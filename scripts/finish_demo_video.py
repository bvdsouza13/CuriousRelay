"""Turn the newest recorded walkthrough into a shareable, narrated H.264 MP4.

Run after `playwright test --config playwright.demo.config.ts` (`npm run demo:record`
does both). Uses the ffmpeg binary bundled with imageio-ffmpeg (installed by
`uv sync --extra speech`), or `ffmpeg` on PATH.

Inputs (all under the ignored .local/demo-results folder):
  */video.webm                 Playwright's screen recording
  narration/timeline.json      spoken lines with start offsets, written by demo/stage.ts
  narration/NN.aiff            audio for each line, rendered locally by macOS `say`

Outputs:
  docs/demo/curious-relay-walkthrough.mp4   video + narration + soft English subtitles
  docs/demo/curious-relay-walkthrough.srt   the same captions as a standalone file
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / ".local" / "demo-results"
OUTPUT = ROOT / "docs" / "demo"
NAME = "curious-relay-walkthrough"
# Playwright starts recording slightly before the test body starts the narration clock.
OFFSET_MS = int(os.environ.get("DEMO_AUDIO_OFFSET_MS", "200"))


def ffmpeg_path():
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg")


def timestamp(ms):
    hours, rest = divmod(max(ms, 0), 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, millis = divmod(rest, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def write_srt(lines, path):
    blocks = []
    for number, line in enumerate(lines, start=1):
        start = line["start_ms"] + OFFSET_MS
        end = start + line["duration_ms"] + 300
        blocks.append(f"{number}\n{timestamp(start)} --> {timestamp(end)}\n{line['text']}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")


def make_webm(ffmpeg, mp4, *, with_audio):
    """VP9 + Opus copy. VS Code's built-in preview (and other players without
    licensed codecs) shows the MP4's H.264 picture but cannot decode its AAC sound."""
    webm = mp4.with_suffix(".webm")
    command = [ffmpeg, "-y", "-loglevel", "error", "-i", str(mp4), "-map", "0:v"]
    command += ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "36"]
    command += ["-deadline", "good", "-cpu-used", "4", "-row-mt", "1"]
    if with_audio:
        command += ["-map", "0:a", "-c:a", "libopus", "-b:a", "96k", "-map", "0:s", "-c:s", "webvtt"]
    subprocess.run([*command, str(webm)], check=True)
    return webm


def main() -> int:
    videos = sorted(RESULTS.rglob("*.webm"), key=lambda path: path.stat().st_mtime)
    if not videos:
        print(f"No recorded walkthrough found under {RESULTS}", file=sys.stderr)
        return 1
    ffmpeg = ffmpeg_path()
    if not ffmpeg:
        print("ffmpeg is unavailable; install imageio-ffmpeg (uv sync --extra speech).", file=sys.stderr)
        return 1

    source = videos[-1]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    mp4 = OUTPUT / f"{NAME}.mp4"
    srt = OUTPUT / f"{NAME}.srt"

    timeline_path = RESULTS / "narration" / "timeline.json"
    lines = json.loads(timeline_path.read_text())["lines"] if timeline_path.exists() else []
    lines = [line for line in lines if Path(line["file"]).exists()]

    command = [ffmpeg, "-y", "-loglevel", "error", "-i", str(source)]
    for line in lines:
        command += ["-i", line["file"]]
    video_codec = ["-c:v", "libx264", "-preset", "slow", "-crf", "22", "-pix_fmt", "yuv420p"]

    if lines:
        write_srt(lines, srt)
        command += ["-i", str(srt)]
        delays = [
            f"[{index}:a]aresample=48000,adelay={line['start_ms'] + OFFSET_MS}:all=1[n{index}]"
            for index, line in enumerate(lines, start=1)
        ]
        mix = "".join(f"[n{index}]" for index in range(1, len(lines) + 1))
        graph = ";".join(delays) + f";{mix}amix=inputs={len(lines)}:normalize=0:dropout_transition=0[voice]"
        command += [
            "-filter_complex", graph,
            "-map", "0:v", "-map", "[voice]", "-map", f"{len(lines) + 1}:s",
            *video_codec,
            "-c:a", "aac", "-b:a", "128k",
            "-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
            "-movflags", "+faststart", str(mp4),
        ]
    else:
        command += [*video_codec, "-an", "-movflags", "+faststart", str(mp4)]

    subprocess.run(command, check=True)
    webm = make_webm(ffmpeg, mp4, with_audio=bool(lines))
    narrated = f"with {len(lines)} narrated lines" if lines else "without narration (captions are burned in)"
    print(f"Walkthrough video {narrated}: {mp4}")
    print(f"Open-codec copy for VS Code and browsers: {webm}")
    if lines:
        print(f"Captions: {srt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
