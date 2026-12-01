"""All callers hold the wallet lock until their surrounding transaction commits."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models.application import Ledger, Wallet, uid


def lock_wallet(db: Session, household_id: str, child_id: str) -> Wallet:
    db.execute(
        insert(Wallet)
        .values(id=uid(), household_id=household_id, child_id=child_id, balance=0, reserved=0)
        .on_conflict_do_nothing(index_elements=["child_id"])
    )
    return db.scalar(
        select(Wallet)
        .where(Wallet.child_id == child_id, Wallet.household_id == household_id)
        .with_for_update()
    )


def award(
    db: Session,
    household_id: str,
    child_id: str,
    event_key: str,
    amount: int,
    reason: str,
    rule_version: str = "participation-v1",
) -> int:
    wallet = lock_wallet(db, household_id, child_id)
    if db.scalar(select(Ledger.id).where(Ledger.child_id == child_id, Ledger.event_key == event_key)):
        return 0
    if amount < 0 or amount > 100000:
        raise ValueError("Award must be a nonnegative integer within the configured limit.")
    db.add(
        Ledger(
            household_id=household_id,
            child_id=child_id,
            amount=amount,
            reason=reason,
            event_key=event_key,
            rule_version=rule_version,
        )
    )
    wallet.balance += amount
    return amount


def local_day(timezone_name: str, at: datetime | None = None) -> str:
    return (at or datetime.now(timezone.utc)).astimezone(ZoneInfo(timezone_name)).date().isoformat()


def wallet_view(wallet: Wallet) -> dict:
    return {
        "balance": wallet.balance,
        "reserved": wallet.reserved,
        "available": wallet.balance - wallet.reserved,
    }
