# Paired reading and soccer plan evaluation

Measured on 1 December 2026 on an Apple M4 with 16 GiB unified memory, Darwin 25.2.0 arm64, Python 3.12.15 and llama-cpp-python 0.3.38. The local provider used Qwen3-4B-Instruct-2507 Q4_K_M, SHA-256 `8cdb57cbb880d313736a9bc4e3d3d2485f145b5e19cf33783746e753e82641fc`.

Both providers processed the same five synthetic prompts (zero-based indices 30–34 in [the case file](../supervisor_cases.json)) through the application API, LangGraph, PostgreSQL and the same approved source fixtures. Each request supplied a 25-minute limit, a ball, and 12 m² of outdoor space. Explicit domain selectors were omitted. The baseline was the supervisor's guided rules provider.

A valid preview had one daily-plan effect containing a reading source and a soccer source, known durations within the time limit, and an empty unresolved-constraints list. Every incomplete initial preview received the same single scripted follow-up, “Include both reading and soccer in the plan.” Activity order was outside this scoring rubric.

| Provider | Valid on first request | Valid after up to one follow-up | Scripted follow-ups | First request | Later initial requests, median |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local Qwen3 | 5/5 (100%) | 5/5 (100%) | 0 | 3.945 s | 2.724 s |
| Guided rules | 4/5 (80%) | 5/5 (100%) | 1 | 0.078 s | 0.072 s |

The guided rules planner initially selected soccer alone for case 34, “Pair a comprehension exercise with football practice.” The follow-up took 0.074 s and produced both activities. All valid previews totaled 12 minutes. The model used 10 decisions, 10 specialist calls, 4,182 input tokens and 65 output tokens across its five cases. Rules used 12 decisions and 11 specialist calls across five initial requests and one follow-up, with zero model tokens.

Latency measures the request from API submission to preview retrieval with inline worker execution. The local provider reused one inference worker across the five prompts. Its first measurement includes starting that worker and loading the model, with filesystem cache state uncontrolled. Rules ran after the model. All ten initial requests returned their intended provider mode.

These five fixed prompts measure scripted planning outcomes. They provide no estimate of human correction rates or real-world latency.

## Reproduce

Run from the repository root with the evaluated GGUF and local runtime available.

```sh
RELAY_RUN_LOCAL_SUPERVISOR=1 \
RELAY_TEST_SUPERVISOR_GGUF="$PWD/.local/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf" \
RELAY_TEST_SUPERVISOR_EVALUATED_SHA256=8cdb57cbb880d313736a9bc4e3d3d2485f145b5e19cf33783746e753e82641fc \
RELAY_TEST_SUPERVISOR_PYTHON="$PWD/.local/supervisor-runtime/bin/python" \
RELAY_TEST_SUPERVISOR_COMPARISON_OUTPUT="$PWD/.local/supervisor-comparison.json" \
.venv/bin/pytest -q --tb=short tests/test_supervisor_local_model.py
```

The paired comparison and the separate actual-model approval-to-Child-Today integration test both passed in 22.05 s. The optional JSON captures case-level outcomes, latency and usage.
