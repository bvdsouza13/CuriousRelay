"""Private caregiver financial planning. Authoritative values stay in PostgreSQL."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import authorize_child, require_module, require_permission, require_principal
from .db import get_db
from .models.application import Item
from .models.identity import Household
from .money import amount_text, education_projection, money_amount, validate_allocation


def active_financial_scope(db: Session = Depends(get_db), p=Depends(require_principal)):
    from .lifecycle import ensure_finance_active

    ensure_finance_active(db, p.household_id)


router = APIRouter(dependencies=[Depends(active_financial_scope)])
DB = Annotated[Session, Depends(get_db)]
ReadFinance = Annotated[object, Depends(require_permission("finance:manage"))]
WriteFinance = Annotated[object, Depends(require_permission("finance:manage", recent=True))]
Purpose = Literal["general", "education"]


def scoped_items(db, principal, kind):
    return list(
        db.scalars(
            select(Item).where(
                Item.household_id == principal.household_id, Item.kind == kind, Item.status != "deleted"
            )
        )
    )


def financial_item(db, principal, id, kind, *, lock=False):
    query = select(Item).where(
        Item.id == id,
        Item.kind == kind,
        Item.household_id == principal.household_id,
        Item.status != "deleted",
    )
    if lock:
        query = query.with_for_update()
    item = db.scalar(query)
    if item is None:
        raise HTTPException(404, "Financial record not found.")
    return item


def lock_household(db, principal):
    # One lock order for account statements and allocations prevents lost updates
    # and concurrent use of the same verified assets across several goals.
    db.scalar(select(Household).where(Household.id == principal.household_id).with_for_update())


def checked_amount(value, currency):
    try:
        return money_amount(value, currency)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def allocation_total(db, principal, account_id, exclude_goal=None):
    return sum(
        (
            Decimal(item.payload["amount"])
            for item in scoped_items(db, principal, "financial_allocation")
            if item.payload["account_id"] == account_id and item.payload["goal_id"] != exclude_goal
        ),
        Decimal(0),
    )


def account_view(db, principal, account):
    payload = account.payload
    statement = payload.get("balance_statement")
    allocated = allocation_total(db, principal, account.id)
    currency = payload["currency"]
    balance = Decimal(statement["amount"]) if statement else None
    unavailable = {
        "status": "unavailable",
        "reason": (
            "Dated balance statements and transaction imports do not establish "
            "complete current holdings or investment returns."
        ),
    }
    return {
        "id": account.id,
        "label": account.title,
        **payload,
        "balance_statement": statement,
        "allocated": amount_text(allocated, currency),
        "unallocated": amount_text(balance - allocated, currency) if balance is not None else None,
        "holdings": unavailable,
        "returns": unavailable,
        "balance_status": "dated_caregiver_verified_statement" if statement else "unavailable",
    }


class BalanceStatement(BaseModel):
    amount: str
    as_of: date
    note: str = Field(min_length=5, max_length=1000)

    @field_validator("as_of")
    @classmethod
    def date_not_future(cls, value):
        if value > date.today():
            raise ValueError("A verified statement cannot have a future date.")
        return value


class FinancialAccountInput(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    purpose: Purpose
    currency: str
    statement: BalanceStatement | None = None
    share_with_child_id: str | None = None
    child_summary: str = Field(default="", max_length=1000)
    share_balance: bool = False


class FinancialAccountPatch(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=200)
    statement: BalanceStatement | None = None
    share_with_child_id: str | None = None
    child_summary: str | None = Field(default=None, max_length=1000)
    share_balance: bool | None = None


def statement_payload(statement, currency, principal):
    amount = checked_amount(statement.amount, currency)
    return {
        "amount": amount_text(amount, currency),
        "as_of": statement.as_of.isoformat(),
        "note": statement.note,
        "source": "caregiver_verified",
        "verified_by": principal.caregiver_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/caregiver/money/accounts")
def accounts(db: DB, principal: ReadFinance):
    return {
        "items": [
            account_view(db, principal, item) for item in scoped_items(db, principal, "financial_account")
        ]
    }


@router.post("/caregiver/money/accounts", status_code=201)
def create_account(data: FinancialAccountInput, db: DB, principal: WriteFinance):
    checked_amount("0", data.currency)
    if data.share_with_child_id:
        authorize_child(db, principal, data.share_with_child_id)
    payload = data.model_dump(exclude={"label", "statement"})
    statement = statement_payload(data.statement, data.currency, principal) if data.statement else None
    payload.update({"balance_statement": statement, "statements": [statement] if statement else []})
    item = Item(
        household_id=principal.household_id, kind="financial_account", title=data.label, payload=payload
    )
    db.add(item)
    db.commit()
    return account_view(db, principal, item)


@router.patch("/caregiver/money/accounts/{id}")
def update_account(id: str, data: FinancialAccountPatch, db: DB, principal: WriteFinance):
    lock_household(db, principal)
    item = financial_item(db, principal, id, "financial_account", lock=True)
    payload = dict(item.payload)
    if data.statement is not None:
        statement = statement_payload(data.statement, payload["currency"], principal)
        if Decimal(statement["amount"]) < allocation_total(db, principal, item.id):
            raise HTTPException(
                409, "Reduce or release existing allocations before lowering this verified balance."
            )
        payload["balance_statement"] = statement
        payload["statements"] = [*payload.get("statements", []), statement]
    updates = data.model_dump(exclude_unset=True, exclude={"label", "statement"})
    if updates.get("share_with_child_id"):
        authorize_child(db, principal, updates["share_with_child_id"])
    payload.update(updates)
    if data.label is not None:
        item.title = data.label
    item.payload = payload
    db.commit()
    return account_view(db, principal, item)


class FinancialGoalInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    purpose: Purpose
    currency: str
    target_amount: str
    target_date: date
    child_id: str | None = None


@router.get("/caregiver/money/goals")
def goals(db: DB, principal: ReadFinance):
    allocations = scoped_items(db, principal, "financial_allocation")
    return {
        "items": [
            {
                "id": item.id,
                "title": item.title,
                **item.payload,
                "allocated": amount_text(
                    sum(
                        (
                            Decimal(row.payload["amount"])
                            for row in allocations
                            if row.payload["goal_id"] == item.id
                        ),
                        Decimal(0),
                    ),
                    item.payload["currency"],
                ),
            }
            for item in scoped_items(db, principal, "financial_goal")
        ]
    }


@router.post("/caregiver/money/goals", status_code=201)
def create_goal(data: FinancialGoalInput, db: DB, principal: WriteFinance):
    amount = checked_amount(data.target_amount, data.currency)
    if amount <= 0:
        raise HTTPException(422, "A financial goal needs a positive target amount.")
    if data.child_id:
        authorize_child(db, principal, data.child_id)
    item = Item(
        household_id=principal.household_id,
        child_id=data.child_id,
        kind="financial_goal",
        title=data.title,
        payload={
            "purpose": data.purpose,
            "currency": data.currency,
            "target_amount": amount_text(amount, data.currency),
            "target_date": data.target_date.isoformat(),
        },
    )
    db.add(item)
    db.commit()
    return {
        "id": item.id,
        "title": item.title,
        **item.payload,
        "allocated": amount_text(Decimal(0), data.currency),
    }


class FinancialAllocationInput(BaseModel):
    account_id: str
    goal_id: str
    amount: str


def allocate_funds(db, principal, account_id, goal_id, amount):
    lock_household(db, principal)
    account = financial_item(db, principal, account_id, "financial_account", lock=True)
    goal = financial_item(db, principal, goal_id, "financial_goal", lock=True)
    statement = account.payload.get("balance_statement")
    try:
        value = validate_allocation(
            account_purpose=account.payload["purpose"],
            goal_purpose=goal.payload["purpose"],
            account_currency=account.payload["currency"],
            goal_currency=goal.payload["currency"],
            verified_balance=statement["amount"] if statement else None,
            allocated_other=str(allocation_total(db, principal, account.id, exclude_goal=goal.id)),
            new_amount=amount,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    existing = next(
        (
            row
            for row in scoped_items(db, principal, "financial_allocation")
            if row.payload["account_id"] == account.id and row.payload["goal_id"] == goal.id
        ),
        None,
    )
    payload = {
        "account_id": account.id,
        "goal_id": goal.id,
        "currency": account.payload["currency"],
        "amount": amount_text(value, account.payload["currency"]),
        "set_by": principal.caregiver_id,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if existing:
        existing.payload = payload
    else:
        existing = Item(
            household_id=principal.household_id,
            kind="financial_allocation",
            title=f"{account.title} → {goal.title}",
            payload=payload,
        )
        db.add(existing)
    db.flush()
    return {"id": existing.id, **payload, "note": "Planning allocation only; no money was transferred."}


@router.get("/caregiver/money/allocations")
def allocations(db: DB, principal: ReadFinance):
    return {
        "items": [
            {"id": item.id, "title": item.title, **item.payload}
            for item in scoped_items(db, principal, "financial_allocation")
        ]
    }


@router.post("/caregiver/money/allocations")
def allocate(data: FinancialAllocationInput, db: DB, principal: WriteFinance):
    result = allocate_funds(db, principal, data.account_id, data.goal_id, data.amount)
    db.commit()
    return result


class EducationProjectionInput(BaseModel):
    annual_cost: str
    currency: str
    program_years: int = Field(ge=1, le=12)
    expected_start_date: date
    source_date: date
    annual_growth: str
    annual_inflation: str
    starting_balance: str = "0"
    contribution_timing: Literal["start_of_month", "end_of_month"] = "end_of_month"


def projection_result(data):
    try:
        return education_projection(**data.model_dump())
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/caregiver/money/education-projection")
def project_education(data: EducationProjectionInput, principal: ReadFinance):
    return projection_result(data)


class EducationPlanInput(EducationProjectionInput):
    title: str = Field(min_length=1, max_length=200)
    path: str = Field(min_length=1, max_length=200)
    institution: str = Field(default="Not chosen", max_length=200)
    region: str = Field(max_length=100)
    source_note: str = Field(min_length=5, max_length=2000)
    child_id: str | None = None


@router.get("/caregiver/money/education-plans")
def education_plans(db: DB, principal: ReadFinance):
    return {
        "items": [
            {"id": item.id, "title": item.title, **item.payload}
            for item in scoped_items(db, principal, "education_plan")
        ]
    }


@router.post("/caregiver/money/education-plans", status_code=201)
def save_education(data: EducationPlanInput, db: DB, principal: WriteFinance):
    if data.child_id:
        authorize_child(db, principal, data.child_id)
    input_fields = data.model_dump(include=set(EducationProjectionInput.model_fields))
    result = projection_result(EducationProjectionInput(**input_fields))
    payload = {
        **data.model_dump(mode="json", exclude={"title", "child_id"}),
        "scenario": result,
        "source_kind": "caregiver_supplied_estimate",
        "recorded_by": principal.caregiver_id,
    }
    item = Item(
        household_id=principal.household_id,
        child_id=data.child_id,
        kind="education_plan",
        title=data.title,
        payload=payload,
    )
    db.add(item)
    db.commit()
    return {"id": item.id, "title": item.title, **payload}


@router.get("/money/summary")
def child_summary(db: DB, principal=Depends(require_module("money"))):
    if principal.role != "child" or not principal.child_id:
        raise HTTPException(403, "A child-scoped session is required.")
    result = []
    for item in scoped_items(db, principal, "financial_account"):
        payload = item.payload
        if payload.get("share_with_child_id") != principal.child_id:
            continue
        record = {
            "id": item.id,
            "title": item.title,
            "purpose": payload["purpose"],
            "summary": payload.get("child_summary", ""),
        }
        if payload.get("share_balance") and payload.get("balance_statement"):
            statement = payload["balance_statement"]
            record["balance"] = {
                "amount": statement["amount"],
                "currency": payload["currency"],
                "as_of": statement["as_of"],
                "source": "caregiver_verified",
            }
        result.append(record)
    return {"items": result}
