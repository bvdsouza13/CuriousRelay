from datetime import timedelta
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi_users import exceptions, schemas
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .api_identity import LoginInput, login_response
from .auth import CaregiverCreate, auth_components, authenticate_credentials, require_permission
from .db import get_db
from .mail import deliver_pending, digest, queue_challenge
from .models.base import utcnow
from .models.identity import (
    OWNER_PERMISSIONS,
    AccessToken,
    AccountChallenge,
    Caregiver,
    Household,
    LoginThrottle,
    Membership,
)
from .models.lifecycle import ErasureTombstone
from .onboarding import FamilyInput, atomic_identity, installation_empty, provision_family

router = APIRouter(prefix="/api")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmailInput(Strict):
    email: EmailStr


class TokenInput(Strict):
    token: str = Field(min_length=16, max_length=256)


class ResetInput(TokenInput):
    password: str = Field(min_length=12, max_length=1024)


class InvitationInput(EmailInput):
    permissions: list[str] = Field(default_factory=list, max_length=40)


class AcceptInput(TokenInput, EmailInput):
    password: str = Field(min_length=1, max_length=1024)
    display_name: str = Field(default="Caregiver", min_length=1, max_length=100)


class Progress(Strict):
    step: str = Field(max_length=32)
    preferences: dict[str, Any] = Field(default_factory=dict)
    completed: bool = False


def loopback(value):
    if value == "localhost":
        return True
    try:
        return ip_address(value).is_loopback
    except (ValueError, TypeError):
        return False


def local_mode(request):
    settings = request.app.state.settings
    return (
        settings.registration_mode in {"local_first_run", "local_signup"}
        and (settings.registration_mode != "local_signup" or settings.demo)
        and request.client
        and loopback(request.client.host)
        and loopback(request.url.hostname)
        and all(loopback(urlparse(origin).hostname) for origin in settings.allowed_origins)
    )


def hosted(request):
    if request.app.state.settings.registration_mode != "hosted":
        raise HTTPException(403, "Hosted registration is closed")


@router.get("/auth/options")
async def options(request: Request):
    mode, actions = "closed", ["login"]
    if local_mode(request):
        if request.app.state.settings.registration_mode == "local_signup":
            mode, actions = "local_signup", ["login", "setup"]
        else:
            async with request.app.state.auth_session_factory() as session:
                if await installation_empty(session):
                    mode, actions = "local_first_run", ["login", "setup"]
    elif request.app.state.settings.registration_mode == "hosted":
        mode, actions = "hosted", ["login", "register", "verify", "password_reset"]
    return {"registration_mode": mode, "actions": actions}


@router.post("/auth/setup")
async def setup(body: FamilyInput, request: Request, db: Session = Depends(get_db)):
    if not local_mode(request):
        raise HTTPException(403, "Local account creation is closed for this connection")
    settings = request.app.state.settings
    first_run = settings.registration_mode == "local_first_run"
    if not first_run:
        await throttle_public(request, "local_signup", body.email)
    try:
        async with atomic_identity(request.app.state.auth_engine) as session:
            if not first_run:
                email = body.email.lower()
                await serialize_email(session, email)
                if await session.scalar(select(Caregiver.id).where(func.lower(Caregiver.email) == email)):
                    raise HTTPException(409, "An account with this email already exists. Sign in instead.")
            await provision_family(session, settings, body, first_run=first_run)
    except exceptions.UserAlreadyExists as exc:
        raise HTTPException(409, "An account with this email already exists. Sign in instead.") from exc
    except ValueError as exc:
        raise HTTPException(409, "A caregiver already exists") from exc
    return await login_response(request, LoginInput(email=body.email, password=body.password), db)


@router.get("/onboarding")
def get_progress(db: Session = Depends(get_db), principal=Depends(require_permission("profiles:manage"))):
    current = db.get(Household, principal.household_id).onboarding
    return {"step": "family", "preferences": {}, "completed": not bool(current)} | current


@router.patch("/onboarding")
def progress(
    body: Progress, db: Session = Depends(get_db), principal=Depends(require_permission("profiles:manage"))
):
    family = db.get(Household, principal.household_id)
    family.onboarding = body.model_dump()
    db.commit()
    return family.onboarding


async def deliver(request):
    def send():
        with request.app.state.mail_session_factory() as db:
            deliver_pending(db, request.app.state.settings, getattr(request.app.state, "capture_mail", None))

    try:
        await run_in_threadpool(send)
    except OSError:
        # SMTP unavailable. The committed delivery remains eligible for scheduler retry.
        pass


async def serialize_email(session, email):
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:email, 0))"), {"email": email})


