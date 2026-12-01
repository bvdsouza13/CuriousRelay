"""Optional in-process-machine GGUF inference isolated in a deadline-bound subprocess."""

import json
import os
import subprocess
import sys
from pathlib import Path


class LocalGGUFProvider:
    locality = "local"
    eligible_data_classes = {"family"}
    evaluated = True

    def __init__(self, path, digest):
        self.path = path
        self.digest = digest

    def choose(self, goal, rows, *, timeout):
        request = {"goal": goal, "titles": [r.title for r in rows]}
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).with_name("gguf_worker.py")),
                    self.path,
                    self.digest,
                ],
                input=json.dumps(request),
                capture_output=True,
                text=True,
                timeout=timeout,
                check=True,
            )
            index = int(result.stdout.strip())
            if not 0 <= index < len(rows):
                raise ValueError
        except (OSError, ValueError, subprocess.SubprocessError):
            raise ValueError("Local selection unavailable") from None
        return rows[index].ref


def configured_provider():
    path = os.getenv("RELAY_AGENT_GGUF")
    digest = os.getenv("RELAY_AGENT_EVALUATED_SHA256")
    if not path and not digest:
        return None
    if not path or not digest or len(digest) != 64:
        raise ValueError("Incomplete local provider configuration")
    return LocalGGUFProvider(path, digest)
