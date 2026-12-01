"""Private answer evaluation and explicitly whitelisted child payloads."""

from collections.abc import Sequence

from .schemas import AssistanceEvent, CompletionResult, ExposureRecord, Passage, Question, ScoreResult


def public_passage(passage: Passage) -> dict:
    return passage.model_dump(
        include={
            "id",
            "version",
            "version_id",
            "title",
            "text",
            "word_count",
            "estimated_level",
            "accessibility_estimate",
            "age_min",
            "age_max",
            "grade_min",
            "grade_max",
            "challenge",
            "interests",
            "pack",
            "question_ids",
            "review_status",
            "synthetic",
        }
    )


def public_question(question: Question, *, hint_stage: int = 0) -> dict:
    if hint_stage < 0 or hint_stage > len(question.hints):
        raise ValueError("invalid hint stage")
    result = question.model_dump(
        include={
            "id",
            "version",
            "version_id",
            "passage_id",
            "passage_version_id",
            "skill",
            "prompt",
            "type",
            "options",
            "permitted_visual_ids",
            "review_status",
            "synthetic",
        }
    )
    if hint_stage:
        result["hints"] = question.hints[:hint_stage]
    return result


def score_response(question: Question, response: str | list[str]) -> ScoreResult:
    if question.type == "free_text":
        if not isinstance(response, str) or not response.strip():
            return ScoreResult(status="invalid", method="unscored", explanation="Add a response or skip.")
        return ScoreResult(
            status="unresolved",
            method="unscored",
            explanation="Your response needs review using the passage and its rubric; it has no score yet.",
        )
    if question.type == "choice":
        valid = isinstance(response, str) and response in question.options
    else:
        valid = (
            isinstance(response, list)
            and len(response) == len(question.options)
            and len(set(response)) == len(response)
            and set(response) == set(question.options)
        )
    if not valid:
        return ScoreResult(
            status="invalid", method="unscored", explanation="Choose the supplied response options."
        )
    correct = response in question.acceptable_answers
    return ScoreResult(
        status="scored",
        score=int(correct),
        method="deterministic",
        explanation="That matches the passage." if correct else "Try checking the passage evidence again.",
    )


def record_assistance(events: Sequence[AssistanceEvent], event: AssistanceEvent) -> list[AssistanceEvent]:
    return list(events) if event in events else [*events, event]


def record_exposure(records: Sequence[ExposureRecord], event: ExposureRecord) -> list[ExposureRecord]:
    return list(records) if event in records else [*records, event]


def has_prior_exposure(
    records: Sequence[ExposureRecord],
    content_version_ids: set[str],
    current_session_id: str,
) -> bool:
    return any(
        record.content_version_id in content_version_ids and record.session_id != current_session_id
        for record in records
    )


def classify_evidence(assistance: Sequence[AssistanceEvent], prior_exposure: bool) -> str:
    # Caller passes events for the current question, not every event in the session.
    if any(event.kind == "read_aloud" for event in assistance):
        return "repeat_listening_supported" if prior_exposure else "listening_supported"
    if assistance:
        return "repeat_assisted" if prior_exposure else "assisted"
    return "repeat_unaided" if prior_exposure else "independent_first_exposure"


def completion_eligibility(
    question_ids: Sequence[str],
    submitted_ids: Sequence[str],
    skipped_ids: Sequence[str],
    deliberate_finish: bool,
) -> CompletionResult:
    expected, submitted, skipped = set(question_ids), set(submitted_ids), set(skipped_ids)
    if not expected or len(expected) != len(question_ids):
        raise ValueError("activity needs unique question IDs")
    if (submitted | skipped) - expected:
        raise ValueError("response belongs to a different activity")
    if submitted & skipped:
        raise ValueError("an item cannot be both submitted and skipped")
    if not deliberate_finish or submitted | skipped != expected:
        return CompletionResult(
            status="in_progress", eligible=False, reason="Finish or explicitly skip every item."
        )
    if not submitted:
        return CompletionResult(status="skipped", eligible=False, reason="The activity was entirely skipped.")
    return CompletionResult(
        status="completed", eligible=True, reason="Submitted an activity and deliberately finished."
    )
