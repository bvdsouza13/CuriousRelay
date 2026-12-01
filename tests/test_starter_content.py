"""Exercise the published starter manifest and its validation boundary."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "content" / "starter"
VALIDATOR = ROOT / "scripts" / "validate_starter_content.py"


def run_validator(starter_dir):
    return subprocess.run(
        [sys.executable, str(VALIDATOR), "--directory", str(starter_dir)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_phase_one_starter_content_validates():
    result = run_validator(STARTER)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "28 reading packs, 112 questions" in result.stdout


@pytest.mark.parametrize(
    ("corruption", "message"),
    [
        ("altered_provenance", "content hash"),
        ("mismatched_question", "passage version"),
        ("unsupported_kind", "unsupported kind"),
        ("unreviewed_drill_match", "unresolved media association"),
    ],
)
def test_validator_rejects_invalid_starter_content(tmp_path, corruption, message):
    import hashlib

    shutil.copytree(STARTER, tmp_path, dirs_exist_ok=True)
    path = tmp_path / "phase1.json"
    section = json.loads(path.read_text())
    resources = section["resources"]
    passage = next(resource for resource in resources if resource["kind"] == "passage")
    video = next(resource for resource in resources if resource["kind"] == "video")
    edited = passage
    if corruption == "altered_provenance":
        passage["source_url"] = "https://example.com/old-version"
    elif corruption == "mismatched_question":
        passage["payload"]["questions"][0]["passage_version_id"] = "unrelated-v1"
    elif corruption == "unsupported_kind":
        passage["kind"] = "unsupported"
    elif corruption == "unreviewed_drill_match":
        edited = video
        video["payload"]["segments"] = [{"activity_id": "unknown-drill"}]
    if corruption != "altered_provenance":
        record = {key: value for key, value in edited.items() if key != "content_hash"}
        edited["content_hash"] = hashlib.sha256(
            json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()
    path.write_text(json.dumps(section))
    result = run_validator(tmp_path)
    assert result.returncode != 0
    assert message in result.stderr


def test_phase_two_starter_content_validates():
    result = run_validator(STARTER)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "four social stories, six support cards, eight building projects" in result.stdout
