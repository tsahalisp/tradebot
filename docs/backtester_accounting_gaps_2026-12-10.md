# Backtester accounting gaps (2026-12-10)

Found by `tests/test_backtester_accounting_invariants.py`. Nothing in the backtester was changed; each gap is an `xfail` test. Fixes below are **proposals only**.

## What exists (inventory)
- **Return/cost loop:** `backend/backtest.py::evaluate_pos(closes, pos, fee_bps, granularity)`. The position chosen at bar i is realized into i+1. Cost is `fee * |pos[i]-pos[i-1]|` for i>0. Metrics come from `backend/metrics.py::compute_metrics`.
  - No CLI. `run_backtest()` returns `{"error": ...}` dicts; `<35` bars gives `"not enough bars"`.
  - `backend/validate.py` requires `>=120` bars.
- **Trade-level engine:** `agentic/backtest.py` (CLI) with `core/execution.py::PaperBroker` for slippage and commission, and `core/risk.py::RiskManager.position_size` for sizing and the `max_position_pct` cap.
  - CLI args: `--strategy --data --synthetic --seed --start --end --horizon --verbose --include-holdout`.
  - Exit-code convention: none. `main()` never calls `sys.exit`, so success is 0 and any bad input is an uncaught exception (traceback, exit 1). Only `agentic/validate.py` uses `sys.exit("msg")` (holdout guard).
- **Existing tests:** `agentic/tests/check_validation.py` (script-style: noise, planted edge, cash interest, leverage interest, P&L+financing = equity change, holdout) and `backend/tests/test_data_loading_quality.py` (ingest). None tested `evaluate_pos` return/cost directly.
- **Environment:** pandas is not installed in the worker sandbox. The 6 `load_csv` file-ingest tests were **skipped** and are unverified. They are written against a read of `core/data.py`.

## Gaps (each has an xfail test)
1. **No entry cost on the opening position** (`evaluate_pos`, `if i > 0 and ...`). An always-long strategy pays 0 entry cost.
   - Fix: keep a `prev = 0.0` before the loop and charge `fee*abs(pos[i]-prev)` for every i. This changes published numbers slightly, so version it. Also charge the closing exit at the last bar, since `trades` already counts `2*fee`.
2. **Negative equity is not clamped or flagged**. A 3x position on a -40% day gives equity < 0.
   - Fix: `equity.append(max(0.0, equity[-1]*(1+r)))`, set `ruin=True`, and add `"ruined"` to the metrics.
3. **No leverage/position limit in `evaluate_pos`**. Only `vol_target` caps itself.
   - Fix: add `max_leverage=1.5` (or reject with `ValueError`) and a `"max_abs_position"` metric.
4. **No short-sample guard in `evaluate_pos`**. It computes Sharpe on 5 bars.
   - Fix: `if len(closes) < 20: return {"insufficient_data": True, "n": len(closes)}, []`. The error text in `run_backtest` should use the same marker, `"insufficient data"`; it currently says `"not enough bars"` at 35.
5. **NaN/inf closes** flow through to NaN metrics, unflagged.
   - Fix: `if not np.isfinite(closes).all(): raise ValueError(f"non-finite close at index {i}")`.
6. **Empty input** returns an all-zero metrics dict as if it succeeded.
   - Fix: raise `ValueError("empty price series")`.
7. **`len(pos) > len(closes)`** is silently truncated. A shorter `pos` already raises `IndexError`.
   - Fix: `if len(pos) != len(closes): raise ValueError(...)`.
8. **File ingest (`agentic/core/data.py::load_csv`/`validate_bars`)**: errors (NaN, duplicates, empty/header-only file) do not name the file, and `inf` is caught only by accident via the OHLC check.
   - Unsorted/shuffled dates are silently sorted with no flag.
   - Fix: wrap with `raise ValueError(f"{path}: ...") from e`, add `np.isfinite` to `validate_bars`, and warn or raise when the index was not monotonic on read.
   - Unverified here (no pandas).

## Passing invariants (for the record)
- Constant 1.0 with zero cost equals buy-and-hold, matching an independent numpy recomputation.
- A coin-flip placebo has no excess return over a driftless benchmark (|t|<3 over 300 placebos).
- Daily net = gross - fee*turnover for days after the first.
- Cost scales with trade size.
- `position_size` never exceeds `max_position_pct` and gives 0 shares on non-positive equity.
- `vol_target` respects its cap.
- `PaperBroker` slippage and commission arithmetic.
