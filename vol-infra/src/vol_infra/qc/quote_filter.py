"""Quote normalization and quality control (Step 7).

Named, independently-logged checks. Every rejection carries a stable
reason code; the raw snapshot is never mutated, so QC decisions stay
auditable.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple

from ..snapshots.builder import MarketStateSnapshot, OptionRow

MAX_SPREAD_PCT = 0.25
MIN_OPEN_INTEREST = 10
REQUIRE_POSITIVE_BID = True
THRESHOLD_VERSION = "qc-1.0.0"


@dataclass(frozen=True)
class QuoteDecision:
    contract_key: str
    status: str          # usable / reject
    reason_codes: tuple
    threshold_version: str = THRESHOLD_VERSION


def _intrinsic(row: OptionRow, spot: float) -> float:
    c = row.contract
    return max(spot - c.strike, 0.0) if c.right == "C" else max(c.strike - spot, 0.0)


def filter_quotes(snapshot: MarketStateSnapshot) -> Tuple[List[OptionRow], List[QuoteDecision]]:
    usable, decisions = [], []
    for row in snapshot.option_rows:
        reasons = list(row.flags)
        if row.mid is not None:
            if REQUIRE_POSITIVE_BID and (row.bid or 0) <= 0:
                reasons.append("non_positive_bid")
            if row.spread_pct is not None and row.spread_pct > MAX_SPREAD_PCT:
                reasons.append("spread_too_wide")
            if row.open_interest < MIN_OPEN_INTEREST:
                reasons.append("open_interest_too_low")
            if row.ask is not None and row.ask < _intrinsic(row, snapshot.reference_spot):
                reasons.append("price_below_intrinsic")
        status = "usable" if not reasons else "reject"
        decisions.append(QuoteDecision(row.contract.instrument_key, status, tuple(reasons)))
        if status == "usable":
            usable.append(row)
    return usable, decisions
