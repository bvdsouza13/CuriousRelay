from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .auth import (
    SESSION_COOKIE,
    Principal,
    auth_components,
    authenticate_credentials,
    authorize_child,
    cookie_transport,
    issue_session,
    require_module,
    require_permission,
    require_principal,
)
from .db import get_db
from .models.application import Outbox
from .models.identity import (
    DEFAULT_MODULES,
    AccessToken,
    Caregiver,
    ChildProfile,
    Household,
    Membership,
)
from .supporting import validate_personalization

router = APIRouter(prefix="/api")


class LoginInput(BaseModel):
    household_id: str | None = None
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class ChildSelection(BaseModel):
    child_id: str


class ChildInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(min_length=1, max_length=100)
    age_range: str = Field(default="not specified", max_length=32)
    reading_level: str = Field(default="caregiver to configure", max_length=100)
    interests: list[str] = Field(default_factory=list, max_length=30)
    preferences: dict[str, Any] = Field(default_factory=dict)
    modules: dict[str, bool] = Field(default_factory=lambda: dict(DEFAULT_MODULES))

    @field_validator("preferences")
    @classmethod
    def valid_preferences(cls, value):
        return validate_personalization(value)

    @field_validator("display_name")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("A display name is required")
        return value.strip()


class ChildPatch(ChildInput):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)


class HouseholdPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    timezone: str | None = None
    region: str | None = Field(default=None, min_length=2, max_length=32)
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    language: str | None = Field(default=None, pattern="^en$")
    modules: dict[str, bool] | None = None

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        if value is not None:
            try:
                ZoneInfo(value)
            except ZoneInfoNotFoundError as exc:
                raise ValueError("Choose a recognized time zone") from exc
        return value


def child_json(child):
    return {
        field: getattr(child, field)
        for field in (
            "id",
            "display_name",
            "age_range",
            "reading_level",
            "interests",
            "preferences",
            "modules",
        )
    }


def household_json(household):
    return {
        field: getattr(household, field)
        for field in ("id", "display_name", "timezone", "region", "currency", "language", "modules")
    }


def me_json(db, principal):
    household = db.get(Household, principal.household_id)
    query = select(ChildProfile).where(
        ChildProfile.household_id == household.id, ChildProfile.active.is_(True)
    )
    if principal.role == "child":
        query = query.where(ChildProfile.id == principal.child_id)
    return {
        "principal": principal.model_dump(),
        "household": household_json(household),
        "children": [child_json(child) for child in db.scalars(query.order_by(ChildProfile.display_name))],
    }


@router.get("/auth/csrf")
def csrf(request: Request):
    return {"csrf_token": request.state.csrf_token}


async def login_response(request, credentials, db):
    from .onboarding import atomic_identity

    async with request.app.state.auth_session_factory() as auth_session:
        authenticated = await authenticate_credentials(
            request, auth_session, credentials.email, credentials.password
        )
    async with atomic_identity(request.app.state.auth_engine) as session:
        user = await session.scalar(
            select(Caregiver).where(Caregiver.id == authenticated.id).with_for_update()
        )
        if not user or not user.is_active or user.hashed_password != authenticated.hashed_password:
            raise HTTPException(401, "Credentials changed. Sign in again.")
        query = select(Membership).where(Membership.caregiver_id == user.id, Membership.active)
        selected = credentials.household_id
        if request.url.path.endswith("/reauth") and request.cookies.get(SESSION_COOKIE):
            previous = await session.get(AccessToken, request.cookies[SESSION_COOKIE])
            if previous and previous.user_id == user.id:
                selected = previous.household_id
        if selected:
            query = query.where(Membership.household_id == selected)
        memberships = list(await session.scalars(query))
        if len(memberships) > 1:
            families = [await session.get(Household, member.household_id) for member in memberships]
            existing = request.cookies.get(SESSION_COOKIE)
            if existing:
                await session.execute(delete(AccessToken).where(AccessToken.token == existing))
            response = JSONResponse(
                {
                    "family_selection_required": True,
                    "families": [
                        {"id": family.id, "display_name": family.display_name} for family in families
                    ],
                }
            )
            response.delete_cookie(SESSION_COOKIE)
            return response
        membership = memberships[0] if memberships else None
        if not membership:
            raise HTTPException(403, "No active household membership")
        household = await session.get(Household, membership.household_id)
        if household.demo != request.app.state.settings.demo:
            raise HTTPException(403, "Household does not match this application's data mode")
        token = await issue_session(request, session, user, membership)
        db.info["household_id"] = household.id
        principal = Principal(
            platform_operator=user.is_superuser,
            household_id=membership.household_id,
            caregiver_id=user.id,
            role="caregiver",
            permissions=membership.permissions,
            demo=household.demo,
        )
        response = JSONResponse(me_json(db, principal))
        cookie = await cookie_transport(request.app.state.settings).get_login_response(token)
        for value in cookie.headers.getlist("set-cookie"):
            response.headers.append("set-cookie", value)
        return response


@router.post("/auth/login")
async def login(request: Request, credentials: LoginInput, db: Session = Depends(get_db)):
    return await login_response(request, credentials, db)


