# Settlement Desk: Review Lab

A sample-only Streamlit front end for the existing Settlement Desk 0.2.0 Python engine. No uploads, live payments, bank integration, accounts, transaction changes or private data. The app runs the same engine as the CLI.

## Try it in one minute

1. Start on **Daily close / Dec 5**. KSh 2,170.00 posted gross includes KSh 2,120.00 matched and KSh 50.00 still unassigned. Trace sale C to the original sales row and its KSh 300.00 settlement against KSh 500.00 expected.
2. Move the cutoff to **Dec 6**. Sale D goes from pending to exact; payout EV05 enters the inclusive cutoff. This affects posted gross, not the unrelated shortfall.
3. Choose **Ambiguous reference**. PAY-9 is held even though KSh 450.00 equals one of the two candidate sales. Both candidates share store, currency and reference `000009`; amount alone is not evidence. Trace PAY-9 to line 2 in the settlement file and both candidate source rows.
4. Download the exception queue. The bytes are the same format as the engine's CLI output for the same fixture and date. All amounts in the CSV are in minor units. To preserve leading zeros in raw fixture references, import reference columns as text.

## Local use and tests

From `settlement-desk/` on Python 3.12 (the verified runtime), in an isolated virtual environment:

```sh
python -m pip install -r requirements.txt
python -m streamlit run review_lab.py
python -m unittest discover -s tests -t .
python -m unittest discover -s ui_tests
```

The last two commands cover the original engine suite and the demo interactions (cutoff, source trace, ambiguous key, and byte parity with the CLI export). No new engine rules were added.

## Deployment

If this branch is approved for deployment, configure Streamlit Community Cloud with repository `CatherineMuigai/catherinemuigai.github.io`, this branch, main file path `settlement-desk/review_lab.py`, and Python 3.12. The dependency file is adjacent to the main file. Before linking from the portfolio, verify both sample workflows and the downloaded CSV in the deployed app. This is code on a review branch, not a deployed app.

The case study remains a useful fallback if Streamlit is asleep. The engine's checks confirm the fictional files are reconciled according to the declared rules; they do not validate real data or prove that any money reached a bank.
