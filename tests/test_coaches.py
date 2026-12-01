"""Coach rules must preserve constraints, evidence quality and answer secrecy."""

import json

import pytest


def catalog():
    from curious_relay.coaches.catalog import load_demo_catalog

    return load_demo_catalog()


def constraints(**changes):
    from curious_relay.coaches.schemas import SoccerConstraints

    return SoccerConstraints(
        **(
            {
                "target_skill": "close_control",
                "minutes": 10,
                "participants": 1,
                "equipment": {"ball", "cones"},
                "location": "outdoor",
                "space_m2": 30,
                "age": 8,
                "difficulty": 1,
            }
            | changes
        )
    )


def test_demo_samples_are_ineligible_for_real_child_selection():
    from curious_relay.coaches.soccer import select_drills

    result = select_drills(constraints(), catalog().drills)
    assert result.eligible == []
    assert all("not_approved" in item.reasons for item in result.excluded)


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"equipment": set()}, "equipment"),
        ({"participants": 6}, "participants"),
        ({"minutes": 1}, "duration"),
        ({"space_m2": 1}, "space"),
        ({"space_m2": None}, "space_unknown"),
        ({"location": "indoor"}, "location"),
        ({"age": 4}, "age_suitability"),
        ({"difficulty": 0}, "difficulty"),
        ({"target_skill": "shooting"}, "skill"),
    ],
)
def test_soccer_never_relaxes_hard_constraints(change, reason):
    from curious_relay.coaches.soccer import select_drills

    drill = catalog().drills[0]
    assert select_drills(constraints(), [drill], demo=True).eligible
    result = select_drills(constraints(**change), [drill], demo=True)
    assert result.eligible == []
    assert reason in result.excluded[0].reasons


def test_unknown_source_requirements_do_not_qualify():
    from curious_relay.coaches.soccer import select_drills

    drill = catalog().drills[0].model_copy(update={"space_m2": None})
    result = select_drills(constraints(), [drill], demo=True)
    assert not result.eligible
    assert "space_unknown" in result.excluded[0].reasons


def test_public_reading_payload_omits_keys_rubrics_and_future_hints():
    from curious_relay.coaches.reading import public_passage, public_question

    source = catalog()
    passage = public_passage(source.passages[0])
    question = source.questions[0]
    initial = public_question(question)
    data = json.dumps({"passage": passage, "question": initial})
    assert "acceptable_answers" not in data
    assert "rubric" not in data
    assert "evidence_locations" not in data
    assert "hints" not in initial
    assert public_question(question, hint_stage=1)["hints"] == question.hints[:1]
    assert question.hints[-1] not in json.dumps(public_question(question, hint_stage=1))
    assert initial["version"] == question.version
    assert passage["version"] == source.passages[0].version


def test_choice_and_sequence_score_exactly_but_free_text_stays_unresolved():
    from curious_relay.coaches.reading import score_response

    questions = catalog().questions
    choice = next(q for q in questions if q.type == "choice")
    sequence = next(q for q in questions if q.type == "sequence")
    free = next(q for q in questions if q.type == "free_text")
    assert score_response(choice, choice.acceptable_answers[0]).score == 1
    assert score_response(choice, "not-a-choice").status == "invalid"
    assert score_response(sequence, list(reversed(sequence.acceptable_answers[0]))).score == 0
    assert score_response(free, "An unexpected but thoughtful answer").status == "unresolved"
    assert score_response(free, "").status == "invalid"


def test_assistance_and_prior_exposure_prevent_independent_evidence():
    from curious_relay.coaches.reading import classify_evidence, record_assistance
    from curious_relay.coaches.schemas import AssistanceEvent

    event = AssistanceEvent(
        question_version_id="q1-v1", kind="read_aloud", stage=0, introduced_at="2026-11-29T12:00:00Z"
    )
    original = []
    recorded = record_assistance(original, event)
    assert original == []
    assert classify_evidence([], False) == "independent_first_exposure"
    assert classify_evidence([], True) == "repeat_unaided"
    assert classify_evidence(recorded, False) == "listening_supported"
    assert record_assistance(recorded, event) == recorded


@pytest.mark.parametrize(
    "submitted,skipped,finish,status,eligible",
    [
        (["q1"], ["q2", "q3"], True, "completed", True),
        ([], ["q1", "q2", "q3"], True, "skipped", False),
        (["q1"], [], True, "in_progress", False),
        (["q1"], ["q2", "q3"], False, "in_progress", False),
    ],
)
def test_completion_requires_action_and_deliberate_finish(submitted, skipped, finish, status, eligible):
    from curious_relay.coaches.reading import completion_eligibility

    result = completion_eligibility(["q1", "q2", "q3"], submitted, skipped, finish)
    assert result.status == status
    assert result.eligible is eligible


def test_foreign_or_double_classified_questions_cannot_complete():
    from curious_relay.coaches.reading import completion_eligibility

    with pytest.raises(ValueError):
        completion_eligibility(["q1"], ["foreign"], [], True)
    with pytest.raises(ValueError):
        completion_eligibility(["q1"], ["q1"], ["q1"], True)


def test_exposure_is_recorded_once_and_previous_sessions_count():
    from curious_relay.coaches.reading import has_prior_exposure, record_exposure
    from curious_relay.coaches.schemas import ExposureRecord

    event = ExposureRecord(
        content_version_id="passage-v1",
        kind="passage",
        exposed_at="2026-11-29T12:00:00Z",
        session_id="session-1",
    )
    records = record_exposure([], event)
    assert record_exposure(records, event) == records
    assert has_prior_exposure(records, {"passage-v1", "question-v1"}, "session-2")
    assert not has_prior_exposure(records, {"passage-v1"}, "session-1")
    assert not has_prior_exposure(records, {"different-passage-v1"}, "session-2")
