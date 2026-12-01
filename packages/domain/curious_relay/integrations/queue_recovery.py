"""Read delivery history without treating queue success as canonical completion."""

from sqlalchemy import text


def delivery_history(db, task_name: str, argument_name: str, identifier: str) -> list[str]:
    if not db.scalar(text("SELECT to_regclass('procrastinate_jobs')")):
        return []
    return list(
        db.scalars(
            text(
                "SELECT status::text FROM procrastinate_jobs "
                "WHERE task_name=:task_name AND args->>:argument_name=:identifier "
                "ORDER BY id DESC"
            ),
            {"task_name": task_name, "argument_name": argument_name, "identifier": identifier},
        )
    )


def delivery_is_terminal_failure(history: list[str], *, max_deliveries: int = 3) -> bool:
    """A terminal queue failure or repeated false success needs an explicit new attempt."""
    return bool(history) and (
        history[0] in {"failed", "aborted"}
        or sum(status in {"succeeded", "failed", "aborted"} for status in history) >= max_deliveries
    )
