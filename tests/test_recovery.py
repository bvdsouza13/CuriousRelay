"""Local administrator recovery against PostgreSQL and the maintained password manager."""

import asyncio
import secrets
import warnings
from datetime import timedelta

import pytest
from curious_relay import cli
from curious_relay.auth import UserManager
from curious_relay.models.base import utcnow
from curious_relay.models.identity import AccessToken, Caregiver, ChildProfile, LoginThrottle
from fastapi_users import exceptions
from sqlalchemy import select, text


def seed_sessions(db, owner):
    child = ChildProfile(household_id=owner["household_id"], display_name="Synthetic profile")
    other = Caregiver(email="another@example.com", hashed_password="unused")
    db.add_all([child, other])
    db.flush()
    db.add_all(
        [
            AccessToken(token="owner-session", user_id=owner["caregiver_id"], role="caregiver"),
            AccessToken(
                token="child-session", user_id=owner["caregiver_id"], role="child", child_id=child.id
            ),
            AccessToken(token="other-session", user_id=other.id, role="caregiver"),
            LoginThrottle(
                key="account:owner@example.com", attempts=5, locked_until=utcnow() + timedelta(hours=1)
            ),
            LoginThrottle(key="account:another@example.com", attempts=2),
            LoginThrottle(key="ip:127.0.0.1", attempts=2),
        ]
    )
    db.commit()


def test_recovery_uses_manager_and_revokes_all_account_sessions(settings, db, owner, monkeypatch):
    seed_sessions(db, owner)
    updated = []
    original = UserManager.update

    async def tracked_update(self, update, user, **kwargs):
        updated.append((user.id, kwargs))
        return await original(self, update, user, **kwargs)

    monkeypatch.setattr(UserManager, "update", tracked_update)
    password = secrets.token_urlsafe(24)
    result = asyncio.run(
        cli.recover_caregiver_password(settings, email="  OWNER@EXAMPLE.COM  ", password=password)
    )
    db.expire_all()
    assert result == {"caregiver_id": owner["caregiver_id"], "revoked_sessions": 2}
    assert updated == [(owner["caregiver_id"], {"safe": True})]
    caregiver = db.get(Caregiver, owner["caregiver_id"])
    from pwdlib import PasswordHash

    assert PasswordHash.recommended().verify(password, caregiver.hashed_password)
    assert list(db.scalars(select(AccessToken.token))) == ["other-session"]
    assert db.get(LoginThrottle, "account:owner@example.com") is None
    assert db.get(LoginThrottle, "account:another@example.com").attempts == 2
    assert db.get(LoginThrottle, "ip:127.0.0.1").attempts == 2


def test_invalid_password_changes_nothing(settings, db, owner):
    seed_sessions(db, owner)
    before = db.get(Caregiver, owner["caregiver_id"]).hashed_password
    with pytest.raises(exceptions.InvalidPasswordException):
        asyncio.run(cli.recover_caregiver_password(settings, email="owner@example.com", password="short"))
    db.expire_all()
    assert db.get(Caregiver, owner["caregiver_id"]).hashed_password == before
    assert len(list(db.scalars(select(AccessToken)))) == 3
    assert db.get(LoginThrottle, "account:owner@example.com").attempts == 5


def test_cleanup_failure_rolls_back_manager_password_commit(settings, db, owner):
    seed_sessions(db, owner)
    before = db.get(Caregiver, owner["caregiver_id"]).hashed_password
    db.execute(text("""
        CREATE FUNCTION prevent_throttle_delete() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'injected cleanup failure'; END $$
    """))
    db.execute(text("""
        CREATE TRIGGER prevent_throttle_delete BEFORE DELETE ON login_throttles
        FOR EACH ROW EXECUTE FUNCTION prevent_throttle_delete()
    """))
    db.commit()
    with pytest.raises(Exception, match="injected cleanup failure"):
        asyncio.run(
            cli.recover_caregiver_password(
                settings, email="owner@example.com", password=secrets.token_urlsafe(24)
            )
        )
    db.expire_all()
    assert db.get(Caregiver, owner["caregiver_id"]).hashed_password == before
    assert len(list(db.scalars(select(AccessToken)))) == 3
    assert db.get(LoginThrottle, "account:owner@example.com").attempts == 5


def test_recovery_unknown_account_does_not_create_account(settings, db, owner):
    with pytest.raises(exceptions.UserNotExists):
        asyncio.run(
            cli.recover_caregiver_password(
                settings, email="missing@example.com", password=secrets.token_urlsafe(24)
            )
        )
    assert len(list(db.scalars(select(Caregiver)))) == 1


def test_cli_recovery_password_is_hidden_and_not_printed(settings, db, owner, monkeypatch, capsys):
    password = secrets.token_urlsafe(24)
    prompts = []
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr("sys.argv", ["relay-admin", "recover-caregiver"])
    monkeypatch.setattr("builtins.input", lambda _: "owner@example.com")

    def hidden_input(prompt):
        prompts.append(prompt)
        return password

    monkeypatch.setattr(cli, "getpass", hidden_input)
    cli.main()
    captured = capsys.readouterr()
    assert len(prompts) == 2
    assert password not in captured.out + captured.err
    assert "recovered" in captured.out.lower()


def test_cli_bootstrap_uses_configured_media_root(settings, db, monkeypatch):
    from curious_relay import seed

    calls = []
    password = secrets.token_urlsafe(24)
    answers = iter(["bootstrap@example.com", "Caregiver", "Synthetic household"])
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr("sys.argv", ["relay-admin", "bootstrap-caregiver"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(cli, "getpass", lambda _: password)
    monkeypatch.setattr(seed, "seed_household", lambda db, household, media_root: calls.append(media_root))
    cli.main()
    assert calls == [settings.media_root]


def test_cli_refuses_unhidden_password_fallback(monkeypatch):
    def unavailable_terminal(_):
        warnings.warn("Cannot control terminal echo", cli.GetPassWarning, stacklevel=2)

    monkeypatch.setattr(cli, "getpass", unavailable_terminal)
    with pytest.raises(SystemExit, match="hidden password input"):
        cli._read_password()


def test_cli_password_mismatch_stops_before_recovery(settings, monkeypatch):
    values = iter(["synthetic-first-password", "synthetic-second-password"])
    monkeypatch.setattr("sys.argv", ["relay-admin", "recover-caregiver"])
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr("builtins.input", lambda _: "owner@example.com")
    monkeypatch.setattr(cli, "getpass", lambda _: next(values))
    with pytest.raises(SystemExit, match="Passwords did not match"):
        cli.main()


def test_cli_database_error_does_not_print_credentials(monkeypatch, capsys):
    secret = secrets.token_urlsafe(24)
    monkeypatch.setattr("sys.argv", ["relay-admin", "recover-caregiver"])

    def failed_settings():
        raise ValueError(secret)

    monkeypatch.setattr(cli, "Settings", failed_settings)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert secret not in str(exc.value)
    captured = capsys.readouterr()
    assert secret not in captured.out + captured.err
