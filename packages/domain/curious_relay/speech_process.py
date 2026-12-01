"""Bounded private speech subprocess. Never prints recordings, text, or provider errors."""

import argparse
import json
import os
import threading
import time
from dataclasses import asdict
from pathlib import Path

from .transcription import LocalWhisperProvider


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-seconds", type=int, choices=[180, 3600], required=True)
    args = parser.parse_args()
    parent = os.getppid()
    started = time.monotonic()

    def guard_lifetime():
        # A killed worker cannot leave model inference or its inherited mutex running indefinitely.
        while True:
            if os.getppid() != parent or time.monotonic() - started >= 300:
                os._exit(124)
            time.sleep(0.5)

    threading.Thread(target=guard_lifetime, daemon=True).start()
    try:
        if not args.input.is_file() or args.input.is_symlink() or args.input.stat().st_size > 100_000_000:
            return 2
        result = LocalWhisperProvider(str(args.model)).transcribe(args.input, max_seconds=args.max_seconds)
        payload = asdict(result)
        with args.output.open("x") as output:
            os.chmod(args.output, 0o600)
            json.dump(payload, output)
        return 0
    except Exception:
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
