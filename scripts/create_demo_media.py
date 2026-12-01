"""Author a nonprivate synthetic narrated setup animation and truly aligned captions.

Requires macOS `say` for the original synthetic narration. No third-party media is downloaded.
The captions align to the measured durations of the authored speech segments, including silence.
"""

import hashlib
import json
import subprocess
import tempfile
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np

LINES = [
    "Place two cones three steps apart.",
    "Roll the ball gently between the cones.",
    "Stop the ball with your foot.",
    "Take a short break before trying again.",
]


def timestamp(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def main():
    output = Path("content/demo/media")
    output.mkdir(parents=True, exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cues, chunks, cursor = [], [], 0
    with tempfile.TemporaryDirectory(prefix="relay-authored-media-") as directory:
        temp = Path(directory)
        for i, line in enumerate(LINES):
            aiff, wav = temp / f"{i}.aiff", temp / f"{i}.wav"
            subprocess.run(["/usr/bin/say", "-r", "150", "-o", str(aiff), line], check=True)
            subprocess.run(
                [
                    ffmpeg,
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(aiff),
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    str(wav),
                ],
                check=True,
            )
            with wave.open(str(wav)) as audio:
                frames = audio.readframes(audio.getnframes())
                duration = audio.getnframes()
            cues.append(
                {
                    "id": f"demo-cue-{i + 1}",
                    "start_ms": round(cursor / 16),
                    "end_ms": round((cursor + duration) / 16),
                    "text": line,
                }
            )
            chunks.extend([frames, bytes(16000 * 2 // 2)])
            cursor += duration + 8000
        audio_path = output / "original-narration.wav"
        with wave.open(str(audio_path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b"".join(chunks))
        width, height, fps = 640, 360, 10
        command = [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{width}x{height}",
            "-r",
            str(fps),
            "-i",
            "pipe:0",
            "-i",
            str(audio_path),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output / "original-setup.mp4"),
        ]
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        yy, xx = np.mgrid[:height, :width]
        for frame in range(int(cursor / 16000 * fps) + 1):
            image = np.empty((height, width, 3), dtype=np.uint8)
            image[:] = [21, 77, 61]
            image[30:33, 30:610] = image[327:330, 30:610] = [213, 230, 203]
            image[30:330, 30:33] = image[30:330, 607:610] = [213, 230, 203]
            for x in [180, 460]:
                triangle = (yy > 150) & (yy < 200) & (abs(xx - x) < (yy - 150) * 0.5)
                image[triangle] = [244, 154, 55]
            ball_x = int(320 + 80 * np.sin(frame / fps * 0.8))
            image[(xx - ball_x) ** 2 + (yy - 250) ** 2 <= 11**2] = [250, 247, 235]
            process.stdin.write(image.tobytes())
        process.stdin.close()
        errors = process.stderr.read()
        if process.wait(timeout=30):
            raise RuntimeError(errors.decode()[:200])
    (output / "original-setup.srt").write_text(
        "\n\n".join(
            f"{i + 1}\n{timestamp(c['start_ms'])} --> {timestamp(c['end_ms'])}\n{c['text']}"
            for i, c in enumerate(cues)
        )
        + "\n"
    )
    manifest = {
        "id": "original-setup-demo-v1",
        "title": "A gentle ball practice setup",
        "origin": "original authored synthetic narration and programmatic diagram animation",
        "review_status": "pending_review",
        "synthetic": True,
        "duration_ms": round(cursor / 16),
        "cues": cues,
        "transcript_acquisition": "authored narration aligned to measured audio segment durations",
        "visual_evidence": "illustrative setup only; no reviewed technical body mechanics",
        "media_sha256": hashlib.sha256((output / "original-setup.mp4").read_bytes()).hexdigest(),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("Created original synthetic media, four measured caption cues and provenance manifest.")


if __name__ == "__main__":
    main()