@router.post("/auth/reauth")
async def reauth(request: Request, credentials: LoginInput, db: Session = Depends(get_db)):
    # A full credential check is necessary even when the current session is child-scoped or expired.
    return await login_response(request, credentials, db)


@router.post("/auth/logout", status_code=204)
async def logout(request: Request):
    async with request.app.state.auth_session_factory() as session:
        _, tokens, _ = auth_components(session, request.app.state.settings)
        token = request.cookies.get(SESSION_COOKIE)
        record = await tokens.get_by_token(token) if token else None
        if record:
            expected = request.headers.get("X-Relay-Session")
            if expected and expected != record.id:
                raise HTTPException(409, "The session changed", headers={"X-Relay-Session-Changed": "true"})
            await tokens.delete(record)
    return await cookie_transport(request.app.state.settings).get_logout_response()


@router.post("/auth/child")
async def child_session(
    request: Request,
    selection: ChildSelection,
    principal: Principal = Depends(require_permission("child_mode:enter", recent=True)),
    db: Session = Depends(get_db),
    journal_grant: Principal = Depends(require_permission("journals:read", recent=True)),
):
    child = authorize_child(db, principal, selection.child_id)
    async with request.app.state.auth_session_factory() as session:
        manager, _, _ = auth_components(session, request.app.state.settings)
        user = await manager.get(principal.caregiver_id)
        membership = (
            await session.execute(
                select(Membership).where(
                    Membership.caregiver_id == user.id,
                    Membership.household_id == principal.household_id,
                    Membership.active.is_(True),
                )
            )
        ).scalar_one()
        token = await issue_session(request, session, user, membership, role="child", child_id=child.id)
    scoped = principal.model_copy(
        update={"role": "child", "child_id": child.id, "permissions": [], "platform_operator": False}
    )
    response = JSONResponse(me_json(db, scoped))
    cookie = await cookie_transport(request.app.state.settings).get_login_response(token)
    for value in cookie.headers.getlist("set-cookie"):
        response.headers.append("set-cookie", value)
    return response


@router.get("/me")
def me(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    return me_json(db, principal)


@router.get("/features")
def features(request: Request):
    from .features import feature_values

    return {"features": feature_values(request.app.state.settings)}


@router.get("/children")
def children(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    return me_json(db, principal)["children"]


@router.get("/children/{child_id}")
def get_child(
    child_id: str, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)
):
    return child_json(authorize_child(db, principal, child_id))


@router.post("/children", status_code=201)
def create_child(
    body: ChildInput,
    principal: Principal = Depends(require_permission("profiles:manage", recent=True)),
    db: Session = Depends(get_db),
):
    child = ChildProfile(household_id=principal.household_id, **body.model_dump())
    db.add(child)
    db.flush()
    db.add(
        Outbox(
            household_id=principal.household_id,
            kind="learning_projection",
            resource_id=child.id,
            payload={
                "household_id": principal.household_id,
                "resource_type": "profile",
                "resource_id": child.id,
            },
        )
    )
    db.commit()
    return child_json(child)


@router.patch("/children/{child_id}")
def update_child(
    child_id: str,
    body: ChildPatch,
    principal: Principal = Depends(require_permission("profiles:manage", recent=True)),
    db: Session = Depends(get_db),
):
    child = authorize_child(db, principal, child_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is None:
            raise HTTPException(422, "Profile fields cannot be null")
        setattr(child, key, value)
    db.add(
        Outbox(
            household_id=principal.household_id,
            kind="learning_projection",
            resource_id=child.id,
            payload={
                "household_id": principal.household_id,
                "resource_type": "profile",
                "resource_id": child.id,
            },
        )
    )
    db.commit()
    return child_json(child)


@router.delete("/children/{child_id}", status_code=204)
def deactivate_child(
    child_id: str,
    principal: Principal = Depends(require_permission("profiles:manage", recent=True)),
    db: Session = Depends(get_db),
):
    child = authorize_child(db, principal, child_id)
    child.active = False
    db.execute(delete(AccessToken).where(AccessToken.child_id == child.id))
    db.commit()
    return Response(status_code=204)


@router.get("/settings")
def settings(
    principal: Principal = Depends(require_permission("settings:manage")), db: Session = Depends(get_db)
):
    return household_json(db.get(Household, principal.household_id))


@router.patch("/settings")
def update_settings(
    body: HouseholdPatch,
    principal: Principal = Depends(require_permission("settings:manage", recent=True)),
    db: Session = Depends(get_db),
):
    household = db.get(Household, principal.household_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is None:
            raise HTTPException(422, "Settings cannot be null")
        setattr(household, key, value)
    db.commit()
    return household_json(household)


@router.get("/modules/{module}")
async def module_access(
    module: str,
    request: Request,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    require_module(module)(principal, db)
    return {"module": module, "enabled": True}


@router.post("/caregivers", status_code=410, deprecated=True)
def retired_caregiver_creation(
    principal: Principal = Depends(require_permission("caregivers:manage", recent=True)),
):
    raise HTTPException(410, "Invite the caregiver by email")
