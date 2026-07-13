"""Validation framework (Step 14): named checks with stable reason codes."""
from __future__ import annotations
from dataclasses import dataclass
from typing import List

THRESHOLDS = {
    "min_chain_coverage": 0.60,
    "min_solver_convergence": 0.97,
    "max_fit_rmse": 0.02,
    "min_forward_confidence": 0.2,
}
THRESHOLD_VERSION = "qc-checks-1.0.0"


@dataclass(frozen=True)
class QcResult:
    check_name: str
    target_key: str
    status: str            # pass / warn / fail
    measured_value: float
    threshold: float
    reason_code: str
    threshold_version: str = THRESHOLD_VERSION


def check_chain_coverage(target: str, usable: int, total: int) -> QcResult:
    ratio = usable / total if total else 0.0
    thr = THRESHOLDS["min_chain_coverage"]
    status = "pass" if ratio >= thr else "fail"
    return QcResult("chain_coverage", target, status, round(ratio, 4), thr,
                    "" if status == "pass" else "coverage_below_threshold")


def check_solver_convergence(target: str, converged: int, attempted: int) -> QcResult:
    ratio = converged / attempted if attempted else 0.0
    thr = THRESHOLDS["min_solver_convergence"]
    status = "pass" if ratio >= thr else ("warn" if ratio >= thr - 0.05 else "fail")
    return QcResult("iv_solver_convergence", target, status, round(ratio, 4), thr,
                    "" if status == "pass" else "convergence_below_threshold")


def check_surface_fit(target: str, rmse: float) -> QcResult:
    thr = THRESHOLDS["max_fit_rmse"]
    ok = rmse == rmse and rmse <= thr   # NaN-safe
    return QcResult("surface_fit_rmse", target, "pass" if ok else "fail",
                    rmse, thr, "" if ok else "fit_rmse_above_threshold")


def check_forward_confidence(target: str, confidence: float) -> QcResult:
    thr = THRESHOLDS["min_forward_confidence"]
    status = "pass" if confidence >= thr else "fail"
    return QcResult("forward_confidence", target, status, confidence, thr,
                    "" if status == "pass" else "forward_low_confidence")


def check_calendar_sanity(target: str, violations: List[str]) -> QcResult:
    status = "pass" if not violations else "fail"
    return QcResult("calendar_sanity", target, status, float(len(violations)), 0.0,
                    "" if status == "pass" else ";".join(violations))


def summarize(results: List[QcResult]) -> dict:
    return {
        "pass": sum(r.status == "pass" for r in results),
        "warn": sum(r.status == "warn" for r in results),
        "fail": sum(r.status == "fail" for r in results),
    }
