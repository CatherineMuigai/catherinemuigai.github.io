"""Settlement Desk reconciliation engine.

Standard library only. All money is integer cents (minor units). All dates are
ISO calendar dates (YYYY-MM-DD) read as Africa/Nairobi local dates. No
conversion is done, the label is recorded so the as-of date is explicit.

Matching rule: exact match on (store + currency + nonblank payment_ref), after
trimming and uppercasing only. Leading zeros and punctuation are preserved.
Amounts are never used to decide a match.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ENGINE_VERSION = "0.2.0"
TIMEZONE = "Africa/Nairobi"

SALES_COLUMNS = ("sale_id", "sale_date", "store_id", "payment_ref", "expected_minor", "currency")
EVENT_COLUMNS = (
    "event_id", "posted_date", "store_id", "payment_ref",
    "gross_minor", "fee_minor", "net_minor", "currency",
)

# Optional extra column on settlements.csv. If present, these values mark a
# reversal-shaped event. Reversals are out of scope: flagged, never allocated.
REVERSAL_TYPES = {"REVERSAL", "REVERSED", "REFUND", "CHARGEBACK"}

ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
SIGNED_INT = re.compile(r"-?[0-9]+")
CURRENCY = re.compile(r"[A-Z]{3}")

PRECEDENCE = [
    "Rows are decided in this order, first rule that applies wins.",
    "1. Quarantine: malformed row, missing ID, or ID shared by more than one row (all copies).",
    "2. Excluded reversal: negative gross or event_type of reversal/refund/chargeback. Out of scope, flagged.",
    "3. Quarantine: any other validation failure (blank store/currency/reference, bad date, "
    "non-integer amount, gross <= 0, fee < 0, net < 0, gross != net + fee).",
    "4. Excluded by cutoff: event posted after as-of date, or sale dated after as-of date (cutoff is inclusive).",
    "5. Orphan: valid in-scope event whose key matches no sale row of any kind.",
    "6. Held, quarantined sale: key also belongs to a quarantined sale row.",
    "7. Held, ambiguous key: key belongs to more than one valid sale row.",
    "8. Held, timing anomaly: the only matching sale is dated after the as-of date.",
    "9. Matched: key belongs to exactly one valid in-scope sale. Event allocates in full to that sale.",
    "Sale state, after allocation: needs_review (key shared by more than one sale row), "
    "else pending/overdue_unmatched (no money, split by grace), else partial, exact, overpaid.",
]


class InputError(Exception):
    """Raised for problems that stop the run (missing file, missing columns)."""


# ---------------------------------------------------------------- parsing


def norm(value: Optional[str]) -> str:
    return (value or "").strip().upper()


def parse_date(text: Optional[str]) -> Optional[date]:
    t = (text or "").strip()
    if not ISO_DATE.fullmatch(t):
        return None
    try:
        return date.fromisoformat(t)
    except ValueError:
        return None


def parse_int(text: Optional[str]) -> Optional[int]:
    t = (text or "").strip()
    if not SIGNED_INT.fullmatch(t):
        return None
    return int(t)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclass
class Row:
    source_row: int  # physical line number in the file, header is line 1
    values: Dict[str, str]
    malformed: bool = False


def read_rows(path: Path, required: Tuple[str, ...]) -> Tuple[List[Row], str, str]:
    """Read a CSV without changing it. Returns rows, sha256, file name."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError(f"{path.name} is not valid UTF-8: {exc}")
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = [h.strip() for h in next(reader)]
    except StopIteration:
        raise InputError(f"{path.name} is empty")
    missing = [c for c in required if c not in header]
    if missing:
        raise InputError(f"{path.name} is missing required column(s): {', '.join(missing)}")
    if len(set(header)) != len(header):
        raise InputError(f"{path.name} has duplicate column names")
    rows: List[Row] = []
    for fields in reader:
        if not fields:  # fully blank line
            continue
        malformed = len(fields) != len(header)
        padded = (fields + [""] * len(header))[: len(header)]
        rows.append(Row(reader.line_num, dict(zip(header, padded)), malformed))
    return rows, hashlib.sha256(raw).hexdigest(), path.name


