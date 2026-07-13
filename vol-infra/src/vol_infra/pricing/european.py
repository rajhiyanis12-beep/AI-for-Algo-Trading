"""Forward-consistent Black-Scholes pricing and analytic Greeks.

Unit conventions (canonical for the whole platform):
* vega   — per 1.00 of volatility (divide by 100 for a per-vol-point vega)
* theta  — per year fraction (divide by 365 for per-calendar-day theta)
* delta/gamma — w.r.t. the underlying reference spot
"""
from __future__ import annotations
import math
from dataclasses import dataclass

SQRT_2PI = math.sqrt(2.0 * math.pi)


def _norm_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / SQRT_2PI


def d1_d2(s: float, k: float, t: float, r: float, q: float, sigma: float):
    st = sigma * math.sqrt(t)
    d1 = (math.log(s / k) + (r - q + 0.5 * sigma ** 2) * t) / st
    return d1, d1 - st


def bs_price(s: float, k: float, t: float, r: float, q: float,
             sigma: float, right: str) -> float:
    """European price under Black-Scholes with continuous carry q."""
    if t <= 0 or sigma <= 0:
        intrinsic = max(s - k, 0.0) if right == "C" else max(k - s, 0.0)
        return intrinsic
    d1, d2 = d1_d2(s, k, t, r, q, sigma)
    if right == "C":
        return s * math.exp(-q * t) * _norm_cdf(d1) - k * math.exp(-r * t) * _norm_cdf(d2)
    return k * math.exp(-r * t) * _norm_cdf(-d2) - s * math.exp(-q * t) * _norm_cdf(-d1)


@dataclass(frozen=True)
class Greeks:
    price: float
    delta: float
    gamma: float
    vega: float
    theta: float


def bs_greeks(s: float, k: float, t: float, r: float, q: float,
              sigma: float, right: str) -> Greeks:
    """Analytic Greeks under the canonical unit conventions."""
    price = bs_price(s, k, t, r, q, sigma, right)
    if t <= 0 or sigma <= 0:
        d = 1.0 if (right == "C" and s > k) else (-1.0 if (right == "P" and s < k) else 0.0)
        return Greeks(price, d, 0.0, 0.0, 0.0)
    d1, d2 = d1_d2(s, k, t, r, q, sigma)
    disc_q, disc_r = math.exp(-q * t), math.exp(-r * t)
    pdf = _norm_pdf(d1)
    gamma = disc_q * pdf / (s * sigma * math.sqrt(t))
    vega = s * disc_q * pdf * math.sqrt(t)
    if right == "C":
        delta = disc_q * _norm_cdf(d1)
        theta = (-s * disc_q * pdf * sigma / (2 * math.sqrt(t))
                 - r * k * disc_r * _norm_cdf(d2) + q * s * disc_q * _norm_cdf(d1))
    else:
        delta = -disc_q * _norm_cdf(-d1)
        theta = (-s * disc_q * pdf * sigma / (2 * math.sqrt(t))
                 + r * k * disc_r * _norm_cdf(-d2) - q * s * disc_q * _norm_cdf(-d1))
    return Greeks(price, delta, gamma, vega, theta)
