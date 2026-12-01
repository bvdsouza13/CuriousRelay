import argparse
import logging
from threading import Event

from curious_relay.config import Settings
from curious_relay.jobs import scheduler_tick


def main():
    parser = argparse.ArgumentParser(description="Curious Relay independent durable scheduler")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    if settings.worker_database_url:
        settings = settings.model_copy(update={"database_url": settings.worker_database_url})
    stopped = Event()
    try:
        while not stopped.is_set():
            try:
                scheduler_tick(settings)
            except Exception:
                # Deliberately omit database URLs, job payloads and media content.
                logging.error("Scheduler tick failed; pending database work will be retried")
                if args.once:
                    raise SystemExit(1) from None
            if args.once:
                return
            stopped.wait(10)
    except KeyboardInterrupt:
        stopped.set()


if __name__ == "__main__":
    main()