# ---------------------------------------------------------------- records


@dataclass
class Sale:
    source_row: int
    sale_id: str
    id_norm: str
    raw_store: str
    raw_ref: str
    raw_date: str
    key: Optional[Tuple[str, str, str]]
    sale_date: Optional[date]
    expected: Optional[int]
    reasons: List[str] = field(default_factory=list)
    scope: str = ""
    disposition: str = ""
    events: List["Event"] = field(default_factory=list)
    candidates: List["Sale"] = field(default_factory=list)
    due_date: Optional[date] = None
    allocated: int = 0
    fee: int = 0
    net: int = 0
    outstanding: int = 0
    overpaid: int = 0
    explanation: str = ""

    @property
    def valid(self) -> bool:
        return not self.reasons


@dataclass
class Event:
    source_row: int
    event_id: str
    id_norm: str
    raw_store: str
    raw_ref: str
    raw_date: str
    key: Optional[Tuple[str, str, str]]
    posted_date: Optional[date]
    gross: Optional[int]
    fee: Optional[int]
    net: Optional[int]
    reversal: bool
    reasons: List[str] = field(default_factory=list)
    scope: str = ""
    disposition: str = ""
    sale: Optional[Sale] = None
    related: List[Sale] = field(default_factory=list)
    explanation: str = ""


def key_text(key: Optional[Tuple[str, str, str]]) -> str:
    return "|".join(key) if key else ""


def _make_key(store: str, currency: str, ref: str) -> Optional[Tuple[str, str, str]]:
    return (store, currency, ref) if store and currency and ref else None


def _mark_duplicates(items) -> None:
    counts = Counter(i.id_norm for i in items if i.id_norm)
    for i in items:
        if i.id_norm and counts[i.id_norm] > 1:
            i.reasons.insert(0, "DUPLICATE_ID")


def _common_reasons(v: Dict[str, str], malformed: bool, id_col: str, date_col: str):
    reasons: List[str] = []
    if malformed:
        reasons.append("MALFORMED_ROW")
    rec_id = v[id_col].strip()
    if not rec_id:
        reasons.append("MISSING_ID")
    store = norm(v["store_id"])
    if not store:
        reasons.append("MISSING_STORE")
    ref = norm(v["payment_ref"])
    if not ref:
        reasons.append("MISSING_REFERENCE")
    currency = norm(v["currency"])
    if not currency:
        reasons.append("MISSING_CURRENCY")
    elif not CURRENCY.fullmatch(currency):
        reasons.append("INVALID_CURRENCY")
    when = parse_date(v[date_col])
    if when is None:
        reasons.append("INVALID_DATE")
    return reasons, rec_id, store, ref, currency, when


def build_sales(rows: List[Row], as_of: date) -> List[Sale]:
    sales: List[Sale] = []
    for row in rows:
        v = row.values
        reasons, sale_id, store, ref, currency, when = _common_reasons(
            v, row.malformed, "sale_id", "sale_date"
        )
        expected = parse_int(v["expected_minor"])
        if expected is None:
            reasons.append("INVALID_AMOUNT")
        elif expected <= 0:
            reasons.append("NONPOSITIVE_AMOUNT")
        sales.append(Sale(
            source_row=row.source_row, sale_id=sale_id, id_norm=norm(sale_id),
            raw_store=v["store_id"], raw_ref=v["payment_ref"], raw_date=v["sale_date"],
            key=_make_key(store, currency, ref), sale_date=when, expected=expected,
            reasons=reasons,
        ))
    _mark_duplicates(sales)
    for s in sales:
        if s.reasons:
            s.scope, s.disposition = "quarantined", "quarantined"
        elif s.sale_date > as_of:
            s.scope, s.disposition = "excluded", "excluded_after_cutoff"
        else:
            s.scope = "in_scope"
    return sales


