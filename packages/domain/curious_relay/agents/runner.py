"""Finite graph. Models can select a supplied reference, never an operation or payload."""

import re
import time
from collections.abc import Mapping
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from .schemas import AgentReasoningProvider, Candidate
from .tools import SPECIALISTS


class State(TypedDict, total=False):
    rows: list[Candidate]
    selected: str | None
    mode: str
    audit: list[str]
    tool: str
    remaining: list[str]


def plan(
    kind, goal, read, *, provider: AgentReasoningProvider | None = None, seconds=3.0, cancelled=lambda: False
):
    if kind not in SPECIALISTS:
        raise ValueError("Unknown specialist")
    if provider and (
        provider.locality != "local"
        or not provider.evaluated
        or "family" not in provider.eligible_data_classes
    ):
        raise ValueError("Private planning requires an evaluated local provider")
    deadline = time.monotonic() + seconds

    def budget():
        if cancelled() or time.monotonic() >= deadline:
            raise ValueError("Planning cancelled or timed out")

    specialist = SPECIALISTS[kind]
    allowed = {specialist.TOOL, "read_routines"} if kind == "planner" else {specialist.TOOL}
    readers = read if isinstance(read, Mapping) else {specialist.TOOL: read}
    if not readers or not set(readers) <= allowed:
        raise ValueError("Unauthorized planning tool")

    def select_tool(state):
        budget()
        available = state.get("remaining", list(readers))
        if provider and len(available) > 1:
            options = [Candidate(ref=name, title=name.replace("_", " ")) for name in available]
            tool = provider.choose(goal, options, timeout=deadline - time.monotonic())
        elif "routine" in goal.casefold() and "read_routines" in available:
            tool = "read_routines"
        else:
            tool = available[0]
        if tool not in available:
            raise ValueError("Unauthorized planning tool")
        return {"tool": tool, "remaining": [name for name in available if name != tool]}

    def retrieve(state):
        budget()
        rows = readers[state["tool"]]()
        if len(rows) > 16 or len(goal) > 300:
            raise ValueError("Input budget exhausted")
        return {"rows": rows, "audit": state.get("audit", []) + [state["tool"]]}

    def choose(state):
        budget()
        rows = state["rows"]
        if provider:
            selected = provider.choose(goal, rows, timeout=deadline - time.monotonic())
        else:
            words = set(re.findall(r"\w+", goal.casefold()))
            selected = max(
                rows, key=lambda r: len(words.intersection(re.findall(r"\w+", r.title.casefold())))
            ).ref
        return {"selected": selected}

    def validate(state):
        budget()
        if state["rows"] and state.get("selected") not in {r.ref for r in state["rows"]}:
            raise ValueError("Provider selected unsupported evidence")
        return {
            "mode": "local" if provider else "deterministic",
            "audit": state["audit"] + ["validated_source"],
        }

    graph = StateGraph(State)
    graph.add_node("select_tool", select_tool)
    graph.add_node("retrieve", retrieve)
    graph.add_node("choose", choose)
    graph.add_node("validate", validate)
    graph.add_edge(START, "select_tool")
    graph.add_edge("select_tool", "retrieve")
    graph.add_conditional_edges(
        "retrieve",
        lambda s: "choose" if s["rows"] else ("select_tool" if s["remaining"] else "validate"),
        ["choose", "select_tool", "validate"],
    )
    graph.add_edge("choose", "validate")
    graph.add_edge("validate", END)
    with tracing_context(enabled=False):
        return graph.compile().invoke({}, config={"recursion_limit": 8})
