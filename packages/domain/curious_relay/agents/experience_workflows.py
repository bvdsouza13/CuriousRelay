"""Reference-only caregiver workflow graphs and bounded local selection."""

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .provider import configured_provider
from .schemas import Candidate


class ExperienceState(TypedDict, total=False):
    workflow_id: str
    source_ids: list[str]
    preview_hash: str
    result_id: str | None
    status: str


def choose_candidate(goal: str, candidates: list[Candidate]) -> tuple[str, str]:
    """A provider may choose one existing reference. It cannot author an action."""
    try:
        provider = configured_provider()
        if (
            provider
            and provider.locality == "local"
            and provider.evaluated
            and "family" in provider.eligible_data_classes
        ):
            identifier = provider.choose(goal, candidates, timeout=3.0)
            if identifier in {candidate.ref for candidate in candidates}:
                return identifier, "local"
    except ValueError:
        pass
    words = set(re.findall(r"\w+", goal.casefold()))
    chosen = max(
        candidates,
        key=lambda candidate: len(words.intersection(re.findall(r"\w+", candidate.title.casefold()))),
    )
    return chosen.ref, "deterministic"


def build_experience_workflow(
    *, authorize, collect, propose, validate, persist, checkpointer, submitted_decision=None
):
    def check_permission(state):
        authorize()
        return {"status": "authorized"}

    def bounded_tools(state):
        return {"source_ids": collect(), "status": "collected"}

    def compose(state):
        return propose(state["source_ids"])

    def validate_proposal(state):
        validate(state)
        return {"status": "awaiting_review"}

    def caregiver_review(state):
        receipt = interrupt(
            {
                "workflow_id": state["workflow_id"],
                "preview_hash": state["preview_hash"],
            }
        )
        authorize()
        if (
            not isinstance(receipt, dict)
            or receipt.get("preview_hash") != state["preview_hash"]
            or submitted_decision not in {"apply", "reject"}
        ):
            raise ValueError("The decision does not match the reviewed proposal.")
        # LangGraph replays a saved resume receipt after a failed node.
        # The current authorized request supplies the action on every attempt.
        if submitted_decision == "apply":
            validate(state)
        return persist(submitted_decision)

    graph = StateGraph(ExperienceState)
    graph.add_node("authorize", check_permission)
    graph.add_node("collect_bounded_tools", bounded_tools)
    graph.add_node("compose_proposal", compose)
    graph.add_node("validate_preview", validate_proposal)
    graph.add_node("parent_review", caregiver_review)
    graph.add_edge(START, "authorize")
    graph.add_edge("authorize", "collect_bounded_tools")
    graph.add_edge("collect_bounded_tools", "compose_proposal")
    graph.add_conditional_edges(
        "compose_proposal",
        lambda state: END if state["status"] == "empty" else "validate_preview",
        [END, "validate_preview"],
    )
    graph.add_edge("validate_preview", "parent_review")
    graph.add_edge("parent_review", END)
    return graph.compile(checkpointer=checkpointer)
