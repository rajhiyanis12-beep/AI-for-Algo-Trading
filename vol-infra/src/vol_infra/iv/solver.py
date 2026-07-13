"""Implied-volatility inversion engine.

Bracketed (Brent) root finding on the European pricer. Economics (bounds,
admissible price interval) is separated from numerics (root finder), and
every solve — success or failure — returns a structured diagnostics object.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import List, Optional

from scipy.optimize import brentq

from ..pricing.european import bs_price

LOWER_VOL = 1e-4
UPPER_VOL = 5.0
PRICE_TOL = 1e-8
MAX_ITER = 100
MODEL_NAME = "black_scholes_forward"
MODEL_VERSION = "1.0.0"


@dataclass(frozen=True)
class IvSolveResult:
    contract_key: str
    snapshot_ts: str
    market_price: float
    implied_vol: Optional[float]
    converged: bool
    iterations: int
    residual: float
    lower_bound: float
    upper_bound: float
    failure_reason: Optional[str]
    model_name: str = MODEL_NAME
    model_version: str = MODEL_VERSION


def solve_iv(contract_key: str, snapshot_ts: str, market_price: float,
             s: float, k: float, t: float, r: float, q: float, right: str) -> IvSolveResult:
    """Solve one implied volatility with intrinsic / no-arbitrage pre-checks."""
    def fail(reason: str) -> IvSolveResult:
        return IvSolveResult(contract_key, snapshot_ts, market_price, None,
                             False, 0, float("nan"), LOWER_VOL, UPPER_VOL, reason)

    if t <= 0:
        return fail("expired")
    disc_r, disc_q = math.exp(-r * t), math.exp(-q * t)
    if right == "C":
        intrinsic = max(s * disc_q - k * disc_r, 0.0)
        upper = s * disc_q
    else:
        intrinsic = max(k * disc_r - s * disc_q, 0.0)
        upper = k * disc_r
    if market_price < intrinsic - 1e-12:
        return fail("price_below_intrinsic")
    if market_price >= upper:
        return fail("price_above_no_arb_bound")
    if market_price <= intrinsic + 1e-10:
        return fail("price_at_intrinsic")

    def objective(sigma: float) -> float:
        return bs_price(s, k, t, r, q, sigma, right) - market_price

    lo, hi = objective(LOWER_VOL), objective(UPPER_VOL)
    if lo * hi > 0:
        return fail("no_bracket")
    try:
        iv, res = brentq(objective, LOWER_VOL, UPPER_VOL,
                         xtol=1e-10, maxiter=MAX_ITER, full_output=True)
    except (ValueError, RuntimeError) as exc:
        return fail(f"solver_error:{exc}")
    residual = objective(iv)
    return IvSolveResult(contract_key, snapshot_ts, market_price, float(iv),
                         bool(res.converged) and abs(residual) < 1e-6,
                         int(res.iterations), float(residual),
                         LOWER_VOL, UPPER_VOL, None)


def solve_chain(rows: List[dict]) -> List[IvSolveResult]:
    """Batch interface over prepared per-quote input dicts."""
    return [solve_iv(**row) for row in rows]
