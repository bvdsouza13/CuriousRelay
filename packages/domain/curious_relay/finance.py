"""Deterministic educational calculations; never infer balances from transactions."""

import csv
import hashlib
import io
import json
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext

from .money import amount_text, money_amount


def preview_csv(data: bytes) -> dict:
    if len(data) > 5_000_000:
        raise ValueError("CSV exceeds 5 MB.")
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    expected = {"date", "type", "symbol", "quantity", "amount", "currency"}
    if set(reader.fieldnames or []) != expected:
        raise ValueError("Supported columns: date,type,symbol,quantity,amount,currency.")
    rows, seen = [], set()
    for index, row in enumerate(reader, start=2):
        status, reason = "valid", ""
        malformed = None in row or any(v is None for v in row.values())
        # Normalize malformed DictReader keys before hashing/reporting; never drop a row silently.
        row = {str(k) if k is not None else "_extra_columns": v for k, v in row.items()}
        fingerprint = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
        try:
            if malformed:
                raise ValueError()
            date.fromisoformat(row["date"])
            amount = Decimal(row["amount"])
            if not amount.is_finite() or len(row["currency"]) != 3 or not row["currency"].isupper():
                raise ValueError()
            if row["type"] in {"buy", "sell", "holding"}:
                quantity = Decimal(row["quantity"])
                if not row["symbol"] or not quantity.is_finite() or quantity < 0:
                    raise ValueError()
        except (ValueError, InvalidOperation, TypeError):
            status, reason = "invalid", "Invalid date, number, currency or required security fields."
        required = ["date", "type", "amount", "currency"]
        if row.get("type") in {"buy", "sell", "holding"}:
            required += ["symbol", "quantity"]
        if not malformed and any(not row.get(field) for field in required):
            status, reason = "incomplete", "Required fields are missing; this row will not be imported."
        if status == "valid" and row["type"] not in {
            "buy",
            "sell",
            "deposit",
            "withdrawal",
            "dividend",
            "fee",
            "holding",
            "balance",
        }:
            status, reason = "unsupported", "Unsupported record type."
        if status == "valid" and fingerprint in seen:
            status, reason = "duplicate", "Identical row already appears in this file."
        seen.add(fingerprint)
        rows.append(
            {"line": index, "status": status, "reason": reason, "data": row, "fingerprint": fingerprint}
        )
    return {
        "rows": rows,
        "hash": hashlib.sha256(data).hexdigest(),
        "current_holdings": None,
        "performance": None,
        "message": "Transactions alone do not establish current holdings or returns.",
    }


def project_savings(
    starting_balance: str,
    monthly_contribution: str,
    years: int,
    annual_growth: str,
    annual_inflation: str,
    currency: str,
) -> dict:
    if not currency or len(currency) != 3 or not currency.isupper() or not 0 <= years <= 100:
        raise ValueError("Use a three-letter currency and a horizon from 0 to 100 years.")
    start, contribution, growth, inflation = map(
        Decimal, (starting_balance, monthly_contribution, annual_growth, annual_inflation)
    )
    start, contribution = (
        money_amount(starting_balance, currency),
        money_amount(monthly_contribution, currency),
    )
    if not all(v.is_finite() for v in (start, contribution, growth, inflation)):
        raise ValueError("Amounts and rates must be finite.")
    if min(start, contribution) < 0 or not -1 < growth <= 1 or not -1 < inflation <= 1:
        raise ValueError("Invalid amount or annual rate; rates are decimal fractions.")
    with localcontext() as ctx:
        ctx.prec = 36
        monthly_rate = (1 + growth) ** (Decimal(1) / 12) - 1
        balance = start
        for _ in range(years * 12):
            balance = balance * (1 + monthly_rate) + contribution
        return {
            "nominal_balance": amount_text(balance, currency),
            "real_balance": amount_text(balance / (1 + inflation) ** years, currency),
            "total_contributions": amount_text(start + contribution * years * 12, currency),
            "currency": currency,
            "assumptions": {
                "annual_growth": str(growth),
                "annual_inflation": str(inflation),
                "contribution_timing": "end_of_month",
                "years": years,
                "guaranteed": False,
            },
        }
