"""Versioned destination staging, read-back receipts, explicit cutover and rollback."""

from fastapi import HTTPException
from sqlalchemy import select

from curious_relay.models.application import ContentVersion, Item, Outbox, now
from curious_relay.models.identity import Household

from .canonical import has_indexing_grant
from .config import IntegrationSettings


def destination_config(config, name):
    if name == "primary":
        return config
    raw = config.embedding_destinations.get(name)
    if not raw or set(raw) - {"embedding_model", "embedding_dimensions", "pinecone_host"}:
        raise ValueError(
            "Destination must be configured on the server with an explicit model, dimensions and index host."
        )
    if not all(raw.get(field) for field in ("embedding_model", "embedding_dimensions", "pinecone_host")):
        raise ValueError("Destination configuration is incomplete.")
    return IntegrationSettings.model_validate(config.model_dump() | raw)


def space_for(config):
    return f"openai:{config.embedding_model}:{config.embedding_dimensions}:cosine:plain-v1:sections-v1"


def active_destination(db, household_id):
    row = db.scalar(select(Item).where(Item.household_id == household_id, Item.kind == "embedding_active"))
    return row.payload.get("destination", "primary") if row else "primary"


def receipt(db, row, destination, config, *, graph_ready, vector_ready):
    key = f"{row.id}:{destination}"
    record = next(
        (
            r
            for r in db.scalars(
                select(Item).where(Item.household_id == row.household_id, Item.kind == "embedding_receipt")
            )
            if r.payload.get("key") == key
        ),
        None,
    )
    if record is None:
        record = Item(
            household_id=row.household_id, kind="embedding_receipt", title="Index read-back verification"
        )
        db.add(record)
    record.payload = {
        "key": key,
        "content_version_id": row.id,
        "payload_hash": row.payload_hash,
        "destination": destination,
        "embedding_space": space_for(config),
        "graph_ready": graph_ready,
        "vector_ready": vector_ready,
        "checked_at": now().isoformat(),
    }
    record.status = "ready" if graph_ready and vector_ready else "pending_verification"


def destination_status(db, household_id, config=None):
    config = config or IntegrationSettings()
    rows = [
        r
        for r in db.scalars(
            select(ContentVersion).where(
                ContentVersion.household_id == household_id, ContentVersion.status == "approved"
            )
        )
        if has_indexing_grant(db, r)
    ]
    receipts = list(
        db.scalars(select(Item).where(Item.household_id == household_id, Item.kind == "embedding_receipt"))
    )
    result = []
    for name in ["primary", *config.embedding_destinations]:
        try:
            selected = destination_config(config, name)
            space = space_for(selected)
        except ValueError:
            continue
        verified = {
            r.payload["content_version_id"]
            for r in receipts
            if r.status == "ready"
            and r.payload.get("destination") == name
            and r.payload.get("embedding_space") == space
            and r.payload.get("graph_ready")
            and r.payload.get("vector_ready")
            and any(
                row.id == r.payload["content_version_id"] and row.payload_hash == r.payload["payload_hash"]
                for row in rows
            )
        }
        result.append(
            {
                "destination": name,
                "embedding_space": space,
                "expected": len(rows),
                "verified": len(verified),
                "ready": bool(rows) and len(verified) == len(rows),
                "configured": selected.availability()["configured"],
            }
        )
    return {"active": active_destination(db, household_id), "destinations": result}


def stage_destination(db, household_id, name, config=None):
    config = config or IntegrationSettings()
    try:
        destination_config(config, name)
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    count = 0
    for row in db.scalars(
        select(ContentVersion).where(
            ContentVersion.household_id == household_id, ContentVersion.status == "approved"
        )
    ):
        if has_indexing_grant(db, row):
            db.add(
                Outbox(
                    household_id=row.household_id,
                    kind="catalog_index",
                    resource_id=row.id,
                    payload={"version": row.version, "destination": name},
                )
            )
            count += 1
    db.add(
        Item(
            household_id=household_id,
            kind="embedding_migration",
            title="Embedding destination staging",
            status="pending",
            payload={"destination": name, "expected_versions": count, "created_at": now().isoformat()},
        )
    )
    return count


def cutover_destination(db, household_id, name, reviewed_evaluation, reason, *, rollback=False, config=None):
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    status = destination_status(db, household_id, config)
    target = next((row for row in status["destinations"] if row["destination"] == name), None)
    if not target or not target["ready"] or not reviewed_evaluation:
        raise HTTPException(
            409, "Cutover requires verified exact versions in both stores and a reviewed evaluation."
        )
    active = db.scalar(select(Item).where(Item.household_id == household_id, Item.kind == "embedding_active"))
    previous = active.payload.get("destination", "primary") if active else "primary"
    if rollback and (not active or active.payload.get("previous") != name):
        raise HTTPException(409, "Rollback must select the immediately previous verified destination.")
    if active is None:
        active = Item(
            household_id=household_id, kind="embedding_active", title="Active embedding destination"
        )
        db.add(active)
    active.payload = {
        "destination": name,
        "previous": previous,
        "reviewed_evaluation": True,
        "reason": reason,
        "changed_at": now().isoformat(),
    }
    return {"active": name, "previous": previous}