async def throttle_public(request, purpose, email):
    settings = request.app.state.settings
    ip = request.client.host if request.client else "local"
    now = utcnow()
    async with atomic_identity(request.app.state.auth_engine) as session:
        for namespace, identifier, limit in (
            ("email", email.lower(), settings.login_max_attempts),
            ("ip", ip, settings.login_max_attempts * 8),
        ):
            key = f"public:{purpose}:{namespace}:{identifier}"
            await session.execute(insert(LoginThrottle).values(key=key).on_conflict_do_nothing())
            row = await session.scalar(
                select(LoginThrottle).where(LoginThrottle.key == key).with_for_update()
            )
            if now - row.window_started_at >= timedelta(seconds=settings.login_lock_seconds):
                row.window_started_at, row.attempts = now, 0
            if row.attempts >= limit:
                raise HTTPException(429, "Too many requests. Try again later.")
            row.attempts += 1


@router.post("/auth/register", status_code=202)
async def register(body: FamilyInput, request: Request):
    hosted(request)
    settings = request.app.state.settings
    await throttle_public(request, "register", body.email)
    async with atomic_identity(request.app.state.auth_engine) as session:
        email = body.email.lower()
        await serialize_email(session, email)
        if not await session.scalar(select(Caregiver.id).where(func.lower(Caregiver.email) == email)):
            await provision_family(session, settings, body)
            await queue_challenge(session, settings, "verify", email)
    await deliver(request)
    return {"status": "accepted"}


async def request_link(request, email, purpose):
    hosted(request)
    email = email.lower()
    await throttle_public(request, purpose, email)
    async with atomic_identity(request.app.state.auth_engine) as session:
        await serialize_email(session, email)
        user = await session.scalar(select(Caregiver).where(func.lower(Caregiver.email) == email))
        if user and user.is_active and (purpose != "verify" or not user.is_verified):
            pending = select(AccountChallenge).where(
                AccountChallenge.email == email,
                AccountChallenge.purpose == purpose,
                AccountChallenge.used.is_(False),
            )

            lifetime = timedelta(hours=1 if purpose == "reset" else 24)
            if not await session.scalar(
                pending.where(AccountChallenge.expires_at > utcnow() + lifetime - timedelta(minutes=1))
            ):
                await session.execute(
                    update(AccountChallenge)
                    .where(AccountChallenge.id.in_(pending.with_only_columns(AccountChallenge.id)))
                    .values(used=True)
                )
                await queue_challenge(session, request.app.state.settings, purpose, email)
    await deliver(request)
    return {"status": "accepted"}


@router.post("/auth/password/forgot", status_code=202)
async def forgot(body: EmailInput, request: Request):
    return await request_link(request, body.email, "reset")


@router.post("/auth/verification/request", status_code=202)
async def request_verification(body: EmailInput, request: Request):
    return await request_link(request, body.email, "verify")


async def consume(session, token, purpose):
    row = await session.scalar(
        select(AccountChallenge)
        .where(AccountChallenge.digest == digest(token), AccountChallenge.purpose == purpose)
        .with_for_update()
    )
    if not row or row.used or row.expires_at <= utcnow():
        raise HTTPException(400, "Link has expired or was already used")
    row.used = True
    return row


@router.post("/auth/verification/confirm")
async def confirm(body: ResetInput, request: Request):
    hosted(request)
    async with atomic_identity(request.app.state.auth_engine) as session:
        row = await consume(session, body.token, "verify")
        manager, _, _ = auth_components(session, request.app.state.settings)
        user = await manager.get_by_email(row.email)
        if user.is_verified:
            raise HTTPException(400, "Email already verified")
        await manager.update(schemas.BaseUserUpdate(password=body.password), user, safe=True)
        user.is_verified = True
        await session.execute(delete(AccessToken).where(AccessToken.user_id == user.id))
    return {"status": "verified"}


@router.post("/auth/password/reset")
async def reset(body: ResetInput, request: Request):
    hosted(request)
    async with atomic_identity(request.app.state.auth_engine) as session:
        row = await consume(session, body.token, "reset")
        manager, _, _ = auth_components(session, request.app.state.settings)
        user = await manager.get_by_email(row.email)
        await manager.update(schemas.BaseUserUpdate(password=body.password), user, safe=True)
        await session.execute(delete(AccessToken).where(AccessToken.user_id == user.id))
    return {"status": "reset"}


def grantable(permissions, inviter):
    if not set(permissions).issubset(OWNER_PERMISSIONS):
        raise HTTPException(422, "Unsupported family permissions")
    if "caregivers:manage" not in inviter or not set(permissions).issubset(inviter):
        raise HTTPException(403, "Inviter no longer has the necessary permissions")


