"""Isolated browser-test server: real PostgreSQL, real password auth, no bypass."""

import asyncio
import hashlib
import io
import math
import os
import secrets
import struct
import tempfile
import wave
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import psycopg
import uvicorn
from curious_relay.cli import bootstrap_caregiver
from curious_relay.config import Settings
from curious_relay.models import application, identity  # noqa: F401
from curious_relay.models.application import Lesson, Media
from curious_relay.models.base import Base
from curious_relay.models.identity import Caregiver, ChildProfile, Household
from curious_relay.onboarding import FamilyInput, atomic_identity, provision_family
from curious_relay.seed import seed_household
from curious_relay.storage import LocalMediaStore
from embedded_postgres import PostgresServer
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import Session

from services.api.main import create_app


async def planning_family(settings, email, password):
    engine = create_async_engine(settings.database_url)
    try:
        async with atomic_identity(engine) as session:
            _, household = await provision_family(
                session,
                settings,
                FamilyInput(
                    email="supervisor-" + email,
                    password=password,
                    household_name="Relay planning fixtures",
                ),
            )
            return household.id
    finally:
        await engine.dispose()


def main():
    password = os.environ["RELAY_BROWSER_PASSWORD"]
    email = os.environ["RELAY_BROWSER_EMAIL"]
    with tempfile.TemporaryDirectory(prefix="relay-browser-") as folder:
        root = Path(folder)
        with PostgresServer(root / "postgres") as postgres:
            url = make_url(postgres.get_uri())
            database = "relay_test_browser_" + secrets.token_hex(6)
            with psycopg.connect(
                url.set(drivername="postgresql").render_as_string(hide_password=False), autocommit=True
            ) as conn:
                conn.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(database)))
            settings = Settings(
                database_url=url.set(database=database, drivername="postgresql+psycopg").render_as_string(
                    hide_password=False
                ),
                secret_key=secrets.token_urlsafe(48),
                media_root=root / "media-demo",
                demo=True,
                allowed_origins=["http://127.0.0.1:3100"],
                secure_cookies=False,
                supervisor_enabled=True,
            )
            engine = create_engine(settings.database_url)
            Base.metadata.create_all(engine)
            owner = asyncio.run(
                bootstrap_caregiver(settings, email=email, password=password, household_name="Curious Relay")
            )
            # Supervisor tests publish original sources. Keep their family separate
            # so those sources cannot change the existing coach journeys' choices.
            supervisor_household = asyncio.run(planning_family(settings, email, password))
            with Session(engine) as session:
                seed_household(session, session.get(Household, supervisor_household))
                session.get(Caregiver, owner["caregiver_id"]).is_superuser = True
                household = session.get(Household, owner["household_id"])
                seed_household(session, household)
                for name in ["River", "Sky"]:
                    session.add(
                        ChildProfile(
                            household_id=household.id,
                            display_name=name,
                            age_range="8–10",
                            reading_level="short paragraphs",
                            interests=["space", "soccer"],
                            preferences={"theme": "illustrated", "voice_enabled": False},
                        )
                    )
                # Original nonprivate acoustic timing fixture, not instructional speech.
                # Captions in the browser test describe these two actual tones.
                audio = io.BytesIO()
                with wave.open(audio, "wb") as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(16000)
                    wav.writeframes(
                        b"".join(
                            struct.pack(
                                "<h",
                                int(6000 * math.sin(2 * math.pi * 440 * sample / 16000))
                                if 16000 <= sample < 32000 or 48000 <= sample < 64000
                                else 0,
                            )
                            for sample in range(80000)
                        )
                    )
                movie = io.BytesIO()
                with av.open(movie, "w", format="mp4") as output:
                    video = output.add_stream("libx264", rate=10)
                    video.width, video.height, video.pix_fmt = 640, 360, "yuv420p"
                    soundtrack = output.add_stream("aac", rate=16000)
                    soundtrack.layout = "mono"
                    for number in range(50):
                        pixels = np.full((360, 640, 3), [24, 77, 73], dtype=np.uint8)
                        pixels[160:200, 30 : 30 + number * 11] = [218, 149, 99]
                        frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
                        frame.pts, frame.time_base = number, Fraction(1, 10)
                        for packet in video.encode(frame):
                            output.mux(packet)
                    for packet in video.encode():
                        output.mux(packet)
                    with av.open(io.BytesIO(audio.getvalue()), "r") as source:
                        for frame in source.decode(audio=0):
                            for packet in soundtrack.encode(frame):
                                output.mux(packet)
                    for packet in soundtrack.encode():
                        output.mux(packet)
                data = movie.getvalue()
                key = LocalMediaStore(settings.media_root).put(data, ".mp4")
                media = Media(
                    household_id=household.id,
                    key=key,
                    content_type="video/mp4",
                    purpose="lesson",
                    size=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                )
                session.add(media)
                session.flush()
                session.add(
                    Lesson(
                        household_id=household.id,
                        title="Synthetic timing fixture (not instructional)",
                        rights_basis="Original generated test tones, owned by this test suite",
                        duration_ms=5000,
                        media_id=media.id,
                        provider="local",
                        permissions={"processing": True, "display": True, "indexing": False},
                        instructions=[
                            "This original synthetic audio contains two tones for player timing checks. "
                            "It is not a soccer lesson."
                        ],
                    )
                )
                session.commit()
            from supervisor_fixture import supervisor_worker

            with supervisor_worker(settings, engine):
                uvicorn.run(create_app(settings), host="127.0.0.1", port=8100, log_level="warning")
            engine.dispose()


if __name__ == "__main__":
    main()
