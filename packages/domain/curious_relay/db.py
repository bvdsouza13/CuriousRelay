from collections.abc import Generator

from fastapi import Request
from sqlalchemy import create_engine, event, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings


class TenantSession(Session):
    pass


@event.listens_for(TenantSession, "after_begin")
def apply_tenant(session, transaction, connection):
    request = session.info.get("request")
    household_id = session.info.get("household_id") or (
        getattr(request.state, "household_id", None) if request else None
    )
    connection.execute(text("SELECT set_config('relay.household_id', :id, true)"), {"id": household_id or ""})


def configure_database(app, settings: Settings) -> None:
    app.state.engine = create_engine(settings.database_url, pool_pre_ping=True, hide_parameters=True)
    app.state.session_factory = sessionmaker(app.state.engine, class_=TenantSession, expire_on_commit=False)
    identity_url = settings.identity_database_url or settings.database_url
    app.state.auth_engine = create_async_engine(identity_url, pool_pre_ping=True, hide_parameters=True)
    app.state.auth_session_factory = async_sessionmaker(app.state.auth_engine, expire_on_commit=False)
    app.state.mail_engine = create_engine(identity_url, hide_parameters=True)
    app.state.mail_session_factory = sessionmaker(app.state.mail_engine)
    if settings.registration_mode == "hosted":
        from .hosted import check_hosted

        check_hosted(app, settings)


def get_db(request: Request) -> Generator[Session, None, None]:
    with request.app.state.session_factory(info={"request": request}) as session:
        yield session
