"""End-to-end demo: synthetic session -> full pipeline -> replay parity check."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from datetime import date

from vol_infra.connectivity.adapter import SyntheticAdapter, ReplayAdapter
from vol_infra.orchestration.jobs import run_day
from vol_infra.storage.store import Store


def main():
    session_date = date(2026, 4, 6)
    store = Store(os.path.join(os.path.dirname(__file__), "..", "data"))

    adapter = SyntheticAdapter(symbol="SYN", spot=100.0, seed=42)
    out = run_day(adapter, store, "SYN", session_date)
    m = out["manifest"]

    print("\n=== DAILY MANIFEST ===")
    for k, v in m.items():
        print(f"  {k}: {v}")

    print("\n=== FORWARD CURVE ===")
    for e, f in sorted(out["forwards"].items()):
        print(f"  {e}  T={f.maturity_years:.3f}  F={f.chosen_forward:.4f}  "
              f"carry={f.implied_carry:+.4f}  conf={f.confidence_score:.2f} ({f.quality_label})")

    print("\n=== SURFACE SLICES ===")
    for s in out["surface"].slices:
        atm = s.implied_vol(0.0) if s.model != "failed" else float("nan")
        print(f"  {s.expiry}  model={s.model:<15} rmse={s.rmse:.5f}  "
              f"pts={s.n_points}  ATM vol={atm:.4f}")

    print("\n=== PORTFOLIO AGGREGATES ===")
    for pid, agg in out["aggregates"].items():
        print(f"  {pid}: delta={agg['delta']:+.1f}  $gamma={agg['dollar_gamma']:+.0f}  "
              f"$vega={agg['dollar_vega']:+.0f}  MV={agg['market_value']:+.0f}")

    rep = out["scenario_report"]
    print("\n=== SCENARIO PNL ===")
    for sid, pnl in rep.pnl_by_scenario().items():
        print(f"  {sid:<14} {pnl:+12.2f}")
    wid, wp = rep.worst_case()
    print(f"  worst case: {wid} ({wp:+.2f}); top contributors:")
    for r in rep.top_contributors(wid):
        print(f"    {r.contract_key}  pnl={r.pnl:+.2f}")

    replay = ReplayAdapter(out["events"], out["master"])
    out2 = run_day(replay, store, "SYN", session_date)
    same = out2["manifest"]["worst_case_pnl"] == m["worst_case_pnl"] and \
           out2["manifest"]["iv_solved"] == m["iv_solved"]
    print(f"\n=== REPLAY PARITY: {'OK - identical analytics' if same else 'MISMATCH'} ===")


if __name__ == "__main__":
    main()
