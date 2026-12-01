from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from conftest import csrf_headers
from curious_relay.models.base import utcnow
from curious_relay.models.identity import AccessToken, AccountChallenge, Caregiver, ChildProfile, Household
from fastapi.testclient import TestClient
from sqlalchemy import func, select

PASSWORD = "example-long-password"


def account(email):
    return {
        "email": email,
        "password": PASSWORD,
        "display_name": "Adult",
        "household_name": email.split("@")[0],
    }


def token(messages, email, purpose):
    return next(
        url.split("#token=")[1]
        for recipient, action, url in reversed(messages)
        if recipient == email and action == purpose
    )


def register_verified(fixture, email):
    client, headers, messages = fixture
    assert client.post("/api/auth/register", headers=headers, json=account(email)).status_code == 202
    payload = {"token": token(messages, email, "verify"), "password": PASSWORD}
    assert client.post("/api/auth/verification/confirm", headers=headers, json=payload).is_success
    return payload


def test_registration_verification_and_rotating_recovery(hosted, db):
    client, headers, messages = hosted
    email = "first@example.com"
    data = account(email)
    login = {"email": email, "password": PASSWORD}
    result = client.post("/api/auth/register", headers=headers, json=data)
    assert result.status_code == 202 and result.json() == {"status": "accepted"}
    assert client.post("/api/auth/login", headers=headers, json=login).status_code == 403
    verify = {"token": token(messages, email, "verify"), "password": PASSWORD}
    assert (
        client.post(
            "/api/auth/password/reset", headers=headers, json=verify | {"password": PASSWORD}
        ).status_code
        == 400
    )
    assert client.post("/api/auth/verification/confirm", headers=headers, json=verify).is_success
    assert client.post("/api/auth/verification/confirm", headers=headers, json=verify).status_code == 400
    session = client.post("/api/auth/login", headers=headers, json=login).json()
    assert not session["children"] and not session["principal"]["platform_operator"]
    assert client.get("/api/caregiver/evaluation/status").status_code == 403
    assert client.get("/api/caregiver/integrations/operations").status_code == 403
    assert client.get("/api/caregiver/integrations/destinations").status_code == 403
    assert client.post("/api/caregivers", json=data | {"permissions": []}, headers=headers).status_code == 410
    second = TestClient(client.app)
    other_headers = csrf_headers(second)
    second.post("/api/auth/login", headers=other_headers, json=login).raise_for_status()
    child = second.post("/api/children", headers=other_headers, json={"display_name": "Kid"}).json()
    second.post("/api/auth/child", headers=other_headers, json={"child_id": child["id"]}).raise_for_status()
    known = client.post("/api/auth/password/forgot", headers=headers, json={"email": email})
    unknown = client.post("/api/auth/password/forgot", headers=headers, json={"email": "unknown@example.com"})
    assert known.json() == unknown.json()
    reset = {"token": token(messages, email, "reset"), "password": "another-long-password"}
    assert client.post("/api/auth/password/reset", headers=headers, json=reset).is_success
    assert client.post("/api/auth/password/reset", headers=headers, json=reset).status_code == 400
    assert db.scalar(select(func.count()).select_from(AccessToken)) == 0
    assert client.get("/api/me").status_code == second.get("/api/me").status_code == 401
    second.close()


def test_duplicate_concurrent_registration_and_expired_link(hosted, db):
    client, headers, messages = hosted
    email = "twice@example.com"

    def register(_):
        return client.post("/api/auth/register", json=account(email), headers=headers).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(register, range(2))) == [202, 202]
    for model, count in [(Caregiver, 1), (Household, 1), (ChildProfile, 0)]:
        assert db.scalar(select(func.count()).select_from(model)) == count
    row = db.scalar(select(AccountChallenge))
    row.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert (
        client.post(
            "/api/auth/verification/confirm",
            headers=headers,
            json={"token": token(messages, email, "verify"), "password": PASSWORD},
        ).status_code
        == 400
    )


