import math
from datetime import date
from vol_infra.connectivity.adapter import SyntheticAdapter
from vol_infra.collectors.collector import RawCollector
from vol_infra.snapshots.builder import build_snapshot
from vol_infra.forwards.engine import estimate_forward
from vol_infra.storage.store import Store
from vol_infra.utils.dates import year_fraction


def _snapshot(tmp_path):
    d = date(2026, 4, 6)
    a = SyntheticAdapter(seed=7)
    master = a.discover_universe(d)
    events = RawCollector(a, Store(str(tmp_path)), d.isoformat()).run()
    return d, master, build_snapshot(events, "ts", master, "SYN")


def test_forward_recovers_carry(tmp_path):
    d, master, snap = _snapshot(tmp_path)
    expiry = sorted({o.expiry for o in master.options})[2]
    t = year_fraction(d, expiry)
    fr = estimate_forward(snap, expiry, t, rate=0.03)
    theo = 100.0 * math.exp((0.03 - 0.01) * t)
    assert fr.chosen_forward is not None
    assert abs(fr.chosen_forward - theo) / theo < 0.005
    assert fr.quality_label in ("high", "low")
    assert any(c.quality_flag == "accepted" for c in fr.candidates)


def test_forward_diagnostics_present(tmp_path):
    d, master, snap = _snapshot(tmp_path)
    expiry = sorted({o.expiry for o in master.options})[0]
    fr = estimate_forward(snap, expiry, year_fraction(d, expiry), 0.03)
    for c in fr.candidates:
        assert c.weight > 0 and c.call_mid > 0 and c.put_mid > 0
