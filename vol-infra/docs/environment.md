# Environment

## Installation
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Smoke test
```bash
PYTHONPATH=src python3 scripts/run_demo.py
PYTHONPATH=src python3 -m pytest tests/ -q
```

## Moving to IBKR production
Implement `IbkrAdapter(BrokerAdapter)` (ib_insync) exposing the exact same
interface as `SyntheticAdapter`: `connect / is_healthy / discover_universe / stream_events`.
No other layer changes — that is the point of the adapter pattern.
Credentials are loaded through environment variables, never hard-coded.
