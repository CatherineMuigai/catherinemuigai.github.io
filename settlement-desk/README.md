# Settlement Desk

Reconciles a fictional shop's till (`sales.csv`) against an independent mobile-money-style
settlement export (`settlements.csv`). Explains fees, split payments, timing and real shortfalls,
with a traceable row for every input. All data is fictional. Python 3 standard library only.

Not a recovery tool. It never claims cash was recovered. It sorts rows into states a human can check.

## Run it (Windows PowerShell, from this folder)

    py -3 -m settlement_desk --sales fixtures/baseline/sales.csv --settlements fixtures/baseline/settlements.csv --as-of 2026-12-05 --out out/dec5
    py -3 -m unittest discover -s tests -t .

`--as-of` is a required Africa/Nairobi calendar date, inclusive. `--grace-days` defaults to 2.
Exit code 0 ok, 2 bad input, 3 an internal check failed.

## Outputs (written to --out)

| file | what it holds |
|---|---|
| decisions.csv | one row per input row (sales then events, in file order) with scope, disposition, reason codes, linked IDs, amounts, plain-English explanation, source file and source row |
| links.csv | one row per allocation: event to sale. An event appears at most once. A sale can have many events |
| exceptions.csv | rows a person should look at: shortfalls, overpayments, orphans, held events, quarantined rows, reversals |
| summary.json | totals, counts, excluded and quarantined rows kept apart from posted totals, input hashes, check results, precedence |

Open CSVs in Excel with Data > From Text/CSV and set payment_ref to Text, or Excel will strip leading zeros.
The files themselves keep them.

## Rules

- Money is integer cents. Dates are ISO `YYYY-MM-DD`. Cutoff is inclusive.
- Key = store + currency + payment_ref. Trim and uppercase only. `007` is not `7`, `A-01` is not `A01`.
- Amount is never used to decide a match.
- One event can match only one sale. One sale can have many events.
- Match is on gross. Fees explain the gap to net, they do not create a shortfall.
- Overpayments are reported on their own and never subtracted from shortfalls.
- Reversals are out of scope. A negative gross, or an optional `event_type` column saying
  reversal/refund/chargeback, is flagged and left out of every total.

## Precedence when rules overlap

1. Quarantine: malformed row, missing ID, or an ID on more than one row (all copies).
2. Excluded reversal.
3. Quarantine: any other validation failure (blank store/currency/reference, non-ISO date, non-integer amount,
   gross <= 0, fee < 0, net < 0, gross != net + fee).
4. Excluded by cutoff: event posted after as-of, or sale dated after as-of.
5. Orphan: no sale row of any kind has this key.
6. Held, quarantined sale: key also belongs to a quarantined sale.
7. Held, ambiguous key: key belongs to more than one valid sale.
8. Held, timing anomaly: the only matching sale is dated after as-of.
9. Matched: exactly one valid in-scope sale.

Sale state after allocation: needs_review if its key is shared by more than one sale row, else
pending or overdue_unmatched when nothing matched (overdue when as-of is after sale_date + grace),
else partial, exact or overpaid.

## Checks the engine runs on itself

valid gross = net + fees. valid gross = matched + orphan + held. No event allocated twice.
Every in-scope event has one disposition. Sale totals add up by state. Every input row has one decision.
Input files hash the same before and after the run.

## Two real limits

1. It is only as good as the reference. A customer paying with a typo, or a reference with a dropped
   zero, shows up as an overdue sale and an orphan event side by side. The engine will not pair them
   by amount, so a person has to.
2. It checks that the two files agree with each other, not that money reached a bank. Fees are only
   checked as gross = net + fee, not against a fee schedule. Reversals are flagged but not processed,
   so a refunded sale can still look exact.

## Where to change things

- Grace default and CLI flags: `settlement_desk/cli.py`
- Validation codes, reversal words, precedence: `settlement_desk/engine.py`
  (`REVERSAL_TYPES`, `build_sales`, `build_events`, `match_events`, `apply_sale_states`)


**Release 0.2.0:** This engine rejects mixed-currency batches before publishing totals. See [release notes and benchmark results](RELEASE.md).
