import copy

import pytest
from curious_relay.coaches.catalog import load_demo_catalog
from curious_relay.coaches.schemas import Question
from pydantic import ValidationError


@pytest.mark.parametrize("mutation", ["duplicate_options", "unanswerable_choice", "malformed_sequence"])
def test_closed_questions_require_coherent_options_and_answer_keys(mutation):
    question = copy.deepcopy(load_demo_catalog().questions[0].model_dump())
    if mutation == "duplicate_options":
        question.update(type="choice", options=["one", "one"], acceptable_answers=["one"])
    elif mutation == "unanswerable_choice":
        question.update(type="choice", options=["one", "two"], acceptable_answers=["missing"])
    else:
        question.update(type="sequence", options=["one", "two"], acceptable_answers=[["one", "one"]])
    with pytest.raises(ValidationError):
        Question.model_validate(question)


def test_authored_passages_reject_duplicate_question_identity(authenticated, db, owner):
    from curious_relay.models.application import ContentVersion
    from curious_relay.models.identity import Household
    from curious_relay.seed import seed_household
    from sqlalchemy import select

    client, headers = authenticated
    seed_household(db, db.get(Household, owner["household_id"]))
    row = db.scalar(select(ContentVersion).where(ContentVersion.kind == "passage"))
    payload = copy.deepcopy(row.payload)
    payload["questions"] = [payload["questions"][0], payload["questions"][0]]
    response = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={"kind": "passage", "title": "Invalid duplicate pack", "payload": payload},
    )
    assert response.status_code == 422, response.text
