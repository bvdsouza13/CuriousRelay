"""Read-only adapters that expose bounded, scoped source summaries."""

from fastapi import HTTPException
from sqlalchemy import or_, select

from ..api_coach_profiles import preferences
from ..api_common import capability, visible_versions
from ..api_experience_workflows import activity_fingerprint, content_source_fingerprint, eligible_story_source
from ..auth import authorize_child
from ..lifecycle import is_erased
from ..models.application import ContentVersion, Item, ReadingSession, now
from ..models.identity import Household
from ..next_activity import activity_cards
from ..reading_curriculum import matches_grade, validate_strategy_associations
from .supervisor_schemas import Candidate, Delegation, SpaceConstraints, SpecialistResult
from .tools import eligible_discovery_source

ACTIVITY_DOMAINS = {
    "reading": "reading",
    "reading_session": "reading",
    "routine": "routines",
    "soccer": "soccer",
}
CONTENT_ACTIVITY_KINDS = {"reading": "passage", "soccer": "drill"}
DOMAIN_MODULES = {
    "reading": "reading",
    "soccer": "soccer",
    "routines": "routines",
    "discoveries": "discoveries",
    "social": "help",
}
DRAFT_KINDS = {"discoveries": "source", "social": "social_story"}


def child_scope(db, principal, child_id):
    if not child_id:
        raise HTTPException(409, "Choose a child profile first.")
    authorize_child(db, principal, child_id)
    if is_erased(db, principal.household_id, child_id=child_id):
        raise HTTPException(404, "Profile unavailable.")
    return principal.model_copy(
        update={"role": "child", "child_id": child_id, "demo": False, "permissions": []}
    )


def module_enabled(db, scoped, domain):
    module = DOMAIN_MODULES[domain]
    profile = authorize_child(db, scoped, scoped.child_id)
    household = db.get(Household, scoped.household_id)
    return household.modules.get(module, False) and profile.modules.get(module, False)


def activity_candidates(db, scoped, at, *, delegation=None, limit=16, source_ids=None, lock=False):
    """Yield candidate/card pairs so Today receives its original card contract."""
    content_by_kind = {}
    for card in activity_cards(db, scoped, at):
        kind = card["kind"]
        domain = ACTIVITY_DOMAINS[kind]
        if delegation and domain != delegation.specialist:
            continue
        resource_id = card["resource_id"]
        version = card["version_id"]
        if kind in CONTENT_ACTIVITY_KINDS:
            source_kind = CONTENT_ACTIVITY_KINDS[kind]
            if source_kind not in content_by_kind:
                content_by_kind[source_kind] = {
                    (row.canonical_id, row.version): row for row in visible_versions(db, scoped, source_kind)
                }
            row = content_by_kind[source_kind].get((resource_id, version))
            if row is None:
                continue
            source_id = row.id
        else:
            source_kind = kind
            source_id = resource_id
            row = db.get(ReadingSession if kind == "reading_session" else Item, source_id)
            if row is None:
                continue
        if source_ids is not None and source_id not in source_ids:
            continue
        if is_erased(db, scoped.household_id, child_id=scoped.child_id, content_id=source_id):
            continue
        if kind == "reading_session":
            if "passage" not in content_by_kind:
                content_by_kind["passage"] = {
                    (content.canonical_id, content.version): content
                    for content in visible_versions(db, scoped, "passage")
                }
            passage = content_by_kind["passage"].get((row.passage_id, row.passage_version))
            if passage is None:
                continue
        else:
            passage = row if kind == "reading" else None
        if passage is not None and not current_passage(db, scoped, passage, delegation):
            continue

        equipment = space = allowed_locations = None
        minutes = card["estimated_minutes"]
        duration_kind = "estimate" if minutes is not None else "unknown"
        if kind == "soccer":
            value = row.payload
            minutes = value.get("duration_minutes")
            duration_kind = "source" if minutes is not None else "unknown"
            equipment = sorted(
                set(value.get("required_equipment") or []) | set(value.get("equipment_counts", {}))
            )
            space = SpaceConstraints(space_m2=value["space_m2"])
            allowed_locations = sorted(set(value["allowed_locations"]) & {"indoor", "outdoor"})
            if delegation and (
                (delegation.equipment is not None and not set(equipment).issubset(delegation.equipment))
                or (
                    delegation.space is not None
                    and (
                        (
                            delegation.space.location is not None
                            and delegation.space.location not in allowed_locations
                        )
                        or (
                            delegation.space.space_m2 is not None
                            and space.space_m2 > delegation.space.space_m2
                        )
                    )
                )
            ):
                continue
        if (
            delegation
            and delegation.minutes is not None
            and minutes is not None
            and minutes > delegation.minutes
        ):
            continue

        candidate = Candidate(
            id=source_id,
            domain=domain,
            source_kind=source_kind,
            source_id=source_id,
            source_version=version,
            source_hash=activity_fingerprint(db, scoped, card, lock=lock),
            title=card["title"][:200],
            estimated_minutes=minutes,
            duration_kind=duration_kind,
            equipment=equipment,
            space=space,
            allowed_locations=allowed_locations,
            href=card["route"],
        )
        yield candidate, card
        if limit is not None:
            limit -= 1
            if limit == 0:
                return


