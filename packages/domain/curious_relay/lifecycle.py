"""Canonical erasure barriers and recoverable private archive operations.

No external store is authoritative. Confirmation removes access and private canonical
payloads in one database transaction; independently retryable cleanup then removes bytes.
Minimal IDs, digests and cleanup progress survive for reconciliation, never erased payloads.
"""

import hashlib
import io
import json
from datetime import datetime, timedelta
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import HTTPException
from sqlalchemy import and_, delete, or_, select, text

from .api_common import capability, payload_hash
from .models.agents import ProposalRecord
from .models.application import (
    ContentVersion,
    Draft,
    FinancialImport,
    Item,
    Job,
    JournalEntry,
    Ledger,
    Lesson,
    Media,
    Outbox,
    Practice,
    ReadingSession,
    Reminder,
    RewardRequest,
    RoutineCompletion,
    Wallet,
    now,
    uid,
)
from .models.identity import AccessToken, ChildProfile, Household, Membership
from .models.lifecycle import ErasureTombstone, LifecycleOperation
from .models.social import StorySession
from .storage import media_store, validate_key
from .worker_scope import scoped_job

BACKUP_NOTE = (
    "Live application records and current media objects only. Retained backups, object versions, "
    "provider logs and previously downloaded copies are not erased by this operation. "
    "Follow the backup retention and restore runbook before restoring data."
)
MODELS = (
    StorySession,
    ProposalRecord,
    Draft,
    Lesson,
    Item,
    ContentVersion,
    Job,
    ChildProfile,
    Media,
    JournalEntry,
    Wallet,
    Ledger,
    RewardRequest,
    Practice,
    ReadingSession,
    FinancialImport,
    RoutineCompletion,
    Reminder,
)
TABLE_MODELS = {m.__tablename__: m for m in MODELS}
JOURNAL_PURPOSES = {"diary", "journal_photo", "journal_attachment"}
FINANCIAL_KINDS = {"education_plan"}
EXPORT_ITEM_KINDS = {
    "supervisor_workflow",
    "daily_plan",
    "story_illustration",
    "support_card",
    "relationship_card",
    "goal",
    "routine",
    "reward",
    "saved_project",
    "project",
    "discovery",
    "game",
    "link",
    "help",
    "trusted_adult",
    "help_phrase",
    "memory",
    "wishlist",
    "wish",
    "conversation_practice",
    "communication_practice",
    "practice_correction",
    "coach_profile",
    "education_plan",
    "financial_record",
    "financial_account",
    "financial_allocation",
    "financial_goal",
    "journal_photo",
    "practice_media",
    "communication_phrase",
    "memory_correction",
    "learning_event",
    "practice_observation",
    "reading_correction",
    "sports",
    "money_lesson",
    "phrase",
    "catalog_review",
    "media_derivation",
    "journal_day",
    "journal_highlight",
}


def household_barrier_key(household_id):
    """Stable, parameterized transaction advisory lock; no credentials enter SQL/logs."""
    return int.from_bytes(
        hashlib.sha256(("relay-lifecycle:" + household_id).encode()).digest()[:8],
        byteorder="big",
        signed=True,
    )


def acquire_household_barrier(db, household_id, exclusive=False):
    function = "pg_advisory_xact_lock" if exclusive else "pg_advisory_xact_lock_shared"
    db.execute(text(f"SELECT {function}(:key)"), {"key": household_barrier_key(household_id)})


def is_erased(db, household_id, child_id=None, content_id=None, financial=False):
    conditions = [ErasureTombstone.scope_type == "household"]
    if child_id:
        conditions.append(
            and_(ErasureTombstone.scope_type == "profile", ErasureTombstone.resource_id == child_id)
        )
    if content_id:
        conditions.append(
            and_(ErasureTombstone.scope_type == "content", ErasureTombstone.resource_id == content_id)
        )
    if financial:
        conditions.append(ErasureTombstone.scope_type == "finance")
    return (
        db.scalar(
            select(ErasureTombstone.id)
            .where(ErasureTombstone.household_id == household_id, or_(*conditions))
            .limit(1)
        )
        is not None
    )


