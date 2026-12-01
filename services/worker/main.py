import argparse

from curious_relay.config import Settings
from curious_relay.jobs import initialize_queue, make_queue


def main():
    parser = argparse.ArgumentParser(description="Curious Relay durable speech and catalog worker")
    parser.add_argument("--once", action="store_true", help="Drain currently ready work and exit")
    args = parser.parse_args()
    settings = Settings()
    if settings.worker_database_url:
        settings = settings.model_copy(update={"database_url": settings.worker_database_url})
    initialize_queue(settings)
    app = make_queue(settings)
    app.run_worker(
        queues=["speech", "catalog", "routines", "agents"],
        concurrency=1,
        wait=not args.once,
        update_heartbeat_interval=10,
        stalled_worker_timeout=90,
        shutdown_graceful_timeout=310,
    )


if __name__ == "__main__":
    main()
