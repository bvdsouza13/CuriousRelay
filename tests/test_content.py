"""Validate catalog linkage, bounded diagrams and honest review/coverage metadata."""

import pytest


def test_catalog_builder_reproduces_loadable_content_in_isolated_storage(tmp_path):
    import runpy
    from pathlib import Path

    from curious_relay.coaches.catalog import load_demo_catalog

    source = Path(__file__).resolve().parents[1] / "content" / "demo" / "build_catalog.py"
    builder = runpy.run_path(str(source))["build"]
    builder.__globals__["BASE"] = tmp_path
    builder()
    regenerated = load_demo_catalog(tmp_path / "catalog.json")
    assert regenerated == load_demo_catalog()


def test_original_catalog_meets_coverage_and_exact_version_links():
    from curious_relay.coaches.catalog import load_demo_catalog

    data = load_demo_catalog()
    assert len(data.drills) == 12
    assert {s for drill in data.drills for s in drill.skills} == {
        "close_control",
        "turning",
        "passing",
        "receiving",
        "shooting",
        "shielding",
        "defending",
        "spatial_awareness",
    }
    assert len(data.passages) == 18
    assert len(data.questions) == 54
    assert len({q.id for q in data.questions}) == 54
    assert {q.skill for q in data.questions} == {
        "recall",
        "sequencing",
        "main_idea",
        "inference",
        "cause_effect",
        "summarizing",
    }
    assert set(data.interests) == {"soccer", "building", "space", "animals", "friendship", "science"}
    for passage in data.passages:
        assert passage.word_count == len(passage.text.split())
        if passage.pack == "starter":
            assert 80 <= passage.word_count <= 150
        questions = [q for q in data.questions if q.passage_id == passage.id]
        assert len(questions) == 3
        assert all(q.passage_version_id == passage.version_id for q in questions)
        assert all(passage.text[start:end].strip() for q in questions for start, end in q.evidence_locations)
    for item in [*data.drills, *data.passages, *data.questions]:
        assert item.synthetic is True
        assert item.review_status == "pending_review"
        assert item.origin == "original_demo"


def test_visuals_match_drill_counts_and_mark_answer_revealing_reading_aids():
    from curious_relay.coaches.catalog import load_demo_catalog, validate_catalog

    data = load_demo_catalog()
    assert len(data.visuals) == 8
    assert len([v for v in data.visuals if v.domain == "soccer"]) == 4
    assert len([v for v in data.visuals if v.domain == "reading"]) == 4
    assert all(v.alt_text for v in data.visuals)
    assert all(v.answer_revealing for v in data.visuals if v.domain == "reading")
    broken = data.model_copy(deep=True)
    soccer = next(v for v in broken.visuals if v.domain == "soccer")
    soccer.elements = [e for e in soccer.elements if e.kind != "player"]
    with pytest.raises(ValueError, match="player"):
        validate_catalog(broken)


def test_unverified_video_slots_do_not_invent_identity_or_timestamps():
    from curious_relay.coaches.catalog import load_demo_catalog

    slots = load_demo_catalog().video_slots
    assert len(slots) == 6
    assert sum(v.domain == "soccer" for v in slots) == 3
    assert sum(v.domain == "reading" for v in slots) == 3
    assert all(v.url is None and v.segment_start_ms is None and v.segment_end_ms is None for v in slots)
    assert all(v.review_status == "pending_review" and v.availability == "unavailable" for v in slots)
