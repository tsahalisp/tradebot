# Backtester gaps found by tests/test_backtester_failure_modes.py (2026-12-24)

Nothing below has been fixed; each item is an `xfail(strict=True)` test (it turns red when fixed, so remove the marker then).

## Audit summary
- Engine: `backend/backtest.py::evaluate_pos(closes, pos, fee_bps, granularity)` -> `(metrics, trades)`; position at bar i earns `closes[i+1]/closes[i]-1`, fee = `fee_bps/1e4 * |Δpos|`. Metrics in `backend/metrics.py`. Library only: no CLI, no exit codes.
- Second engine: `agentic/backtest.py` (argparse: `--strategy --data --synthetic --seed --start --end --horizon --verbose --include-holdout`) with `core/data.py::load_csv`. No explicit `sys.exit`; failures are uncaught exceptions (exit 1 + traceback). Success = exit 0.
- Existing tests: `backend/tests/test_data_loading_quality.py` (datasource/holdings ingest) and `agentic/tests/check_validation.py` (script, not pytest: noise, planted edge, cash interest, leverage, accounting, holdout). Neither covered the engine's lag, flat portfolio, min-observations, bad-input handling or CLI exit codes.

## Gaps and proposed fixes
| # | Test | Gap | Proposed fix |
|---|------|-----|--------------|
| 1 | `test_evaluate_pos_under_20_obs_marked_insufficient` | `evaluate_pos` computes Sharpe etc. on 19 bars | In `evaluate_pos`, `if len(closes) < 20: return {"status": "insufficient data", "n_obs": len(closes)}, []` (constant `MIN_OBS = 20`). |
| 2 | `test_run_backtest_short_history_message_says_insufficient_data` | guard is 35 bars, message "not enough bars" | Return `{"error": "insufficient data: need >= 35 bars, got N"}`. |
| 3 | `test_engine_rejects_nan_inf_prices` | NaN/inf prices flow into equity/metrics silently | At top of `evaluate_pos`: `if not all(math.isfinite(c) and c > 0 for c in closes): raise ValueError("non-finite or non-positive close at index i")`. |
| 4 | `test_engine_rejects_empty_input` | empty input returns metrics | `raise ValueError("empty price series")` (or the insufficient-data result). |
| 5 | `test_engine_rejects_bad_dates` | `dates` accepted but never validated | In `evaluate`, if `dates` given: require strictly increasing, same length as closes, else `ValueError`. |
| 6 | `test_engine_rejects_signals_longer_than_prices` | extra signals silently dropped | `if len(pos) != len(closes): raise ValueError(...)` (shorter already raises IndexError, with an unhelpful message). |
| 7 | `test_csv_*_names_file`, `test_non_numeric_price_names_file` | `load_csv` errors ("Bad bar data: ...", pandas errors) never name the file | Wrap body of `load_csv` in try/except and re-raise `ValueError(f"{path}: {e}") from e`; make `validate_bars(df, name=path)` prefix the name. |
| 8 | `test_csv_inf_price_rejected` | `validate_bars` has no finiteness check (inf only caught incidentally) | Add `np.isfinite` check on OHLC. |
| 9 | `test_csv_empty_rows_rejected` | header-only CSV loads as an empty frame | `if df.empty: raise ValueError(f"{path}: no data rows")`. |
| 10 | `test_csv_non_monotonic_dates_rejected` | out-of-order dates silently re-sorted | Check `df.index.is_monotonic_increasing` before `sort_index()`; raise naming the file (or warn loudly if re-sorting is intended). |

Also noted (not tested): `agentic/backtest.py` has no minimum-bars check, so a 10-row CSV is backtested.
