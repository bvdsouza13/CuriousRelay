"""Atomic creation of an independent household and its initial membership."""

from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import CaregiverCreate, auth_components
from .models.identity import OWNER_PERMISSIONS, Caregiver, Household, Membership


class FamilyInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: EmailStr
    password: str = Field(min_length=12, max_length=1024)
    display_name: str = Field(default="Caregiver", min_length=1, max_length=100)
    household_name: str = Field(default="My family", min_length=1, max_length=100)
    timezone: str = Field(default="America/New_York", max_length=64)
    region: str = Field(default="US", min_length=2, max_length=32)
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")

    @field_validator("display_name", "household_name")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Enter a name")
        return value.strip()

    @field_validator("timezone")
    @classmethod
    def timezone_exists(cls, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Choose a recognized time zone") from exc
        return value


@asynccontextmanager
async def atomic_identity(engine):
    async with engine.begin() as connection:
        async with AsyncSession(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as session:
            yield session
            await session.commit()


def initialize_family(settings, data):
    return Household(
        display_name=data.household_name,
        demo=settings.demo,
        timezone=data.timezone,
        currency=data.currency,
        region=data.region,
        onboarding={"step": "family", "preferences": {}},
    )


async def installation_empty(session):
    return not await session.scalar(select(Caregiver.id).limit(1)) and not await session.scalar(
        select(Household.id).limit(1)
    )


async def provision_family(session, settings, data, *, first_run=False, verified=False):
    if first_run:
        await session.execute(text("SELECT pg_advisory_xact_lock(458512067)"))
        if not await installation_empty(session):
            raise ValueError("A caregiver already exists; sign in to manage additional caregivers")
    manager, _, _ = auth_components(session, settings)
    user = await manager.create(
        CaregiverCreate(
            email=data.email.lower(),
            password=data.password,
            display_name=data.display_name,
            is_verified=verified,
        )
    )
    household = initialize_family(settings, data)
    session.add(household)
    await session.flush()
    session.add(
        Membership(household_id=household.id, caregiver_id=user.id, permissions=list(OWNER_PERMISSIONS))
    )
    await session.flush()
    return user, household