def build_events(rows: List[Row], as_of: date) -> List[Event]:
    events: List[Event] = []
    for row in rows:
        v = row.values
        reasons, event_id, store, ref, currency, when = _common_reasons(
            v, row.malformed, "event_id", "posted_date"
        )
        gross, fee, net = parse_int(v["gross_minor"]), parse_int(v["fee_minor"]), parse_int(v["net_minor"])
        etype = norm(v.get("event_type", ""))
        reversal = (gross is not None and gross < 0) or etype in REVERSAL_TYPES
        if not reversal:
            if gross is None:
                reasons.append("INVALID_GROSS")
            elif gross <= 0:
                reasons.append("NONPOSITIVE_GROSS")
            if fee is None:
                reasons.append("INVALID_FEE")
            elif fee < 0:
                reasons.append("NEGATIVE_FEE")
            if net is None:
                reasons.append("INVALID_NET")
            elif net < 0:
                reasons.append("NEGATIVE_NET")
            if gross is not None and fee is not None and net is not None and gross != net + fee:
                reasons.append("GROSS_NET_FEE_MISMATCH")
        events.append(Event(
            source_row=row.source_row, event_id=event_id, id_norm=norm(event_id),
            raw_store=v["store_id"], raw_ref=v["payment_ref"], raw_date=v["posted_date"],
            key=_make_key(store, currency, ref), posted_date=when,
            gross=gross, fee=fee, net=net, reversal=reversal, reasons=reasons,
        ))
    _mark_duplicates(events)
    id_problems = {"MALFORMED_ROW", "MISSING_ID", "DUPLICATE_ID"}
    for e in events:
        if id_problems & set(e.reasons):
            e.scope, e.disposition = "quarantined", "quarantined"
        elif e.reversal:
            e.reasons.insert(0, "REVERSAL_OUT_OF_SCOPE")
            e.scope, e.disposition = "excluded", "excluded_reversal"
        elif e.reasons:
            e.scope, e.disposition = "quarantined", "quarantined"
        elif e.posted_date > as_of:
            e.scope, e.disposition = "excluded", "excluded_future_dated"
        else:
            e.scope = "in_scope"
    return events


# ---------------------------------------------------------------- matching


def match_events(sales: List[Sale], events: List[Event], as_of: date) -> Dict[tuple, List[Sale]]:
    key_map: Dict[tuple, List[Sale]] = {}
    for s in sales:  # every row with a usable key is a candidate, valid or not
        if s.key:
            key_map.setdefault(s.key, []).append(s)
    for s in sales:
        s.candidates = key_map.get(s.key, []) if s.key else []

    for e in events:
        if e.scope != "in_scope":
            continue
        cands = key_map.get(e.key, [])
        e.related = list(cands)
        if not cands:
            e.disposition = "orphan"
        elif any(not c.valid for c in cands):
            e.disposition = "held_quarantined_sale"
        elif len(cands) > 1:
            e.disposition = "held_ambiguous_key"
        elif cands[0].sale_date > as_of:
            e.disposition = "held_timing_anomaly"
        else:
            e.disposition = "matched"
            e.sale = cands[0]
            cands[0].events.append(e)
    return key_map


def apply_sale_states(sales: List[Sale], as_of: date, grace_days: int) -> None:
    for s in sales:
        if s.scope != "in_scope":
            continue
        s.due_date = s.sale_date + timedelta(days=grace_days)
        s.allocated = sum(e.gross for e in s.events)
        s.fee = sum(e.fee for e in s.events)
        s.net = sum(e.net for e in s.events)
        if len(s.candidates) > 1:
            s.disposition = "needs_review"
        elif s.allocated == 0:
            s.outstanding = s.expected
            s.disposition = "pending" if as_of <= s.due_date else "overdue_unmatched"
        elif s.allocated < s.expected:
            s.outstanding = s.expected - s.allocated
            s.disposition = "partial"
        elif s.allocated == s.expected:
            s.disposition = "exact"
        else:
            s.overpaid = s.allocated - s.expected
            s.disposition = "overpaid"


# ---------------------------------------------------------------- explanations


