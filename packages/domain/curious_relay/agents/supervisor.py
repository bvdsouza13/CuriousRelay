"""Durable routing over opaque references. SQL owns all sensitive inputs and receipts."""

from typing import TypedDict

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt


class SupervisorState(TypedDict):
    run_id: str
    revision: int
    route: str


def build_supervisor_graph(services, provider, checkpointer):
    graph = StateGraph(SupervisorState)
    phases = ("authorize", "decide", "delegate", "observe", "validate", "parent_review", "clarify")
    for phase in phases:

        def transition(state, phase=phase):
            if phase in {"parent_review", "clarify"}:
                interrupt({"run_id": state["run_id"], "revision": state["revision"], "status": phase})
                return {"route": "done"}
            try:
                return {"route": services.transition(phase, provider)}
            except (ValueError, HTTPException):
                # LangGraph persists errors as pending writes. Never serialize validation inputs.
                raise ValueError("Planning transition unavailable") from None

        graph.add_node(phase, transition)
    graph.add_edge(START, "authorize")
    routes = {p: p for p in phases} | {"done": END}
    for phase in phases:
        graph.add_conditional_edges(phase, lambda state: state["route"], routes)
    return graph.compile(checkpointer=checkpointer)


def close_parent_interrupt(settings, household_id, run_id):
    """Finish an existing pause after the durable decision has committed."""
    from langgraph.types import Command
    from langsmith import tracing_context

    from ..integrations.workflows import open_postgres_checkpointer
    from ..jobs import postgres_dsn

    with (
        open_postgres_checkpointer(postgres_dsn(settings), household_id=household_id) as saver,
        tracing_context(enabled=False),
    ):
        graph = build_supervisor_graph(None, None, saver)
        config = {"configurable": {"thread_id": run_id}, "recursion_limit": 32}
        if graph.get_state(config).interrupts:
            graph.invoke(Command(resume=True), config)
