# Operator runbooks

## 1. Start of day
1. Verify broker session health (`adapter.is_healthy()`), scheduler and storage endpoints.
2. Refresh the instrument master (`discover_universe(session_date)`) and check for duplicates.
3. Start the collector; verify the first batch of events lands in `data/raw_market_events/`.
4. Run the smoke test: `PYTHONPATH=src python3 scripts/run_demo.py`.

## 2. Intraday
1. Monitor collected event counts and the rejected-quote ratio (`qc_quotes/`).
2. Review the forward confidence score distribution and the IV solver convergence ratio.
3. Escalate if any QC check remains in `fail` (see severity policy below).

## 3. End of day
1. Check the manifest (`data/manifests/dt=<date>/`): `status: success`.
2. Archive partitions; record code_version and threshold versions.

## 4. Replay / backfill
1. Load the raw events for the day (`raw_market_events`).
2. Instantiate `ReplayAdapter(events, master)` and rerun `run_day()` — same code path as live.
3. Compare live vs replay manifests (parity is verified automatically by `test_pipeline_replay.py`).

## 5. Incident response
1. Identify the failing layer: connectivity, data, analytics, or orchestration.
2. Restart only the affected service; raw writes are append-only, so no analytics state gets corrupted.
3. Replay the missing window through the ReplayAdapter and write a short incident note.

## Severity policy
- **S1**: data collection halted / storage unavailable → immediate intervention.
- **S2**: QC hard fail on a monitored underlying → same-session intervention.
- **S3**: degradation within tolerances → investigate and track.
- **S4**: informational → log and review later.
