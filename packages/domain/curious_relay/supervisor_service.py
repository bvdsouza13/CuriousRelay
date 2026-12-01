"""Canonical supervisor state, exact previews and atomic caregiver decisions."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import func, select

from .agents.specialist_services import DOMAIN_MODULES, child_scope, module_enabled
from .agents.supervisor_schemas import (
    Candidate,
    ProposedEffect,
    SaveDailyPlan,
    SpaceConstraints,
    SupervisorRequest,
)
from .api_common import payload_hash
from .models.agents import ProposalRecord
from .models.application import Item, Outbox, now
from .models.identity import ChildProfile, Household
from .supervisor_actions import apply_effects, reviewed_sources, settings_fingerprint

OPEN = {"queued", "running", "awaiting_input", "awaiting_review"}
EFFECTS = TypeAdapter(list[ProposedEffect])


def enforce_quota(db, household_id):
    since = now() - timedelta(hours=1)
    proposals = db.scalar(
        select(func.count(ProposalRecord.id)).where(
            ProposalRecord.household_id == household_id, ProposalRecord.created_at >= since
        )
    )
    requests = db.scalar(
        select(func.count(Item.id)).where(
            Item.household_id == household_id,
            Item.created_at >= since,
            (
                (Item.kind == "supervisor_workflow")
                | ((Item.kind == "supervisor_step") & (Item.payload["task_id"].as_string() == "parent-turn"))
            ),
        )
    )
    if proposals + requests >= 30:
        raise HTTPException(429, "Hourly family proposal limit reached.")


def today(home):
    return now().astimezone(ZoneInfo(home.timezone)).date()


def allowed_domains(db, p, run, settings):
    scope = child_scope(db, p, run.child_id)
    domains = run.payload["request"].get("domains") or list(DOMAIN_MODULES)
    return [
        d
        for d in domains
        if module_enabled(db, scope, d) and (d != "social" or settings.social_practice_enabled)
    ]


def view(row):
    data = row.payload
    status = row.status
    if status == "expiry_pending" or (status in OPEN and datetime.fromisoformat(data["expires_at"]) <= now()):
        status = "expired"
    return dict(
        id=row.id,
        child_id=row.child_id,
        goal=data.get("goal", ""),
        status=status,
        revision=data.get("revision", 1),
        mode=data.get("mode", "rules"),
        question=data.get("question"),
        trace=data.get("trace", []),
        preview=data.get("preview") if status != "expired" else None,
        result_ids=data.get("result_ids", []),
        error=data.get("error"),
    )


def enqueue(db, row):
    db.add(
        Outbox(
            kind="supervisor_plan",
            resource_id=row.id,
            household_id=row.household_id,
            payload={"revision": row.payload["revision"]},
        )
    )


def revision_fields():
    return dict(
        phase="authorize",
        decisions=0,
        calls=0,
        input_tokens=0,
        output_tokens=0,
        observations=[],
        queue=[],
        trace=[],
        preview=None,
        question=None,
        deadline=None,
        selected=None,
    )


EQUIPMENT_TERMS = "ball|cones|goal|net|wall|markers"
EQUIPMENT_EXCLUSION = re.compile(rf"\b(?:no|without)\s+(?:a |any )?({EQUIPMENT_TERMS}|equipment)\b")
UNCERTAIN_CONSTRAINT = re.compile(
    r"\?|\b(?:cannot|not|no|never|without|unavailable|impossible|maybe|perhaps|if|unless|"
    r"might|may|possibly|could|would|unsure|false|rather than|instead of|too long|used to)\b|n['’]t\b"
)
DURATION_ANSWER = re.compile(
    r"(?:please\s+)?(?:(?:make it|we (?:now |only )?have|we have time for)\s+)?"
    r"(?:(?:only|no more than|at most|up to)\s+)?\d+\s*[- ]?\s*min(?:ute)?s?"
    r"(?:\s+(?:indoors?|outdoors?|inside|outside|today|now|instead|please|total))*[.!]?"
)
BALL_ONLY = re.compile(r"\b(?:only (?:have )?(?:a |the )?ball|(?:a )?ball only)\b")
BALL_ONLY_ANSWER = re.compile(rf"(?:we )?{BALL_ONLY.pattern}(?:\s+(?:today|now|instead))*[.!]?")
EQUIPMENT_ANSWER = re.compile(
    rf"(?:(?:we (?:now )?have|we can (?:now )?use) (?:a |some )?(?P<have>{EQUIPMENT_TERMS})"
    rf"|(?P<available>{EQUIPMENT_TERMS}) (?:is|are) (?:now )?available)"
    r"(?:\s+(?:today|now|instead))*[.!]?"
)


def uncertain_constraint(clause):
    qualifiers = EQUIPMENT_EXCLUSION.sub("", clause)
    qualifiers = re.sub(r"\bno more than(?=\s+\d)", "", qualifiers)
    return UNCERTAIN_CONSTRAINT.search(qualifiers) is not None


def request_constraints(request, turns):
    """Resolve plain numeric limits and common soccer restrictions in parent messages."""
    minutes = request.minutes
    space = request.space
    equipment = request.equipment
    excluded = set()
    unresolved = {}
    for index, message in enumerate([request.goal, *(t["text"] for t in turns)]):
        followup = index > 0
        sentence = message.casefold()
        clauses = [clause.rstrip(";") for clause in re.split(r"(?<=[.!?;])\s+", sentence.strip())]
        time_clauses = [clause for clause in clauses if re.search(r"\b(?:minutes?|mins?|hours?)\b", clause)]
        if time_clauses and (followup or request.minutes is None):
            durations = re.findall(r"(?<![\d.])(\d+)\s*[- ]?\s*min(?:ute)?s?\b", sentence)
            if (
                len(time_clauses) == 1
                and len(durations) == 1
                and 1 <= int(durations[0]) <= 180
                and not re.search(r"\d\s*(?:-|to)\s*\d|\bhours?\b", sentence)
                and not uncertain_constraint(time_clauses[0])
                and (not followup or DURATION_ANSWER.fullmatch(time_clauses[0]))
            ):
                minutes = int(durations[0])
                unresolved.pop("time", None)
            else:
                unresolved["time"] = "Confirm a single total duration in minutes."
        locations = {
            "indoor" if word in {"indoor", "indoors", "inside"} else "outdoor"
            for word in re.findall(r"\b(?:indoors?|outdoors?|inside|outside)\b", sentence)
        }
        if locations and (followup or not (request.space and request.space.location)):
            # A mention in a question, condition or negation cannot authorize a location.
            location_text = re.sub(
                r"\b(?:no|without) (?:a |any )?(?:ball|cones|goal|net|wall|markers)\b", "", sentence
            )
            uncertain_location = "?" in location_text or re.search(
                r"\b(?:cannot|not|no|never|without|unavailable|impossible|maybe|perhaps|if|unless|"
                r"might|possibly|rather than|instead of)\b|n['’]t\b",
                location_text,
            )
            # For corrections accept direct instructions, a location answer, or a time/location pair.
            affirmative = not followup or re.search(
                r"(?:^|[.!;]\s*)(?:please\s+)?(?:(?:stay|go|practice|play|train|move(?: practice)?)\s+"
                r"|(?:make it )?\d+\s+minutes?\s+)?(?:indoors?|outdoors?|inside|outside)"
                r"(?:\s+(?:today|now|instead))?[.!]?(?:\s*$|\s+(?:please|thanks)[.!]?$)",
                location_text.strip(),
            )
            if len(locations) == 1 and not uncertain_location and affirmative:
                space = SpaceConstraints(location=locations.pop(), space_m2=space.space_m2 if space else None)
                unresolved.pop("location", None)
            else:
                unresolved["location"] = "Confirm the available practice location."
        equipment_state = followup or request.equipment is None
        for clause in clauses:
            if not re.search(rf"\b(?:{EQUIPMENT_TERMS}|equipment)\b", clause):
                continue
            restrictions = EQUIPMENT_EXCLUSION.findall(clause)
            affirmative = EQUIPMENT_ANSWER.fullmatch(clause)
            only_ball = BALL_ONLY_ANSWER.fullmatch(clause) if followup else BALL_ONLY.search(clause)
            if uncertain_constraint(clause) or (followup and BALL_ONLY.search(clause) and not only_ball):
                if equipment_state or restrictions:
                    unresolved["equipment"] = "Confirm the available practice equipment."
                continue
            if followup and affirmative:
                term = affirmative["have"] or affirmative["available"]
                excluded.discard(term)
                if equipment is not None and term not in equipment:
                    equipment = [*equipment, term]
            if equipment_state and only_ball:
                equipment = ["ball"]
                excluded.discard("ball")
            if equipment_state and "equipment" in restrictions:
                equipment = []
            excluded.update(term for term in restrictions if term != "equipment")
            if restrictions or only_ball or (followup and affirmative):
                unresolved.pop("equipment", None)
    return (
        request.model_copy(update={"minutes": minutes, "space": space, "equipment": equipment}),
        excluded,
        list(unresolved.values()),
    )


def build_preview(
    request,
    candidates,
    effects,
    allocations,
    revision,
    settings_hash,
    day,
    *,
    narrowed=False,
    excluded=(),
    constraints=(),
):
    by_id = {c.id: c for c in candidates}
    if sum(isinstance(e, SaveDailyPlan) for e in effects) > 1:
        raise HTTPException(422, "Select only one daily plan.")
    if len({payload_hash(e.model_dump()) for e in effects}) != len(effects):
        raise HTTPException(422, "Choose distinct effects.")
    selected = []
    daily = []
    for effect in effects:
        ids = effect.candidate_ids if isinstance(effect, SaveDailyPlan) else [effect.candidate_id]
        if any(i not in by_id for i in ids):
            raise HTTPException(422, "Choose an observed activity.")
        selected.extend(ids)
        if isinstance(effect, SaveDailyPlan):
            daily.extend(ids)
    if set(allocations) - set(daily):
        raise HTTPException(422, "Allocate time only to selected daily activities.")
    if any(
        by_id[i].duration_kind == "source" and minutes < by_id[i].estimated_minutes
        for i, minutes in allocations.items()
    ):
        raise HTTPException(422, "The allocation must cover the source duration.")
    unresolved = list(constraints)
    for identifier in set(selected):
        candidate = by_id[identifier]
        if candidate.domain != "soccer":
            continue
        requirements = set(candidate.equipment or [])
        if requirements.intersection(excluded) or (
            request.equipment is not None and requirements - set(request.equipment)
        ):
            unresolved.append("A selected drill needs unavailable equipment.")
        if request.space and (
            (request.space.location and request.space.location not in (candidate.allowed_locations or []))
            or (
                request.space.space_m2
                and candidate.space
                and candidate.space.space_m2
                and candidate.space.space_m2 > request.space.space_m2
            )
        ):
            unresolved.append("A selected drill does not fit the available space.")
    if not narrowed:
        for domain in dict.fromkeys(request.domains or []):
            if not any(by_id[i].domain == domain for i in selected):
                unresolved.append(f"No {domain} activity selected.")
    if not effects:
        unresolved.append("No eligible effects selected.")
    durations = [allocations.get(i, by_id[i].estimated_minutes) for i in daily]
    if request.minutes and any(x is None for x in durations):
        unresolved.append("Allocate time for activities with unknown durations.")
    if request.minutes and sum(x or 0 for x in durations) > request.minutes:
        unresolved.append("Selected activities exceed the requested time.")
    preview = dict(
        revision=revision,
        local_date=day.isoformat(),
        settings_hash=settings_hash,
        effects=[e.model_dump(mode="json") for e in effects],
        allocations=allocations,
        candidates=[c.model_dump(mode="json") for c in candidates],
        unresolved=unresolved,
    )
    preview["preview_hash"] = payload_hash(preview)
    return preview


def observed(data):
    return list(
        {
            c["id"]: Candidate.model_validate(c)
            for result in data["observations"]
            for c in result["candidates"]
        }.values()
    )


def validate_bundle(db, principal, run, plan):
    data = run.payload
    candidates = observed(data)
    effects = EFFECTS.validate_python(plan["effects"])
    scope = child_scope(db, principal, run.child_id)
    reviewed_sources(db, scope, effects, candidates, now())
    home = db.get(Household, run.household_id)
    profile = db.get(ChildProfile, run.child_id)
    request = SupervisorRequest.model_validate(data["request"])
    request, excluded, constraints = request_constraints(request, data.get("turns", []))
    requested = list(
        dict.fromkeys([*(request.domains or []), *(o["specialist"] for o in data["observations"])])
    )
    return build_preview(
        request.model_copy(update={"domains": requested}),
        candidates,
        effects,
        plan.get("allocations", {}),
        plan["revision"],
        settings_fingerprint(profile, home),
        today(home),
        narrowed=plan.get("narrowed", False),
        excluded=excluded,
        constraints=constraints,
    )


def apply_bundle(db, principal, run_id, revision, preview_hash, request_key):
    run = db.scalar(
        select(Item)
        .where(
            Item.id == run_id, Item.household_id == principal.household_id, Item.kind == "supervisor_workflow"
        )
        .with_for_update()
    )
    if not run:
        raise HTTPException(404, "Plan unavailable.")
    data = run.payload
    receipt = dict(revision=revision, preview_hash=preview_hash, request_key=request_key, decision="apply")
    if run.status == "applied" and data.get("receipt") == receipt:
        return view(run)
    preview = data.get("preview") or {}
    if (
        view(run)["status"] != "awaiting_review"
        or data["revision"] != revision
        or preview.get("preview_hash") != preview_hash
        or preview["unresolved"]
    ):
        raise HTTPException(409, "Review the current complete preview.")
    ids = apply_effects(
        db,
        principal,
        run.child_id,
        preview["local_date"],
        EFFECTS.validate_python(preview["effects"]),
        observed(data),
        allocations=preview["allocations"],
        settings_hash=preview["settings_hash"],
    )
    run.status = "applied"
    run.payload = {**data, "receipt": receipt, "result_ids": ids}
    db.flush()
    return view(run)
