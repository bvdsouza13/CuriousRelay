"""Stale browser tabs cannot apply a former session's payload after cookie replacement."""

from curious_relay.models.identity import ChildProfile
from sqlalchemy import select


def test_replaced_cookie_rejects_old_tab_session_binding_before_mutation(authenticated, credentials, db):
    client, headers = authenticated
    original = client.get("/api/me").headers.get("X-Relay-Session")
    assert original
    reauthenticated = client.post("/api/auth/reauth", json=credentials, headers=headers)
    assert reauthenticated.status_code == 200
    replacement = reauthenticated.headers.get("X-Relay-Session")
    assert replacement and replacement != original
    assert client.get("/api/me").headers["X-Relay-Session"] == replacement

    stale = client.post(
        "/api/children",
        headers=headers | {"X-Relay-Session": original},
        json={"display_name": "Previous tab's private profile"},
    )
    assert stale.status_code == 409
    assert stale.headers["X-Relay-Session-Changed"] == "true"
    assert not list(db.scalars(select(ChildProfile)))
    assert client.get("/api/children", headers={"X-Relay-Session": original}).status_code == 409
    current = client.post(
        "/api/children",
        headers=headers | {"X-Relay-Session": replacement},
        json={"display_name": "Current tab's profile"},
    )
    assert current.status_code == 201, current.text
    selected = client.post(
        "/api/auth/child",
        headers=headers,
        json={"child_id": current.json()["id"]},
    )
    assert selected.status_code == 200
    child_stamp = selected.headers.get("X-Relay-Session")
    assert child_stamp and child_stamp not in {original, replacement}
    assert client.get("/api/me").headers["X-Relay-Session"] == child_stamp


def test_stale_logout_cannot_revoke_replacement_session(authenticated, credentials):
    client, headers = authenticated
    original = client.get("/api/me").headers["X-Relay-Session"]
    replacement = client.post("/api/auth/reauth", json=credentials, headers=headers)
    assert replacement.status_code == 200
    stale = client.post("/api/auth/logout", headers=headers | {"X-Relay-Session": original})
    assert stale.status_code == 409
    assert stale.headers["X-Relay-Session-Changed"] == "true"
    assert client.get("/api/me").status_code == 200
