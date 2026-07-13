"""American option pricing via a CRR binomial lattice.

Benchmarked against the European engine in degenerate cases (no dividend
call: American == European). Greeks are computed by documented central
finite differences (bump sizes versioned in configs/pricing.yaml).
"""
from __future__ import annotations
import math

from .european import Greeks

FD_SPOT_BUMP_REL = 1e-3
FD_VOL_BUMP_ABS = 1e-3
FD_TIME_BUMP = 1.0 / 365.0


def crr_price(s: float, k: float, t: float, r: float, q: float,
              sigma: float, right: str, steps: int = 400) -> float:
    """Cox-Ross-Rubinstein backward induction with early exercise."""
    if t <= 0 or sigma <= 0:
        return max(s - k, 0.0) if right == "C" else max(k - s, 0.0)
    dt = t / steps
    u = math.exp(sigma * math.sqrt(dt))
    d = 1.0 / u
    p = (math.exp((r - q) * dt) - d) / (u - d)
    p = min(max(p, 0.0), 1.0)
    disc = math.exp(-r * dt)
    sign = 1.0 if right == "C" else -1.0
    values = [max(sign * (s * u ** j * d ** (steps - j) - k), 0.0)
              for j in range(steps + 1)]
    for n in range(steps - 1, -1, -1):
        for j in range(n + 1):
            cont = disc * (p * values[j + 1] + (1 - p) * values[j])
            exer = max(sign * (s * u ** j * d ** (n - j) - k), 0.0)
            values[j] = max(cont, exer)
    return values[0]


def crr_greeks(s, k, t, r, q, sigma, right, steps: int = 400) -> Greeks:
    """Central finite-difference Greeks for the American pricer."""
    ds = s * FD_SPOT_BUMP_REL
    p0 = crr_price(s, k, t, r, q, sigma, right, steps)
    pu = crr_price(s + ds, k, t, r, q, sigma, right, steps)
    pd = crr_price(s - ds, k, t, r, q, sigma, right, steps)
    delta = (pu - pd) / (2 * ds)
    gamma = (pu - 2 * p0 + pd) / (ds * ds)
    vega = (crr_price(s, k, t, r, q, sigma + FD_VOL_BUMP_ABS, right, steps)
            - crr_price(s, k, t, r, q, sigma - FD_VOL_BUMP_ABS, right, steps)) / (2 * FD_VOL_BUMP_ABS)
    tm = max(t - FD_TIME_BUMP, 1e-8)
    theta = (crr_price(s, k, tm, r, q, sigma, right, steps) - p0) / FD_TIME_BUMP
    return Greeks(p0, delta, gamma, vega, theta)
