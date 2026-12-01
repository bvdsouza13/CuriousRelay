"""Financial planning tests use exact decimals and isolated real PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal

import pytest
from curious_relay.money import education_projection, money_amount, validate_allocation
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_currency_precision_and_nonfinite_values():
    assert money_amount("12.30", "USD") == Decimal("12.30")
    assert money_amount("120", "JPY") == Decimal("120")
    for value, currency in [
        ("NaN", "USD"),
        ("Infinity", "USD"),
        ("-1", "USD"),
        ("1.001", "USD"),
        ("1.5", "JPY"),
        ("1", "XYZ"),
    ]:
        with pytest.raises(ValueError):
            money_amount(value, currency)


def test_education_full_program_cost_and_zero_growth_contributions():
    value = education_projection(
        annual_cost="12000",
        currency="USD",
        program_years=4,
        expected_start_date=date(2028, 1, 1),
        source_date=date(2026, 1, 1),
        as_of=date(2026, 1, 1),
        annual_growth="0",
        annual_inflation="0",
        starting_balance="0",
    )
    assert value["full_program_cost"] == "48000.00"
    assert value["monthly_required"] == "2000.00"
    assert value["yearly_required"] == "24000.00"
    assert len(value["program_years"]) == 4
    assert value["assumptions"]["source_kind"] == "caregiver_supplied_estimate"
    assert value["assumptions"]["guaranteed"] is False


def test_inflation_applies_to_each_program_year_and_contribution_timing_is_explicit():
    base = dict(
        annual_cost="100",
        currency="USD",
        program_years=2,
        expected_start_date=date(2027, 1, 1),
        source_date=date(2026, 1, 1),
        as_of=date(2026, 1, 1),
        annual_growth="0.10",
        annual_inflation="0.10",
        starting_balance="0",
    )
    end = education_projection(**base)
    start = education_projection(**base, contribution_timing="start_of_month")
    assert Decimal(end["program_years"][1]["cost"]) > Decimal(end["program_years"][0]["cost"])
    assert Decimal(start["monthly_required"]) < Decimal(end["monthly_required"])
    assert end["assumptions"]["contribution_timing"] == "end_of_month"


def test_immediate_shortfall_and_negative_growth_are_honest():
    value = education_projection(
        annual_cost="1000",
        currency="USD",
        program_years=1,
        expected_start_date=date(2026, 1, 1),
        source_date=date(2026, 1, 1),
        as_of=date(2026, 1, 1),
        annual_growth="-0.05",
        annual_inflation="0",
        starting_balance="100",
    )
    assert value["monthly_required"] is None
    assert value["immediate_shortfall"] == "900.00"
    assert value["months_to_start"] == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"goal_currency": "EUR"},
        {"account_purpose": "education", "goal_purpose": "general"},
        {"new_amount": "80", "allocated_other": "30"},
        {"verified_balance": None},
    ],
)
def test_allocations_reject_currency_restrictions_overallocation_and_unverified_balance(changes):
    args = dict(
        account_purpose="general",
        goal_purpose="education",
        account_currency="USD",
        goal_currency="USD",
        verified_balance="100",
        allocated_other="20",
        new_amount="50",
    )
    args.update(changes)
    with pytest.raises(ValueError):
        validate_allocation(**args)


@pytest.fixture
def money_authenticated(authenticated, app):
    from curious_relay.api_money import router

    if "/api/caregiver/money/accounts" not in app.openapi()["paths"]:
        app.include_router(router, prefix="/api")
    return authenticated


def create_account(client, headers, purpose="general", amount="100.00", currency="USD"):
    response = client.post(
        "/api/caregiver/money/accounts",
        headers=headers,
        json={
            "label": "Synthetic savings",
            "purpose": purpose,
            "currency": currency,
            "statement": {
                "amount": amount,
                "as_of": "2026-01-01",
                "note": "Synthetic caregiver-verified test statement",
            },
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_goal(client, headers, purpose="general", currency="USD"):
    response = client.post(
        "/api/caregiver/money/goals",
        headers=headers,
        json={
            "title": "Synthetic plan",
            "purpose": purpose,
            "currency": currency,
            "target_amount": "100.00",
            "target_date": "2030-01-01",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_account_summary_never_infers_holdings_or_returns_and_rejects_child_access(money_authenticated):
    client, headers = money_authenticated
    account = create_account(client, headers)
    assert account["balance_statement"]["source"] == "caregiver_verified"
    assert account["holdings"]["status"] == "unavailable"
    assert account["returns"]["status"] == "unavailable"
    profile = client.post("/api/children", headers=headers, json={"display_name": "Synthetic child"}).json()
    assert (
        client.post("/api/auth/child", headers=headers, json={"child_id": profile["id"]}).status_code == 200
    )
    assert client.get("/api/caregiver/money/accounts").status_code == 403
    assert client.get("/api/money/summary").status_code == 403


def test_allocation_update_does_not_double_count_and_balance_cannot_undercut_allocations(money_authenticated):
    client, headers = money_authenticated
    account = create_account(client, headers)
    goal = create_goal(client, headers)
    body = {"account_id": account["id"], "goal_id": goal["id"], "amount": "80.00"}
    first = client.post("/api/caregiver/money/allocations", headers=headers, json=body)
    assert first.status_code == 200, first.text
    second = client.post("/api/caregiver/money/allocations", headers=headers, json=body)
    assert second.json()["id"] == first.json()["id"]
    summary = client.get("/api/caregiver/money/accounts").json()["items"][0]
    assert summary["allocated"] == "80.00" and summary["unallocated"] == "20.00"
    response = client.patch(
        f"/api/caregiver/money/accounts/{account['id']}",
        headers=headers,
        json={"statement": {"amount": "70.00", "as_of": "2026-02-01", "note": "New synthetic statement"}},
    )
    assert response.status_code == 409, response.text
    assert len(client.get("/api/caregiver/money/accounts").json()["items"][0]["statements"]) == 1


def test_household_scope_prevents_foreign_account_allocation(money_authenticated, db, owner):
    from curious_relay.models.application import Item
    from curious_relay.models.identity import Household

    client, headers = money_authenticated
    goal = create_goal(client, headers)
    foreign = Household(display_name="Other synthetic household", demo=True)
    db.add(foreign)
    db.flush()
    account = Item(
        household_id=foreign.id,
        kind="financial_account",
        title="Other account",
        payload={
            "purpose": "general",
            "currency": "USD",
            "balance_statement": {"amount": "100", "as_of": "2026-01-01", "source": "caregiver_verified"},
        },
    )
    db.add(account)
    db.commit()
    response = client.post(
        "/api/caregiver/money/allocations",
        headers=headers,
        json={"account_id": account.id, "goal_id": goal["id"], "amount": "10"},
    )
    assert response.status_code == 404


def test_concurrent_allocations_cannot_overdraw_the_verified_account(money_authenticated, settings):
    from curious_relay.api_money import allocate_funds
    from curious_relay.auth import Principal
    from curious_relay.models.application import Item
    from sqlalchemy import create_engine

    client, headers = money_authenticated
    account = create_account(client, headers)
    goals = [create_goal(client, headers) for _ in range(2)]
    principal = Principal(**client.get("/api/me").json()["principal"])
    engine = create_engine(settings.database_url)

    def allocate(goal):
        with Session(engine) as session:
            try:
                value = allocate_funds(session, principal, account["id"], goal["id"], "80")
                session.commit()
                return value["amount"]
            except Exception:
                session.rollback()
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(allocate, goals))
    assert sorted(results) == ["80.00", "rejected"]
    with Session(engine) as session:
        allocations = list(session.scalars(select(Item).where(Item.kind == "financial_allocation")))
        assert sum(Decimal(row.payload["amount"]) for row in allocations) == Decimal("80.00")
    engine.dispose()


def test_child_summary_requires_explicit_profile_sharing_and_hides_statement_notes(
    money_authenticated, credentials
):
    client, headers = money_authenticated
    current = client.get("/api/me").json()
    modules = {**current["household"]["modules"], "money": True}
    assert client.patch("/api/settings", headers=headers, json={"modules": modules}).status_code == 200
    children = []
    for name in ["First child", "Sibling"]:
        result = client.post(
            "/api/children", headers=headers, json={"display_name": name, "modules": modules}
        )
        assert result.status_code == 201
        children.append(result.json())
    account = create_account(client, headers)
    changed = client.patch(
        f"/api/caregiver/money/accounts/{account['id']}",
        headers=headers,
        json={
            "share_with_child_id": children[0]["id"],
            "child_summary": "A family-approved saving goal.",
            "share_balance": False,
        },
    )
    assert changed.status_code == 200
    client.post("/api/auth/child", headers=headers, json={"child_id": children[1]["id"]})
    assert client.get("/api/money/summary").json() == {"items": []}
    client.post("/api/auth/reauth", headers=headers, json=credentials)
    client.post("/api/auth/child", headers=headers, json={"child_id": children[0]["id"]})
    summary = client.get("/api/money/summary").json()["items"][0]
    assert summary["summary"] == "A family-approved saving goal."
    assert "balance" not in summary and "statements" not in summary and "note" not in summary