def current_passage(db, scoped, passage, delegation):
    profile = authorize_child(db, scoped, scoped.child_id)
    defaults = preferences(profile)["reading"]
    value = passage.payload
    if not (
        value.get("challenge", 6) <= defaults["challenge"]
        and value.get("age_min", 100) <= defaults["audience_age"] <= value.get("age_max", 0)
        and (not defaults["topic"] or defaults["topic"] in value.get("interests", []))
        and any(q.get("skill") == defaults["skill"] for q in value.get("questions", []))
    ):
        return False
    if (
        delegation
        and delegation.grade is not None
        and not matches_grade(delegation.grade, value.get("grade_min"), value.get("grade_max"))
    ):
        return False
    try:
        validate_strategy_associations(
            value, db, scoped.household_id, require_approved=True, child_id=scoped.child_id
        )
    except ValueError:
        return False
    return True


def draft_candidates(db, scoped, domain, *, limit=16, source_ids=None, lock=False):
    kind = DRAFT_KINDS[domain]
    current = visible_versions(db, scoped, kind)
    yielded = 0
    for row in current:
        if source_ids is not None and row.id not in source_ids:
            continue
        if lock:
            row = db.scalar(
                select(ContentVersion)
                .where(
                    ContentVersion.id == row.id,
                    ContentVersion.household_id == scoped.household_id,
                    or_(ContentVersion.child_id.is_(None), ContentVersion.child_id == scoped.child_id),
                    ContentVersion.kind == kind,
                    ContentVersion.status == "approved",
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if row is None:
                continue
        eligible = eligible_story_source if domain == "social" else eligible_discovery_source
        if not eligible(db, scoped, row):
            continue
        yield (
            Candidate(
                id=row.id,
                domain=domain,
                source_kind=kind,
                source_id=row.id,
                source_version=row.version,
                source_hash=content_source_fingerprint(row),
                title=row.title,
            ),
            row,
        )
        yielded += 1
        if yielded == limit:
            return


def propose_specialist(db, principal, child_id, delegation: Delegation, *, at=None) -> SpecialistResult:
    capability(principal, "manage_settings")
    capability(principal, "approve_content")
    scoped = child_scope(db, principal, child_id)
    domain = delegation.specialist
    if not module_enabled(db, scoped, domain):
        return SpecialistResult(task_id=delegation.task_id, status="empty", reason_codes=["module_disabled"])
    if domain in DRAFT_KINDS:
        choices = draft_candidates(db, scoped, domain)
    else:
        choices = activity_candidates(db, scoped, at or now(), delegation=delegation)
    rows = [candidate for candidate, _ in choices]
    return SpecialistResult(
        task_id=delegation.task_id,
        status="ready" if rows else "empty",
        candidates=rows,
        reason_codes=[] if rows else ["no_eligible_sources"],
    )