def ensure_finance_active(db, household_id):
    if is_erased(db, household_id, financial=True):
        raise HTTPException(410, "Financial data was erased. This financial scope is closed.")


def authorize_scope(db, principal, scope, action):
    capability(principal, "delete_data" if action == "delete" else "export_data")
    scope_type = scope["type"]
    target = scope.get("id")
    if scope_type == "profile":
        row = db.get(ChildProfile, target)
        if row is None or row.household_id != principal.household_id:
            raise HTTPException(404, "Profile not found.")
    elif scope_type == "content":
        found = db.scalar(
            select(ContentVersion.id).where(
                ContentVersion.household_id == principal.household_id,
                or_(ContentVersion.id == target, ContentVersion.canonical_id == target),
            )
        )
        lesson = db.get(Lesson, target)
        if not found and (not lesson or lesson.household_id != principal.household_id):
            raise HTTPException(404, "Content not found.")
        capability(principal, "approve_content")
    elif scope_type not in {"household", "finance"}:
        raise HTTPException(422, "Choose a supported data scope.")
    if (
        scope_type == "finance"
        or scope.get("include_finance")
        or (action == "delete" and scope_type in {"household", "profile"})
    ):
        capability(principal, "finance:manage")
    if scope.get("include_journals") or (action == "delete" and scope_type in {"household", "profile"}):
        capability(principal, "view_journals")
    if action == "delete" and scope_type in {"household", "profile"}:
        capability(principal, "profiles:manage")
    if scope_type == "household" and action == "delete":
        capability(principal, "caregivers:manage")


def _financial(item):
    return item.kind.startswith("financial_") or item.kind in FINANCIAL_KINDS


def _serialize(row):
    def value(v):
        return v.isoformat() if isinstance(v, datetime) else v

    return {column.name: value(getattr(row, column.name)) for column in row.__table__.columns}


def _referenced_ids(value):
    """Only UUID-shaped values can select objects; client filenames/paths never do."""
    if isinstance(value, dict):
        result = set()
        for key, val in value.items():
            if key in {
                "media_id",
                "original_media_id",
                "derivative_media_id",
                "attachment_id",
                "illustration_asset_id",
            }:
                if isinstance(val, str):
                    result.add(val)
            elif key in {"media_ids", "attachment_ids", "photo_ids", "derivative_media_ids"}:
                if isinstance(val, list):
                    result.update(v for v in val if isinstance(v, str))
            result.update(_referenced_ids(val))
        return result
    if isinstance(value, list):
        return set().union(*(_referenced_ids(v) for v in value)) if value else set()
    return set()


