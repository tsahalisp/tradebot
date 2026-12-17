# Walk-forward splitter: gaps found by tests/test_walk_forward_split_invariants.py (2026-12-17)

Code under test: `agentic/core/validation.py` (`make_folds`, `walk_forward`) and `agentic/core/data.py` (`load_csv`, `validate_bars`).
Each gap is an `xfail(strict=True)` test; when the fix lands the test XPASSes and fails loudly, prompting removal of the marker.
Nothing in `agentic/` was changed. All fixes below are proposals for Peter to approve.

## 1. No embargo / purge between train and test
`make_folds` sets test start = train end + 1 bar. Any strategy whose exit/label looks N bars ahead (e.g. `max_bars_held`) can have train trades whose outcome overlaps the first test bars.
Proposal: add `embargo_bars: int = 0` to `make_folds`; `c = b + 1 + embargo_bars`; wire to `validation.embargo_bars` in YAML (default 0 keeps current results). Suggested value >= `max_bars_held`.
Test: `test_embargo_parameter_is_respected`.

## 2. "Insufficient data" is not labelled
Too-short input raises `ValueError` (safe, nothing computed) but with messages like "Indicators never warm up..." or "Only X usable years...". No explicit minimum-observation guard (<20 rows).
Proposal: at top of `walk_forward`: `if len(df) < 20: raise ValueError("insufficient data: N rows (<20)")`, and prefix the no-folds message with "insufficient data:".
Test: `test_insufficient_data_is_labelled_as_such`.

## 3. Bad-data errors do not name the file
`validate_bars` raises "Bad bar data: ..." without a path; an empty CSV raises pandas `EmptyDataError` without the path.
Proposal: in `load_csv`, wrap read + `validate_bars` in `try/except (ValueError, pd.errors.EmptyDataError) as e: raise ValueError(f"{path}: {e}") from e`.
Test: `test_errors_name_the_file[nan|dup|empty]`.

## 4. Non-finite volume (and non-finite prices) not checked
`validate_bars` tests `isna()` only. `inf` close happens to fail the OHLC consistency check, but `inf` volume (or inf in all four prices) passes.
Proposal: in `validate_bars`: `if not np.isfinite(df[REQUIRED].to_numpy()).all(): problems.append("NaN/inf values")`.
Test: `test_inf_volume_raises`.

## 5. Non-monotonic dates silently re-sorted
`load_csv` calls `.sort_index()`, hiding out-of-order rows (a sign of a corrupted/merged export).
Proposal: before sorting, `if not df.index.is_monotonic_increasing: raise ValueError(f"{path}: dates not in increasing order")` (or log a loud warning if re-sorting is intended).
Test: `test_non_monotonic_dates_are_flagged`.

## Observations (no test failure)
- `validate.py main()` has no try/except: a missing/malformed `--data` file ends as an uncaught exception (exit 1 with traceback), which is loud, but the exit code is not a documented convention.
