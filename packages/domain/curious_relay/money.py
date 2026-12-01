"""Exact-decimal planning scenarios; no market prices, holdings inference, or advice."""

from datetime import date
from decimal import ROUND_CEILING, ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext

# Deliberately bounded formatting support, not a claim to all ISO currencies.
CURRENCY_DECIMALS = {"USD": 2, "CAD": 2, "EUR": 2, "GBP": 2, "AUD": 2, "NZD": 2, "CHF": 2, "INR": 2, "JPY": 0}


def quantum(currency: str) -> Decimal:
    if currency not in CURRENCY_DECIMALS:
        raise ValueError("Supported currencies: " + ", ".join(CURRENCY_DECIMALS))
    return Decimal(1).scaleb(-CURRENCY_DECIMALS[currency])


def money_amount(value: str, currency: str) -> Decimal:
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Enter an exact monetary amount.") from exc
    step = quantum(currency)
    if not amount.is_finite() or amount < 0 or amount > Decimal("1000000000000000"):
        raise ValueError("Amounts must be finite, nonnegative, and within the supported range.")
    if amount != amount.quantize(step):
        raise ValueError("The amount has more fractional digits than this currency supports.")
    return amount.quantize(step)


def amount_text(value: Decimal, currency: str, *, ceiling: bool = False) -> str:
    return str(value.quantize(quantum(currency), rounding=ROUND_CEILING if ceiling else ROUND_HALF_EVEN))


def rate(value: str) -> Decimal:
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Rates must be decimal fractions, such as 0.03 for 3%.") from exc
    if not number.is_finite() or not Decimal("-1") < number <= Decimal("1"):
        raise ValueError("Annual rates must be finite and greater than -1 and no greater than 1.")
    return number


def validate_allocation(
    *,
    account_purpose: str,
    goal_purpose: str,
    account_currency: str,
    goal_currency: str,
    verified_balance: str | None,
    allocated_other: str,
    new_amount: str,
) -> Decimal:
    if account_currency != goal_currency:
        raise ValueError("Account and goal currencies must match; no exchange rate is assumed.")
    if account_purpose == "education" and goal_purpose != "education":
        raise ValueError("Education-designated assets cannot be allocated to a general savings goal.")
    if verified_balance is None:
        raise ValueError("Add a dated caregiver-verified balance before allocating this account.")
    balance = money_amount(verified_balance, account_currency)
    other = money_amount(allocated_other, account_currency)
    amount = money_amount(new_amount, account_currency)
    if other + amount > balance:
        raise ValueError("Total allocations would exceed the dated verified balance.")
    return amount


def education_projection(
    *,
    annual_cost: str,
    currency: str,
    program_years: int,
    expected_start_date: date,
    source_date: date,
    annual_growth: str,
    annual_inflation: str,
    starting_balance: str = "0",
    contribution_timing: str = "end_of_month",
    as_of: date | None = None,
) -> dict:
    """Fund all projected program-year costs by the start date, conservatively.

    Uses annual effective growth converted to a monthly effective rate. Payments
    occur at the chosen month boundary. No growth during study, investment fees,
    taxes, grants, or transfers are assumed. Input costs are caregiver estimates.
    """
    as_of = as_of or date.today()
    if not 1 <= program_years <= 12 or expected_start_date < as_of or source_date > as_of:
        raise ValueError(
            "Use 1–12 program years, a present/future start, and a dated cost source no later than today."
        )
    months = (expected_start_date.year - as_of.year) * 12 + expected_start_date.month - as_of.month
    if expected_start_date.day < as_of.day:
        months -= 1
    months = max(0, months)
    if months > 720 or (as_of - source_date).days > 36525:
        raise ValueError("The supported start horizon is 60 years; source dates must be within 100 years.")
    if contribution_timing not in {"start_of_month", "end_of_month"}:
        raise ValueError("Choose start_of_month or end_of_month contributions.")
    cost, balance = money_amount(annual_cost, currency), money_amount(starting_balance, currency)
    growth, inflation = rate(annual_growth), rate(annual_inflation)
    with localcontext() as context:
        context.prec = 44
        source_horizon = Decimal((expected_start_date - source_date).days) / Decimal("365.2425")
        yearly_costs = [cost * (1 + inflation) ** (source_horizon + year) for year in range(program_years)]
        total = sum(yearly_costs, Decimal(0))
        monthly_rate = (1 + growth) ** (Decimal(1) / 12) - 1
        grown_balance = balance * (1 + monthly_rate) ** months
        gap = max(Decimal(0), total - grown_balance)
        contribution = None
        if months:
            factor = (
                Decimal(months) if monthly_rate == 0 else ((1 + monthly_rate) ** months - 1) / monthly_rate
            )
            if contribution_timing == "start_of_month":
                factor *= 1 + monthly_rate
            contribution = gap / factor
        elif gap == 0:
            contribution = Decimal(0)
        monthly = (
            Decimal(amount_text(contribution, currency, ceiling=True)) if contribution is not None else None
        )
        return {
            "currency": currency,
            "as_of": as_of.isoformat(),
            "expected_start_date": expected_start_date.isoformat(),
            "months_to_start": months,
            "full_program_cost": amount_text(total, currency),
            "projected_starting_balance": amount_text(grown_balance, currency),
            "monthly_required": str(monthly) if monthly is not None else None,
            "yearly_required": amount_text(monthly * 12, currency) if monthly is not None else None,
            "immediate_shortfall": amount_text(gap, currency) if months == 0 else None,
            "program_years": [
                {"year": year + 1, "cost": amount_text(value, currency)}
                for year, value in enumerate(yearly_costs)
            ],
            "assumptions": {
                "annual_growth": str(growth),
                "annual_inflation": str(inflation),
                "contribution_timing": contribution_timing,
                "cost_source_date": source_date.isoformat(),
                "source_kind": "caregiver_supplied_estimate",
                "funding_target": "full_program_cost_funded_at_start",
                "inflation_year_basis": "actual_days_divided_by_365.2425",
                "growth_during_study": "not_assumed",
                "taxes_fees_grants": "not_included",
                "guaranteed": False,
            },
        }
