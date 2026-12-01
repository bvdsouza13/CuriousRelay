"""Download a pinned public model explicitly; never called by a child request."""

import json
from pathlib import Path

from huggingface_hub import snapshot_download

MODEL = "Systran/faster-whisper-base.en"
REVISION = "3d3d5dee26484f91867d81cb899cfcf72b96be6c"
if __name__ == "__main__":
    target = Path(".local/models/faster-whisper-base.en")
    snapshot_download(
        MODEL,
        revision=REVISION,
        local_dir=target,
        allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.json"],
    )
    Path(".local/model-provenance.json").write_text(
        json.dumps({"repository": MODEL, "revision": REVISION, "path": str(target)}, indent=2) + "\n"
    )
    print("Pinned English model installed. Enable it in server settings and per-child voice preferences.")
