# vol-infra — Volatility Infrastructure Platform

**Retake project — AI for Algorithmic Trading**
**Group: Rajhi Yanis · Salmon Pierre · Meredith Enzo · Gilhodes Nicolas**

Python implementation of the sixteen-step industrial roadmap ("Industrial Roadmap for a Volatility Infrastructure Platform", v4.0). The platform is deliberately *strategy-agnostic*: it covers market-data capture, forward reconstruction, implied-volatility inversion, surface calibration, pricing, Greeks, scenario risk, QC and orchestration — with no alpha logic whatsoever.

---

## Architecture

Five separated layers, following the specification's engineering principles (determinism, layer separation, idempotency, provenance):

```
connectivity  →  raw capture  →  normalized market state  →  derived analytics  →  portfolio risk
(adapter)        (append-only)    (deterministic snapshots)    (forwards, IV,        (Greeks, scenarios,
                                                                surface, pricing)      aggregates, QC)
```

```
vol-infra/
├── configs/                 # QC thresholds, scenario grid, universe, pricing (versioned)
├── docs/                    # runbooks, table schemas, environment
├── scripts/run_demo.py      # full end-to-end pipeline + replay parity check
├── src/vol_infra/
│   ├── connectivity/        # BrokerAdapter (ABC) + SyntheticAdapter + ReplayAdapter
│   ├── universe/            # canonical instrument master, broker-agnostic keys
│   ├── collectors/          # append-only raw capture (no analytics in the callback)
│   ├── snapshots/           # pure builder: raw events → market-state snapshot
│   ├── forwards/            # put-call parity forward, liquidity weights, MAD rejection, confidence score
│   ├── iv/                  # bracketed Brent inversion + structured diagnostics
│   ├── surfaces/            # per-slice SVI calibration in total variance + flagged PCHIP fallback
│   ├── pricing/             # forward-consistent Black-Scholes (analytic Greeks) + CRR American
│   ├── risk/                # line-level Greeks, aggregation, scenario engine (full repricing)
│   ├── qc/                  # quote filter (reason codes) + pass/warn/fail validation framework
│   ├── storage/             # date-partitioned store, identical live/replay schemas, manifests
│   └── orchestration/       # run_day(): canonical daily sequence (Part IV-F)
└── tests/                   # 16 tests: pricing, solver, forwards, surface, scenarios, replay parity
```

## Installation and usage

```bash
pip install -r requirements.txt
PYTHONPATH=src python3 scripts/run_demo.py    # full pipeline + replay
PYTHONPATH=src python3 -m pytest tests/ -q    # 16 tests
```

The demo generates a deterministic synthetic session (reference SVI surface + microstructure noise + ~5% deliberately pathological quotes), runs the full sixteen-step pipeline, publishes the daily manifest, then **replays the same raw events through `ReplayAdapter` and verifies the analytics are identical** (replay = same code path as live).

## Mapping to the sixteen-step roadmap

| Steps | Module(s) | Acceptance criterion verified |
|---|---|---|
| 1 — Access & environments | `connectivity/adapter.py`, `docs/environment.md` | Connectivity smoke test without placing orders |
| 2 — Instrument master | `universe/contracts.py` | Reproducible universe, deterministic dedupe, canonical key round-trip |
| 3 — Ingestion | `collectors/collector.py` | Append-only capture, callbacks free of analytics |
| 4 — Storage | `storage/store.py`, `docs/schemas.md` | Identical live/replay schemas, lineage manifests |
| 5 — Spot builder | `snapshots/builder.py` | Labeled fallbacks (`reference_type`), pure deterministic builder |
| 6 — Forward & carry | `forwards/engine.py` | Liquidity-weighted parity forward, MAD rejection, diagnostics bundle, confidence score |
| 7 — Quote QC | `qc/quote_filter.py` | Stable, exhaustive reason codes, auditable decisions |
| 8 — IV solver | `iv/solver.py` | Bracketed Brent, intrinsic/no-arb bounds, structured failures (never silent NaN) |
| 9 — Surface | `surfaces/calibration.py` | SVI in total variance, flagged fallback, reconstructed grid, calendar check |
| 10 — Pricing | `pricing/european.py`, `pricing/american.py` | Reference cases (Hull), degenerate American = European |
| 11 — Greeks & risk | `risk/aggregation.py` | Analytic vs finite-difference Greeks, dollar gamma/vega, line + aggregate |
| 12 — Scenarios | `risk/scenarios.py` | Versioned grid, full repricing, worst case + top contributors, reproducible |
| 13 — Historical replay | `connectivity/ReplayAdapter` + `tests/test_pipeline_replay.py` | Replay ≡ live under the same code version |
| 14 — Validation | `qc/checks.py` | Named pass/warn/fail checks with versioned thresholds |
| 15 — Orchestration | `orchestration/jobs.py` | Canonical run sequence, structured logs, one manifest per run |
| 16 — Handover | `README.md`, `docs/runbooks.md` | SOD/intraday/EOD/replay/incident runbooks |

## Demo results (synthetic session, 2026-04-06)

- 518 raw events collected, 125 usable quotes after QC (injected crossed / sub-intrinsic / zero quotes rejected with reason codes);
- forwards recovered within < 0.5% of the theoretical forward, confidence 0.98 across all 5 maturities;
- 5 SVI slices calibrated, RMSE ≤ 0.0013 in total variance, no calendar violation;
- IV solver convergence: 124/125;
- worst-case scenario `spot_dn_10` with top-contributor attribution;
- **replay/live parity: OK** (identical manifests).

---

## Task allocation

| Member | Scope | Deliverables |
|---|---|---|
| **Rajhi Yanis** | Data & connectivity layer (steps 1–5) | `connectivity/` (adapter pattern, `SyntheticAdapter`, `ReplayAdapter`), `universe/contracts.py` (instrument master, canonical keys), `collectors/`, `snapshots/builder.py`, `storage/store.py`, `configs/universe.yaml`, `docs/environment.md` |
| **Salmon Pierre** | Mathematical core (steps 6, 8, 10) | `forwards/engine.py` (parity, liquidity weighting, MAD, confidence), `iv/solver.py` (bracketed Brent, no-arb bounds, diagnostics), `pricing/european.py` and `pricing/american.py` (BS + CRR, unit conventions), `configs/pricing.yaml`, tests `test_pricing.py`, `test_iv_solver.py`, `test_forwards.py` |
| **Meredith Enzo** | Surface & risk (steps 9, 11, 12) | `surfaces/calibration.py` (SVI in total variance, PCHIP fallback, calendar diagnostics), `risk/aggregation.py` (line/aggregate Greeks, monetization), `risk/scenarios.py` (versioned grid, full repricing, worst case), `configs/scenarios.yaml`, tests `test_surface_and_scenarios.py` |
| **Gilhodes Nicolas** | QC, orchestration & production (steps 7, 13–16) | `qc/quote_filter.py` and `qc/checks.py` (reason codes, pass/warn/fail framework), `orchestration/jobs.py` (`run_day` pipeline, lineage manifests), replay/backfill and parity test `test_pipeline_replay.py`, `scripts/run_demo.py`, `configs/qc.yaml`, `docs/runbooks.md`, `docs/schemas.md`, `README.md` |

Final integration, cross code review, and validation of the test suite were carried out jointly by all four members.
