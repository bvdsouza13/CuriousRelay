"""Load server-only original samples. Never mount this directory as public assets."""

from pathlib import Path

from .schemas import DemoCatalog


def validate_catalog(catalog: DemoCatalog) -> DemoCatalog:
    entities = [
        *catalog.drills,
        *catalog.passages,
        *catalog.questions,
        *catalog.visuals,
        *catalog.video_slots,
    ]
    if len({item.id for item in entities}) != len(entities):
        raise ValueError("duplicate canonical content ID")
    if len({item.version_id for item in entities}) != len(entities):
        raise ValueError("duplicate version ID")
    passages = {p.id: p for p in catalog.passages}
    drills = {d.id: d for d in catalog.drills}
    questions = {q.id: q for q in catalog.questions}
    for question in catalog.questions:
        passage = passages[question.passage_id]
        if question.passage_version_id != passage.version_id or question.id not in passage.question_ids:
            raise ValueError("question/passage version mismatch")
        if any(
            start < 0 or start >= end or end > len(passage.text) for start, end in question.evidence_locations
        ):
            raise ValueError("invalid evidence location")
        if question.type == "choice" and any(
            answer not in question.options for answer in question.acceptable_answers
        ):
            raise ValueError("choice key is not a supplied option")
        if question.type == "sequence" and any(
            not isinstance(answer, list)
            or set(answer) != set(question.options)
            or len(answer) != len(question.options)
            for answer in question.acceptable_answers
        ):
            raise ValueError("sequence key does not cover supplied options")
    for passage in catalog.passages:
        if len(set(passage.question_ids)) != len(passage.question_ids):
            raise ValueError("duplicate question in passage")
        if any(q not in questions or questions[q].passage_id != passage.id for q in passage.question_ids):
            raise ValueError("invalid passage/question link")
    for visual in catalog.visuals:
        activity = drills[visual.activity_id] if visual.domain == "soccer" else passages[visual.activity_id]
        if visual.activity_version_id != activity.version_id or visual.id not in activity.visual_ids:
            raise ValueError("visual/activity version mismatch")
        if visual.domain == "soccer":
            players = sum(e.kind == "player" for e in visual.elements)
            if not activity.min_participants <= players <= activity.max_participants:
                raise ValueError("diagram player count does not match drill")
            for kind, equipment in [("cone", "cones"), ("ball", "ball")]:
                count = sum(e.kind == kind for e in visual.elements)
                if count != activity.equipment_counts.get(equipment, 0):
                    raise ValueError(f"diagram {kind} count does not match drill")
        elif any(q not in activity.question_ids for q in visual.question_ids):
            raise ValueError("visual linked to a foreign question")
    return catalog


def load_demo_catalog(path: Path | str | None = None) -> DemoCatalog:
    if path is None:
        path = Path(__file__).resolve().parents[4] / "content" / "demo" / "catalog.json"
    return validate_catalog(DemoCatalog.model_validate_json(Path(path).read_text(encoding="utf-8")))
