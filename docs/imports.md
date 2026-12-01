# Imports and financial assumptions

No existing AJ installation was supplied or modified. The owner chose a new synthetic installation. Future real-family migration requires a concrete source-to-target mapping, preview, backup, recovery exercise and owner approval; do not treat this app's empty-database migrations as authorization to migrate existing data.

## Canonical CSV v1

The implemented financial adapter accepts UTF-8 (optional BOM) CSV, up to 5 MB, with exactly these columns in any order:

```csv
date,type,symbol,quantity,amount,currency
2026-01-01,deposit,,,100.00,USD
2026-01-02,buy,EXAMPLE,2,20.00,USD
```

This is a fictional format example, not an investment recommendation. Dates are ISO calendar dates; numbers are exact decimals without currency signs or separators. Supported record types: buy, sell, deposit, withdrawal, dividend, fee, holding and balance. Security records require symbol and nonnegative quantity. Required missing fields are reported as incomplete; malformed dates/numbers/columns as invalid; unknown types as unsupported; repeated normalized record fingerprints as duplicates. Every input row remains in the preview report.

A private original file is retained separately from normalized records. Apply requires the exact preview hash. Repeated files and cross-file duplicate records are checked, including again under a household lock at apply. Only valid rows are imported. No brokerage-specific or 529-specific parser is implemented. Do not relabel arbitrary brokerage exports as this canonical format without an explicit reviewed mapping.

Transactions and arbitrary holding rows do not establish complete current positions, market values or investment returns. Those reports honestly remain unavailable. Account balances require dated caregiver-verified statements, which retain source notes and history. No market feeds or exchange rates are assumed. Children receive only explicitly shared summaries; balance sharing is a separate choice.

## Planning calculations

Money calculations use Python Decimal, explicit supported currencies and their minor-unit precision. Supported: USD, CAD, EUR, GBP, AUD, NZD, CHF, INR and JPY. No automatic foreign exchange. Allocations lock the household, respect account/goal currency, prevent aggregate allocation above a verified balance, and prohibit assigning education-designated assets to general spending goals.

Savings scenarios use end-of-month contributions, an effective annual growth rate converted to its monthly equivalent, and explicit inflation assumptions. Education scenarios project each program year's caregiver-supplied annual cost, inflation-adjusted from its source date, and estimate contributions to fund the full program by the start date. They make no assumption about investment growth during study, taxes, fees, scholarships, financial aid or transfers. Costs are estimates; no official institution-cost source was fetched or verified. Saved plans retain source note/date, path, institution, dates and assumptions. Scenarios are not guarantees or personalized investment advice.