def _explain(sales: List[Sale], events: List[Event], as_of: date, grace_days: int) -> None:
    for s in sales:
        d = s.disposition
        if d == "exact":
            s.explanation = (f"allocated {s.allocated} of {s.expected} on gross; fees {s.fee} "
                             f"explain net {s.net}; match is on gross, not net")
        elif d == "overpaid":
            s.explanation = (f"allocated {s.allocated} exceeds expected {s.expected} by {s.overpaid}; "
                             f"not offset against any other sale")
        elif d == "partial":
            s.explanation = (f"allocated {s.allocated} of {s.expected}; shortfall {s.outstanding}; "
                             f"not offset against any other sale")
        elif d == "pending":
            s.explanation = (f"no matching event yet; due {s.due_date.isoformat()} "
                             f"(sale date + {grace_days} days grace), as-of {as_of.isoformat()}")
        elif d == "overdue_unmatched":
            s.explanation = (f"no matching event; grace ended {s.due_date.isoformat()}, "
                             f"as-of {as_of.isoformat()}; shortfall {s.outstanding}")
        elif d == "needs_review":
            ids = "|".join(c.sale_id for c in s.candidates)
            s.explanation = (f"key {key_text(s.key)} is shared by {len(s.candidates)} sale rows ({ids}); "
                             f"matching events are held, nothing guessed")
        elif d == "excluded_after_cutoff":
            s.explanation = f"sale dated after as-of {as_of.isoformat()}; not in scope"
        elif d == "quarantined":
            s.explanation = f"failed validation ({'|'.join(s.reasons)}); excluded from all totals"
    for e in events:
        d = e.disposition
        if d == "matched":
            e.explanation = (f"exact key {key_text(e.key)} to unique sale {e.sale.sale_id}; "
                             f"gross {e.gross} = net {e.net} + fee {e.fee}")
        elif d == "orphan":
            e.explanation = f"no sale row has key {key_text(e.key)}; never matched on amount"
        elif d == "held_quarantined_sale":
            ids = "|".join(c.sale_id for c in e.related)
            e.explanation = f"key also belongs to a quarantined sale row ({ids}); held, not allocated"
        elif d == "held_ambiguous_key":
            ids = "|".join(c.sale_id for c in e.related)
            e.explanation = f"key matches {len(e.related)} sale rows ({ids}); held, not guessed"
        elif d == "held_timing_anomaly":
            s = e.related[0]
            e.explanation = (f"only matching sale {s.sale_id} is dated {s.sale_date.isoformat()}, "
                             f"after as-of {as_of.isoformat()}; money before sale")
        elif d == "excluded_future_dated":
            e.explanation = f"posted {e.posted_date.isoformat()}, after as-of {as_of.isoformat()}; cutoff is inclusive"
        elif d == "excluded_reversal":
            e.explanation = "reversal-shaped event; reversals are out of scope, flagged and not allocated"
        elif d == "quarantined":
            e.explanation = f"failed validation ({'|'.join(e.reasons)}); excluded from all totals"


# ---------------------------------------------------------------- outputs

DECISION_COLUMNS = [
    "record_type", "record_id", "source_file", "source_row", "store_id", "payment_ref", "date",
    "scope", "disposition", "reason_codes", "linked_ids", "amount_minor", "fee_minor", "net_minor",
    "allocated_minor", "outstanding_minor", "overpaid_minor", "explanation",
]
LINK_COLUMNS = [
    "event_id", "sale_id", "event_source_row", "sale_source_row", "key", "posted_date",
    "sale_date", "allocated_gross_minor", "fee_minor", "net_minor", "rule",
]
EXCEPTION_COLUMNS = [
    "exception_type", "record_type", "record_id", "source_row", "amount_minor",
    "amount_meaning", "related_ids", "detail",
]

