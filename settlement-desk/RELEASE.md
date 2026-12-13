# Settlement Desk 0.2.0

A fictional till-to-payout reconciliation project, not a live financial system. See the portfolio case study, the README and docs/WALKTHROUGH.md.

- The Python CLI rejects mixed-currency inputs before publishing totals and labels the single currency in summary.json. An original diagnostic in benchmark-results records the problem in version 0.1.0; it is not a result from this version.
- 50 unit tests passed on Linux/Python 3.12. Two fixed-seed all-KES runs covered 12,788 sales and 13,553 settlement rows. An independent generator supplied expected outcomes, including clean rows and planted mistakes. All 26,341 decisions, 9,731 expected allocation rows and 7,287 expected exceptions agreed. Deliberately changing one link in an output copy was detected.
- No money was recovered, no bank was contacted, and no Windows or provider export was verified. Run only with synthetic data.

## Reproduce

1. From the settlement-desk folder run `python -m unittest discover -s tests -t .`
2. Run `python -m settlement_desk --sales fixtures/baseline/sales.csv --settlements fixtures/baseline/settlements.csv --as-of 2026-12-05 --out out/dec5`
3. Run `python stress_test.py --out bench/seed17 --seed 17 --blocks 10000` or use seed 43 with 1500 blocks. Read score.json. Per-case results are in benchmark-results. On Windows use `py -3` if that is your installed launcher.

First engine built with Claude's assistance. Independent benchmark and release guard developed with Dot's assistance.
