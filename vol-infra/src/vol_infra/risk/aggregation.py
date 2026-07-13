"""Per-position risk analytics: line-level Greeks, monetized sensitivities,
and transparent aggregation. Line-level outputs are always preserved.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List

from ..pricing.european import Greeks


@dataclass(frozen=True)
class Position:
    portfolio_id: str
    contract_key: str
    quantity: int              # signed number of contracts


@dataclass(frozen=True)
class RiskLine:
    portfolio_id: str
    contract_key: str
    quantity: int
    multiplier: int
    price: float
    delta: float
    gamma: float
    vega: float
    theta: float
    dollar_delta: float
    dollar_gamma: float
    dollar_vega: float
    market_value: float


def build_risk_line(pos: Position, greeks: Greeks, spot: float, multiplier: int) -> RiskLine:
    q = pos.quantity
    return RiskLine(
        pos.portfolio_id, pos.contract_key, q, multiplier,
        greeks.price,
        q * multiplier * greeks.delta,
        q * multiplier * greeks.gamma,
        q * multiplier * greeks.vega,
        q * multiplier * greeks.theta,
        q * multiplier * greeks.delta * spot,
        q * multiplier * greeks.gamma * spot ** 2,
        q * multiplier * greeks.vega,
        q * multiplier * greeks.price,
    )


def aggregate(lines: List[RiskLine], key: str = "portfolio_id") -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for ln in lines:
        g = out.setdefault(getattr(ln, key), {
            "delta": 0.0, "gamma": 0.0, "vega": 0.0, "theta": 0.0,
            "dollar_delta": 0.0, "dollar_gamma": 0.0, "dollar_vega": 0.0,
            "market_value": 0.0, "n_lines": 0})
        for f in ("delta", "gamma", "vega", "theta",
                  "dollar_delta", "dollar_gamma", "dollar_vega", "market_value"):
            g[f] += getattr(ln, f)
        g["n_lines"] += 1
    return out
