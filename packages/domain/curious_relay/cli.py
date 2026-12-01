"""Local interactive administration. Never accepts passwords as command-line arguments."""

import argparse
import asyncio
import warnings
from getpass import GetPassWarning, getpass

from fastapi_users import exceptions, schemas
from sqlalchemy import create_engine, delete, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import Session

from .auth import auth_components
from .config import Settings
from .models.identity import AccessToken, Caregiver, Household, LoginThrottle


async def bootstrap_caregiver(
    settings: Settings,
    *,
    email: str,
    password: str,
    household_name: str = "Curious Relay",
    display_name: str = "Caregiver",
) -> dict:
    engine = create_async_engine(settings.database_url)
    try:
        from .onboarding import FamilyInput, atomic_identity, provision_family

        async with atomic_identity(engine) as session:
            data = FamilyInput(
                email=email, password=password, household_name=household_name, display_name=display_name
            )
            user, household = await provision_family(session, settings, data, first_run=True)
            return {"household_id": household.id, "caregiver_id": user.id}
    finally:
        await engine.dispose()


async def recover_caregiver_password(settings: Settings, *, email: str, password: str) -> dict:
    """Recover locally while API processes are stopped; revoke every session for this account.

    The outer transaction contains the maintained manager's savepoint commits, so failure
    in token or throttle cleanup also rolls back the password change. Existing account
    activation and household permissions are deliberately preserved.
    """
    normalized_email = email.strip().lower()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.begin() as connection:
            async with AsyncSession(
                bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
            ) as session:
                manager, _, _ = auth_components(session, settings)
                user = await manager.get_by_email(normalized_email)
                # Serialize administrator recovery for the same account.
                await session.execute(select(Caregiver.id).where(Caregiver.id == user.id).with_for_update())
                await manager.update(schemas.BaseUserUpdate(password=password), user, safe=True)
                deleted = await session.execute(delete(AccessToken).where(AccessToken.user_id == user.id))
                await session.execute(
                    delete(LoginThrottle).where(LoginThrottle.key == "account:" + normalized_email)
                )
                await session.commit()
                return {"caregiver_id": user.id, "revoked_sessions": deleted.rowcount}
    finally:
        await engine.dispose()


def _read_password():
    # getpass otherwise falls back to echoed stdin on a terminal it cannot control.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Password (at least 12 characters): ")
            confirmation = getpass("Repeat password: ")
    except GetPassWarning:
        raise SystemExit("A terminal with hidden password input is required; no changes were made") from None
    if password != confirmation:
        raise SystemExit("Passwords did not match; no changes were made")
    return password


def _run_command(args):
    settings = Settings()
    email = input("Caregiver email: ").strip()
    if args.command in {"grant-operator", "revoke-operator"}:
        # Local administration uses the migration/administrator connection.
        engine = create_engine(settings.database_url, hide_parameters=True)
        try:
            with Session(engine) as db, db.begin():
                user = db.scalar(select(Caregiver).where(Caregiver.email == email.lower()).with_for_update())
                if not user or not user.is_active:
                    raise exceptions.UserNotExists()
                user.is_superuser = args.command == "grant-operator"
                db.execute(delete(AccessToken).where(AccessToken.user_id == user.id))
            print("Platform access updated. Sign in again.")
        finally:
            engine.dispose()
        return
    if args.command == "recover-caregiver":
        asyncio.run(recover_caregiver_password(settings, email=email, password=_read_password()))
        print("Caregiver password recovered. All account sessions were revoked. Sign in again.")
        return
    name = input("Caregiver display name: ").strip() or "Caregiver"
    household = input("Household display name: ").strip() or "Curious Relay"
    result = asyncio.run(
        bootstrap_caregiver(
            settings, email=email, password=_read_password(), display_name=name, household_name=household
        )
    )
    if not settings.demo:
        print("Caregiver created. Sign in to finish family setup.")
        return
    from .seed import seed_household

    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session:
            seed_household(session, session.get(Household, result["household_id"]), settings.media_root)
    finally:
        engine.dispose()
    print("Caregiver created. Sign in with your chosen credentials.")


def main():
    parser = argparse.ArgumentParser(description="Curious Relay local administration")
    parser.add_argument(
        "command",
        choices=["bootstrap-caregiver", "recover-caregiver", "grant-operator", "revoke-operator"],
        help="Stop the API before recovering an account; passwords are entered with hidden terminal input",
    )
    args = parser.parse_args()
    try:
        _run_command(args)
    except exceptions.InvalidPasswordException as exc:
        raise SystemExit(exc.reason) from None
    except exceptions.UserNotExists:
        raise SystemExit("Caregiver account not found; no changes were made") from None
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Local administration canceled") from None
    except Exception:
        # Tracebacks from validation/database errors may contain configuration or credentials.
        raise SystemExit(
            "Local administration failed; check account state and database configuration"
        ) from None


if __name__ == "__main__":
    main()
