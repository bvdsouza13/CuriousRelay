"""Bounded local instructional extraction subprocess. No URL acquisition or provider access."""

import argparse
import json
import resource
from pathlib import Path

from .ingestion import extract_local_text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
    memory_limited = False
    try:
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, resource.getrlimit(resource.RLIMIT_AS)[1]))
        memory_limited = True
    except (ValueError, OSError):
        # macOS may reject address-space limits; timeout/CPU/input/page/text bounds still apply.
        pass
    if arguments.input.suffix == ".json":
        if arguments.input.stat().st_size > 10_000_000:
            raise ValueError("Source is too large.")
        payload = json.loads(arguments.input.read_text())
        if not isinstance(payload, dict) or set(payload) != {"text"}:
            raise ValueError("Manifest text must be inline; no source locations are fetched.")
        text = payload["text"]
        if not isinstance(text, str) or not 0 < len(text) <= 500000:
            raise ValueError("Inline instructional text is invalid.")
    else:
        text = extract_local_text(arguments.input, arguments.input.parent)
    arguments.output.write_text(
        json.dumps(
            {"text": text, "extraction_limits": {"cpu_seconds": 90, "memory_limit_applied": memory_limited}},
            ensure_ascii=False,
        )
    )
    arguments.output.chmod(0o600)


if __name__ == "__main__":
    main()
