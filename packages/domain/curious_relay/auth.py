"""FastAPI Users credentials and database tokens with explicit household authorization."""

from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from fastapi_users import BaseUserManager, exceptions, schemas
from fastapi_users.authentication import CookieTransport
from fastapi_users.authentication.strategy.db import DatabaseStrategy
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyAccessTokenDatabase
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .db import get_db
from .models.base import utcnow
from .models.identity import AccessToken, Caregiver, ChildProfile, Household, LoginThrottle, Membership

SESSION_COOKIE = "relay_session"


class Principal(BaseModel):
    household_id: str
    caregiver_id: str
    role: Literal["caregiver", "child"]
    child_id: str | None = None
    permissions: list[str]
    platform_operator: bool = False
    demo: bool


class CaregiverCreate(schemas.BaseUserCreate):
    display_name: str = "Caregiver"


class UserManager(BaseUserManager[Caregiver, str]):
    def parse_id(self, value):
        try:
            return str(UUID(str(value)))
        except ValueError as exc:
            raise exceptions.InvalidID() from exc

    async def validate_password(self, password, user):
        if len(password) < 12:
            raise exceptions.InvalidPasswordException(reason="Use at least 12 characters")
        if len(password) > 1024:
            raise exceptions.InvalidPasswordException(reason="Password is too long")


def auth_components(session, settings):
    manager = UserManager(SQLAlchemyUserDatabase(session, Caregiver))
    tokens = SQLAlchemyAccessTokenDatabase(session, AccessToken)
    strategy = DatabaseStrategy(tokens, lifetime_seconds=settings.session_lifetime_seconds)
    return manager, tokens, strategy


def cookie_transport(settings):
    return CookieTransport(
        cookie_name=SESSION_COOKIE,
        cookie_max_age=settings.session_lifetime_seconds,
        cookie_secure=settings.secure_cookies,
        cookie_httponly=True,
        cookie_samesite="lax",
    )


async def authenticate_credentials(request: Request, session, email: str, password: str):
    settings = request.app.state.settings
    email = email.strip().lower()
    ip = request.client.host if request.client else "local"
    now = utcnow()
    throttles = []
    for key, limit in (
        ("account:" + email, settings.login_max_attempts),
        ("ip:" + ip, settings.login_max_attempts * 4),
    ):
        await session.execute(insert(LoginThrottle).values(key=key).on_conflict_do_nothing())
        row = (
            await session.execute(select(LoginThrottle).where(LoginThrottle.key == key).with_for_update())
        ).scalar_one()
        if row.locked_until and row.locked_until > now:
            await session.rollback()
            raise HTTPException(429, "Too many sign-in attempts. Try again later.")
        if now - row.window_started_at >= timedelta(seconds=settings.login_lock_seconds):
            row.attempts = 0
            row.locked_until = None
            row.window_started_at = now
        throttles.append((row, limit))
    manager, _, _ = auth_components(session, settings)
    credentials = OAuth2PasswordRequestForm(username=email, password=password, scope="")
    user = await manager.authenticate(credentials)
    if user is None or not user.is_active:
        for row, limit in throttles:
            row.attempts += 1
            if row.attempts >= limit:
                row.locked_until = now + timedelta(seconds=settings.login_lock_seconds)
        await session.commit()
        raise HTTPException(401, "Email or password was not accepted")
    for row, _ in throttles:
        row.attempts = 0
        row.locked_until = None
    await session.commit()
    if settings.registration_mode == "hosted" and not user.is_verified:
        raise HTTPException(403, "Verify your email before signing in")
    return user


async def issue_session(request, session, user, membership, *, role="caregiver", child_id=None):
    _, tokens, strategy = auth_components(session, request.app.state.settings)
    old = request.cookies.get(SESSION_COOKIE)
    if old:
        old_record = await tokens.get_by_token(old)
        if old_record:
            await tokens.delete(old_record)
    # Revoke first. A failed replacement leaves the browser signed out, never privileged.
    token = await strategy.write_token(user)
    record = await tokens.get_by_token(token)
    await tokens.update(
        record,
        {
            "household_id": membership.household_id,
            "role": role,
            "child_id": child_id,
            "last_seen_at": utcnow(),
            "reauthenticated_at": utcnow(),
        },
    )
    # This is a nonsecret identifier, not the bearer token. Returning the new
    # identifier lets browser tabs bind their requests to the session they show.
    request.state.auth_session_id = record.id
    return token