SALE_EXCEPTIONS = {
    "partial": ("SALE_PARTIAL", "shortfall"),
    "overdue_unmatched": ("SALE_OVERDUE_UNMATCHED", "shortfall"),
    "overpaid": ("SALE_OVERPAID", "overpaid"),
    "needs_review": ("SALE_NEEDS_REVIEW", "expected"),
    "quarantined": ("SALE_QUARANTINED", "expected"),
}
EVENT_EXCEPTIONS = {
    "orphan": "EVENT_ORPHAN",
    "held_ambiguous_key": "EVENT_HELD_AMBIGUOUS_KEY",
    "held_quarantined_sale": "EVENT_HELD_QUARANTINED_SALE",
    "held_timing_anomaly": "EVENT_HELD_TIMING_ANOMALY",
    "excluded_reversal": "EVENT_REVERSAL_OUT_OF_SCOPE",
    "quarantined": "EVENT_QUARANTINED",
}


def _s(x) -> str:
    return "" if x is None else str(x)


def _sale_decision(s: Sale, file_name: str) -> dict:
    in_scope = s.scope == "in_scope"
    return {
        "record_type": "sale", "record_id": s.sale_id, "source_file": file_name,
        "source_row": s.source_row, "store_id": s.raw_store, "payment_ref": s.raw_ref,
        "date": s.raw_date, "scope": s.scope, "disposition": s.disposition,
        "reason_codes": "|".join(s.reasons),
        "linked_ids": "|".join(e.event_id for e in s.events) if s.events
        else ("|".join(c.sale_id for c in s.candidates if c is not s) if s.disposition == "needs_review" else ""),
        "amount_minor": _s(s.expected),
        "fee_minor": _s(s.fee) if in_scope else "", "net_minor": _s(s.net) if in_scope else "",
        "allocated_minor": _s(s.allocated) if in_scope else "",
        "outstanding_minor": _s(s.outstanding) if in_scope else "",
        "overpaid_minor": _s(s.overpaid) if in_scope else "",
        "explanation": s.explanation,
    }


def _event_decision(e: Event, file_name: str) -> dict:
    in_scope = e.scope == "in_scope"
    if e.disposition == "matched":
        linked = e.sale.sale_id
    elif e.disposition.startswith("held_"):
        linked = "|".join(c.sale_id for c in e.related)
    else:
        linked = ""
    return {
        "record_type": "event", "record_id": e.event_id, "source_file": file_name,
        "source_row": e.source_row, "store_id": e.raw_store, "payment_ref": e.raw_ref,
        "date": e.raw_date, "scope": e.scope, "disposition": e.disposition,
        "reason_codes": "|".join(e.reasons), "linked_ids": linked,
        "amount_minor": _s(e.gross), "fee_minor": _s(e.fee), "net_minor": _s(e.net),
        "allocated_minor": (_s(e.gross) if e.disposition == "matched" else "0") if in_scope else "",
        "outstanding_minor": "", "overpaid_minor": "", "explanation": e.explanation,
    }


def _links(events: List[Event]) -> List[dict]:
    out = []
    for e in events:
        if e.disposition == "matched":
            out.append({
                "event_id": e.event_id, "sale_id": e.sale.sale_id,
                "event_source_row": e.source_row, "sale_source_row": e.sale.source_row,
                "key": key_text(e.key), "posted_date": e.raw_date.strip(),
                "sale_date": e.sale.raw_date.strip(), "allocated_gross_minor": e.gross,
                "fee_minor": e.fee, "net_minor": e.net, "rule": "EXACT_KEY_UNIQUE_SALE",
            })
    return out


