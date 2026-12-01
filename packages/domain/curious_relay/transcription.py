"""Concrete local recorded-speech backend. There is no fixture fallback."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class TranscriptionCapabilities:
    formats: tuple[str, ...] = (
        "audio/wav",
        "audio/mp4",
        "audio/webm",
        "audio/mpeg",
        "video/mp4",
        "video/webm",
    )
    batch: bool = True
    timestamps: bool = True
    realtime: bool = False
    external: bool = False
    confidence: bool = False


@dataclass
class TranscriptionResult:
    text: str
    cues: list[dict] = field(default_factory=list)
    provider: str = "faster-whisper"
    model: str = ""
    language: str | None = None
    duration_ms: int = 0


class TranscriptionProvider(Protocol):
    capabilities: TranscriptionCapabilities

    def transcribe(self, path: Path, max_seconds: int = 180) -> TranscriptionResult: ...


class LocalWhisperProvider:
    capabilities = TranscriptionCapabilities()

    def __init__(self, model_path: str | None):
        self.model_path = Path(model_path) if model_path else None

    @property
    def available(self) -> bool:
        return bool(self.model_path and (self.model_path / "model.bin").is_file())

    def transcribe(self, path: Path, max_seconds: int = 180) -> TranscriptionResult:
        if not self.available:
            raise RuntimeError("Local speech model is not installed. Typing remains available.")
        import av
        import numpy as np
        from faster_whisper import WhisperModel

        with path.open('rb') as input_file:
            header = input_file.read(32)
        if header.startswith(b"RIFF") and header[8:12] == b"WAVE":
            format_name = "wav"
        elif header[4:8] == b"ftyp":
            format_name = "mov"
        elif header.startswith(b"\x1aE\xdf\xa3"):
            format_name = "matroska"
        elif header.startswith(b"ID3") or (len(header) >= 2 and header[0] == 255 and header[1] & 224 == 224):
            format_name = "mp3"
        else:
            raise ValueError("The actual recording container is unsupported.")
        samples, total = [], 0
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        with av.open(
            str(path), format=format_name, options={"protocol_whitelist": "file,pipe", "enable_drefs": "0"}
        ) as container:
            if not container.streams.audio:
                raise ValueError("The recording has no audio stream.")
            # Browser WebM can omit container duration. Bound the actual decoded sample count.
            for frame in container.decode(audio=0):
                for normalized in resampler.resample(frame):
                    values = normalized.to_ndarray().flatten()
                    total += values.size
                    if total > max_seconds * 16000:
                        raise ValueError("Recording exceeds the duration limit.")
                    samples.append(values)
            for normalized in resampler.resample(None):
                values = normalized.to_ndarray().flatten()
                total += values.size
                if total > max_seconds * 16000:
                    raise ValueError("Recording exceeds the duration limit.")
                samples.append(values)
        if not total:
            return TranscriptionResult(text="", model=self.model_path.name)
        audio = np.concatenate(samples).astype(np.float32) / 32768.0
        model = WhisperModel(
            str(self.model_path),
            device="cpu",
            compute_type="int8",
            local_files_only=True,
            cpu_threads=4,
            num_workers=1,
        )
        segments, info = model.transcribe(
            audio, beam_size=3, vad_filter=True, condition_on_previous_text=False, word_timestamps=True
        )
        from .models.application import uid

        cues = []
        for segment in segments:
            # Silence filtering is not a probability that a recognized sentence is correct.
            if segment.no_speech_prob > 0.8 or not segment.text.strip():
                continue
            cues.append(
                {
                    "id": uid(),
                    "start_ms": round(segment.start * 1000),
                    "end_ms": round(segment.end * 1000),
                    "text": segment.text.strip(),
                }
            )
        return TranscriptionResult(
            text=" ".join(c["text"] for c in cues),
            cues=cues,
            model=self.model_path.name,
            language=info.language,
            duration_ms=round(total / 16),
        )
