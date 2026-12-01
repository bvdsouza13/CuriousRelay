"""Append-only, private learning evidence. Never included in external prompts."""

from .models.application import Item, now


def learning_event(db, session, event, question=None, **details):
    payload = {
        "session_id": session.id,
        "event": event,
        "at": now().isoformat(),
        "passage_id": session.passage_id,
        "passage_version": session.passage_version,
        "question_id": question.id if question else None,
        "question_version": question.version_id if question else None,
        **details,
    }
    db.add(
        Item(
            household_id=session.household_id,
            child_id=session.child_id,
            kind="learning_event",
            title=event,
            payload=payload,
        )
    )
    return payload


def record_assistance(db, session, question, kind, **details):
    event = learning_event(db, session, kind, question, **details)
    previous = session.assistance.get(question.id, {})
    history = list(previous.get("history", []))
    if previous and not history:
        history.append({k: v for k, v in previous.items() if k != "history"})
    history.append(event)
    session.assistance = {
        **session.assistance,
        question.id: {**previous, **event, "kind": kind, "history": history},
    }
    return event
