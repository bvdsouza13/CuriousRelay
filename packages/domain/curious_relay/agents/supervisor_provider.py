"""Bounded local reasoning and explicitly identified guided planning."""

import atexit
import json
import os
import re
import select
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .supervisor_schemas import (
    ClarifyDecision,
    DelegateDecision,
    Delegation,
    FinishDecision,
    SupervisorDecision,
)

DOMAINS = ("reading", "soccer", "routines", "discoveries", "social")
QUESTION = "Which activity would you like to plan from the available areas?"
EMPTY_QUESTION = "No matching activity was available. Which other activity would you like to try?"
EVALUATED_DIGESTS = {"8cdb57cbb880d313736a9bc4e3d3d2485f145b5e19cf33783746e753e82641fc"}


class SupervisorProviderError(ValueError):
    """The worker could not produce a safe, timely decision."""


class SupervisorReasoningProvider(Protocol):
    mode: str

    def decide(self, context: dict, *, timeout: float) -> SupervisorDecision: ...


class WireDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tools: list[str] = Field(min_length=1, max_length=3)
    selections: list[str] | None = Field(default=None, min_length=1, max_length=6)


def _context(data):
    allowed = [d for d in DOMAINS if d in data["allowed_specialists"]]
    requested = [d for d in allowed if d in (data.get("requested_domains") or [])]
    observations = [
        {
            "specialist": row["specialist"],
            "status": row["status"],
            "candidate_count": min(16, len(row.get("candidate_ids") or [])),
            "options": [
                {
                    "ref": f"{row['specialist']}-{i}",
                    "minutes": item.get("estimated_minutes"),
                    "duration_kind": item.get("duration_kind"),
                }
                for i, item in enumerate((row.get("candidates") or [])[:16])
                if item.get("id") in (row.get("candidate_ids") or [])
                and item.get("duration_kind") in {"source", "unknown", "estimate"}
                and (item.get("estimated_minutes") is None or type(item["estimated_minutes"]) is int)
            ],
        }
        for row in data.get("observations", [])[:6]
        if row.get("specialist") in allowed and row.get("status") in {"ready", "empty", "failed"}
    ]
    constraints = {}
    if type(data.get("minutes")) is int and 1 <= data["minutes"] <= 180:
        constraints["minutes"] = data["minutes"]
    if isinstance(data.get("equipment"), list):
        constraints["equipment"] = [x[:40] for x in data["equipment"][:20] if isinstance(x, str)]
    space = data.get("space")
    if isinstance(space, dict):
        constraints["space"] = {
            k: v
            for k, v in space.items()
            if (k == "location" and v in ("indoor", "outdoor"))
            or (k == "space_m2" and type(v) in (float, int) and 0 < v <= 10000)
        }
    return {
        "constraints": constraints,
        "goal": str(data["goal"])[:1000],
        "turns": [t[:1000] for t in data.get("turns", [])[-6:] if isinstance(t, str)],
        "allowed_specialists": requested if data.get("requested_domains") else allowed,
        "requested_domains": requested,
        "observations": observations,
        "remaining_calls": max(0, min(6, data.get("remaining_calls", 6))),
    }


def _decision(choices, ctx):
    observations = ctx["observations"]
    if choices == ["clarify"]:
        all_empty = observations and not any(o["candidate_count"] for o in observations)
        return ClarifyDecision(question=EMPTY_QUESTION if all_empty else QUESTION)
    if choices == ["finish"] and observations:
        return FinishDecision()
    allowed = set(ctx["allowed_specialists"]) - {o["specialist"] for o in observations}
    if (
        not choices
        or len(choices) != len(set(choices))
        or len(choices) > ctx["remaining_calls"]
        or not set(choices) <= allowed
    ):
        raise SupervisorProviderError("Invalid local routing decision")
    return DelegateDecision(delegations=[Delegation(specialist=d) for d in choices])


class RulesSupervisorProvider:
    mode = "rules"
    last_usage = {"input_tokens": 0, "output_tokens": 0}

    def decide(self, context, *, timeout=30):
        if timeout <= 0:
            raise SupervisorProviderError("Planning deadline exceeded")
        ctx = _context(context)
        seen = {o["specialist"] for o in ctx["observations"]}
        hints = {
            "reading": r"read|passage|literacy|book",
            "soccer": r"soccer|football|dribbl|ball",
            "routines": r"routine|habit|chore",
            "discoveries": r"discover|curat",
            "social": r"social|friendship",
        }
        requested = ctx["requested_domains"]
        for turn in reversed([ctx["goal"], *ctx["turns"]]):
            if requested:
                break
            requested = [
                d for d in ctx["allowed_specialists"] if re.search(r"\b(?:" + hints[d] + ")", turn.lower())
            ]
        choices = [d for d in requested if d not in seen][: min(3, ctx["remaining_calls"])]
        if not choices:
            choices = ["finish" if any(o["candidate_count"] for o in ctx["observations"]) else "clarify"]
        return _decision(choices, ctx)


