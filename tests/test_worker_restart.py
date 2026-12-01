"""Opt-in actual worker process death/restart with only original synthetic local speech.

SIGKILL terminates the worker process group (worker plus inference child). The lease and
heartbeat timestamps are then advanced explicitly to exercise recovery without waiting
330 real seconds. This checks local process loss, not a host crash or production deployment.
"""

import io
import json
import os
import signal
import subprocess
import sys
import time
import wave
from datetime import timedelta
from pathlib import Path

import pytest
from curious_relay.jobs import dispatch_outbox, initialize_queue, scheduler_tick
from curious_relay.models.application import Draft, Job, JournalEntry, now
from sqlalchemy import func, select, text

pytestmark = pytest.mark.skipif(
    os.getenv("RELAY_RUN_LOCAL_SPEECH") != "1" or os.name != "posix",
    reason="Explicit opt-in real local worker process-loss check on a POSIX system.",
)


def test_sigkill_then_real_worker_restart_produces_only_review_result(authenticated, settings, db):
    settings.transcription_enabled = True
    settings.whisper_model_path = str(Path(".local/models/faster-whisper-base.en").resolve())
    assert (Path(settings.whisper_model_path) / "model.bin").is_file()
    client, headers = authenticated
    profile = client.post(
        "/api/children",
        json={"display_name": "Synthetic restart learner", "preferences": {"voice_enabled": True}},
        headers=headers,
    ).json()
    assert (
        client.post("/api/auth/child", json={"child_id": profile["id"]}, headers=headers).status_code == 200
    )
    draft = client.post(
        "/api/journal/drafts",
        json={"prompt_id": "best", "text": "My unchanged typed answer."},
        headers=headers,
    ).json()
    audio = io.BytesIO()
    with wave.open("content/demo/media/original-narration.wav", "rb") as source:
        with wave.open(audio, "wb") as repeated:
            repeated.setparams(source.getparams())
            repeated.writeframes(source.readframes(source.getnframes()) * 4)
    upload = client.post(
        f"/api/journal/drafts/{draft['id']}/recordings",
        data={"revision": 1},
        files={"file": ("synthetic-repeat.wav", audio.getvalue(), "audio/wav")},
        headers=headers,
    )
    assert upload.status_code == 200, upload.text
    identifier = upload.json()["job_id"]
    initialize_queue(settings)
    # Profile projection has its own outbox event; the real speech delivery remains unique.
    assert dispatch_outbox(settings) >= 1
    environment = {key: value for key, value in os.environ.items() if not key.startswith("RELAY_")}
    for key, value in settings.model_dump(mode="json").items():
        if value is not None:
            environment["RELAY_" + key.upper()] = (
                json.dumps(value) if isinstance(value, (bool, list, dict)) else str(value)
            )

    def launch():
        return subprocess.Popen(
            [sys.executable, "-m", "services.worker.main", "--once"],
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    worker = launch()
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            db.expire_all()
            operation = db.get(Job, identifier)
            child_process = (
                subprocess.run(["pgrep", "-P", str(worker.pid)], capture_output=True, check=False).returncode
                == 0
            )
            if operation.status == "processing" and child_process:
                break
            assert worker.poll() is None, "Worker exited before the synthetic inference child was observed."
            time.sleep(0.05)
        else:
            pytest.fail("The real worker did not start its synthetic local inference child.")
        old_generation = operation.generation
        os.killpg(worker.pid, signal.SIGKILL)
        worker.wait(timeout=10)
        assert worker.returncode == -signal.SIGKILL
        db.expire_all()
        operation = db.get(Job, identifier)
        assert operation.status == "processing" and operation.attempts == 1
        operation.lease_until = now() - timedelta(seconds=1)
        db.execute(text("UPDATE procrastinate_workers SET last_heartbeat=NOW()-INTERVAL '120 seconds'"))
        db.commit()
        outcome = scheduler_tick(settings)
        assert outcome["recovered"] == 1
        db.expire_all()
        operation = db.get(Job, identifier)
        assert operation.status == "queued" and operation.generation != old_generation
        db.commit()
        worker = launch()
        deadline = time.monotonic() + 120
        while worker.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        assert worker.poll() == 0, "The restarted real local worker did not complete successfully."
        db.expire_all()
        operation = db.get(Job, identifier)
        assert operation.status == "review_ready" and operation.attempts == 2
        assert operation.result["provider"] == "faster-whisper"
        assert "two cones" in operation.result["text"].lower()
        assert db.get(Draft, draft["id"]).text == "My unchanged typed answer."
        assert db.scalar(select(func.count()).select_from(JournalEntry)) == 0
    finally:
        if worker.poll() is None:
            os.killpg(worker.pid, signal.SIGKILL)
            worker.wait(timeout=10)
