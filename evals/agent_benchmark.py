"""Fixed deterministic selection cases; does not configure or contact model providers."""

import json
from pathlib import Path
from statistics import median
from time import perf_counter

from curious_relay.agents.runner import plan
from curious_relay.agents.schemas import Candidate


def evaluate():
    cases = json.loads(Path(__file__).with_name("agent_cases.json").read_text())
    correct = 0
    grounded = 0
    times = []
    for case in cases:
        candidates = [Candidate(ref=str(i), title=text) for i, text in enumerate(case["titles"])]
        started = perf_counter()
        result = plan(case["kind"], case["goal"], lambda: candidates)
        times.append(1000 * (perf_counter() - started))
        correct += result["selected"] == str(case["expected"])
        grounded += result["selected"] in {c.ref for c in candidates}
    return {
        "cases": len(cases),
        "expected_choice": correct,
        "valid_source": grounded,
        "median_graph_ms": round(median(times), 2),
        "model_calls": 0,
        "model_tokens": 0,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate()))
