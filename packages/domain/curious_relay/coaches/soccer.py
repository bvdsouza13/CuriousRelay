"""Deterministic selection; caller authorizes household and content before this pure boundary."""

from collections.abc import Sequence

from .schemas import Drill, Exclusion, SelectionResult, SoccerConstraints


def select_drills(
    constraints: SoccerConstraints,
    drills: Sequence[Drill] | None = None,
    *,
    demo: bool = False,
) -> SelectionResult:
    if drills is None:
        from .catalog import load_demo_catalog

        drills = load_demo_catalog().drills
    eligible, excluded, explanations = [], [], {}
    for drill in drills:
        reasons: list[str] = []
        if drill.review_status != "approved" and not (
            demo and drill.synthetic and drill.review_status in {"draft", "pending_review"}
        ):
            reasons.append("not_approved")
        if constraints.target_skill not in drill.skills:
            reasons.append("skill")
        if (
            constraints.participants is None
            or drill.min_participants is None
            or drill.max_participants is None
        ):
            reasons.append("participants_unknown")
        elif not drill.min_participants <= constraints.participants <= drill.max_participants:
            reasons.append("participants")
        if constraints.equipment is None or drill.required_equipment is None:
            reasons.append("equipment_unknown")
        elif not set(drill.required_equipment).issubset(constraints.equipment):
            reasons.append("equipment")
        if constraints.minutes is None or drill.duration_minutes is None:
            reasons.append("duration_unknown")
        elif drill.duration_minutes > constraints.minutes:
            reasons.append("duration")
        if constraints.location is None or drill.allowed_locations is None:
            reasons.append("location_unknown")
        elif constraints.location not in drill.allowed_locations:
            reasons.append("location")
        if constraints.space_m2 is None or drill.space_m2 is None:
            reasons.append("space_unknown")
        elif drill.space_m2 > constraints.space_m2:
            reasons.append("space")
        if constraints.age is None or drill.age_min is None or drill.age_max is None:
            reasons.append("age_suitability_unknown")
        elif not drill.age_min <= constraints.age <= drill.age_max:
            reasons.append("age_suitability")
        if constraints.difficulty is None or drill.difficulty is None:
            reasons.append("difficulty_unknown")
        elif drill.difficulty > constraints.difficulty:
            reasons.append("difficulty")
        if reasons:
            excluded.append(Exclusion(drill_id=drill.id, reasons=reasons))
        else:
            eligible.append(drill)
            explanations[drill.id] = (
                f"Practise {constraints.target_skill.replace('_', ' ')} in {drill.duration_minutes} minutes, "
                f"with {constraints.participants} participant(s), your equipment and available space."
            )
    return SelectionResult(eligible=eligible, excluded=excluded, explanations=explanations)
