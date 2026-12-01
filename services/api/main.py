import http.cookies
import re
from contextlib import asynccontextmanager

from curious_relay.api_identity import router as identity_router
from curious_relay.api_onboarding import router as onboarding_router
from curious_relay.auth import SESSION_COOKIE
from curious_relay.config import Settings
from curious_relay.db import configure_database
from curious_relay.lifecycle import household_barrier_key
from curious_relay.models.identity import AccessToken
from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from starlette.datastructures import MutableHeaders
from starlette_csrf import CSRFMiddleware


class RelayCSRFMiddleware(CSRFMiddleware):
    """Expose the library-generated token without creating a second, mismatching cookie."""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            request = Request(scope)
            scope.setdefault("state", {})["csrf_token"] = (
                request.cookies.get(self.cookie_name) or self._generate_csrf_token()
            )
        await super().__call__(scope, receive, send)

    async def send(self, message, send, scope):
        request = Request(scope)
        if message["type"] == "http.response.start" and self.cookie_name not in request.cookies:
            cookie = http.cookies.SimpleCookie()
            cookie[self.cookie_name] = scope["state"]["csrf_token"]
            cookie[self.cookie_name]["path"] = "/"
            cookie[self.cookie_name]["samesite"] = "lax"
            cookie[self.cookie_name]["secure"] = self.cookie_secure
            MutableHeaders(scope=message).append("set-cookie", cookie.output(header="").strip())
        await send(message)

    def _get_error_response(self, request):
        return JSONResponse({"detail": "CSRF token verification failed"}, status_code=403)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        yield
        await app.state.auth_engine.dispose()
        await app.state.lifecycle_barrier_engine.dispose()
        app.state.engine.dispose()
        app.state.mail_engine.dispose()

    app = FastAPI(title="Curious Relay", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith(("/api/auth/", "/api/caregiver-invitations", "/api/caregivers")):
            # Omit Pydantic's original input, which may contain passwords or mail bearers.
            details = [{key: item[key] for key in ("type", "loc", "msg")} for item in exc.errors()]
            return JSONResponse({"detail": details}, status_code=422)
        return await request_validation_exception_handler(request, exc)

    app.state.settings = settings
    configure_database(app, settings)
    # A distinct non-pooled connection avoids consuming every auth-pool connection
    # while authenticated requests wait for the erasure barrier.
    app.state.lifecycle_barrier_engine = create_async_engine(
        settings.identity_database_url or settings.database_url,
        poolclass=NullPool,
        hide_parameters=True,
        isolation_level="AUTOCOMMIT",
    )
    app.add_middleware(RelayCSRFMiddleware, secret=settings.secret_key, cookie_secure=settings.secure_cookies)

    @app.middleware("http")
    async def private_responses_and_origin(request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path.startswith("/api/"):
            if request.headers.get("origin") not in settings.allowed_origins:
                return JSONResponse({"detail": "Request origin was not accepted"}, status_code=403)
        token = request.cookies.get(SESSION_COOKIE)
        if token and request.url.path.startswith("/api/"):
            async with app.state.lifecycle_barrier_engine.connect() as connection:
                household_id = await connection.scalar(
                    select(AccessToken.household_id).where(AccessToken.token == token)
                )
                if household_id:
                    exclusive = request.method == "POST" and bool(
                        re.fullmatch(r"/api/lifecycle/deletions/[^/]+/confirm", request.url.path)
                    )
                    function = "pg_advisory_lock" if exclusive else "pg_advisory_lock_shared"
                    await connection.execute(
                        text(f"SELECT {function}(:key)"), {"key": household_barrier_key(household_id)}
                    )
                    request.state.lifecycle_barrier = household_id
                # Actual auth and tombstone checks run after obtaining the barrier.
                try:
                    response = await call_next(request)
                finally:
                    if household_id:
                        unlock = "pg_advisory_unlock" if exclusive else "pg_advisory_unlock_shared"
                        await connection.execute(
                            text(f"SELECT {unlock}(:key)"), {"key": household_barrier_key(household_id)}
                        )
        else:
            response = await call_next(request)
        if getattr(request.state, "auth_session_id", None):
            response.headers["X-Relay-Session"] = request.state.auth_session_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    app.include_router(identity_router)
    app.include_router(onboarding_router)
    # Domain routes are included when the shared domain module is available.
    from importlib.util import find_spec

    if find_spec("curious_relay.api") is not None:
        from curious_relay.api import router

        app.include_router(router, prefix="/api")

    @app.get("/health")
    def health():
        return {"status": "ok", "data_mode": settings.mode}

    return app
