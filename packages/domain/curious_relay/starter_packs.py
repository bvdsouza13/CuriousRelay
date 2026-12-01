"""Versioned, explicit family provisioning. No demo seeding or external ingestion."""

import copy
import json
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .api_catalog import AuthorInput, create_version, validate_for_publication
from .api_common import capability, payload_hash
from .auth import authorize_child
from .lifecycle import is_erased
from .media_sources import youtube_id_from_payload
from .models.application import ContentVersion, Item, Outbox, now
from .models.identity import Household

ROOT = Path(__file__).resolve().parents[3] / "content" / "starter"
CATALOG_HANDLERS = {
    "reading_strategy": "reading",
    "passage": "reading",
    "external_resource": "reading",
    "drill": "soccer",
    "video": "soccer",
    "social_story": "help",
    "building_project": "projects",
}
PRIVATE_HANDLERS: dict[str, str] = {"support_card": "help"}


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    child_id: str
    pack_id: str = Field(min_length=1, max_length=40)
    version: int = Field(ge=1)
    selected_resource_ids: list[str] = Field(default_factory=list, max_length=200)
    routine_template_ids: list[str] = Field(default_factory=list, max_length=20)
    routine_task_ids: list[str] | None = Field(default=None, max_length=100)


class ApplySelection(Selection):
    preview_hash: str = Field(min_length=64, max_length=64)
    reviewed_resource_ids: list[str] = Field(max_length=200)
    request_key: str = Field(min_length=1, max_length=100)


