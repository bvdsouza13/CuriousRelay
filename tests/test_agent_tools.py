import pytest
from curious_relay.agents.runner import plan
from curious_relay.agents.schemas import Candidate


def test_deterministic_selection_uses_goal_and_exact_source():
    rows = [Candidate(ref="a", title="Morning reading"), Candidate(ref="b", title="Evening soccer")]
    result = plan("planner", "soccer", lambda: rows)
    assert result["selected"] == "b"
    assert result["mode"] == "deterministic"


def test_unknown_specialist_rejected_before_tool():
    with pytest.raises(ValueError):
        plan("shell", "anything", lambda: pytest.fail("unauthorized tool"))


def test_graph_selects_allowlisted_goal_tool_then_falls_back_to_routines():
    result = plan(
        "planner",
        "goal",
        {
            "read_enabled_goals": lambda: [],
            "read_routines": lambda: [Candidate(ref="routine", title="Reading")],
        },
    )
    assert result["audit"] == ["read_enabled_goals", "read_routines", "validated_source"]
    assert result["selected"] == "routine"
    with pytest.raises(ValueError, match="Unauthorized"):
        plan("reading", "read", {"read_private_journal": lambda: pytest.fail("unauthorized tool")})


def test_fixed_synthetic_cases_are_grounded():
    from evals.agent_benchmark import evaluate

    result = evaluate()
    assert result["valid_source"] == result["expected_choice"] == result["cases"]
    assert result["model_calls"] == result["model_tokens"] == 0