def test_operator_jobs_reject_an_owner_and_reset_expiry(hosted, db, settings):
    from curious_relay.auth import Principal
    from curious_relay.catalog_operations import _guard, enqueue_work
    from curious_relay.models.application import Item, Job
    from fastapi import HTTPException

    email = "jobs@example.com"
    client, headers, messages = hosted
    register_verified(hosted, email)
    result = client.post("/api/auth/login", headers=headers, json={"email": email, "password": PASSWORD})
    p = Principal.model_validate(result.json()["principal"])
    with pytest.raises(HTTPException) as denied:
        enqueue_work(db, p, "catalog_evaluation", {}, "unauthorized")
    assert denied.value.status_code == 403
    resource = Item(
        household_id=p.household_id,
        kind="catalog_evaluation_request",
        title="Forged",
        payload={"authorized_by": p.caregiver_id},
        status="queued",
    )
    db.add(resource)
    db.flush()
    job = Job(
        household_id=p.household_id,
        kind="catalog_evaluation",
        resource_id=resource.id,
        auth_session_id=result.headers["X-Relay-Session"],
    )
    db.add(job)
    db.commit()
    assert not _guard(db, settings, job, resource)
    client.post("/api/auth/password/forgot", headers=headers, json={"email": email}).raise_for_status()
    db.scalar(select(AccountChallenge).where(AccountChallenge.purpose == "reset")).expires_at = (
        utcnow() - timedelta(seconds=1)
    )
    db.commit()
    assert (
        client.post(
            "/api/auth/password/reset",
            headers=headers,
            json={"token": token(messages, email, "reset"), "password": "another-password"},
        ).status_code
        == 400
    )


def test_address_owner_chooses_credentials_when_verifying(hosted):
    client, headers, messages = hosted
    email = "address-owner@example.org"
    client.post("/api/auth/register", headers=headers, json=account(email)).raise_for_status()
    verification = {"token": token(messages, email, "verify")}
    invalid = client.post("/api/auth/verification/confirm", headers=headers, json=verification)
    assert invalid.status_code == 422 and verification["token"] not in invalid.text
    password = "chosen-by-address-owner"
    client.post(
        "/api/auth/verification/confirm", headers=headers, json=verification | {"password": password}
    ).raise_for_status()
    assert (
        client.post(
            "/api/auth/login", headers=headers, json={"email": email, "password": PASSWORD}
        ).status_code
        == 401
    )
    client.post(
        "/api/auth/login", headers=headers, json={"email": email, "password": password}
    ).raise_for_status()


def test_mail_transient_and_permanent_failures_do_not_block_other_recipients(settings, db):
    import smtplib

    from curious_relay.mail import deliver_pending
    from curious_relay.models.identity import MailDelivery

    causes = ["temporary", "permanent", "ok"]
    for cause in causes:
        row = AccountChallenge(
            email=cause + "@example.org",
            purpose="verify",
            digest=cause,
            expires_at=utcnow() + timedelta(minutes=10),
        )
        db.add(row)
        db.flush()
        db.add(MailDelivery(challenge_id=row.id))
    db.commit()

    def capture(email, *args):
        if email.startswith("temporary"):
            raise ConnectionError("temporary SMTP interruption")
        if email.startswith("permanent"):
            raise smtplib.SMTPRecipientsRefused({email: (550, b"unavailable")})

    deliver_pending(db, settings, capture)
    statuses = {
        row.email.split("@")[0]: delivery
        for row, delivery in db.execute(select(AccountChallenge, MailDelivery).join(MailDelivery))
    }
    assert statuses["temporary"].status == "pending" and statuses["temporary"].next_attempt_at > utcnow()
    assert statuses["permanent"].status == "failed" and statuses["permanent"].sent_at is None
    assert statuses["ok"].status == "sent"
    assert all(delivery.attempts == 1 for delivery in statuses.values())
