# Point-in-time universe: gaps found by tests (2026-12-23)

Code: `backend/universe.py` (`fetch_history`, `members_asof`, `ever_members`, `coverage`) and its only consumer `backend/momentum_pit.py`.
Tests: `tests/test_universe_point_in_time_failure_modes.py` (xfail(strict) = gap below). Nothing in the code was changed; these are proposals.

## 1. As-of-D depends on rows after D
`members_asof` starts from today's `current` list and undoes later changes, so cutting change rows after D (keeping `current`) resurrects names added after D. Inherent to the backward walk, but undocumented.
Proposed: document it, and add `members_asof(..., strict=True)` that raises when the log is shorter than `fetched` date / `current` is not consistent with the newest change. Optionally store dated snapshots so truncation is safe.

## 2. <20 names: silent skip then crash
`momentum_pit.main()` does `if len(row) < 20: continue`, then `statistics.mean([])` raises `StatisticsError` with no message.
Proposed: count skipped months, print `insufficient data (n=<k> < 20)` and return non-zero without computing stats; same guard before `rep()`/t-stats when `len(top) < 20` months.

## 3. `fetch_history` swallows cache errors, validates nothing
`except Exception: pass` falls through to the network on an empty/corrupt cache; wrong shape, NaN/inf dates, duplicate or non-monotonic change rows are accepted silently; errors never name the file. Missing cache is a legitimate fetch, but a network failure then does not name the cache path.
Proposed: a `_validate(d, path)` raising `ValueError(f"{path}: ...")` for: not a dict with `current`/`changes`; unparsable (`_parse_date`) / NaN / inf dates; duplicate (date, add, remove) rows; and non-monotonic dates (or sort explicitly and warn). Only a *missing* file triggers a fetch; a present-but-bad file must raise. CLI entry should catch `ValueError`, print to stderr and `sys.exit(2)`.

## 4. Price cache (`sp500_monthly.csv`) unvalidated
`load_prices` reads with `pd.read_csv` and no checks: NaN/inf, duplicate and non-monotonic index rows pass silently (NaN is dropped by `dropna`, inf is not filtered); empty/malformed files raise pandas errors not naming the file.
Proposed: `_validate_prices(px, path)` — index monotonic and unique, no inf, NaN share below a threshold, numeric dtypes, non-empty — raising `ValueError` naming `path`; `main()` exits non-zero.

## No CLI / exit-code convention
Neither module has argparse. `momentum_pit.py` runs `main()` under `__main__` with no arguments; errors surface as uncaught exceptions (exit 1). Importing it performs network I/O (`U.fetch_history()` at module level), so tests stub `fetch_history` and `yfinance`.
