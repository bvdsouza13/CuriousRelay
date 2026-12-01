"""Local multi-family signup is opt-in and never enables public registration."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from curious_relay.config import Settings
from curious_relay.models.identity import AccountChallenge, Caregiver, Household, MailDelivery, Membership
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from services.api.main import create_app

PASSWORD = "Synthetic-local-signup-password!"


def account(email="new@example.com"):
    return {
        "email": email,
        "password": PASSWORD,
        "display_name": "Local parent",
        "household_name": "Local family",
    }


def local_app(settings, **overrides):
    # Runtime guards must remain effective even if a caller copies settings without validation.
    return create_app(
        settings.model_copy(
            update={
                "registration_mode": "local_signup",
                "allowed_origins": ["http://localhost"],
                **overrides,
            }
        )
    )


def headers(client, origin="http://localhost"):
    return {"Origin": origin, "x-csrftoken": client.get("/api/auth/csrf").json()["csrf_token"]}


def test_local_signup_keeps_existing_account_and_creates_separate_empty_families(
    settings, db, owner, credentials
):
    app = local_app(settings)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 43000)) as original:
        original_headers = headers(original)
        original.post("/api/auth/login", json=credentials, headers=original_headers).raise_for_status()
        prior = original.get("/api/me").json()
        child = original.post(
            "/api/children", json={"display_name": "Original child"}, headers=original_headers
        ).json()
        with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 43001)) as newcomer:
            assert newcomer.get("/api/auth/options").json() == {
                "registration_mode": "local_signup",
                "actions": ["login", "setup"],
            }
            new_headers = headers(newcomer)
            result = newcomer.post("/api/auth/setup", json=account(), headers=new_headers)
            assert result.status_code == 200, result.text
            assert result.headers["X-Relay-Session"]
            identity = newcomer.get("/api/me").json()
            assert identity["household"]["id"] != prior["household"]["id"]
            assert identity["children"] == []
            assert not identity["principal"]["platform_operator"]
            assert (
                newcomer.patch(
                    f"/api/children/{child['id']}", json={"display_name": "Wrong family"}, headers=new_headers
                ).status_code
                == 404
            )
            assert newcomer.get("/api/caregiver/integrations/operations").status_code == 403
            assert newcomer.get("/api/auth/options").json()["registration_mode"] == "local_signup"
            assert (
                newcomer.post(
                    "/api/auth/register", json=account("hosted@example.com"), headers=new_headers
                ).status_code
                == 403
            )
            newcomer.post("/api/auth/logout", headers=new_headers).raise_for_status()
            newcomer.post("/api/auth/login", json=account(), headers=new_headers).raise_for_status()
            assert newcomer.get("/api/me").json()["household"] == identity["household"]
        assert original.get("/api/me").json()["children"][0]["display_name"] == "Original child"
        original.post("/api/auth/logout", headers=original_headers).raise_for_status()
        original.post("/api/auth/login", json=credentials, headers=original_headers).raise_for_status()
        assert original.get("/api/me").json()["household"] == prior["household"]
    for model in (Caregiver, Household, Membership):
        assert db.scalar(select(func.count()).select_from(model)) == 2
    assert not db.scalar(select(Caregiver.is_verified).where(Caregiver.email == "new@example.com"))
    for model in (AccountChallenge, MailDelivery):
        assert db.scalar(select(func.count()).select_from(model)) == 0


def test_duplicate_local_signup_is_atomic_case_insensitive_and_preserves_password(settings, db):
    with TestClient(local_app(settings), base_url="http://localhost", client=("127.0.0.1", 43000)) as client:
        request_headers = headers(client)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda email: client.post(
                        "/api/auth/setup", json=account(email), headers=request_headers
                    ),
                    ["duplicate@example.com", "DUPLICATE@example.com"],
                )
            )
        assert sorted(response.status_code for response in results) == [200, 409]
        changed = account("duplicate@example.com") | {"password": "Attacker-replacement-password!"}
        assert client.post("/api/auth/setup", json=changed, headers=request_headers).status_code == 409
        assert client.post("/api/auth/login", json=changed, headers=request_headers).status_code == 401
        assert (
            client.post(
                "/api/auth/login", json=account("duplicate@example.com"), headers=request_headers
            ).status_code
            == 200
        )
    for model in (Caregiver, Household, Membership):
        assert db.scalar(select(func.count()).select_from(model)) == 1


@pytest.mark.parametrize(
    "overrides,host,peer",
    [
        ({"demo": False}, "localhost", "127.0.0.1"),
        ({}, "localhost", "192.0.2.15"),
        ({}, "public.example", "127.0.0.1"),
        ({"allowed_origins": ["https://public.example"]}, "localhost", "127.0.0.1"),
        ({"registration_mode": "closed"}, "localhost", "127.0.0.1"),
    ],
)
def test_local_signup_rejects_nonlocal_or_real_requests(settings, db, overrides, host, peer):
    app = local_app(settings, **overrides)
    with TestClient(app, base_url=f"http://{host}", client=(peer, 43000)) as client:
        forwarded = {"X-Forwarded-For": "127.0.0.1", "X-Forwarded-Host": "localhost"}
        assert client.get("/api/auth/options", headers=forwarded).json() == {
            "registration_mode": "closed",
            "actions": ["login"],
        }
        origin = overrides.get("allowed_origins", ["http://localhost"])[0]
        assert (
            client.post(
                "/api/auth/setup", json=account(), headers=headers(client, origin) | forwarded
            ).status_code
            == 403
        )
    assert db.scalar(select(func.count()).select_from(Caregiver)) == 0
    assert db.scalar(select(func.count()).select_from(Household)) == 0


def test_local_signup_enforces_csrf_permissions_and_rate_limit(settings, db):
    with TestClient(
        local_app(settings, login_max_attempts=2), base_url="http://localhost", client=("127.0.0.1", 43000)
    ) as client:
        request_headers = headers(client)
        assert client.post("/api/auth/setup", json=account()).status_code == 403
        assert (
            client.post(
                "/api/auth/setup", json=account(), headers=request_headers | {"Origin": "http://evil.example"}
            ).status_code
            == 403
        )
        for extra in (
            {"is_superuser": True},
            {"is_verified": True},
            {"permissions": ["*"]},
            {"household_id": "another-family"},
        ):
            assert (
                client.post("/api/auth/setup", json=account() | extra, headers=request_headers).status_code
                == 422
            )
        assert client.post("/api/auth/setup", json=account(), headers=request_headers).status_code == 200
        assert client.post("/api/auth/setup", json=account(), headers=request_headers).status_code == 409
        assert client.post("/api/auth/setup", json=account(), headers=request_headers).status_code == 429
    assert db.scalar(select(func.count()).select_from(Household)) == 1


def test_local_signup_configuration_accepts_only_synthetic_loopback(settings):
    data = settings.model_dump() | {
        "registration_mode": "local_signup",
        "allowed_origins": ["http://localhost"],
    }
    assert Settings.model_validate(data).registration_mode == "local_signup"
    real = data | {
        "demo": False,
        "database_url": make_url(settings.database_url)
        .set(database="curious_relay_real")
        .render_as_string(hide_password=False),
        "media_root": "/tmp/private-real-media",
    }
    public = data | {"allowed_origins": ["https://public.example"], "secure_cookies": True}
    for invalid in (real, public):
        with pytest.raises(ValidationError, match="Local signup requires"):
            Settings.model_validate(invalid)
