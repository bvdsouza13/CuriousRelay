"""Measure real local inference on original synthetic narration; not child-speech validation."""

import json
import re
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from curious_relay.transcription import LocalWhisperProvider


def edit_distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        next_row = [i]
        for j, y in enumerate(b, 1):
            next_row.append(min(next_row[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = next_row
    return row[-1]


def main():
    manifest = json.loads(Path("content/demo/media/manifest.json").read_text())
    reference = " ".join(c["text"] for c in manifest["cues"])
    started = time.perf_counter()
    result = LocalWhisperProvider(".local/models/faster-whisper-base.en").transcribe(
        Path("content/demo/media/original-narration.wav")
    )

    def normalize(t):
        return re.findall(r"[a-z0-9]+", t.lower())

    report = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "mode": "actual_local_inference",
        "input_kind": "original synthetic computer narration, not child speech",
        "seconds": round(time.perf_counter() - started, 3),
        "reference_text": reference,
        "result": asdict(result),
        "word_edit_distance": edit_distance(normalize(reference), normalize(result.text)),
        "reference_words": len(normalize(reference)),
        "physical_ipad_capture": "not_verified",
        "child_speech_accuracy": "not_evaluated",
        "model": json.loads(Path(".local/model-provenance.json").read_text()),
    }
    report["model"].pop("path", None)
    Path("docs/verification").mkdir(exist_ok=True)
    Path("docs/verification/local-speech.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                "mode": report["mode"],
                "seconds": report["seconds"],
                "word_edit_distance": report["word_edit_distance"],
                "reference_words": report["reference_words"],
            }
        )
    )


if __name__ == "__main__":
    main()
