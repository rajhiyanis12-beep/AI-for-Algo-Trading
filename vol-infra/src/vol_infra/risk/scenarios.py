"""Scenario engine: full repricing under versioned spot/vol/time shocks,
worst-case extraction and top-contributor attribution. No strategy logic.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Callable, Dict, List

from .aggregation import Position

SCENARIO_GRID_VERSION = "scn-1.0.0"

DEFAULT_GRID = [
    ("spot_dn_10", -0.10, 0.00, 0),
    ("spot_dn_05", -0.05, 0.00, 0),
    ("spot_up_05", +0.05, 0.00, 0),
    ("spot_up_10", +0.10, 0.00, 0),
    ("vol_up_05", 0.00, +0.05, 0),
    ("vol_dn_05", 0.00, -0.05, 0),
    ("crash_combo", -0.10, +0.10, 0),
    ("melt_up", +0.10, -0.05, 0),
    ("time_roll_5d", 0.00, 0.00, 5),
]


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    spot_shift_pct: float
    vol_shift_abs: float
    time_roll_days: int
    version: str = SCENARIO_GRID_VERSION


@dataclass(frozen=True)
class ScenarioLineResult:
    scenario_id: str
    portfolio_id: str
    contract_key: str
    base_value: float
    scenario_value: float
    pnl: float


@dataclass
class ScenarioReport:
    scenario_version: str
    results: List[ScenarioLineResult]

    def pnl_by_scenario(self) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for r in self.results:
            out[r.scenario_id] = out.get(r.scenario_id, 0.0) + r.pnl
        return out

    def worst_case(self):
        agg = self.pnl_by_scenario()
        sid = min(agg, key=agg.get)
        return sid, agg[sid]

    def top_contributors(self, scenario_id: str, n: int = 3):
        rows = [r for r in self.results if r.scenario_id == scenario_id]
        return sorted(rows, key=lambda r: r.pnl)[:n]


def default_scenarios() -> List[Scenario]:
    return [Scenario(sid, s, v, d) for sid, s, v, d in DEFAULT_GRID]


def run_scenarios(positions: List[Position],
                  price_fn: Callable[[Position, float, float, float], float],
                  scenarios: List[Scenario]) -> ScenarioReport:
    """price_fn(position, spot_mult, vol_shift, time_roll_years) -> position value.

    Full repricing is the reference; the caller supplies the pricing closure so
    the engine stays strategy- and model-agnostic.
    """
    results = []
    base = {p.contract_key: price_fn(p, 1.0, 0.0, 0.0) for p in positions}
    for sc in scenarios:
        roll = sc.time_roll_days / 365.0
        for p in positions:
            v = price_fn(p, 1.0 + sc.spot_shift_pct, sc.vol_shift_abs, roll)
            b = base[p.contract_key]
            results.append(ScenarioLineResult(sc.scenario_id, p.portfolio_id,
                                              p.contract_key, b, v, v - b))
    return ScenarioReport(SCENARIO_GRID_VERSION, results)
