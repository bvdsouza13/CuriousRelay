"""Session erasure barrier spans external I/O without retaining a database snapshot."""

from functools import wraps

import psycopg


def processing_barrier(resource_kind):
    def decorate(function):
        @wraps(function)
        def wrapped(settings, identifier, *args, **kwargs):
            from curious_relay.jobs import postgres_dsn, transaction
            from curious_relay.lifecycle import household_barrier_key
            from curious_relay.models.application import ContentVersion, Job

            model = Job if resource_kind == "job" else ContentVersion
            with transaction(settings) as db:
                row = db.get(model, identifier)
                household_id = row.household_id if row else None
                child_id = (
                    row.child_id
                    if row and resource_kind == "job" and row.kind == "learner_projection"
                    else None
                )
            if household_id is None:
                return function(settings, identifier, *args, **kwargs)
            key = household_barrier_key(household_id)
            with psycopg.connect(postgres_dsn(settings), autocommit=True) as connection:
                connection.execute("SELECT pg_advisory_lock_shared(%s)", (key,))
                child_key = (
                    household_barrier_key("learner-projection:" + child_id)
                    if child_id
                    else (
                        household_barrier_key("catalog-content:" + identifier)
                        if resource_kind == "content"
                        else None
                    )
                )
                if child_key is not None:
                    connection.execute("SELECT pg_advisory_lock(%s)", (child_key,))
                try:
                    return function(settings, identifier, *args, **kwargs)
                finally:
                    if child_key is not None:
                        connection.execute("SELECT pg_advisory_unlock(%s)", (child_key,))
                    connection.execute("SELECT pg_advisory_unlock_shared(%s)", (key,))

        return wrapped

    return decorate