def _exceptions(sales: List[Sale], events: List[Event]) -> List[dict]:
    out = []
    for s in sales:
        if s.disposition not in SALE_EXCEPTIONS:
            continue
        etype, meaning = SALE_EXCEPTIONS[s.disposition]
        amount = {"shortfall": s.outstanding, "overpaid": s.overpaid}.get(meaning, s.expected)
        related = "|".join(e.event_id for e in s.events) if s.events else (
            "|".join(c.sale_id for c in s.candidates if c is not s) if s.disposition == "needs_review" else "")
        out.append({"exception_type": etype, "record_type": "sale", "record_id": s.sale_id,
                    "source_row": s.source_row, "amount_minor": _s(amount), "amount_meaning": meaning,
                    "related_ids": related, "detail": s.explanation})
    for e in events:
        if e.disposition not in EVENT_EXCEPTIONS:
            continue
        related = "|".join(c.sale_id for c in e.related) if e.disposition.startswith("held_") else ""
        out.append({"exception_type": EVENT_EXCEPTIONS[e.disposition], "record_type": "event",
                    "record_id": e.event_id, "source_row": e.source_row, "amount_minor": _s(e.gross),
                    "amount_meaning": "gross", "related_ids": related, "detail": e.explanation})
    out.sort(key=lambda r: (r["exception_type"], r["record_type"], r["source_row"]))
    return out


# ---------------------------------------------------------------- summary


def _sum(items, attr):
    return sum(getattr(i, attr) for i in items)


def _build_summary(sales, events, as_of, grace_days, hashes, files, sales_rows, event_rows) -> dict:
    ev_in = [e for e in events if e.scope == "in_scope"]
    sa_in = [s for s in sales if s.scope == "in_scope"]
    by = lambda d: [e for e in ev_in if e.disposition == d]
    matched, orphan = by("matched"), by("orphan")
    held = [e for e in ev_in if e.disposition.startswith("held_")]

    posted_gross, posted_fee, posted_net = _sum(ev_in, "gross"), _sum(ev_in, "fee"), _sum(ev_in, "net")
    matched_gross, orphan_gross, held_gross = _sum(matched, "gross"), _sum(orphan, "gross"), _sum(held, "gross")
    expected = _sum(sa_in, "expected")

    state = lambda name: [s for s in sa_in if s.disposition == name]
    partial_short = _sum(state("partial"), "outstanding")
    overdue_short = _sum(state("overdue_unmatched"), "outstanding")
    pending = _sum(state("pending"), "outstanding")
    overpaid = _sum(state("overpaid"), "overpaid")

    sales_by_state = {}
    for name in sorted({s.disposition for s in sa_in}):
        group = state(name)
        sales_by_state[name] = {
            "count": len(group), "expected_minor": _sum(group, "expected"),
            "allocated_minor": _sum(group, "allocated"),
        }

    event_link_counts = Counter(e.event_id for e in events if e.disposition == "matched")
    in_scope_dispositions = {"matched", "orphan", "held_ambiguous_key", "held_quarantined_sale", "held_timing_anomaly"}

    def reason_counts(items):
        c = Counter(r for i in items if i.scope == "quarantined" for r in i.reasons)
        return dict(sorted(c.items()))

    checks = {
        "valid_gross_equals_net_plus_fees": posted_gross == posted_net + posted_fee,
        "valid_gross_equals_matched_plus_orphan_plus_held": posted_gross == matched_gross + orphan_gross + held_gross,
        "no_event_allocated_more_than_once": all(n == 1 for n in event_link_counts.values()),
        "every_in_scope_event_has_one_disposition": (
            len(ev_in) == sum(1 for e in ev_in if e.disposition in in_scope_dispositions)),
        "sale_expected_equals_sum_of_states": expected == sum(v["expected_minor"] for v in sales_by_state.values()),
        "sale_allocations_equal_matched_gross": matched_gross == sum(v["allocated_minor"] for v in sales_by_state.values()),
        "every_input_row_has_one_decision": (
            len(sales) == sales_rows and len(events) == event_rows),
        "inputs_unchanged_by_run": hashes["before"] == hashes["after"],
    }

    return {
        "engine_version": ENGINE_VERSION,
        "as_of": as_of.isoformat(), "timezone": TIMEZONE, "cutoff_inclusive": True,
        "grace_days": grace_days, "currency_note": "amounts are integer minor units (cents)",
        "inputs": {
            "sales": {"file": files["sales"], "rows": sales_rows, "sha256": hashes["after"]["sales"]},
            "settlements": {"file": files["settlements"], "rows": event_rows, "sha256": hashes["after"]["settlements"]},
        },
        "totals_minor": {
            "expected": expected,
            "posted_gross": posted_gross, "posted_fees": posted_fee, "posted_net": posted_net,
            "matched_gross": matched_gross, "orphan_gross": orphan_gross,
            "held_unassigned_gross": held_gross,
            "held_unassigned_breakdown": {
                d: _sum(by(d), "gross") for d in
                ("held_ambiguous_key", "held_quarantined_sale", "held_timing_anomaly")
            },
            "actual_shortfall": partial_short + overdue_short,
            "actual_shortfall_breakdown": {"partial": partial_short, "overdue_unmatched": overdue_short},
            "pending": pending,
            "shortfall_plus_pending": partial_short + overdue_short + pending,
            "overpaid": overpaid,
            "needs_review_expected": _sum(state("needs_review"), "expected"),
        },
        "no_netting_note": "overpaid is reported on its own and is never subtracted from shortfall or pending",
        "sales_by_state": sales_by_state,
        "events_by_disposition": dict(sorted(Counter(e.disposition for e in events).items())),
        "excluded_not_in_posted_totals": {
            "events_future_dated": {"count": sum(1 for e in events if e.disposition == "excluded_future_dated"),
                                    "gross_minor": sum(e.gross for e in events if e.disposition == "excluded_future_dated")},
            "events_reversal_out_of_scope": {"count": sum(1 for e in events if e.disposition == "excluded_reversal")},
            "sales_after_cutoff": {"count": sum(1 for s in sales if s.disposition == "excluded_after_cutoff"),
                                   "expected_minor": sum(s.expected for s in sales if s.disposition == "excluded_after_cutoff")},
        },
        "quarantined_not_in_any_total": {
            "sales": {"count": sum(1 for s in sales if s.scope == "quarantined"), "by_reason": reason_counts(sales)},
            "events": {"count": sum(1 for e in events if e.scope == "quarantined"), "by_reason": reason_counts(events)},
        },
        "checks": checks,
        "all_checks_passed": all(checks.values()),
        "precedence": PRECEDENCE,
    }


