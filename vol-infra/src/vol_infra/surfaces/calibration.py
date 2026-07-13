"""Surface engine: per-maturity SVI calibration in total-variance space,
monotone-spline fallback for sparse slices, calendar diagnostics, and a
reconstructed queryable grid. Raw accepted points are always preserved.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import minimize

MIN_POINTS_SVI = 5
MAX_RMSE = 0.02
GRID_K = np.linspace(-0.5, 0.5, 41)
MODEL_VERSION = "surf-1.0.0"


def svi_total_variance(k, a, b, rho, m, sigma):
    k = np.asarray(k, dtype=float)
    return a + b * (rho * (k - m) + np.sqrt((k - m) ** 2 + sigma ** 2))


@dataclass
class SliceFit:
    expiry: str
    maturity_years: float
    model: str                        # svi / pchip_fallback / failed
    params: Optional[dict]
    rmse: float
    n_points: int
    accepted_k: List[float] = field(default_factory=list)
    accepted_w: List[float] = field(default_factory=list)
    grid_k: List[float] = field(default_factory=list)
    grid_w: List[float] = field(default_factory=list)
    quality_flag: str = "ok"
    model_version: str = MODEL_VERSION

    def total_variance(self, k: float) -> float:
        return float(np.interp(k, self.grid_k, self.grid_w))

    def implied_vol(self, k: float) -> float:
        return math.sqrt(max(self.total_variance(k), 1e-10) / self.maturity_years)


@dataclass
class SurfaceResult:
    underlying: str
    snapshot_ts: str
    slices: List[SliceFit]
    calendar_violations: List[str] = field(default_factory=list)

    def slice_for(self, expiry: str) -> Optional[SliceFit]:
        return next((s for s in self.slices if s.expiry == expiry), None)


def _fit_svi(k: np.ndarray, w: np.ndarray) -> Optional[dict]:
    def loss(p):
        a, b, rho, m, s = p
        return float(np.mean((svi_total_variance(k, a, b, rho, m, s) - w) ** 2))

    w_min, w_med = float(w.min()), float(np.median(w))
    x0 = [max(w_min * 0.5, 1e-6), max(w_med, 1e-4), -0.3, 0.0, 0.2]
    bounds = [(1e-8, w.max()), (1e-6, 10.0), (-0.999, 0.999), (-1.0, 1.0), (1e-4, 2.0)]
    res = minimize(loss, x0, method="L-BFGS-B", bounds=bounds)
    if not res.success:
        return None
    a, b, rho, m, s = res.x
    if a + b * s * (1 - abs(rho)) < -1e-8:   # basic positivity diagnostic
        return None
    return {"a": a, "b": b, "rho": rho, "m": m, "sigma": s}


def fit_slice(expiry: str, t: float, ks: List[float], ws: List[float]) -> SliceFit:
    k, w = np.asarray(ks, float), np.asarray(ws, float)
    order = np.argsort(k)
    k, w = k[order], w[order]

    if len(k) >= MIN_POINTS_SVI:
        params = _fit_svi(k, w)
        if params is not None:
            fitted = svi_total_variance(k, **params)
            rmse = float(np.sqrt(np.mean((fitted - w) ** 2)))
            if rmse <= MAX_RMSE:
                grid_w = svi_total_variance(GRID_K, **params)
                return SliceFit(expiry, t, "svi", params, rmse, len(k),
                                list(k), list(w), list(GRID_K),
                                list(np.maximum(grid_w, 1e-10)))
    if len(k) >= 2:   # conservative flagged fallback
        interp = PchipInterpolator(k, w, extrapolate=False)
        grid_w = interp(np.clip(GRID_K, k.min(), k.max()))
        grid_w = np.where(np.isnan(grid_w), np.interp(GRID_K, k, w), grid_w)
        rmse = 0.0
        return SliceFit(expiry, t, "pchip_fallback", None, rmse, len(k),
                        list(k), list(w), list(GRID_K),
                        list(np.maximum(grid_w, 1e-10)), quality_flag="fallback_sparse")
    return SliceFit(expiry, t, "failed", None, float("nan"), len(k),
                    list(k), list(w), quality_flag="fail_insufficient_points")


def build_surface(underlying: str, snapshot_ts: str,
                  points_by_expiry: Dict[str, dict]) -> SurfaceResult:
    """points_by_expiry[expiry] = {"t": float, "k": [...], "w": [...]}"""
    slices = [fit_slice(e, d["t"], d["k"], d["w"])
              for e, d in sorted(points_by_expiry.items(), key=lambda kv: kv[1]["t"])]
    fitted = [s for s in slices if s.model != "failed"]
    violations = []
    for prev, nxt in zip(fitted, fitted[1:]):     # calendar monotonicity at k=0
        if nxt.total_variance(0.0) < prev.total_variance(0.0) - 1e-6:
            violations.append(f"calendar_violation:{prev.expiry}->{nxt.expiry}")
    return SurfaceResult(underlying, snapshot_ts, slices, violations)
