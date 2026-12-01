"""Actual local inference on reproducible synthetic variations; no child recordings."""

import json
import re
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from curious_relay.transcription import LocalWhisperProvider

from scripts.check_local_speech import edit_distance


def main():
    source = Path("content/demo/media/original-narration.wav")
    with wave.open(str(source)) as wav:
        rate = wav.getframerate()
        assert wav.getnchannels() == 1 and wav.getsampwidth() == 2
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
    manifest = json.loads(Path("content/demo/media/manifest.json").read_text())
    reference = " ".join(c["text"] for c in manifest["cues"])
    rng = np.random.default_rng(29611)
    rms = float(np.sqrt(np.mean(samples**2)))
    noise = rng.normal(0, rms / (10 ** (12 / 20)), len(samples))
    variants = {
        "noise_12db_snr": (samples + noise, reference),
        "pace_1_25x_pitch_changed": (
            np.interp(np.arange(0, len(samples), 1.25), np.arange(len(samples)), samples),
            reference,
        ),
        "pace_0_8x_pitch_changed": (
            np.interp(np.arange(0, len(samples), 0.8), np.arange(len(samples)), samples),
            reference,
        ),
        "silence_5_seconds": (np.zeros(rate * 5), ""),
        "noise_only_5_seconds": (rng.normal(0, 0.015, rate * 5), ""),
    }
    directory = Path(".local/speech-variations")
    directory.mkdir(exist_ok=True)
    provider = LocalWhisperProvider(".local/models/faster-whisper-base.en")
    rows = []

    def words(t):
        return re.findall(r"[a-z0-9]+", t.lower())

    for label, (audio, expected) in variants.items():
        path = directory / (label + ".wav")
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        started = time.perf_counter()
        result = provider.transcribe(path)
        row = {
            "case": label,
            "reference": expected,
            "recognized": result.text,
            "reference_words": len(words(expected)),
            "word_edits": edit_distance(words(expected), words(result.text)),
            "seconds": round(time.perf_counter() - started, 3),
            "duration_ms": result.duration_ms,
        }
        rows.append(row)
        print(json.dumps(row))
    report = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "mode": "actual_local_inference",
        "input_kind": "original computer narration with artificial noise and resampled pace; "
        "not child speech",
        "model": "Systran/faster-whisper-base.en@3d3d5dee26484f91867d81cb899cfcf72b96be6c",
        "limitations": "Resampling changes pitch; noise is synthetic. No physical iPad capture, "
        "accents, multiple speakers or soccer background music evaluation.",
        "cases": rows,
    }
    Path("docs/verification/speech-variations.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
