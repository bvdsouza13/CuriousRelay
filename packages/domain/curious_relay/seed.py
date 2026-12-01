"""Original samples remain pending human review, even in an explicit demo database."""

from sqlalchemy import select

from .api_common import payload_hash
from .models.application import ContentVersion, Item


def seed_household(db, household, media_root=None):
    from .coaches.catalog import load_demo_catalog

    if not household.demo:
        raise ValueError("Synthetic seed requires a demonstration household")
    household.onboarding = {"step": "complete", "preferences": {}, "completed": True}
    catalog = load_demo_catalog()
    for kind, values in [
        ("drill", catalog.drills),
        ("passage", catalog.passages),
        ("visual", catalog.visuals),
    ]:
        for value in values:
            payload = value.model_dump(mode="json")
            if kind == "passage":
                payload["questions"] = [
                    q.model_dump(mode="json") for q in catalog.questions if q.passage_id == value.id
                ]
            version = str(getattr(value, "version_id", value.version))
            if not db.scalar(
                select(ContentVersion.id).where(
                    ContentVersion.household_id == household.id,
                    ContentVersion.canonical_id == value.id,
                    ContentVersion.version == version,
                )
            ):
                db.add(
                    ContentVersion(
                        household_id=household.id,
                        canonical_id=value.id,
                        version=version,
                        kind=kind,
                        title=value.title if hasattr(value, "title") else f"Visual for {value.activity_id}",
                        payload=payload,
                        payload_hash=payload_hash(payload),
                    )
                )
    if not db.scalar(select(Item.id).where(Item.household_id == household.id)):
        for kind, title, data in [
            ("routine", "Pack my bag", {"points": 2, "period": "morning"}),
            ("routine", "Put things away", {"points": 2, "period": "evening"}),
            ("reward", "Choose a family game", {"points": 20}),
            ("reward", "Plan a park adventure", {"points": 40}),
            (
                "phrase",
                "I need a pause",
                {"text": "I need a quiet moment. Can we try again in a little while?"},
            ),
            (
                "phrase",
                "Please explain",
                {"text": "I am not sure what you mean. Can you say it another way?"},
            ),
            (
                "project",
                "Build a paper bridge",
                {
                    "description": "Try folding a sheet of paper to support a toy.",
                    "steps": [
                        "Choose two sturdy supports.",
                        "Fold paper into a bridge.",
                        "Test with a light toy.",
                    ],
                    "materials": ["paper", "two books"],
                    "origin": "original_demo",
                },
            ),
            (
                "money_lesson",
                "Save, spend, and share",
                {
                    "description": "Use pretend tokens to plan three different choices.",
                    "origin": "original_demo",
                },
            ),
        ]:
            db.add(
                Item(
                    household_id=household.id,
                    kind=kind,
                    title=title,
                    payload=data,
                    status="approved" if kind in {"routine", "reward", "phrase"} else "pending_review",
                )
            )
    from .supporting_seed import seed_supporting

    seed_supporting(db, household)
    db.commit()
    if household.demo and media_root is not None:
        seed_demo_lesson(db, household, media_root)


def seed_demo_lesson(db, household, media_root):
    import hashlib
    import json
    from pathlib import Path
    from uuid import NAMESPACE_URL, uuid5

    from .models.application import Lesson, Media
    from .storage import LocalMediaStore

    if not household.demo:
        raise ValueError("Synthetic media requires isolated demonstration storage.")
    source = Path(__file__).resolve().parents[3] / "content/demo/media"
    # Source checkout may be absent in a packaged installation; never invent a playable asset.
    if not (source / "manifest.json").is_file():
        source = Path("content/demo/media")
    if not (source / "manifest.json").is_file():
        return
    lesson_id = str(uuid5(NAMESPACE_URL, f"{household.id}:original-setup-demo"))
    if db.get(Lesson, lesson_id):
        return
    manifest = json.loads((source / "manifest.json").read_text())
    data = (source / "original-setup.mp4").read_bytes()
    store = LocalMediaStore(media_root)
    key = store.put(data, ".mp4")
    media = Media(
        household_id=household.id,
        key=key,
        content_type="video/mp4",
        purpose="lesson",
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    db.add(media)
    db.flush()
    lesson = Lesson(
        id=lesson_id,
        household_id=household.id,
        title=manifest["title"],
        media_id=media.id,
        provider="local",
        rights_basis="Original authored synthetic demonstration media.",
        duration_ms=manifest["duration_ms"],
        instructions=[c["text"] for c in manifest["cues"]],
        permissions={"processing": True, "display": True, "indexing": False},
    )
    db.add(lesson)
    payload = {**manifest, "media_id": media.id, "text": " ".join(c["text"] for c in manifest["cues"])}
    version = ContentVersion(
        household_id=household.id,
        canonical_id=lesson.id,
        version="original-setup-v1",
        kind="transcript",
        title=lesson.title,
        payload=payload,
        payload_hash=payload_hash(payload),
    )
    db.add(version)
    db.flush()
    lesson.transcript_version_id = version.id
    db.commit()
