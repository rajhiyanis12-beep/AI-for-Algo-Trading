"""Deterministic market-state snapshot builder.

Pure function: raw events in, snapshot out. No I/O, no external calls.
Reference-spot fallbacks are explicit and labeled, never hidden.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..connectivity.adapter import RawEvent
from ..universe.contracts import InstrumentMaster, OptionContract

MAX_SPOT_SPREAD_PCT = 0.005  # beyond this the mid is not trusted


@dataclass(frozen=True)
class OptionRow:
    contract: OptionContract
    bid: Optional[float]
    ask: Optional[float]
    last: Optional[float]
    open_interest: float
    mid: Optional[float]
    spread_pct: Optional[float]
    flags: tuple


@dataclass
class MarketStateSnapshot:
    snapshot_ts: str
    underlying: str
    reference_spot: float
    reference_type: str          # mid / last / fallback_none
    underlying_bid: Optional[float]
    underlying_ask: Optional[float]
    option_rows: List[OptionRow] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)

    def option_row(self, expiry, strike: float, right: str) -> Optional[OptionRow]:
        for row in self.option_rows:
            c = row.contract
            if c.expiry == expiry and abs(c.strike - strike) < 1e-9 and c.right == right:
                return row
        return None


def _latest_by_field(events: List[RawEvent]) -> Dict[str, Dict[str, float]]:
    state: Dict[str, Dict[str, float]] = {}
    for ev in sorted(events, key=lambda e: (e.receipt_ts, e.event_id)):
        state.setdefault(ev.instrument_key, {})[ev.field_name] = ev.field_value
    return state


def _choose_reference_spot(fields: Dict[str, float]):
    bid, ask, last = fields.get("bid"), fields.get("ask"), fields.get("last")
    if bid and ask and bid > 0 and ask > bid:
        mid = (bid + ask) / 2
        if (ask - bid) / mid <= MAX_SPOT_SPREAD_PCT:
            return mid, "mid", bid, ask
    if last and last > 0:
        return last, "last", bid, ask
    return float("nan"), "fallback_none", bid, ask


def build_snapshot(events: List[RawEvent], snapshot_ts: str,
                   master: InstrumentMaster, symbol: str) -> MarketStateSnapshot:
    state = _latest_by_field(events)
    u = master.get_underlying(symbol)
    spot, ref_type, ubid, uask = _choose_reference_spot(state.get(u.instrument_key, {}))

    rows: List[OptionRow] = []
    for c in sorted(master.get_option_chain(symbol), key=lambda x: x.instrument_key):
        f = state.get(c.instrument_key, {})
        bid, ask = f.get("bid"), f.get("ask")
        flags = []
        mid = spread = None
        if bid is None or ask is None:
            flags.append("missing_quote")
        elif bid <= 0 or ask <= 0:
            flags.append("non_positive_quote")
        elif bid >= ask:
            flags.append("crossed_or_locked")
        else:
            mid = (bid + ask) / 2
            spread = (ask - bid) / mid
        rows.append(OptionRow(c, bid, ask, f.get("last"),
                              f.get("open_interest", 0.0), mid, spread, tuple(flags)))

    snap_flags = [] if ref_type == "mid" else [f"spot_fallback:{ref_type}"]
    return MarketStateSnapshot(snapshot_ts, symbol, spot, ref_type, ubid, uask,
                               rows, snap_flags)
