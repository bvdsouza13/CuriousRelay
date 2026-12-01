# Offline supervisor reasoning

The worker runs on the same Mac as the Relay planning service. It reads a local GGUF file and exchanges JSON with Relay through anonymous pipes. It keeps one Metal model loaded between decisions. A file lock prevents a second worker from loading the same artifact. The worker receives a bounded parent goal, clarification turns, enabled specialist names, structured constraints and sanitized result counts and durations. Candidate references passed to inference are local to the decision. Source text, titles, family identifiers and caregiver notes stay outside the worker.

## Install on an Apple Silicon Mac

From the checkout, provision a dedicated Python 3.12 environment. This installs binaries from the binding project's Metal wheel index. Relay's ordinary application environment does not need the inference package.

```sh
uv venv --python 3.12 .local/supervisor-runtime
uv pip install --python .local/supervisor-runtime/bin/python \
  'llama-cpp-python==0.3.38' --only-binary llama-cpp-python \
  --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/metal
mkdir -p .local/models
curl --fail --location --output .local/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf \
  'https://huggingface.co/lmstudio-community/Qwen3-4B-Instruct-2507-GGUF/resolve/4edb920b6f14e3b9284d4502a6485103d72cde05/Qwen3-4B-Instruct-2507-Q4_K_M.gguf'
shasum -a 256 .local/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
```

The expected SHA-256 is `8cdb57cbb880d313736a9bc4e3d3d2485f145b5e19cf33783746e753e82641fc`. The model's upstream license is Apache-2.0. The Python bindings use the MIT license. [Qwen model card](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) · [Quantized artifact](https://huggingface.co/lmstudio-community/Qwen3-4B-Instruct-2507-GGUF/tree/4edb920b6f14e3b9284d4502a6485103d72cde05) · [Metal installation](https://github.com/abetlen/llama-cpp-python#installation)

## Evaluate and enable

Run the fixture suite from the checkout with the installed application and inference environments. The benchmark uses synthetic goals and observations. It measures the model and the guided rules baseline separately. A nonzero exit indicates an unmet local-model gate.

```sh
PYTHONPATH=packages/domain .venv/bin/python -m evals.supervisor_benchmark \
  .local/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf \
  8cdb57cbb880d313736a9bc4e3d3d2485f145b5e19cf33783746e753e82641fc \
  .local/supervisor-runtime/bin/python
```

Set `RELAY_SUPERVISOR_ENABLED=true` to expose planning. To choose evaluated local reasoning, set `RELAY_SUPERVISOR_GGUF` and `RELAY_SUPERVISOR_PYTHON` to absolute paths for the downloaded file and dedicated interpreter, and set `RELAY_SUPERVISOR_EVALUATED_SHA256` to the digest above. Restart the planning service to pick up configuration changes. An absent or unrecognized artifact selects guided rules. An unhealthy worker or rejected response lets the application switch explicitly to guided rules.

Each inference call has a maximum of 6,000 input tokens, 64 output tokens and 30 seconds, including worker startup and waiting for the provider lock. Timeout kills the worker. The graph owns aggregate revision budgets and the deadline across planning steps. The model can propose searches, request clarification, finish a search or select an observed reference. The graph and deterministic validators own source eligibility, constraint handling, plan construction and parent approval.
