"""Security regressions against actual PostgreSQL and maintained auth adapters."""

from datetime import datetime, timedelta, timezone

import pytest
from conftest import csrf_headers
from sqlalchemy import select


def test_anonymous_requests_are_rejected_and_registration_is_absent(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/children").status_code == 401
    assert client.post("/api/auth/register", json={}).status_code in {403, 404}


def test_login_requires_csrf_and_same_origin_and_sets_opaque_http_only_cookie(client, credentials):
    assert client.post("/api/auth/login", json=credentials).status_code == 403
    headers = csrf_headers(client)
    evil = {**headers, "Origin": "https://attacker.example"}
    assert client.post("/api/auth/login", json=credentials, headers=evil).status_code == 403
    result = client.post("/api/auth/login", json=credentials, headers=headers)
    assert result.status_code == 200
    assert "HttpOnly" in result.headers["set-cookie"]
    token = client.cookies.get("relay_session")
    assert token and "." not in token
    assert result.json()["principal"]["role"] == "caregiver"
    assert result.json()["principal"]["demo"] is True
    assert "password" not in str(result.json()).lower()


def test_failed_login_is_throttled_even_when_password_later_correct(client, credentials, settings):
    headers = csrf_headers(client)
    wrong = {**credentials, "password": "incorrect-credential"}
    for _ in range(settings.login_max_attempts):
        assert client.post("/api/auth/login", json=wrong, headers=headers).status_code == 401
    assert client.post("/api/auth/login", json=credentials, headers=headers).status_code == 429


def test_child_transition_revokes_parent_token_and_reauth_restores_caregiver(authenticated, credentials):
    client, headers = authenticated
    first = client.post("/api/children", json={"display_name": "Orion"}, headers=headers).json()
    second = client.post("/api/children", json={"display_name": "River"}, headers=headers).json()
    caregiver_token = client.cookies.get("relay_session")
    result = client.post("/api/auth/child", json={"child_id": first["id"]}, headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()["principal"]["role"] == "child"
    assert result.json()["principal"]["permissions"] == []
    assert [p["id"] for p in client.get("/api/children").json()] == [first["id"]]
    assert client.get(f"/api/children/{second['id']}").status_code == 404
    assert client.get("/api/settings").status_code == 403
    assert (
        client.patch(
            f"/api/children/{first['id']}", json={"display_name": "Changed"}, headers=headers
        ).status_code
        == 403
    )
    replay = {"Cookie": f"relay_session={caregiver_token}; csrftoken={headers['x-csrftoken']}"}
    assert client.get("/api/me", headers=replay).status_code == 401
    restored = client.post("/api/auth/reauth", json=credentials, headers=headers)
    assert restored.status_code == 200
    assert restored.json()["principal"]["role"] == "caregiver"


def test_idle_expiry_and_logout_invalidate_server_sessions(authenticated, db, settings):
    from curious_relay.models.identity import AccessToken

    client, headers = authenticated
    token = client.cookies.get("relay_session")
    record = db.get(AccessToken, token)
    record.last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=settings.caregiver_idle_seconds + 1)
    db.commit()
    assert client.get("/api/me").status_code == 401
    assert db.execute(select(AccessToken).where(AccessToken.token == token)).scalar_one_or_none() is None


def test_profile_preferences_and_module_disable_are_persisted(authenticated):
    client, headers = authenticated
    response = client.post(
        "/api/children",
        json={
            "display_name": "Sky",
            "age_range": "9–11",
            "reading_level": "short paragraphs",
            "interests": ["space"],
            "modules": {"reading": True, "soccer": False},
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    child_id = response.json()["id"]
    updated = client.patch(f"/api/children/{child_id}", json={"interests": ["robots"]}, headers=headers)
    assert updated.status_code == 200
    assert client.get(f"/api/children/{child_id}").json()["interests"] == ["robots"]
    client.post("/api/auth/child", json={"child_id": child_id}, headers=headers)
    assert client.get("/api/modules/soccer").status_code == 403
    assert client.get("/api/modules/reading").status_code == 200


def test_membership_permissions_are_not_implied_by_caregiver_role(authenticated, db, owner):
    from curious_relay.models.identity import Membership

    client, headers = authenticated
    membership = db.execute(
        select(Membership).where(Membership.caregiver_id == owner["caregiver_id"])
    ).scalar_one()
    membership.permissions = ["journals:read"]
    db.commit()
    assert client.post("/api/children", json={"display_name": "Blocked"}, headers=headers).status_code == 403
    assert client.patch("/api/settings", json={"display_name": "Blocked"}, headers=headers).status_code == 403


def test_logout_revokes_even_a_replayed_cookie(authenticated):
    client, headers = authenticated
    token = client.cookies.get("relay_session")
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/me", headers={"Cookie": f"relay_session={token}"}).status_code == 401


def test_bootstrap_rolls_back_account_if_household_creation_fails(settings, db, credentials):
    import asyncio

    from curious_relay.cli import bootstrap_caregiver
    from curious_relay.models.identity import Caregiver
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    db.execute(text("ALTER TABLE households ADD CONSTRAINT injected_failure CHECK (false)"))
    db.commit()
    with pytest.raises(IntegrityError):
        asyncio.run(bootstrap_caregiver(settings, household_name="Atomic family", **credentials))
    assert db.scalars(select(Caregiver)).all() == []


def test_protected_profile_changes_require_recent_reauthentication(authenticated, db, settings, credentials):
    from curious_relay.models.identity import AccessToken

    client, headers = authenticated
    token = db.get(AccessToken, client.cookies.get("relay_session"))
    token.reauthenticated_at = datetime.now(timezone.utc) - timedelta(
        seconds=settings.recent_auth_seconds + 1
    )
    db.commit()
    assert (
        client.post("/api/children", json={"display_name": "Protected"}, headers=headers).status_code == 403
    )
    assert client.post("/api/auth/reauth", json=credentials, headers=headers).status_code == 200
    assert (
        client.post("/api/children", json={"display_name": "Protected"}, headers=headers).status_code == 201
    )


def test_other_household_selectors_are_rejected(authenticated, db):
    from curious_relay.models.identity import ChildProfile, Household

    client, headers = authenticated
    other = Household(display_name="Another household", demo=True)
    db.add(other)
    db.flush()
    child = ChildProfile(household_id=other.id, display_name="Private sibling")
    db.add(child)
    db.commit()
    assert client.get(f"/api/children/{child.id}").status_code == 404
    assert client.post("/api/auth/child", json={"child_id": child.id}, headers=headers).status_code == 404


def test_owner_cannot_choose_another_adults_password(authenticated):
    client, headers = authenticated
    credentials = {"email": "helper@example.com", "password": "test-only-helper-credential"}
    response = client.post(
        "/api/caregivers",
        json={**credentials, "display_name": "Helper", "permissions": ["journals:read"]},
        headers=headers,
    )
    assert response.status_code == 410
    client.post("/api/auth/logout", headers=headers)
    assert client.post("/api/auth/login", json=credentials, headers=headers).status_code == 401


def test_settings_reject_deceptive_localhost_and_mixed_data_modes(settings):
    from curious_relay.config import Settings
    from pydantic import ValidationError

    values = settings.model_dump()
    with pytest.raises(ValidationError):
        Settings(**{**values, "allowed_origins": ["http://localhost.attacker.example"]})
    with pytest.raises(ValidationError):
        Settings(**{**values, "demo": False})