def load_pack(pack_id, version):
    manifest = json.loads((ROOT / "manifest.json").read_text())
    section = next((s for s in manifest["sections"] if s["id"] == pack_id and s["version"] == version), None)
    if section is None:
        raise HTTPException(422, "This starter-pack version is unavailable.")
    pack = json.loads((ROOT / section["path"]).read_text())
    for row in pack["resources"]:
        digest = sha256(
            json.dumps(
                {k: v for k, v in row.items() if k != "content_hash"},
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode()
        ).hexdigest()
        if digest != row["content_hash"]:
            raise HTTPException(409, "Starter content changed. A new reviewed manifest version is required.")
    return pack


def canonical(child_id, pack_id, local_id):
    return "starter-" + sha256(f"{child_id}:{pack_id}:{local_id}".encode()).hexdigest()[:40]


def current_resource(db, household_id, child_id, pack_id, row):
    if row["kind"] in PRIVATE_HANDLERS:
        return db.scalar(
            select(Item).where(
                Item.household_id == household_id,
                Item.child_id == child_id,
                Item.id == canonical(child_id, pack_id, row["id"])[:36],
            )
        )
    return db.scalar(
        select(ContentVersion)
        .where(
            ContentVersion.household_id == household_id,
            ContentVersion.canonical_id == canonical(child_id, pack_id, row["id"]),
        )
        .order_by(ContentVersion.created_at.desc())
        .limit(1)
    )


def available_strategy(db, existing, child_id):
    if existing is None:
        return None
    clauses = (
        ContentVersion.household_id == existing.household_id,
        ContentVersion.child_id == child_id,
        ContentVersion.kind == "reading_strategy",
        ContentVersion.canonical_id == existing.canonical_id,
        ContentVersion.status == "approved",
    )
    approved = db.scalar(
        select(ContentVersion).where(*clauses).order_by(ContentVersion.created_at.desc()).limit(1)
    )
    if approved and not is_erased(db, approved.household_id, child_id=child_id, content_id=approved.id):
        return approved
    return None


def strategy_dependencies(db, passage, index, household_id, child_id, pack_id):
    """Resolve dependencies for a new passage without changing an existing local strategy."""
    skills = {question["skill"] for question in passage["payload"]["questions"]}
    resolved = {}
    for identifier in passage["payload"].get("strategy_version_ids", []):
        entry = index.get(identifier)
        if not entry or entry["kind"] != "reading_strategy":
            return None
        existing = current_resource(db, household_id, child_id, pack_id, entry)
        approved = available_strategy(db, existing, child_id)
        if existing and not approved:
            return None
        payload = approved.payload if approved else entry["payload"]
        if skills.isdisjoint(payload["skills"]):
            return None
        resolved[identifier] = approved
    return resolved


def family_youtube_ids(db, household_id):
    payloads = db.scalars(
        select(ContentVersion.payload).where(
            ContentVersion.household_id == household_id,
            ContentVersion.kind == "video",
            ContentVersion.status.notin_(["deleted", "rejected"]),
        )
    )
    return {youtube_id_from_payload(payload) for payload in payloads if payload.get("provider") == "youtube"}


def preview_routines(db, p, profile, family, data, routines):
    templates = [copy.deepcopy(routines[identifier]) for identifier in sorted(set(data.routine_template_ids))]
    available_tasks = {task["id"] for template in templates for task in template["payload"]["tasks"]}
    chosen_tasks = available_tasks if data.routine_task_ids is None else set(data.routine_task_ids)
    if not chosen_tasks <= available_tasks:
        raise HTTPException(422, "Select tasks from the chosen routine templates.")
    if not chosen_tasks:
        return [], []
    capability(p, "manage_settings")
    for template in templates:
        template["payload"]["tasks"] = [
            task for task in template["payload"]["tasks"] if task["id"] in chosen_tasks
        ]
    templates = [template for template in templates if template["payload"]["tasks"]]
    if not profile.modules.get("routines", False) or not family.modules.get("routines", False):
        return [], [{"id": row["id"], "reason": "Routines are disabled for this child."} for row in templates]
    existing = list(
        db.scalars(
            select(Item)
            .where(
                Item.household_id == p.household_id,
                Item.child_id == profile.id,
                Item.kind == "routine",
            )
            .order_by(Item.id)
        )
    )
    for template in templates:
        template["existing"] = [
            dict(id=row.id, title=row.title, status=row.status, payload=row.payload)
            for row in existing
            if row.payload.get("starter_template") == f"{data.pack_id}:{template['id']}"
            and row.payload.get("starter_task") in chosen_tasks
        ]
    return templates, []


def preview(db, p, data: Selection):
    capability(p, "approve_content")
    profile = authorize_child(db, p, data.child_id)
    family = db.get(Household, p.household_id)
    pack = load_pack(data.pack_id, data.version)
    index = {r["id"]: r for r in pack["resources"]}
    routines = {r["id"]: r for r in pack.get("routines", [])}
    requested = set(data.selected_resource_ids)
    if not requested <= set(index) or not set(data.routine_template_ids) <= set(routines):
        raise HTTPException(422, "Select current resources from this starter pack.")
    selected, skipped = {}, []
    existing_youtube_ids = None
    for resource_id in sorted(requested):
        row = index[resource_id]
        module = (CATALOG_HANDLERS | PRIVATE_HANDLERS).get(row["kind"])
        if not module:
            raise HTTPException(422, "This content kind is not available in this release.")
        if not profile.modules.get(module, False) or not family.modules.get(module, False):
            skipped.append({"id": resource_id, "reason": f"{module.title()} is disabled for this child."})
            continue
        if resource_id in selected:
            continue
        existing = current_resource(db, p.household_id, profile.id, data.pack_id, row)
        if not existing and row["kind"] == "passage":
            dependencies = strategy_dependencies(db, row, index, p.household_id, profile.id, data.pack_id)
            if dependencies is None:
                skipped.append(
                    {"id": resource_id, "reason": f"{row['title']} needs an available reading strategy."}
                )
                continue
            selected.update(dependencies)
        if not existing and row["kind"] == "video":
            if existing_youtube_ids is None:
                existing_youtube_ids = family_youtube_ids(db, p.household_id)
            if youtube_id_from_payload(row["payload"]) in existing_youtube_ids:
                skipped.append(
                    {"id": resource_id, "reason": f"{row['title']} is already in the family video library."}
                )
                continue
        selected[resource_id] = existing

    resources = []
    for resource_id in sorted(selected, key=lambda rid: (index[rid]["kind"] != "reading_strategy", rid)):
        row, existing = index[resource_id], selected[resource_id]
        resources.append(
            copy.deepcopy(row)
            | {
                "dependency": resource_id not in requested,
                "action": "preserve_existing"
                if existing
                else ("create_video_draft" if row["kind"] == "video" else "approve_after_review"),
                "existing_id": existing.id if existing else None,
                "existing_status": existing.status if existing else None,
                "existing_hash": payload_hash(existing.payload) if existing else None,
            }
        )
    selected_routines, skipped_routines = preview_routines(db, p, profile, family, data, routines)
    snapshot = {
        "child_id": profile.id,
        "pack_id": data.pack_id,
        "version": data.version,
        "pack_hash": payload_hash(pack),
        "resources": resources,
        "routines": selected_routines,
        "skipped": skipped + skipped_routines,
        "suitability": {
            "age_range": profile.age_range,
            "reading_level": profile.reading_level,
            "preferences": profile.preferences,
            "modules": profile.modules,
            "family_modules": family.modules,
        },
    }
    return snapshot | {"preview_hash": payload_hash(snapshot)}


def apply(db, p, data: ApplySelection):
    capability(p, "approve_content")
    authorize_child(db, p, data.child_id)
    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    fingerprint = payload_hash(data.model_dump(exclude_none=True))
    receipt_id = canonical(data.child_id, "apply", data.request_key)[:36]
    receipt = db.scalar(
        select(Item).where(
            Item.id == receipt_id,
            Item.household_id == p.household_id,
            Item.child_id == data.child_id,
            Item.kind == "starter_pack_apply",
        )
    )
    if receipt:
        if receipt.payload.get("request_hash") != fingerprint:
            raise HTTPException(409, "This request key already refers to a different starter selection.")
        return receipt.payload["result"]
    view = preview(db, p, data)
    if data.preview_hash != view["preview_hash"]:
        raise HTTPException(409, "The selection or child settings changed. Preview and review again.")
    if set(data.reviewed_resource_ids) != {r["id"] for r in view["resources"]}:
        raise HTTPException(422, "Review every selected resource and its dependencies before applying.")
    result = {"created": [], "reused": [], "drafts": [], "routines": [], "skipped": view["skipped"]}
    versions = {}
    for resource in view["resources"]:
        if resource["existing_id"]:
            result["reused"].append(resource["existing_id"])
            if resource["kind"] in CATALOG_HANDLERS:
                versions[resource["id"]] = db.get(ContentVersion, resource["existing_id"]).version
            continue
        payload = copy.deepcopy(resource["payload"])
        if resource["kind"] == "support_card":
            from .social.schemas import SupportCardPayload

            payload = SupportCardPayload.model_validate(payload).model_dump(mode="json")
            card = Item(
                id=canonical(data.child_id, data.pack_id, resource["id"])[:36],
                household_id=p.household_id,
                child_id=data.child_id,
                kind="support_card",
                title=payload["label"],
                payload=payload,
                status="approved",
            )
            db.add(card)
            db.flush()
            result["created"].append(card.id)
            continue
        if resource["kind"] == "passage":
            payload["strategy_version_ids"] = [
                versions[rid] for rid in payload.get("strategy_version_ids", [])
            ]
        if resource["kind"] == "external_resource":
            household = db.get(Household, p.household_id)
            date = now().astimezone(ZoneInfo(household.timezone)).date()
            payload.update(review_status="reviewed", reviewed_date=date.isoformat())
        row = create_version(
            db,
            p.household_id,
            AuthorInput(
                kind=resource["kind"],
                title=resource["title"],
                payload=payload,
                canonical_id=canonical(data.child_id, data.pack_id, resource["id"]),
            ),
            child_id=data.child_id,
        )
        row.child_id = data.child_id
        if resource["kind"] != "video":
            validate_for_publication(row, db)
            row.status, row.approved_by, row.approved_at = "approved", p.caregiver_id, now()
            result["created"].append(row.id)
            db.add(
                Item(
                    household_id=p.household_id,
                    child_id=data.child_id,
                    kind="catalog_review",
                    title="Starter content review",
                    status="approved",
                    payload={
                        "content_version_id": row.id,
                        "payload_hash": row.payload_hash,
                        "decision": "approved",
                        "reason": "Parent explicitly reviewed this starter resource",
                        "reviewed_by": p.caregiver_id,
                        "starter_hash": resource["content_hash"],
                    },
                )
            )
            db.add(
                Outbox(
                    household_id=p.household_id,
                    kind="content_changed",
                    resource_id=row.id,
                    payload={"version": row.version, "status": row.status},
                )
            )
        else:
            result["drafts"].append(row.id)
        versions[resource["id"]] = row.version
        db.flush()
    for template in view["routines"]:
        for task in template["payload"]["tasks"]:
            identity = canonical(data.child_id, data.pack_id, template["id"] + ":" + task["id"])[:36]
            routine = db.get(Item, identity)
            if routine is None:
                routine = Item(
                    id=identity,
                    household_id=p.household_id,
                    child_id=data.child_id,
                    kind="routine",
                    title=task["title"],
                    status="approved",
                    payload={k: v for k, v in task.items() if k not in {"id", "title"}}
                    | {"starter_template": f"{data.pack_id}:{template['id']}", "starter_task": task["id"]},
                )
                db.add(routine)
            result["routines"].append(routine.id)
    db.add(
        Item(
            id=receipt_id,
            household_id=p.household_id,
            child_id=data.child_id,
            kind="starter_pack_apply",
            title="Starter pack applied",
            status="complete",
            payload={"request_hash": fingerprint, "result": result},
        )
    )
    db.commit()
    return result
