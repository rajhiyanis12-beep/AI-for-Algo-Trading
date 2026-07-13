import numpy as np
from vol_infra.surfaces.calibration import fit_slice, build_surface, svi_total_variance
from vol_infra.risk.scenarios import default_scenarios, run_scenarios
from vol_infra.risk.aggregation import Position


def test_svi_fit_recovers_slice():
    true_p = dict(a=0.005, b=0.08, rho=-0.4, m=0.0, sigma=0.2)
    k = np.linspace(-0.4, 0.4, 15)
    w = svi_total_variance(k, **true_p)
    fit = fit_slice("2026-12-18", 0.5, list(k), list(w))
    assert fit.model == "svi"
    assert fit.rmse < 1e-3


def test_sparse_slice_uses_flagged_fallback():
    fit = fit_slice("2026-12-18", 0.5, [-0.1, 0.0, 0.1], [0.02, 0.018, 0.021])
    assert fit.model == "pchip_fallback"
    assert fit.quality_flag == "fallback_sparse"


def test_calendar_violation_detected():
    surf = build_surface("X", "ts", {
        "2026-06-19": {"t": 0.25, "k": [-0.2, -0.1, 0.0, 0.1, 0.2],
                        "w": [0.030, 0.026, 0.025, 0.026, 0.030]},
        "2026-09-18": {"t": 0.50, "k": [-0.2, -0.1, 0.0, 0.1, 0.2],
                        "w": [0.015, 0.013, 0.012, 0.013, 0.015]},
    })
    assert surf.calendar_violations


def test_scenarios_deterministic_and_complete():
    positions = [Position("P", "A", 10), Position("P", "B", -5)]

    def price_fn(pos, sm, vs, roll):
        base = 5.0 if pos.contract_key == "A" else 3.0
        return pos.quantity * 100 * base * sm * (1 + vs)

    scns = default_scenarios()
    r1 = run_scenarios(positions, price_fn, scns)
    r2 = run_scenarios(positions, price_fn, scns)
    assert r1.pnl_by_scenario() == r2.pnl_by_scenario()
    assert len(r1.results) == len(scns) * len(positions)
    wid, wpnl = r1.worst_case()
    assert wpnl == min(r1.pnl_by_scenario().values())
