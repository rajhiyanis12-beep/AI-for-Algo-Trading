"""End-of-day pipeline orchestration (canonical run order, Part IV-F).

The exact same run_day() is used for live (SyntheticAdapter / IbkrAdapter)
and for replay (ReplayAdapter): single code path, versioned manifest.
"""
from __future__ import annotations
import math
from dataclasses import asdict
from datetime import date
from typing import List, Optional

from .. import __version__
from ..collectors.collector import RawCollector
from ..connectivity.adapter import BrokerAdapter
from ..forwards.engine import estimate_forward
from ..iv.solver import solve_iv
from ..pricing.european import bs_greeks
from ..qc import checks
from ..qc.quote_filter import filter_quotes
from ..risk.aggregation import Position, aggregate, build_risk_line
from ..risk.scenarios import default_scenarios, run_scenarios
from ..snapshots.builder import build_snapshot
from ..storage.store import Store
from ..surfaces.calibration import build_surface
from ..utils.dates import year_fraction
from ..utils.logging_utils import build_logger

log = build_logger("vol_infra.jobs")


def run_day(adapter: BrokerAdapter, store: Store, symbol: str,
            session_date: date, rate: float = 0.03,
            positions: Optional[List[Position]] = None) -> dict:
    dt = session_date.isoformat()
    snapshot_ts = f"{dt}T15:30:00+00:00"
    run_id = f"{dt}_eod_001"

    # 1-3. connectivity, universe, collection
    master = adapter.discover_universe(session_date)
    collector = RawCollector(adapter, store, dt)
    events = collector.run()
    log.info("collected %d raw events", len(events))

    # 4. snapshot
    snap = build_snapshot(events, snapshot_ts, master, symbol)
    log.info("snapshot spot=%.4f (%s)", snap.reference_spot, snap.reference_type)

    # 5. quote QC
    usable, decisions = filter_quotes(snap)
    store.write_table("qc_quotes", dt, "quote_decisions",
                      [asdict(d) for d in decisions])

    # 6. forwards per maturity
    expiries = sorted({r.contract.expiry for r in snap.option_rows})
    qc_results, forwards, iv_rows, points_by_expiry = [], {}, [], {}
    for e in expiries:
        t = year_fraction(session_date, e)
        fr = estimate_forward(snap, e, t, rate)
        forwards[e] = fr
        qc_results.append(checks.check_forward_confidence(f"{symbol}:{e}", fr.confidence_score))
        if fr.chosen_forward is None:
            continue
        q = fr.implied_carry if fr.implied_carry is not None else 0.0

        # 7. IV inversion on the filtered set
        ks, ws = [], []
        attempted = converged = 0
        for row in usable:
            c = row.contract
            if c.expiry != e or row.mid is None:
                continue
            attempted += 1
            res = solve_iv(c.instrument_key, snapshot_ts, row.mid,
                           snap.reference_spot, c.strike, t, rate, q, c.right)
            iv_rows.append(asdict(res))
            if res.converged:
                converged += 1
                k = math.log(c.strike / fr.chosen_forward)
                ks.append(k)
                ws.append(res.implied_vol ** 2 * t)
        if attempted:
            qc_results.append(checks.check_solver_convergence(f"{symbol}:{e}", converged, attempted))
        points_by_expiry[e.isoformat()] = {"t": t, "k": ks, "w": ws}

    store.write_table("forward_curve", dt, "forwards", [{
        "underlying": f.underlying, "expiry": f.expiry, "maturity_years": f.maturity_years,
        "chosen_forward": f.chosen_forward, "implied_carry": f.implied_carry,
        "confidence_score": f.confidence_score, "quality_label": f.quality_label,
        "n_candidates": len(f.candidates)} for f in forwards.values()])
    store.write_table("iv_points", dt, "iv_points", iv_rows)

    # 8. surface
    surface = build_surface(symbol, snapshot_ts, points_by_expiry)
    for sl in surface.slices:
        qc_results.append(checks.check_surface_fit(f"{symbol}:{sl.expiry}", sl.rmse))
    qc_results.append(checks.check_calendar_sanity(symbol, surface.calendar_violations))
    store.write_table("surface_parameters", dt, "slices", [{
        "expiry": s.expiry, "maturity_years": s.maturity_years, "model": s.model,
        "rmse": s.rmse, "n_points": s.n_points, "quality_flag": s.quality_flag,
        **(s.params or {})} for s in surface.slices])
    store.write_table("surface_grid", dt, "grid", [
        {"expiry": s.expiry, "log_moneyness": k, "total_variance": w}
        for s in surface.slices for k, w in zip(s.grid_k, s.grid_w)])

    # coverage QC
    qc_results.append(checks.check_chain_coverage(
        symbol, len(usable), len(snap.option_rows)))

    # 9-10. risk + scenarios on a synthetic demo book if none supplied
    if positions is None:
        liquid = [r for r in usable
                  if abs(math.log(r.contract.strike / snap.reference_spot)) < 0.06][:6]
        positions = [Position("DEMO", r.contract.instrument_key,
                              10 if i % 2 == 0 else -5)
                     for i, r in enumerate(liquid)]

    def vol_for(contract, t):
        e = contract.expiry.isoformat()
        sl = surface.slice_for(e)
        f = forwards[contract.expiry].chosen_forward or snap.reference_spot
        k = math.log(contract.strike / f)
        return sl.implied_vol(k) if sl and sl.model != "failed" else 0.2

    lines = []
    for p in positions:
        c = master.resolve_contract(p.contract_key)
        t = year_fraction(session_date, c.expiry)
        g = bs_greeks(snap.reference_spot, c.strike, t, rate,
                      forwards[c.expiry].implied_carry or 0.0, vol_for(c, t), c.right)
        lines.append(build_risk_line(p, g, snap.reference_spot, c.multiplier))
    aggregates = aggregate(lines)
    store.write_table("risk_lines", dt, "lines", [asdict(l) for l in lines])

    def price_fn(pos: Position, spot_mult, vol_shift, roll):
        c = master.resolve_contract(pos.contract_key)
        t = max(year_fraction(session_date, c.expiry) - roll, 1e-6)
        sigma = max(vol_for(c, t) + vol_shift, 1e-4)
        from ..pricing.european import bs_price
        px = bs_price(snap.reference_spot * spot_mult, c.strike, t, rate,
                      forwards[c.expiry].implied_carry or 0.0, sigma, c.right)
        return pos.quantity * c.multiplier * px

    report = run_scenarios(positions, price_fn, default_scenarios())
    worst_id, worst_pnl = report.worst_case()
    store.write_table("scenario_results", dt, "results",
                      [asdict(r) for r in report.results])

    # 11. QC report + manifest
    store.write_table("qc_results", dt, "checks", [asdict(r) for r in qc_results])
    summary = checks.summarize(qc_results)
    manifest = {
        "run_id": run_id, "environment": "demo", "code_version": f"vol-infra-{__version__}",
        "symbol": symbol, "session_date": dt,
        "event_count": len(events), "usable_quotes": len(usable),
        "iv_solved": sum(1 for r in iv_rows if r["converged"]),
        "surface_models": {s.expiry: s.model for s in surface.slices},
        "worst_case_scenario": worst_id, "worst_case_pnl": round(worst_pnl, 2),
        "qc_summary": summary, "status": "success" if summary["fail"] == 0 else "completed_with_qc_fails",
    }
    store.write_manifest(dt, manifest)
    log.info("run %s complete: %s", run_id, manifest["status"])
    return {"manifest": manifest, "snapshot": snap, "forwards": forwards,
            "surface": surface, "risk_lines": lines, "aggregates": aggregates,
            "scenario_report": report, "events": events, "master": master}
