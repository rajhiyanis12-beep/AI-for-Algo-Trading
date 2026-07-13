"""Forward and implied-carry engine.

Parity reconstruction F ~ K + e^{rT}(C - P) per near-the-money strike,
liquidity weighting 1/(spread% + eps), MAD outlier rejection, confidence
scoring, and a full per-candidate diagnostics bundle.
"""
from __future__ import annotations
import math
import statistics
from dataclasses import dataclass
from typing import List, Optional

from ..snapshots.builder import MarketStateSnapshot

EPS = 1e-4
MAX_ROBUST_Z = 3.5
MAX_SPREAD_PCT = 0.25
MIN_CANDIDATES = 2
STRIKE_BAND = 0.15          # |ln(K/S)| eligibility band around the money


@dataclass(frozen=True)
class ForwardCandidate:
    strike: float
    call_mid: float
    put_mid: float
    forward_estimate: float
    weight: float
    residual: float
    quality_flag: str        # accepted / rejected_outlier


@dataclass(frozen=True)
class ForwardResult:
    underlying: str
    snapshot_ts: str
    expiry: str
    maturity_years: float
    chosen_forward: Optional[float]
    implied_carry: Optional[float]
    confidence_score: float
    quality_label: str       # high / low / unusable
    candidates: List[ForwardCandidate]
    diagnostics_version: str = "fwd-1.0.0"


def _robust_z(values: List[float]) -> List[float]:
    med = statistics.median(values)
    mad = statistics.median(abs(v - med) for v in values) or EPS
    return [(v - med) / (1.4826 * mad) for v in values]


def estimate_forward(snapshot: MarketStateSnapshot, expiry, t: float,
                     rate: float) -> ForwardResult:
    spot = snapshot.reference_spot
    raw = []
    for row in snapshot.option_rows:
        c = row.contract
        if c.expiry != expiry or c.right != "C":
            continue
        if abs(math.log(c.strike / spot)) > STRIKE_BAND:
            continue
        put = snapshot.option_row(expiry, c.strike, "P")
        if (row.mid is None or put is None or put.mid is None
                or row.spread_pct is None or put.spread_pct is None
                or max(row.spread_pct, put.spread_pct) > MAX_SPREAD_PCT):
            continue
        f_i = c.strike + math.exp(rate * t) * (row.mid - put.mid)
        w = 1.0 / (max(row.spread_pct, put.spread_pct) + EPS)
        raw.append((c.strike, row.mid, put.mid, f_i, w))

    def build(cands, forward, carry, conf, label):
        return ForwardResult(snapshot.underlying, snapshot.snapshot_ts,
                             expiry.isoformat(), t, forward, carry, conf, label, cands)

    if len(raw) < MIN_CANDIDATES:
        cands = [ForwardCandidate(s, cm, pm, f, w, float("nan"), "accepted")
                 for s, cm, pm, f, w in raw]
        return build(cands, None, None, 0.0, "unusable")

    zscores = _robust_z([f for *_, f, _ in raw])
    accepted = [(s, cm, pm, f, w) for (s, cm, pm, f, w), z in zip(raw, zscores)
                if abs(z) <= MAX_ROBUST_Z]
    if len(accepted) < MIN_CANDIDATES:
        accepted = raw
    forward = sum(f * w for *_, f, w in accepted) / sum(w for *_, _, w in accepted)

    candidates = []
    acc_keys = {s for s, *_ in accepted}
    for s, cm, pm, f, w in raw:
        flag = "accepted" if s in acc_keys else "rejected_outlier"
        candidates.append(ForwardCandidate(s, cm, pm, f, w, f - forward, flag))

    residuals = [abs(c.residual) for c in candidates if c.quality_flag == "accepted"]
    dispersion = (max(residuals) / forward) if residuals else 1.0
    confidence = max(0.0, min(1.0, (len(accepted) / 6.0))) * max(0.0, 1.0 - dispersion * 50)
    label = "high" if confidence >= 0.6 else ("low" if confidence >= 0.2 else "unusable")
    carry = rate - math.log(forward / spot) / t if forward > 0 else None
    return build(candidates, forward, carry, round(confidence, 4), label)