def collect_scope(db, household_id, scope, action, *, lock=False):
    rows = {}
    for model in MODELS:
        if lock and model is ChildProfile:
            # Workers lock their resource, operation, household, profile, then media.
            db.scalar(select(Household).where(Household.id == household_id).with_for_update())
        query = select(model).where(model.household_id == household_id).order_by(model.id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        rows[model.__tablename__] = list(db.scalars(query))
    scope_type, target = scope["type"], scope.get("id")
    if scope_type == "profile":
        household_items = rows["items"]
        rows = {
            table: [r for r in values if (r.id == target if table == "children" else r.child_id == target)]
            for table, values in rows.items()
        }
        # Financial household rows may explicitly name the beneficiary without child_id.
        rows["items"] += [
            r
            for r in household_items
            if r.child_id is None
            and _financial(r)
            and (r.payload.get("child_id") == target or r.payload.get("share_with_child_id") == target)
        ]
        financial_ids = {r.id for r in rows["items"] if _financial(r)}
        rows["items"] += [
            r
            for r in household_items
            if r.kind == "financial_allocation"
            and r.id not in financial_ids
            and (r.payload.get("account_id") in financial_ids or r.payload.get("goal_id") in financial_ids)
        ]
    elif scope_type == "finance":
        rows = {
            table: [
                r
                for r in values
                if (
                    (table == "items" and _financial(r))
                    or table == "financial_imports"
                    or (table == "media" and r.purpose == "financial")
                )
            ]
            for table, values in rows.items()
        }
    elif scope_type == "content":
        content_versions = rows["content_versions"]
        canonical_ids = {row.canonical_id for row in content_versions if target in {row.id, row.canonical_id}}
        while True:
            versions = [row for row in content_versions if row.canonical_id in canonical_ids | {target}]
            version_rows = {row.id for row in versions}
            derivatives = {
                row.canonical_id
                for row in content_versions
                if (
                    row.kind == "social_story"
                    and isinstance(row.payload.get("source_story_version_id"), str)
                    and row.payload["source_story_version_id"] in version_rows
                )
                or (
                    row.kind == "discovery"
                    and isinstance(row.payload.get("source_version_id"), str)
                    and row.payload["source_version_id"] in version_rows
                )
            }
            if derivatives.issubset(canonical_ids):
                break
            canonical_ids.update(derivatives)
        source_versions = {row.version for row in versions}
        lessons = [r for r in rows["lessons"] if r.id in canonical_ids | {target}]
        selected_ids = {r.id for r in versions + lessons}
        attempts = [r for r in rows["soccer_practices"] if r.drill_id in canonical_ids | {target}]
        attempts += [r for r in rows["reading_sessions"] if r.passage_id in canonical_ids | {target}]
        attempts += [r for r in rows["story_sessions"] if r.story_version_id in selected_ids]
        selected_ids.update(r.id for r in attempts)
        media_ids = {r.media_id for r in lessons if r.media_id}
        for r in versions:
            media_ids.update(_referenced_ids(r.payload))
        relations = [r for r in rows["items"] if r.kind in {"media_derivation", "story_illustration"}]
        # Follow explicitly recorded original/derivative links within this household.
        # Never infer ownership from an opaque object key or a referenced foreign ID.
        related_items = set()
        reference_fields = {
            "content_version_id",
            "canonical_id",
            "resource_id",
            "source_version_id",
            "practice_id",
            "session_id",
            "reading_session_id",
            "result_id",
        }
        references = selected_ids | canonical_ids | {target}
        version_references = references | source_versions
        for item in rows["items"]:
            if any(
                item.payload.get(field) in references
                for field in reference_fields
                if isinstance(item.payload.get(field), str)
            ):
                related_items.add(item.id)
            for field in {"version_ids", "content_version_ids", "evidence_ids", "source_refs"}:
                values = item.payload.get(field)
                if isinstance(values, list) and any(
                    isinstance(value, str) and value in version_references for value in values
                ):
                    related_items.add(item.id)
            cards = item.payload.get("items") if item.kind == "daily_plan" else None
            if isinstance(cards, list) and any(
                isinstance(card, dict)
                and (
                    (isinstance(card.get("resource_id"), str) and card["resource_id"] in references)
                    or (isinstance(card.get("version_id"), str) and card["version_id"] in source_versions)
                )
                for card in cards
            ):
                related_items.add(item.id)
        # A run owns every receipt, including earlier revisions and incomplete steps.
        supervisor_ids = {
            r.id for r in rows["items"] if r.kind == "supervisor_workflow" and r.id in related_items
        }
        related_items.update(
            r.id
            for r in rows["items"]
            if r.kind == "supervisor_step" and r.payload.get("run_id") in supervisor_ids
        )
        selected_ids.update(related_items)
        # Attachments are owned by the selected practice/item, rather than by
        # the instructional version itself. Include their bytes before following
        # recorded media derivations so erasure cannot leave exportable uploads.
        for item in rows["items"]:
            if item.id in related_items:
                media_ids.update(_referenced_ids(item.payload))
        changed = True
        while changed:
            changed = False
            for relation in relations:
                referenced = _referenced_ids(relation.payload)
                if referenced & media_ids and relation.id not in related_items:
                    related_items.add(relation.id)
                    media_ids.update(referenced)
                    changed = True
        rows = {
            table: [
                r
                for r in values
                if (
                    (table == "content_versions" and r in versions)
                    or (
                        table == "agent_proposals"
                        and bool(set(r.details.get("source_refs", [])) & selected_ids)
                    )
                    or (table == "lessons" and r in lessons)
                    or (table == "media" and r.id in media_ids)
                    or (table == "operations" and r.resource_id in selected_ids)
                    or (table == "soccer_practices" and r.drill_id in canonical_ids | {target})
                    or (table == "reading_sessions" and r.passage_id in canonical_ids | {target})
                    or (table == "story_sessions" and r.story_version_id in {v.id for v in versions})
                    or (table == "items" and r.id in related_items)
                    or (
                        table == "items"
                        and r.kind in {"catalog_indexing_grant", "publication_workflow"}
                        and r.payload.get("content_version_id") in selected_ids
                    )
                )
            ]
            for table, values in rows.items()
        }
    if action == "export":
        rows.pop("agent_proposals", None)  # Transient local reasoning requests and session references.
        rows.pop("operations", None)  # No auth-session IDs, traces, job prompts or workflow state.
        rows = {
            table: [r for r in values if getattr(r, "status", None) != "deleted"]
            for table, values in rows.items()
        }
        rows["items"] = [r for r in rows["items"] if r.kind in EXPORT_ITEM_KINDS]
        rows["media"] = [
            r for r in rows["media"] if not r.deleted_at and (r.expires_at is None or r.expires_at > now())
        ]
        if not scope.get("include_journals"):
            rows["journal_entries"], rows["journal_drafts"] = [], []
            rows["media"] = [r for r in rows["media"] if r.purpose not in JOURNAL_PURPOSES]
            rows["items"] = [r for r in rows["items"] if not r.kind.startswith("journal")]
        if not scope.get("include_finance") and scope_type != "finance":
            rows["financial_imports"] = []
            rows["items"] = [r for r in rows["items"] if not _financial(r)]
            rows["media"] = [r for r in rows["media"] if r.purpose != "financial"]
    return rows


def _snapshot(rows, household=None):
    data = {table: [_serialize(row) for row in values] for table, values in rows.items()}
    if household:
        data["household"] = _serialize(household)
    return data


def _selection(rows):
    return {table: [r.id for r in values] for table, values in rows.items()}


def operation_view(op):
    return {
        "id": op.id,
        "action": op.action,
        "scope": op.scope,
        "status": op.status,
        "preview_hash": op.preview_hash,
        "counts": {table: len(ids) for table, ids in op.selection.items()},
        "confirmation": "ERASE " + op.id if op.action == "delete" else None,
        "cleanup": {key: val.get("status", "pending") for key, val in op.cleanup.items()},
        "attempts": op.attempts,
        "error": op.error,
        "expires_at": op.expires_at,
        "package_sha256": op.package_sha256,
        "backup_limitations": BACKUP_NOTE,
    }


def preview_operation(db, principal, scope, action, request_key):
    authorize_scope(db, principal, scope, action)
    # Serialize idempotency-key lookup with insertion; duplicate concurrent API
    # requests must return the existing operation rather than a unique-key error.
    household = db.scalar(select(Household).where(Household.id == principal.household_id).with_for_update())
    prior = db.scalar(
        select(LifecycleOperation).where(
            LifecycleOperation.household_id == principal.household_id,
            LifecycleOperation.request_key == request_key,
        )
    )
    if prior:
        if prior.action != action or prior.scope != scope or prior.actor_id != principal.caregiver_id:
            raise HTTPException(409, "This request key already identifies a different operation.")
        return prior
    if is_erased(
        db,
        principal.household_id,
        scope.get("id") if scope["type"] == "profile" else None,
        scope.get("id") if scope["type"] == "content" else None,
        financial=scope["type"] == "finance",
    ):
        raise HTTPException(409, "This scope has already been erased.")
    rows = collect_scope(db, principal.household_id, scope, action)
    snapshot = _snapshot(rows, household if scope["type"] == "household" else None)
    op = LifecycleOperation(
        household_id=principal.household_id,
        actor_id=principal.caregiver_id,
        request_key=request_key,
        action=action,
        scope=scope,
        preview_hash=payload_hash(snapshot),
        selection=_selection(rows),
        status="preview" if action == "delete" else "queued",
        expires_at=now() + timedelta(minutes=15 if action == "delete" else 1440),
    )
    db.add(op)
    db.flush()
    return op


def _tombstone(db, op, kind, identifier):
    existing = db.scalar(
        select(ErasureTombstone).where(
            ErasureTombstone.household_id == op.household_id,
            ErasureTombstone.scope_type == kind,
            ErasureTombstone.resource_id == identifier,
        )
    )
    if not existing:
        db.add(
            ErasureTombstone(
                household_id=op.household_id, scope_type=kind, resource_id=identifier, operation_id=op.id
            )
        )


def confirm_erasure(db, principal, op, digest, confirmation):
    authorize_scope(db, principal, op.scope, "delete")
    if op.action != "delete" or op.actor_id != principal.caregiver_id:
        raise HTTPException(404, "Deletion preview not found.")
    if op.preview_hash != digest or confirmation != "ERASE " + op.id:
        raise HTTPException(409, "The exact preview hash and confirmation text are required.")
    if op.status != "preview":
        return op  # Confirming the same immutable intent is idempotent.
    if not op.expires_at or op.expires_at <= now():
        raise HTTPException(409, "The preview expired. Create a fresh preview.")
    rows = collect_scope(db, op.household_id, op.scope, "delete", lock=True)
    household = db.get(Household, op.household_id)
    fresh = payload_hash(_snapshot(rows, household if op.scope["type"] == "household" else None))
    if fresh != op.preview_hash:
        raise HTTPException(409, "Records changed after this preview. Create a fresh preview.")
    kind = op.scope["type"]
    _tombstone(db, op, kind, op.scope.get("id") or op.household_id)
    versions = rows["content_versions"]
    for version in versions:
        _tombstone(db, op, "content", version.id)
        _tombstone(db, op, "content", version.canonical_id)
    for child in rows["children"]:
        _tombstone(db, op, "profile", child.id)
    cleanup = {
        "media": {"status": "pending", "objects": [{"id": m.id, "key": m.key} for m in rows["media"]]},
        "derived": {
            "status": "pending",
            "versions": [
                {
                    "id": v.id,
                    "canonical_id": v.canonical_id,
                    "version": v.version,
                    "kind": v.kind,
                    "indexing_status": v.indexing_status,
                }
                for v in versions
            ],
        },
        "checkpoints": {
            "status": "pending",
            "ids": [
                r.id
                for r in rows["items"]
                if r.kind
                in {"coach_workflow", "publication_workflow", "experience_workflow", "supervisor_workflow"}
            ],
        },
        "exports": {"status": "pending", "keys": []},
    }
    try:
        from .integrations.lifecycle_cleanup import lifecycle_projection_manifest
    except ImportError:
        if any(v.indexing_status not in {"disabled", "removed"} for v in versions):
            cleanup["derived"]["requires_adapter"] = True
    else:
        cleanup["derived"]["manifest"] = lifecycle_projection_manifest(
            db, op.household_id, versions, [c.id for c in rows["children"]], kind == "household"
        )
    # Every old package could contain this scope. Invalidate all household packages before erasing.
    for export in db.scalars(
        select(LifecycleOperation)
        .where(LifecycleOperation.household_id == op.household_id, LifecycleOperation.action == "export")
        .with_for_update()
    ):
        if export.package_key:
            cleanup["exports"]["keys"].append(export.package_key)
        export.status, export.generation = "canceled", uid()
        export.package_key = None
    selected_ids = {id for ids in op.selection.values() for id in ids}
    for job in rows["operations"]:
        job.status, job.generation, job.result, job.error, job.lease_until = "canceled", uid(), {}, None, None
        job.auth_session_id = None
    for event in db.scalars(select(Outbox).where(Outbox.resource_id.in_(selected_ids)).with_for_update()):
        event.payload, event.dispatched_at = {}, now()
    for media in rows["media"]:
        media.deleted_at, media.cleanup_status = now(), "pending"
    for version in versions:
        version.title, version.payload, version.payload_hash = "Erased content", {}, payload_hash({})
        version.status, version.indexing_status = "deleted", "deletion_pending"
        version.approved_by, version.approved_at = None, None
    for lesson in rows["lessons"]:
        lesson.title, lesson.rights_basis, lesson.instructions, lesson.permissions = (
            "Erased content",
            "",
            [],
            {},
        )
        lesson.status, lesson.revision = "deleted", lesson.revision + 1
        lesson.media_id, lesson.transcript_version_id, lesson.provider_id, lesson.provider = (
            None,
            None,
            None,
            None,
        )
    # Delete dependent records first, preserving only empty resource barriers/job receipts.
    for table in (
        "story_sessions",
        "agent_proposals",
        "journal_entries",
        "reward_requests",
        "routine_completions",
        "reminders",
        "financial_imports",
        "points_ledger",
        "wallets",
        "soccer_practices",
        "reading_sessions",
    ):
        for row in rows[table]:
            db.delete(row)
        db.flush()
    for row in rows["journal_drafts"]:
        row.text, row.status, row.revision = "", "deleted", row.revision + 1
    for row in rows["items"]:
        # IDs retained only for foreign-key references from surviving sibling routines/rewards.
        row.title, row.payload, row.status = "Erased record", {}, "deleted"
    for child in rows["children"]:
        child.display_name, child.age_range, child.reading_level = "Erased profile", "", ""
        child.interests, child.preferences, child.modules, child.active = [], {}, {}, False
    child_ids = [c.id for c in rows["children"]]
    if child_ids:
        db.execute(
            delete(AccessToken).where(
                AccessToken.household_id == op.household_id, AccessToken.child_id.in_(child_ids)
            )
        )
    if kind == "household":
        household.display_name, household.modules, household.onboarding = "Erased household", {}, {}
        household.timezone, household.region, household.currency, household.language = "UTC", "", "", ""
        db.execute(
            delete(AccessToken).where(
                AccessToken.household_id == op.household_id, AccessToken.role == "child"
            )
        )
    op.cleanup, op.status, op.generation = cleanup, "queued", uid()
    op.expires_at = None
    db.flush()
    return op


def _current_actor(db, op):
    from .auth import Principal
    from .models.identity import Caregiver

    membership = db.scalar(
        select(Membership).where(
            Membership.household_id == op.household_id,
            Membership.caregiver_id == op.actor_id,
            Membership.active.is_(True),
        )
    )
    actor = db.get(Caregiver, op.actor_id)
    household = db.get(Household, op.household_id)
    if not membership or not actor or not actor.is_active or not household:
        raise HTTPException(403, "Export authorization is no longer current.")
    return Principal(
        household_id=op.household_id,
        caregiver_id=op.actor_id,
        role="caregiver",
        permissions=membership.permissions,
        demo=household.demo,
    )


def _export_rows(db, op):
    principal = _current_actor(db, op)
    authorize_scope(db, principal, op.scope, "export")
    if is_erased(db, op.household_id, op.scope.get("id") if op.scope["type"] == "profile" else None):
        raise HTTPException(409, "Export scope was erased.")
    rows = collect_scope(db, op.household_id, op.scope, "export")
    # A durable job exports only the records selected at request time; never later sibling content.
    rows = {
        table: [r for r in values if r.id in set(op.selection.get(table, []))]
        for table, values in rows.items()
    }
    return rows


def build_export(db, settings, op, store=None):
    store = store or media_store(settings)
    rows = _export_rows(db, op)
    household = db.get(Household, op.household_id) if op.scope["type"] == "household" else None
    records = _snapshot(rows, household)
    for item in records.get("items", []):
        if item["kind"] == "supervisor_workflow":
            # Export the parent's visible request and result, never internal context,
            # session identifiers, tool receipts or model diagnostics.
            item["payload"] = {
                key: item["payload"][key]
                for key in ("goal", "local_date", "revision", "mode", "question", "preview", "result_ids")
                if key in item["payload"]
            }
    manifest = {
        "schema_version": 1,
        "household_id": op.household_id,
        "operation_id": op.id,
        "scope": op.scope,
        "created_at": now().isoformat(),
        "files": [],
        "omitted": ["credentials", "sessions", "storage keys", "workflow checkpoints", "traces"],
        "backup_limitations": BACKUP_NOTE,
    }
    for row in records.get("media", []):
        row.pop("key", None)
    output = io.BytesIO()
    total_bytes = 0
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        data = json.dumps(records, sort_keys=True, ensure_ascii=False).encode()
        archive.writestr("records.json", data)
        manifest["files"].append(
            {"path": "records.json", "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        )
        for media in rows["media"]:
            validate_key(media.key)
            data = store.read(media.key)
            total_bytes += len(data)
            if total_bytes > 512 * 1024 * 1024:
                raise ValueError(
                    "Export exceeds the private 512 MiB package limit; export profiles separately."
                )
            digest = hashlib.sha256(data).hexdigest()
            if digest != media.sha256 or len(data) != media.size:
                raise ValueError("Stored media does not match its verified metadata.")
            # Fixed UUID identifiers only; no original filenames, object keys or user-supplied paths.
            name = "media/" + media.id + ".bin"
            if any(c not in "abcdef0123456789-" for c in media.id):
                raise ValueError("Invalid media identifier.")
            archive.writestr(name, data)
            manifest["files"].append(
                {
                    "path": name,
                    "media_id": media.id,
                    "sha256": digest,
                    "size": len(data),
                    "content_type": media.content_type,
                }
            )
        archive.writestr("manifest.json", json.dumps(manifest, sort_keys=True).encode())
    return output.getvalue()


def verify_export_snapshot(db, op, data):
    """Old downloaded bytes cannot be recalled; new requests must honor current source deletion."""
    rows = _export_rows(db, op)
    household = db.get(Household, op.household_id) if op.scope["type"] == "household" else None
    records = _snapshot(rows, household)
    for item in records.get("items", []):
        if item["kind"] == "supervisor_workflow":
            # Export the parent's visible request and result, never internal context,
            # session identifiers, tool receipts or model diagnostics.
            item["payload"] = {
                key: item["payload"][key]
                for key in ("goal", "local_date", "revision", "mode", "question", "preview", "result_ids")
                if key in item["payload"]
            }
    for media in records.get("media", []):
        media.pop("key", None)
    with ZipFile(io.BytesIO(data)) as archive:
        if json.loads(archive.read("records.json")) != records:
            raise HTTPException(409, "Export records changed. Create a fresh private export.")


def _cleanup_step(settings, step, data, store):
    if step in {"media", "exports"}:
        objects = data.get("objects", []) if step == "media" else [{"key": k} for k in data.get("keys", [])]
        for obj in objects:
            try:
                store.delete(obj["key"])
            except FileNotFoundError:
                pass
    elif step == "checkpoints" and data.get("ids"):
        from .integrations.workflows import open_postgres_checkpointer
        from .jobs import postgres_dsn

        with open_postgres_checkpointer(postgres_dsn(settings)) as saver:
            for identifier in data["ids"]:
                saver.delete_thread(identifier)
    elif step == "derived":
        if "manifest" in data:
            from .integrations.lifecycle_cleanup import cleanup_lifecycle_derived

            cleanup_lifecycle_derived(settings, data["manifest"])
        elif data.get("requires_adapter"):
            raise RuntimeError("Derived cleanup requires its configured adapter.")


@scoped_job("lifecycle")
def run_lifecycle_operation(settings, operation_id, *, store=None, cleanup_handler=None):
    from .jobs import transaction

    store = store or media_store(settings)
    with transaction(settings) as db:
        op = db.scalar(
            select(LifecycleOperation).where(LifecycleOperation.id == operation_id).with_for_update()
        )
        if not op or op.status not in {"queued", "retry"} or (op.lease_until and op.lease_until > now()):
            return "not_claimed"
        op.status, op.generation, op.attempts = "processing", uid(), op.attempts + 1
        op.lease_until = now() + timedelta(minutes=10)
        generation, action, cleanup = op.generation, op.action, dict(op.cleanup)
    if action == "delete":
        for step, details in cleanup.items():
            if details.get("status") == "complete":
                continue
            try:
                (cleanup_handler or _cleanup_step)(settings, step, details, store)
                details = details | {"status": "complete"}
            except Exception:
                # Provider errors may contain sensitive URLs, secrets or deleted text; never persist them.
                details = details | {"status": "failed"}
            cleanup[step] = details
            with transaction(settings) as db:
                op = db.scalar(
                    select(LifecycleOperation).where(LifecycleOperation.id == operation_id).with_for_update()
                )
                if op.generation != generation or op.status != "processing":
                    return "superseded"
                op.cleanup = dict(cleanup)
                if step == "media" and details["status"] == "complete":
                    for obj in details.get("objects", []):
                        media = db.get(Media, obj["id"])
                        if media:
                            media.cleanup_status = "deleted"
                if step == "derived" and details["status"] == "complete":
                    for version in details.get("versions", []):
                        row = db.get(ContentVersion, version["id"])
                        if row:
                            row.indexing_status = "removed"
        with transaction(settings) as db:
            op = db.scalar(
                select(LifecycleOperation).where(LifecycleOperation.id == operation_id).with_for_update()
            )
            if op.generation != generation:
                return "superseded"
            complete = all(d.get("status") == "complete" for d in cleanup.values())
            op.status, op.lease_until = ("complete" if complete else "retry"), None
            op.error = (
                None
                if complete
                else "Cleanup is incomplete. Retry after checking storage and integration access."
            )
            op.completed_at = now() if complete else None
            return op.status
    key = None
    try:
        with transaction(settings) as db:
            op = db.get(LifecycleOperation, operation_id)
            if op.expires_at <= now():
                raise HTTPException(409, "Export request expired.")
            data = build_export(db, settings, op, store)
        key = store.put(data, ".zip")
        with transaction(settings) as db:
            op = db.scalar(
                select(LifecycleOperation).where(LifecycleOperation.id == operation_id).with_for_update()
            )
            if op.generation != generation or op.status != "processing":
                raise HTTPException(409, "Export was superseded.")
            verify_export_snapshot(db, op, data)
            op.package_key, op.package_sha256 = key, hashlib.sha256(data).hexdigest()
            op.status, op.lease_until, op.completed_at, op.error = "complete", None, now(), None
            return "complete"
    except Exception:
        orphan_key = None
        if key:
            try:
                store.delete(key)
            except OSError:
                orphan_key = key
        with transaction(settings) as db:
            op = db.scalar(
                select(LifecycleOperation).where(LifecycleOperation.id == operation_id).with_for_update()
            )
            if orphan_key:
                pending = op.cleanup.get("orphan_exports", {}).get("keys", []) + [orphan_key]
                op.cleanup = op.cleanup | {"orphan_exports": {"status": "pending", "keys": pending}}
            if op.generation == generation:
                op.status, op.lease_until = "retry", None
                op.error = "Export is incomplete. Check current permissions and source media, then retry."
        return "retry"


def reconcile_lifecycle(settings):
    from .jobs import transaction

    with transaction(settings) as db:
        rows = list(
            db.scalars(
                select(LifecycleOperation)
                .where(
                    LifecycleOperation.status.in_(["queued", "retry", "processing", "complete", "canceled"])
                )
                .limit(500)
                .with_for_update(skip_locked=True)
            )
        )
        ready = []
        for op in rows:
            orphaned = op.cleanup.get("orphan_exports")
            if orphaned and orphaned.get("status") != "complete":
                try:
                    _cleanup_step(settings, "exports", orphaned, media_store(settings))
                    op.cleanup = op.cleanup | {"orphan_exports": orphaned | {"status": "complete"}}
                except OSError:
                    op.error = "Incomplete package cleanup is scheduled for retry."
            if op.action == "export" and op.expires_at and op.expires_at <= now():
                if op.package_key:
                    try:
                        media_store(settings).delete(op.package_key)
                    except OSError:
                        op.error = "Expired package cleanup is incomplete; retry is scheduled."
                        continue
                op.status, op.package_key, op.generation = "expired", None, uid()
            elif op.status == "processing" and op.lease_until and op.lease_until <= now():
                op.status, op.generation, op.lease_until = "retry", uid(), None
            if op.status in {"queued", "retry"} and op.attempts < 3:
                ready.append(op.id)
    for identifier in ready:
        run_lifecycle_operation(settings, identifier)
    return len(ready)
