"""Resolve a queue identifier through narrow SQL functions, then bind its canonical tenant."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from inspect import signature

from sqlalchemy import create_engine, text

current_household = ContextVar("worker_household", default=None)


@contextmanager
def worker_household(household_id):
    token = current_household.set(household_id)
    try:
        yield
    finally:
        current_household.reset(token)


def worker_scalar(settings, statement, **parameters):
    engine = create_engine(settings.worker_database_url, hide_parameters=True)
    try:
        with engine.connect() as db:
            return db.scalar(text(statement), parameters)
    finally:
        engine.dispose()


def scoped_job(table):
    def decorate(func):
        identifier_parameter = list(signature(func).parameters)[1]

        @wraps(func)
        def run(settings, *args, **kwargs):
            operation_id = args[0] if args else kwargs[identifier_parameter]
            if not settings.worker_database_url or current_household.get():
                return func(settings, *args, **kwargs)
            household_id = worker_scalar(
                settings, "SELECT public.relay_job_household(:kind, :id)", kind=table, id=operation_id
            )
            if not household_id:
                return "not_claimed"
            with worker_household(household_id):
                return func(settings, *args, **kwargs)

        return run

    return decorate