@router.post("/caregiver-invitations", status_code=201)
async def invite(
    body: InvitationInput,
    request: Request,
    principal=Depends(require_permission("caregivers:manage", recent=True)),
):
    hosted(request)
    grantable(body.permissions, principal.permissions)
    async with atomic_identity(request.app.state.auth_engine) as session:
        await serialize_email(session, f"invite:{principal.household_id}:{body.email.lower()}")
        await session.execute(
            update(AccountChallenge)
            .where(
                AccountChallenge.household_id == principal.household_id,
                AccountChallenge.email == body.email.lower(),
                AccountChallenge.purpose == "invite",
                AccountChallenge.used.is_(False),
            )
            .values(used=True, outcome="replaced")
        )
        row = await queue_challenge(
            session,
            request.app.state.settings,
            "invite",
            body.email.lower(),
            household_id=principal.household_id,
            inviter_id=principal.caregiver_id,
            permissions=body.permissions,
        )
    await deliver(request)
    return {"id": row.id, "status": "invited"}


@router.delete("/caregiver-invitations/{invitation_id}")
async def revoke(
    invitation_id: str,
    request: Request,
    principal=Depends(require_permission("caregivers:manage", recent=True)),
):
    async with atomic_identity(request.app.state.auth_engine) as session:
        row = await session.scalar(
            select(AccountChallenge)
            .where(
                AccountChallenge.id == invitation_id,
                AccountChallenge.household_id == principal.household_id,
                AccountChallenge.purpose == "invite",
            )
            .with_for_update()
        )
        if not row:
            raise HTTPException(404, "Invitation not found")
        if row.used or row.expires_at <= utcnow():
            raise HTTPException(409, "Invitation is already closed")
        row.used, row.outcome = True, "revoked"
    return {"status": "revoked"}


@router.post("/auth/invitations/accept")
async def accept(body: AcceptInput, request: Request):
    hosted(request)
    async with atomic_identity(request.app.state.auth_engine) as session:
        row = await consume(session, body.token, "invite")
        row.outcome = "accepted"
        if row.email != body.email.lower():
            raise HTTPException(400, "Invitation email does not match")
        await serialize_email(session, row.email)
        inviter = await session.scalar(
            select(Membership)
            .join(Caregiver)
            .where(
                Membership.household_id == row.household_id,
                Membership.caregiver_id == row.inviter_id,
                Membership.active,
                Caregiver.is_active,
            )
            .with_for_update()
        )
        if await session.scalar(
            select(ErasureTombstone.id).where(
                ErasureTombstone.household_id == row.household_id, ErasureTombstone.scope_type == "household"
            )
        ):
            raise HTTPException(400, "The invited family is unavailable")
        grantable(row.permissions, inviter.permissions if inviter else [])
        manager, _, _ = auth_components(session, request.app.state.settings)
        try:
            user = await manager.get_by_email(row.email)
        except exceptions.UserNotExists:
            try:
                user = await manager.create(
                    CaregiverCreate(
                        email=row.email,
                        password=body.password,
                        display_name=body.display_name,
                        is_verified=True,
                    )
                )
            except exceptions.InvalidPasswordException as exc:
                raise HTTPException(422, exc.reason) from exc
        else:
            async with request.app.state.auth_session_factory() as auth_session:
                await authenticate_credentials(request, auth_session, row.email, body.password)
        existing = await session.scalar(
            select(Membership.id).where(
                Membership.household_id == row.household_id, Membership.caregiver_id == user.id
            )
        )
        if existing:
            raise HTTPException(409, "Membership already exists")
        session.add(
            Membership(household_id=row.household_id, caregiver_id=user.id, permissions=row.permissions)
        )
    return {"status": "accepted"}


@router.get("/caregiver-invitations")
async def invitations(request: Request, principal=Depends(require_permission("caregivers:manage"))):
    async with request.app.state.auth_session_factory() as session:
        rows = await session.scalars(
            select(AccountChallenge)
            .where(
                AccountChallenge.household_id == principal.household_id, AccountChallenge.purpose == "invite"
            )
            .order_by(AccountChallenge.expires_at.desc())
        )
        return {
            "invitations": [
                {
                    "id": row.id,
                    "email": row.email,
                    "permissions": row.permissions,
                    "expires_at": row.expires_at,
                    "status": (row.outcome or "closed")
                    if row.used
                    else "expired"
                    if row.expires_at <= utcnow()
                    else "pending",
                }
                for row in rows
            ]
        }
