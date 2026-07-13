from datetime import date
from vol_infra.connectivity.adapter import SyntheticAdapter, ReplayAdapter
from vol_infra.orchestration.jobs import run_day
from vol_infra.storage.store import Store


def test_replay_matches_live(tmp_path):
    d = date(2026, 4, 6)
    live = run_day(SyntheticAdapter(seed=11), Store(str(tmp_path / "a")), "SYN", d)
    replay = run_day(ReplayAdapter(live["events"], live["master"]),
                     Store(str(tmp_path / "b")), "SYN", d)
    m1, m2 = live["manifest"], replay["manifest"]
    assert m1["iv_solved"] == m2["iv_solved"]
    assert m1["usable_quotes"] == m2["usable_quotes"]
    assert m1["worst_case_pnl"] == m2["worst_case_pnl"]
    assert m1["surface_models"] == m2["surface_models"]
