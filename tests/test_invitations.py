from curious_relay.models.identity import Membership
from sqlalchemy import select
from test_registration import PASSWORD, register_verified, token


def test_existing_adult_adds_only_invited_family_and_selects_scope(hosted, db):
    client, headers, messages = hosted
    owner, adult = "owner@example.com", "other@example.com"
    for email in (owner, adult):
        register_verified(hosted, email)

    def login(email):
        return {"email": email, "password": PASSWORD}

    own = client.post("/api/auth/login", headers=headers, json=login(owner)).json()["household"]["id"]
    path = "/api/caregiver-invitations"
    for grant in ["*", "evaluation:run", "catalog:publish_shared"]:
        assert (
            client.post(path, json={"email": adult, "permissions": [grant]}, headers=headers).status_code
            == 422
        )

    def invite():
        res = client.post(path, json={"email": adult, "permissions": ["journals:read"]}, headers=headers)
        assert res.status_code == 201
        return res.json()["id"], {
            "email": adult,
            "password": PASSWORD,
            "token": token(messages, adult, "invite"),
        }

    identifier, data = invite()
    client.delete(path + "/" + identifier, headers=headers).raise_for_status()
    assert client.post("/api/auth/invitations/accept", headers=headers, json=data).status_code == 400
    accepted_id, data = invite()
    assert (
        client.post(
            "/api/auth/invitations/accept", headers=headers, json=data | {"password": "a-different-password"}
        ).status_code
        == 401
    )
    assert client.post("/api/auth/invitations/accept", headers=headers, json=data).is_success
    assert client.delete(path + "/" + accepted_id, headers=headers).status_code == 409
    client.post("/api/auth/logout", headers=headers)
    selection = client.post("/api/auth/login", headers=headers, json=login(adult)).json()
    assert selection["family_selection_required"] and len(selection["families"]) == 2
    assert client.get("/api/me").status_code == 401
    chosen = client.post("/api/auth/login", headers=headers, json=login(adult) | {"household_id": own}).json()
    assert chosen["principal"]["permissions"] == ["journals:read"]
    assert client.get("/api/settings").status_code == 403
    assert (
        client.post("/api/auth/reauth", headers=headers, json=login(adult)).json()["household"]["id"] == own
    )
    assert len(list(db.scalars(select(Membership)))) == 3


def test_expired_invite_and_inviter_lost_authority(hosted, db):
    from datetime import timedelta

    from curious_relay.models.base import utcnow
    from curious_relay.models.identity import AccountChallenge, Caregiver

    client, headers, messages = hosted
    email, invited = "inviter@example.org", "new@example.org"
    register_verified(hosted, email)
    client.post(
        "/api/auth/login", headers=headers, json={"email": email, "password": PASSWORD}
    ).raise_for_status()
    for cause in ("expiry", "revoked permission"):
        result = client.post(
            "/api/caregiver-invitations",
            headers=headers,
            json={"email": invited, "permissions": ["journals:read"]},
        )
        result.raise_for_status()
        if cause == "expiry":
            db.get(AccountChallenge, result.json()["id"]).expires_at = utcnow() - timedelta(seconds=1)
        else:
            db.scalar(select(Membership)).permissions = []
        db.commit()
        response = client.post(
            "/api/auth/invitations/accept",
            headers=headers,
            json={"token": token(messages, invited, "invite"), "email": invited, "password": PASSWORD},
        )
        assert response.status_code == (400 if cause == "expiry" else 403)
        assert db.scalar(select(Caregiver).where(Caregiver.email == invited)) is None


def test_shared_adult_keeps_other_family_after_erasure(hosted, db, settings):
    from curious_relay.lifecycle import run_lifecycle_operation
    from curious_relay.models.identity import Caregiver
    from test_lifecycle import confirm, preview

    client, headers, messages = hosted
    first, second = "one@example.org", "two@example.org"
    for email in (first, second):
        register_verified(hosted, email)

    def login(email):
        return {"email": email, "password": PASSWORD}

    home = client.post("/api/auth/login", headers=headers, json=login(second)).json()["household"]["id"]
    first_household = client.post("/api/auth/login", headers=headers, json=login(first)).json()["household"][
        "id"
    ]
    client.post(
        "/api/caregiver-invitations",
        headers=headers,
        json={"email": second, "permissions": ["journals:read"]},
    ).raise_for_status()
    client.post(
        "/api/auth/invitations/accept",
        headers=headers,
        json=login(second) | {"token": token(messages, second, "invite")},
    ).raise_for_status()
    proposal = preview(client, headers)
    confirm(client, headers, proposal).raise_for_status()
    run_lifecycle_operation(settings, proposal["id"])
    adult = db.scalar(select(Caregiver).where(Caregiver.email == second))
    assert adult.is_active
    selected = client.post("/api/auth/login", headers=headers, json=login(second) | {"household_id": home})
    assert selected.is_success
    assert client.get("/api/me").json()["household"]["id"] == home != first_household


def test_concurrent_reissue_replaces_previous_invitation_and_revoke_closes_latest(hosted, db):
    from concurrent.futures import ThreadPoolExecutor

    from curious_relay.models.identity import AccountChallenge

    client, headers, messages = hosted
    owner, adult = "inviter@example.com", "invited@example.com"
    register_verified(hosted, owner)
    client.post(
        "/api/auth/login", headers=headers, json={"email": owner, "password": PASSWORD}
    ).raise_for_status()

    def send(_):
        return client.post(
            "/api/caregiver-invitations", headers=headers, json={"email": adult, "permissions": []}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(send, range(2))) == [201, 201]
    rows = list(db.scalars(select(AccountChallenge).where(AccountChallenge.purpose == "invite")))
    assert len(rows) == 2
    (pending,) = [r for r in rows if not r.used]
    client.delete("/api/caregiver-invitations/" + pending.id, headers=headers).raise_for_status()
    for email, action, url in messages:
        if action == "invite":
            assert (
                client.post(
                    "/api/auth/invitations/accept",
                    headers=headers,
                    json={"email": email, "token": url.split("#token=")[1], "password": PASSWORD},
                ).status_code
                == 400
            )
