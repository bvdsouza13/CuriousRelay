"""Private, bounded image/video sanitation. Nothing is sent to external providers."""

import io
import shutil
import subprocess
import tempfile
import warnings
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_PRACTICE_BYTES = 30 * 1024 * 1024
MAX_PIXELS = 20_000_000


def sanitize_photo(data: bytes) -> tuple[bytes, str, str]:
    if not data or len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Choose a photo smaller than 8 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as source:
                if source.format not in {"PNG", "JPEG", "WEBP"} or source.width * source.height > MAX_PIXELS:
                    raise ValueError()
                source.verify()
            with Image.open(io.BytesIO(data)) as source:
                source.load()
                oriented = ImageOps.exif_transpose(source)
                oriented.thumbnail((2048, 2048))
                # Recreate pixel content: EXIF, GPS, comments and arbitrary PNG fields do not survive.
                mode = "RGBA" if "A" in oriented.getbands() else "RGB"
                pixels = oriented.convert(mode)
                clean = Image.frombytes(mode, pixels.size, pixels.tobytes())
                output = io.BytesIO()
                clean.save(output, format="PNG", optimize=True)
                return output.getvalue(), "image/png", ".png"
    except (
        UnidentifiedImageError,
        SyntaxError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise HTTPException(
            422, "Choose a readable JPEG, PNG or WebP photo, up to 20 million pixels."
        ) from None


def sanitize_practice(data: bytes, mime: str, work_root: Path | None = None) -> tuple[bytes, str, str]:
    if mime.startswith("image/"):
        return sanitize_photo(data)
    if not data or len(data) > MAX_PRACTICE_BYTES:
        raise HTTPException(413, "Choose a recording smaller than 30 MB.")
    if mime not in {"video/mp4", "video/webm"} or not (
        data[4:8] == b"ftyp" or data.startswith(b"\x1aE\xdf\xa3")
    ):
        raise HTTPException(422, "Choose a photo, MP4 or WebM video.")
    executable = shutil.which("ffmpeg")
    if not executable:
        try:
            import imageio_ffmpeg

            executable = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            raise HTTPException(503, "Video decoding is not installed. A photo remains available.") from None
    if work_root is not None:
        work_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    # The production caller uses the worker-cleaned private materialization directory.
    with tempfile.TemporaryDirectory(prefix="relay-private-media-", dir=work_root) as directory:
        source, target = Path(directory) / "input.bin", Path(directory) / "output.mp4"
        source.write_bytes(data)
        source.chmod(0o600)
        try:
            result = subprocess.run(
                [
                    executable,
                    "-nostdin",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-f",
                    "mov" if data[4:8] == b"ftyp" else "matroska",
                    "-i",
                    str(source),
                    "-t",
                    "61",
                    "-map",
                    "0:v:0",
                    "-an",
                    "-sn",
                    "-dn",
                    "-map_metadata",
                    "-1",
                    "-vf",
                    "scale=640:640:force_original_aspect_ratio=decrease:force_divisible_by=2",
                    "-r",
                    "24",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-crf",
                    "28",
                    "-threads",
                    "2",
                    "-movflags",
                    "+faststart",
                    "-progress",
                    "pipe:1",
                    str(target),
                ],
                capture_output=True,
                timeout=90,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise HTTPException(
                422, "This recording could not be safely decoded. Try a shorter video or photo."
            ) from None
        times = [
            int(line.split(b"=")[1])
            for line in result.stdout.splitlines()
            if line.startswith(b"out_time_us=") and line.split(b"=")[1].isdigit()
        ]
        if (
            result.returncode
            or not times
            or max(times) > 60_000_000
            or not target.exists()
            or target.stat().st_size > MAX_PRACTICE_BYTES
        ):
            raise HTTPException(422, "Choose a readable video no longer than one minute.")
        return target.read_bytes(), "video/mp4", ".mp4"


CONFIGURABLE_MODULES = {
    "today",
    "coaches",
    "explore",
    "space",
    "goals",
    "reading",
    "soccer",
    "journal",
    "routines",
    "projects",
    "discoveries",
    "games",
    "help",
    "rewards",
    "money",
}
AVATARS = {"initial", "leaf", "star", "rocket", "fox", "ball", "book", "art"}


def validate_personalization(preferences: dict) -> dict:
    """Validate explicit upload controls and presentation keys, preserving other profile preferences."""
    if "avatar" in preferences and (
        not isinstance(preferences["avatar"], str) or preferences["avatar"] not in AVATARS
    ):
        raise ValueError("Choose one of the available profile avatars.")
    for key in ["journal_photos_enabled", "practice_uploads_enabled"]:
        if key in preferences and type(preferences[key]) is not bool:
            raise ValueError("Optional media settings must be true or false.")
    for key, maximum in [("journal_photo_retention_days", 365), ("practice_media_retention_days", 30)]:
        if key in preferences and (type(preferences[key]) is not int or not 1 <= preferences[key] <= maximum):
            raise ValueError(f"{key} must be between 1 and {maximum} whole days.")
    if "module_labels" in preferences:
        labels = preferences["module_labels"]
        if not isinstance(labels, dict) or any(
            key not in CONFIGURABLE_MODULES or not isinstance(value, str) or not 1 <= len(value.strip()) <= 50
            for key, value in labels.items()
        ):
            raise ValueError("Module names must use recognized modules and 1 to 50 characters.")
    if "module_order" in preferences:
        order = preferences["module_order"]
        if (
            not isinstance(order, list)
            or any(not isinstance(value, str) or value not in CONFIGURABLE_MODULES for value in order)
            or len(set(order)) != len(order)
        ):
            raise ValueError("Module order must contain each recognized module at most once.")
    return preferences
