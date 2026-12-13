"""Interactive, fictional-only front end for Settlement Desk 0.2.0."""
from datetime import date
from pathlib import Path
import csv
import io

import streamlit as st
from settlement_desk import ENGINE_VERSION, reconcile
from settlement_desk.engine import EXCEPTION_COLUMNS

BASE = Path(__file__).resolve().parent / "fixtures"
D5 = date(2026, 12, 5)
D6 = date(2026, 12, 6)
SCENARIOS = {"Daily close": "baseline", "Ambiguous reference": "ambiguous-demo"}
FOCUS = {"Daily close": "C", "Ambiguous reference": "PAY-9"}


def money(minor):
    return f"KSh {int(minor)/100:,.2f}" if str(minor) else "—"


def file_rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def export_exceptions(exceptions):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=EXCEPTION_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(exceptions)
    return output.getvalue().encode("utf-8")


@st.cache_data(show_spinner=False)
def process(scenario, cutoff):
    folder = BASE / SCENARIOS[scenario]
    sales, settlements = folder / "sales.csv", folder / "settlements.csv"
    result = reconcile(sales, settlements, cutoff, 2)
    # Demo fixtures are single-line CSV records. Row numbers match the engine's
    # physical source-line numbers; the input header is line 1.
    return result, {"sale": file_rows(sales), "event": file_rows(settlements)}


def options_label(item):
    return f"{item['record_id']} · {item['exception_type'].replace('_', ' ').lower()}"


st.set_page_config(page_title="Settlement Desk | Review Lab", page_icon="📋", layout="wide")
st.caption(f"CATHERINE MUIGAI  /  PYTHON DATA OPERATIONS  /  ENGINE {ENGINE_VERSION}")
st.title("Settlement Desk: Review Lab")
st.write("Close a fictional shop’s day by checking till sales against mobile-money payouts. "
         "Trace the exceptions instead of guessing which rows belong together.")
st.info("Sample data only. No uploads, accounts, bank access, or live payments.")

controls, timing = st.columns([3, 2])
scenario = controls.radio("1 · Choose a sample", list(SCENARIOS), horizontal=True)
cutoff_label = timing.radio("As-of date (Nairobi, inclusive)", ["Dec 5", "Dec 6"], horizontal=True)
cutoff = D5 if cutoff_label == "Dec 5" else D6
result, raw = process(scenario, cutoff)
totals = result.summary["totals_minor"]
if not result.summary["all_checks_passed"]:
    st.error("The reconciliation checks failed. Do not use these outputs.")
    st.stop()

st.header("2 · Check the totals")
metrics = st.columns(4)
for col, label, field in zip(metrics, ("Gross posted", "Matched gross", "Shortfall¹", "Needs assignment²"),
                             ("posted_gross", "matched_gross", "actual_shortfall", None)):
    minor = totals[field] if field else totals["orphan_gross"] + totals["held_unassigned_gross"]
    col.metric(label, money(minor))
st.caption("¹ Excludes pending sales. ² Unmatched posted money: orphan plus held payouts, not a sales shortfall.")
st.write(f"**Posted breakdown:** {money(totals['posted_gross'])} gross = "
         f"{money(totals['posted_net'])} net + {money(totals['posted_fees'])} fees. "
         f"Shortfalls are not netted against {money(totals['overpaid'])} in overpayments.")
decisions = {(r["record_type"], r["source_row"]): r for r in result.decisions}
if scenario == "Daily close":
    sale_d = next(row for row in result.decisions if row["record_type"] == "sale" and row["record_id"] == "D")
    ev05 = next(row for row in result.decisions if row["record_type"] == "event" and row["record_id"] == "EV05")
    st.write(f"**Try both dates:** Sale D is **{sale_d['disposition'].replace('_', ' ')}**; "
             f"EV05 (posted Dec 6) is **{ev05['disposition'].replace('_', ' ')}** at this cutoff. "
             "An unmatched sale is still pending through its two-day grace period.")
else:
    st.write("**Try PAY-9:** Two sales share its store, currency, and reference. "
             "The engine holds the payout even though its amount equals the smaller sale.")
st.caption(f"{len(result.summary['checks'])} engine checks passed. These checks verify relationships within the fictional files, not real bank deposits.")

st.header("3 · Trace a case")
exceptions = result.exceptions
st.caption(f"{len(exceptions)} exceptions at this cutoff. Select a row to see its decision and original inputs.")
rows = []
for row in exceptions:
    decision = decisions[row["record_type"], row["source_row"]]
    rows.append({"Record": row["record_id"], "Reason": row["exception_type"], "Amount": money(row["amount_minor"]),
                 "Amount means": row["amount_meaning"], "Source": f"{decision['source_file']} · line {row['source_row']}"})
if rows:
    st.dataframe(rows, hide_index=True, width="stretch")
    first = next((i for i,r in enumerate(exceptions) if r["record_id"] == FOCUS[scenario]), 0)
    view = st.selectbox("Trace this exception", list(range(len(exceptions))), index=first,
                        format_func=lambda i: options_label(exceptions[i]), key=f"trace_{scenario}_{cutoff_label}")
    item = exceptions[view]
    record = decisions[item["record_type"], item["source_row"]]
    st.markdown(f"**Engine decision:** {record['explanation']}")
    st.caption(f"Reason code: {item['exception_type']}")
    st.write(f"**Original row:** `{record['source_file']}` line {record['source_row']}")
    st.dataframe([raw[record["record_type"]][record["source_row"]-2]], hide_index=True, width="stretch")

    other = "event" if record["record_type"] == "sale" else "sale"
    links_to = set(record["linked_ids"].split("|")) - {""}
    related = [r for r in result.decisions
               if r["record_type"] == other and r["record_id"] in links_to]
    if related:
        st.write("**Related source rows** (candidates are not allocations)")
        st.dataframe(
            [{"Source line": r["source_row"], **raw[other][r["source_row"]-2]} for r in related],
            hide_index=True, width="stretch",
        )
else:
    st.success("No exceptions in this sample at this cutoff.")

st.download_button("Download the exception queue (CSV)", data=export_exceptions(exceptions),
                   file_name=f"{SCENARIOS[scenario]}-{cutoff}-exceptions.csv", mime="text/csv")
with st.expander("What the engine does and doesn’t do"):
    st.write("A link requires one valid, in-scope sale with the same store, currency and reference. "
             "Leading zeroes are significant. Amount is never a matching criterion. This demo does not "
             "resolve exceptions, process refunds, confirm a deposit or recover money.")
    st.markdown("[Read the case study](https://catherinemuigai.github.io/settlement-desk/) · "
                "[Inspect the engine and fixtures](https://github.com/CatherineMuigai/catherinemuigai.github.io/tree/main/settlement-desk)")