class LocalSupervisorProvider:
    mode = "local_model"

    def __init__(self, path, digest, python=sys.executable):
        self.path, self.digest, self.python = str(path), digest, str(python)
        self._lock = threading.Lock()
        self._worker = None
        self._retired = False
        self._usage = threading.local()
        atexit.register(self.close)

    @property
    def last_usage(self):
        return getattr(self._usage, "tokens", {"input_tokens": 0, "output_tokens": 0})

    def retire(self):
        with self._lock:
            self._retired = True
            self._stop_worker()
            atexit.unregister(self.close)

    def close(self):
        with self._lock:
            self._stop_worker()

    def _stop_worker(self):
        if self._worker is not None:
            self._worker.kill()
            self._worker.wait()
            self._worker.stdin.close()
            self._worker.stdout.close()
            self._worker = None

    def _exchange(self, payload, timeout):
        deadline = time.monotonic() + timeout
        if not self._lock.acquire(timeout=timeout):
            raise SupervisorProviderError("Local worker busy")
        try:
            if self._retired:
                raise SupervisorProviderError("Local provider retired")
            if self._worker is None:
                self._worker = subprocess.Popen(
                    [
                        self.python,
                        "-I",
                        str(Path(__file__).with_name("supervisor_model_worker.py")),
                        self.path,
                        self.digest,
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    bufsize=0,
                    env={"PATH": os.defpath},
                )
            line = (json.dumps(payload) + "\n").encode()
            pipe = self._worker.stdin.fileno()
            os.set_blocking(pipe, False)
            while line:
                if not select.select([], [pipe], [], max(0, deadline - time.monotonic()))[1]:
                    raise TimeoutError
                line = line[os.write(pipe, line) :]
            response = bytearray()
            pipe = self._worker.stdout.fileno()
            while len(response) < 4096:
                if not select.select([pipe], [], [], max(0, deadline - time.monotonic()))[0]:
                    raise TimeoutError
                chunk = os.read(pipe, 4096)
                if not chunk:
                    raise EOFError
                response.extend(chunk)
                if response.endswith(b"\n"):
                    return json.loads(response)
            raise ValueError
        except SupervisorProviderError:
            raise
        except (OSError, EOFError, ValueError):
            self._stop_worker()
            raise SupervisorProviderError("Local inference unavailable or deadline exceeded") from None
        finally:
            self._lock.release()

    def decide(self, context, *, timeout=30):
        self._usage.tokens = {"input_tokens": 0, "output_tokens": 0}
        if timeout <= 0:
            raise SupervisorProviderError("Planning deadline exceeded")
        ctx = _context(context)
        result = self._exchange(ctx, min(timeout, 30))
        try:
            usage = {k: result[k] for k in ("input_tokens", "output_tokens")}
            if any(type(v) is not int for v in usage.values()) or not (
                0 < usage["input_tokens"] <= 6000 and 0 < usage["output_tokens"] <= 64
            ):
                raise ValueError
            self._usage.tokens = usage
            self._usage.peak_rss = result.get("peak_rss")
            wire = WireDecision.model_validate_json(result["output"])
            decision = _decision(wire.tools, ctx)
            if wire.selections:
                if decision.kind != "finish" or len(wire.selections) != len(set(wire.selections)):
                    raise ValueError
                ids = {}
                for row in context.get("observations", []):
                    if row["specialist"] in ctx["allowed_specialists"] and row["status"] == "ready":
                        for i, item in enumerate((row.get("candidates") or [])[:16]):
                            if item["id"] in row.get("candidate_ids", []):
                                ids[f"{row['specialist']}-{i}"] = item["id"]
                observed_refs = {o["ref"] for row in ctx["observations"] for o in row["options"]}
                if not set(wire.selections) <= observed_refs:
                    raise ValueError
                return FinishDecision(candidate_ids=[ids[ref] for ref in wire.selections])
            return decision
        except (KeyError, ValueError, ValidationError):
            raise SupervisorProviderError("Invalid local model result") from None


_configuration_lock = threading.Lock()
_configuration_key = None
_configuration_provider = None


def _configured(path, digest, python):
    global _configuration_key, _configuration_provider
    key = (path, digest, python)
    with _configuration_lock:
        if _configuration_key != key:
            if isinstance(_configuration_provider, LocalSupervisorProvider):
                _configuration_provider.retire()
            if path and digest in EVALUATED_DIGESTS and Path(path).is_file():
                _configuration_provider = LocalSupervisorProvider(path, digest, python)
            else:
                _configuration_provider = RulesSupervisorProvider()
            _configuration_key = key
        return _configuration_provider


def get_supervisor_provider(settings=None):
    path = getattr(settings, "supervisor_gguf", None) or os.getenv("RELAY_SUPERVISOR_GGUF")
    digest = getattr(settings, "supervisor_evaluated_sha256", None) or os.getenv(
        "RELAY_SUPERVISOR_EVALUATED_SHA256"
    )
    python = (
        getattr(settings, "supervisor_python", None) or os.getenv("RELAY_SUPERVISOR_PYTHON") or sys.executable
    )
    return _configured(path, digest, python)
