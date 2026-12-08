# Universe / point-in-time gaps (2026-12-08)

Found by `backend/tests/test_universe_point_in_time_invariants.py`. Nothing in the code was changed; each item is a **proposal** for Peter to approve.

## What exists
- `backend/universe.py` — library only, **no CLI, no exit codes**. `fetch_history()` (Wikipedia change log -> `~/.tradebot/sp500_history.json`), `members_asof(date, d)`, `ever_members(d)`, `coverage(d)`.
- `backend/momentum_pit.py` — script, **no arguments**, exit code 0 unless an uncaught exception (1). Runs `fetch_history()` at import time (network).
- Prior tests for these modules: none.

## Gaps
- **G1 – lookahead structure.** `members_asof` starts from *today's* list and undoes changes dated after D, so it needs post-D rows; a cache truncated at D yields a wrong universe. Membership facts are historical, so this is not data leakage, but results are only reproducible with the full log. Fix: store dated snapshots (`{date: [members]}`) or assert in `members_asof` that `fetched >= date`; document that the log must be complete up to `fetched`.
- **G2 – no validation of loaded data.** Duplicates, NaN/inf tickers, empty history, unsorted dates, and NaN/inf prices in the monthly CSV all pass silently. Fix: add `validate_history(d, path)` called by `fetch_history` that raises `ValueError(f"{path}: ...")` for each case; same for `load_prices`.
- **G3 – malformed cache is swallowed.** `except Exception: pass` in `fetch_history` then refetches over the network, hiding corruption (and giving a different universe over time). Fix: catch `json.JSONDecodeError`, raise `RuntimeError(f"{CACHE} is malformed: ...")` unless `force=True`; also require keys `current` and `changes`.
- **G4 – <20 observations not marked.** `momentum_pit.main` does `continue` for months with <20 eligible names and prints nothing; if all months skip it crashes in `statistics`. Fix: count skipped months, print `insufficient data (n<20)` per month/summary, exit non-zero if none computed.
- **G5 – empty price cache.** `load_prices` ignores every download failure and writes an empty `sp500_monthly.csv`, which later loads as a valid empty panel. Fix: raise if fewer than a minimum number of tickers downloaded and do not write the cache.

## Test status in this environment
pandas/yfinance are not installed, so the 3 `momentum_pit` tests (G2 prices, G4, G5) are **skipped, unverified**; run them where pandas is available.
