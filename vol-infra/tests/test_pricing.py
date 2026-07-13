import math
from vol_infra.pricing.european import bs_price, bs_greeks
from vol_infra.pricing.american import crr_price, crr_greeks


def test_put_call_parity():
    s, k, t, r, q, sig = 100, 105, 0.5, 0.03, 0.01, 0.25
    c = bs_price(s, k, t, r, q, sig, "C")
    p = bs_price(s, k, t, r, q, sig, "P")
    assert abs((c - p) - (s * math.exp(-q * t) - k * math.exp(-r * t))) < 1e-10


def test_reference_case_hull():
    # Hull reference: S=42, K=40, r=10%, sigma=20%, T=0.5 -> C ~ 4.759, P ~ 0.808
    assert abs(bs_price(42, 40, 0.5, 0.10, 0.0, 0.20, "C") - 4.759) < 5e-3
    assert abs(bs_price(42, 40, 0.5, 0.10, 0.0, 0.20, "P") - 0.808) < 5e-3


def test_analytic_greeks_vs_finite_difference():
    s, k, t, r, q, sig = 100, 100, 0.25, 0.02, 0.0, 0.3
    g = bs_greeks(s, k, t, r, q, sig, "C")
    h = 1e-4
    fd_delta = (bs_price(s + h, k, t, r, q, sig, "C") - bs_price(s - h, k, t, r, q, sig, "C")) / (2 * h)
    fd_vega = (bs_price(s, k, t, r, q, sig + h, "C") - bs_price(s, k, t, r, q, sig - h, "C")) / (2 * h)
    assert abs(g.delta - fd_delta) < 1e-6
    assert abs(g.vega - fd_vega) < 1e-4


def test_american_degenerate_equals_european():
    # No-dividend American call == European call
    s, k, t, r, sig = 100, 95, 0.5, 0.05, 0.25
    assert abs(crr_price(s, k, t, r, 0.0, sig, "C", 600)
               - bs_price(s, k, t, r, 0.0, sig, "C")) < 0.02


def test_american_put_early_exercise_premium():
    s, k, t, r, sig = 100, 120, 0.5, 0.08, 0.20
    amer = crr_price(s, k, t, r, 0.0, sig, "P", 600)
    euro = bs_price(s, k, t, r, 0.0, sig, "P")
    assert amer >= euro
    assert amer >= k - s  # never below intrinsic


def test_crr_greeks_signs():
    g = crr_greeks(100, 100, 0.5, 0.03, 0.0, 0.25, "P")
    assert g.delta < 0 and g.gamma > 0 and g.vega > 0