async def require_principal(request: Request) -> Principal:
    settings = request.app.state.settings
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "Sign in to continue")
    async with request.app.state.auth_session_factory() as session:
        record = (
            await session.execute(select(AccessToken).where(AccessToken.token == token).with_for_update())
        ).scalar_one_or_none()
        manager, tokens, strategy = auth_components(session, settings)
        user = await strategy.read_token(token, manager)
        if (
            not record
            or not user
            or not user.is_active
            or (settings.registration_mode == "hosted" and not user.is_verified)
        ):
            if record:
                await tokens.delete(record)
            raise HTTPException(401, "Your session ended. Sign in again.")
        expected_session = request.headers.get("X-Relay-Session")
        if expected_session is not None and expected_session != record.id:
            raise HTTPException(
                409,
                "The browser session changed. Sign in again before continuing.",
                headers={"X-Relay-Session-Changed": "true"},
            )
        idle_seconds = (
            settings.caregiver_idle_seconds if record.role == "caregiver" else settings.child_idle_seconds
        )
        if utcnow() - record.last_seen_at > timedelta(seconds=idle_seconds):
            await strategy.destroy_token(token, user)
            raise HTTPException(401, "Your session ended. Sign in again.")
        membership = (
            await session.execute(
                select(Membership).where(
                    Membership.household_id == record.household_id,
                    Membership.caregiver_id == user.id,
                    Membership.active.is_(True),
                )
            )
        ).scalar_one_or_none()
        household = await session.get(Household, record.household_id) if record.household_id else None
        if not membership or not household or household.demo != settings.demo:
            raise HTTPException(401, "This session no longer has household access")
        from .models.lifecycle import ErasureTombstone

        erased = list(
            (
                await session.scalars(
                    select(ErasureTombstone).where(ErasureTombstone.household_id == household.id)
                )
            ).all()
        )
        household_erased = any(t.scope_type == "household" for t in erased)
        profile_erased = record.child_id and any(
            t.scope_type == "profile" and t.resource_id == record.child_id for t in erased
        )
        cleanup_access = record.role == "caregiver" and (
            request.url.path.startswith("/api/lifecycle/") or request.url.path == "/api/auth/logout"
        )
        if profile_erased or (household_erased and not cleanup_access):
            raise HTTPException(401, "This household or profile has been erased")
        if record.role == "child":
            child = await session.get(ChildProfile, record.child_id)
            if not child or not child.active or child.household_id != household.id:
                await strategy.destroy_token(token, user)
                raise HTTPException(401, "This child session ended")
        elif record.role != "caregiver":
            raise HTTPException(401, "Invalid session scope")
        record.last_seen_at = utcnow()
        request.state.reauthenticated_at = record.reauthenticated_at
        request.state.auth_session_id = record.id
        await session.commit()
        request.state.household_id = household.id
        return Principal(
            platform_operator=user.is_superuser and record.role == "caregiver",
            household_id=household.id,
            caregiver_id=user.id,
            role=record.role,
            child_id=record.child_id,
            permissions=membership.permissions if record.role == "caregiver" else [],
            demo=household.demo,
        )


def require_caregiver(principal: Principal = Depends(require_principal)) -> Principal:
    if principal.role != "caregiver":
        raise HTTPException(403, "Caregiver sign-in is required")
    return principal


def require_permission(permission: str, *, recent: bool = False):
    def dependency(request: Request, principal: Principal = Depends(require_caregiver)):
        if permission in {"evaluation:run", "catalog:publish_shared"}:
            if not principal.platform_operator:
                raise HTTPException(403, "Platform operator access is required")
            if recent and utcnow() - request.state.reauthenticated_at > timedelta(
                seconds=request.app.state.settings.recent_auth_seconds
            ):
                raise HTTPException(403, "Sign in again to continue")
            return principal
        aliases = {
            "settings:manage": "manage_settings",
            "journals:read": "view_journals",
            "content:approve": "approve_content",
            "rewards:approve": "approve_rewards",
            "data:export": "export_data",
            "data:delete": "delete_data",
        }
        accepted = {permission, aliases.get(permission, permission)}
        accepted.update(name for name, alias in aliases.items() if alias == permission)
        if "*" not in principal.permissions and not accepted.intersection(principal.permissions):
            raise HTTPException(403, "This caregiver does not have permission for this action")
        if recent and utcnow() - request.state.reauthenticated_at > timedelta(
            seconds=request.app.state.settings.recent_auth_seconds
        ):
            raise HTTPException(403, "Sign in again before changing protected settings")
        return principal

    return dependency


def authorize_child(db: Session, principal: Principal, child_id: str) -> ChildProfile:
    if principal.role == "child" and principal.child_id != child_id:
        raise HTTPException(404, "Child profile not found")
    child = db.get(ChildProfile, child_id)
    if not child or not child.active or child.household_id != principal.household_id:
        raise HTTPException(404, "Child profile not found")
    return child


def require_module(module: str):
    def dependency(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
        household = db.get(Household, principal.household_id)
        if not household or not household.modules.get(module, False):
            raise HTTPException(403, "This module is disabled")
        if principal.role == "child":
            child = authorize_child(db, principal, principal.child_id)
            if not child.modules.get(module, False):
                raise HTTPException(403, "This module is disabled for this profile")
        return principal

    return dependency
