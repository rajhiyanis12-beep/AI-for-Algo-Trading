from vol_infra.iv.solver import solve_iv
from vol_infra.pricing.european import bs_price


def test_iv_round_trip():
    s, k, t, r, q, sig = 100, 110, 0.5, 0.03, 0.01, 0.32
    price = bs_price(s, k, t, r, q, sig, "C")
    res = solve_iv("X", "ts", price, s, k, t, r, q, "C")
    assert res.converged
    assert abs(res.implied_vol - sig) < 1e-7
    assert abs(res.residual) < 1e-7


def test_price_below_intrinsic_is_structured_failure():
    res = solve_iv("X", "ts", 1.0, 100, 80, 0.5, 0.03, 0.0, "C")  # intrinsic ~ 20
    assert not res.converged
    assert res.failure_reason == "price_below_intrinsic"
    assert res.implied_vol is None


def test_price_above_upper_bound_fails():
    res = solve_iv("X", "ts", 150.0, 100, 100, 0.5, 0.03, 0.0, "C")
    assert not res.converged
    assert res.failure_reason == "price_above_no_arb_bound"
