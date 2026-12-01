"""Validate reviewed source picks and flush their allowlisted effects atomically."""

from collections.abc import Mapping
from datetime import date
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select

from .agents.specialist_services import (
    ACTIVITY_DOMAINS,
    DRAFT_KINDS,
    activity_candidates,
    child_scope,
    draft_candidates,
    module_enabled,
)
from .agents.supervisor_schemas import AddRoutine, CreateDiscoveryDraft, CreateStoryDraft, SaveDailyPlan
from .api_catalog import create_private_draft_record
from .api_common import capability, payload_hash
from .api_experience_workflows import copied_story_payload
from .api_family import create_routine_record
from .lifecycle import acquire_household_barrier
from .models.application import Item, now
from .models.identity import ChildProfile, Household


def settings_fingerprint(profile, household):
    return payload_hash(
        {
            "preferences": profile.preferences,
            "modules": profile.modules,
            "age_range": profile.age_range,
            "reading_level": profile.reading_level,
            "interests": profile.interests,
            "household_modules": household.modules,
            "timezone": household.timezone,
        }
    )


def reviewed_sources(db, scope, effects, candidates, at):
    by_id = {candidate.id: candidate for candidate in candidates}
    selected = set()
    domains = set(ACTIVITY_DOMAINS.values())
    allowed = {
        SaveDailyPlan: domains,
        AddRoutine: domains,
        CreateStoryDraft: {"social"},
        CreateDiscoveryDraft: {"discoveries"},
    }
    for effect in effects:
        if type(effect) not in allowed:
            raise HTTPException(422, "Unsupported plan effect.")
        ids = effect.candidate_ids if isinstance(effect, SaveDailyPlan) else [effect.candidate_id]
        if len(set(ids)) != len(ids):
            raise HTTPException(422, "A daily plan must use distinct activities.")
        for candidate_id in ids:
            candidate = by_id.get(candidate_id)
            if candidate is None or candidate.domain not in allowed[type(effect)]:
                raise HTTPException(422, "This effect requires an eligible reviewed source.")
        selected.update(ids)
    reviewed = {identifier: by_id[identifier] for identifier in selected}
    source_ids = {candidate.source_id for candidate in reviewed.values()}
    eligible = {
        candidate.id: (candidate, card)
        for candidate, card in activity_candidates(
            db, scope, at, source_ids=source_ids, limit=None, lock=True
        )
    }
    for domain in DRAFT_KINDS:
        if module_enabled(db, scope, domain) and any(
            candidate.domain == domain for candidate in reviewed.values()
        ):
            eligible.update(
                (candidate.id, (candidate, row))
                for candidate, row in draft_candidates(
                    db, scope, domain, source_ids=source_ids, limit=None, lock=True
                )
            )
    if any(
        identifier not in eligible or eligible[identifier][0] != candidate
        for identifier, candidate in reviewed.items()
    ):
        raise HTTPException(409, "A reviewed source is no longer eligible. Prepare a new plan.")
    return eligible


def apply_effects(
    db,
    principal,
    child_id,
    local_date,
    effects,
    candidates,
    *,
    at=None,
    settings_hash=None,
    allocations: Mapping[str, int] | None = None,
):
    capability(principal, "manage_settings")
    capability(principal, "approve_content")
    at = at or now()
    day = local_date if isinstance(local_date, date) else date.fromisoformat(local_date)
    if not 1 <= len(effects) <= 6:
        raise HTTPException(422, "Select one to six proposed effects.")
    daily_plans = [effect for effect in effects if isinstance(effect, SaveDailyPlan)]
    if len(daily_plans) > 1:
        raise HTTPException(422, "Only one daily plan can be saved per proposal.")
    allocations = allocations or {}
    plan_ids = set(daily_plans[0].candidate_ids) if daily_plans else set()
    if allocations.keys() - plan_ids or any(
        type(minutes) is not int or not 1 <= minutes <= 180 for minutes in allocations.values()
    ):
        raise HTTPException(422, "Allocate 1 to 180 minutes to selected daily plan activities.")

    acquire_household_barrier(db, principal.household_id)
    household = db.scalar(
        select(Household)
        .where(Household.id == principal.household_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    scope = child_scope(db, principal, child_id)
    profile = db.scalar(
        select(ChildProfile)
        .where(ChildProfile.id == child_id, ChildProfile.household_id == household.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not profile or not profile.active:
        raise HTTPException(404, "Profile unavailable.")
    if at.astimezone(ZoneInfo(household.timezone)).date() != day:
        raise HTTPException(409, "The household day changed. Prepare a new plan.")
    if settings_hash is not None and settings_hash != settings_fingerprint(profile, household):
        raise HTTPException(409, "Profile choices changed. Prepare a new plan.")
    if any(isinstance(effect, AddRoutine) for effect in effects) and not module_enabled(
        db, scope, "routines"
    ):
        raise HTTPException(409, "Routines are no longer enabled. Prepare a new plan.")
    sources = reviewed_sources(db, scope, effects, candidates, at)
    result = []
    for effect in effects:
        if isinstance(effect, SaveDailyPlan):
            pairs = [sources[identifier] for identifier in effect.candidate_ids]
            record = Item(
                household_id=scope.household_id,
                child_id=child_id,
                kind="daily_plan",
                title="Daily activity plan",
                status="approved",
                payload={
                    "day": day.isoformat(),
                    "items": [
                        card
                        | {
                            "estimated_minutes": allocations.get(candidate.id, candidate.estimated_minutes),
                            "duration_kind": "parent_estimate"
                            if candidate.id in allocations
                            else candidate.duration_kind,
                        }
                        for candidate, card in pairs
                    ],
                    "version_ids": [
                        candidate.source_version for candidate, _ in pairs if candidate.source_version
                    ],
                },
            )
            db.add(record)
            db.flush()
        else:
            candidate, source = sources[effect.candidate_id]
            if isinstance(effect, AddRoutine):
                record = create_routine_record(
                    db,
                    principal,
                    child_id=child_id,
                    title=effect.title or candidate.title,
                    payload={
                        "weekdays": sorted(set(effect.weekdays)),
                        "points": 0,
                        "source_version_id": candidate.source_id,
                    },
                )
            else:
                if isinstance(effect, CreateStoryDraft):
                    kind = "social_story"
                    payload = copied_story_payload(source)
                    title = payload["title"]
                else:
                    kind = "discovery"
                    title = f"From {source.title}"[:200]
                    payload = source.payload | {
                        "visibility": "household",
                        "source_version_id": source.id,
                        "source_payload_hash": source.payload_hash,
                    }
                record = create_private_draft_record(
                    db,
                    scope.household_id,
                    child_id=child_id,
                    kind=kind,
                    title=title,
                    payload=payload,
                )
        result.append(record.id)
    return result
