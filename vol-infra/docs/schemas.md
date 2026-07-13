# Schemas and table contracts

| Table | Primary keys | Content |
|---|---|---|
| raw_market_events | session_id, event_id | Immutable raw events (bid/ask/last/OI), UTC receipt_ts |
| qc_quotes | contract_key | usable/reject decision + reason codes + threshold_version |
| forward_curve | underlying, expiry | Chosen forward, implied carry, confidence, quality label |
| iv_points | contract_key | Solved IV + full diagnostics (converged, iterations, residual, bounds, failure_reason) |
| surface_parameters | expiry, model_version | SVI parameters (a,b,ρ,m,σ) or fallback, RMSE, n_points, quality_flag |
| surface_grid | expiry, log_moneyness | Regularized total-variance grid |
| risk_lines | portfolio_id, contract_key | Line-level Greeks + monetized Greeks (dollar gamma/vega) |
| scenario_results | scenario_id, contract_key | Full-repricing PnL per scenario |
| qc_results | check_name, target_key | pass/warn/fail, measured value, threshold, reason_code |
| manifests | run_id | Lineage: code_version, counts, worst case, status |

Conventions: UTC ISO-8601 timestamps; ACT/365F day count; vega per unit of vol;
theta per year fraction; broker-agnostic canonical instrument key
`UNDERLYING|OPT|EXCHANGE|EXPIRY|STRIKE|RIGHT|MULT|CCY`.