# ---------------------------------------------------------------- public API


@dataclass
class Result:
    decisions: List[dict]
    links: List[dict]
    exceptions: List[dict]
    summary: dict
    sales: List[Sale]
    events: List[Event]


def reconcile(sales_path, settlements_path, as_of: date, grace_days: int = 2) -> Result:
    sales_path, settlements_path = Path(sales_path), Path(settlements_path)
    if grace_days < 0:
        raise InputError("grace_days must be zero or more")
    before = {"sales": sha256_file(sales_path), "settlements": sha256_file(settlements_path)}
    sales_rows, _, sales_name = read_rows(sales_path, SALES_COLUMNS)
    event_rows, _, event_name = read_rows(settlements_path, EVENT_COLUMNS)

    # A batch publishes one set of money totals. Refuse mixed currency at
    # intake, including currencies found on rows that would later be held.
    currencies = {norm(r.values["currency"]) for r in (*sales_rows, *event_rows)
                  if CURRENCY.fullmatch(norm(r.values["currency"]))}
    if len(currencies) > 1:
        raise InputError(f"mixed-currency batch ({', '.join(sorted(currencies))}); "
                         "split inputs by currency before reconciling")

    sales = build_sales(sales_rows, as_of)
    events = build_events(event_rows, as_of)
    match_events(sales, events, as_of)
    apply_sale_states(sales, as_of, grace_days)
    _explain(sales, events, as_of, grace_days)

    decisions = [_sale_decision(s, sales_name) for s in sales] + [_event_decision(e, event_name) for e in events]
    after = {"sales": sha256_file(sales_path), "settlements": sha256_file(settlements_path)}
    summary = _build_summary(
        sales, events, as_of, grace_days, {"before": before, "after": after},
        {"sales": sales_name, "settlements": event_name}, len(sales_rows), len(event_rows),
    )
    summary["currency"] = next(iter(currencies), None)
    return Result(decisions, _links(events), _exceptions(sales, events), summary, sales, events)
