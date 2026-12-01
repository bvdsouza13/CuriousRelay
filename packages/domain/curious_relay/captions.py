"""Authorized caption parsing. Times are media-relative integer milliseconds."""

import html
import io
import re
from uuid import uuid4

import srt
import webvtt
from pydantic import BaseModel, Field, model_validator


class Cue(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def positive_span(self):
        if self.end_ms <= self.start_ms:
            raise ValueError("Cue end must follow its start.")
        return self


def validate_cues(cues: list[Cue], duration_ms: int, allow_overlap: bool = False) -> list[Cue]:
    previous_start = previous_end = -1
    seen = set()
    for cue in cues:
        if cue.id in seen or cue.end_ms > duration_ms or cue.start_ms < previous_start:
            raise ValueError("Cue IDs, order or media bounds are invalid.")
        if not allow_overlap and cue.start_ms < previous_end:
            raise ValueError("Overlapping cues require explicit review.")
        seen.add(cue.id)
        previous_start, previous_end = cue.start_ms, cue.end_ms
    return cues


def parse_captions(data: bytes, format: str, duration_ms: int) -> list[Cue]:
    if len(data) > 2_000_000 or duration_ms <= 0:
        raise ValueError("Caption file or media duration is outside the allowed limits.")
    text = data.decode("utf-8-sig", errors="strict")
    if format == "txt":
        if not text.strip():
            raise ValueError("Transcript is empty.")
        return []
    cues = []
    if format == "srt":
        try:
            parsed = list(srt.parse(text, ignore_errors=False))
        except srt.SRTParseError as exc:
            raise ValueError("Malformed SRT captions.") from exc
        for c in parsed:
            cues.append(
                Cue(
                    start_ms=round(c.start.total_seconds() * 1000),
                    end_ms=round(c.end.total_seconds() * 1000),
                    text=_plain(c.content),
                )
            )
    elif format == "vtt":
        for c in webvtt.from_buffer(io.StringIO(text)):
            cues.append(
                Cue(
                    start_ms=round(c.start_in_seconds * 1000),
                    end_ms=round(c.end_in_seconds * 1000),
                    text=_plain(c.text),
                )
            )
    else:
        raise ValueError("Use SRT, WebVTT or plain text.")
    if not cues:
        raise ValueError("No valid caption cues were found.")
    return validate_cues(cues, duration_ms)


def _plain(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]*>", "", text)).strip()
