import pytest
from curious_relay.onboarding import FamilyInput
from pydantic import ValidationError


def test_registration_rejects_escalation():
    with pytest.raises(ValidationError):
        FamilyInput(email="adult@example.com", password="a-long-test-password", is_superuser=True)


@pytest.mark.parametrize("demo", [True, False])
def test_local_gate_csrf_and_atomic_first_run(settings, db, credentials, demo):
    from concurrent.futures import ThreadPoolExecutor

    from curious_relay.models.identity import Caregiver, Household, Membership
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from services.api.main import create_app

    local = settings.model_copy(
        update={"demo": demo, "registration_mode": "local_first_run", "allowed_origins": ["http://localhost"]}
    )
    service = create_app(local)
    with TestClient(service, base_url="http://localhost", client=("127.0.0.1", 43000)) as client:
        assert client.get("/api/auth/options").json()["actions"] == ["login", "setup"]
        headers = {
            "Origin": "http://localhost",
            "x-csrftoken": client.get("/api/auth/csrf").json()["csrf_token"],
        }
        assert client.post("/api/auth/setup", json=credentials).status_code == 403
        assert (
            client.post(
                "/api/auth/setup", json=credentials, headers=headers | {"Origin": "https://invalid.example"}
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/auth/setup", json=credentials | {"permissions": ["*"]}, headers=headers
            ).status_code
            == 422
        )
        remote = TestClient(service, base_url="http://localhost", client=("192.0.2.10", 43001))
        assert (
            remote.get("/api/auth/options", headers={"X-Forwarded-For": "127.0.0.1"}).json()[
                "registration_mode"
            ]
            == "closed"
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(
                pool.map(
                    lambda _: client.post("/api/auth/setup", headers=headers, json=credentials), range(2)
                )
            )
        assert sorted(r.status_code for r in responses) == [200, 409]
        assert next(r for r in responses if r.is_success).headers["X-Relay-Session"]
        assert client.get("/api/auth/options").json()["registration_mode"] == "closed"
        for model in (Household, Caregiver, Membership):
            assert db.scalar(select(func.count()).select_from(model)) == 1
        assert not db.scalar(select(Caregiver.is_verified))
        remote.close()
