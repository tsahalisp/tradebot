# Walk-forward splitter gaps (2026-12-01)

Found by `tests/test_walk_forward_splitter_invariants.py` against `agentic/core/validation.py`
(`make_folds`, `walk_forward`). No existing module was changed; each item below is an
`xfail(strict=True)` test. These are proposals only.

## What exists
- Splitter/runner: `agentic/core/validation.py` (`make_folds`, `walk_forward`, `run_window`).
  `backend/validate.py` is a separate single 70/30 split (no folds).
- Prior coverage: `agentic/tests/check_validation.py`, a script (not pytest): noise stays quiet,
  planted edge found, holdout untouched, accounting. Nothing checked fold ordering or per-fold fitting.

## Gaps
1. **No purge/embargo.** Test starts on the bar right after train ends (`c = b + 1`).
   Today this is safe in practice: `run_window` force-closes every position at the window end
   (tested), and indicators only look backward. It would not be safe for labels/features that
   look forward. Proposal: add `validation.embargo_bars` (default 0), `c = b + 1 + embargo_bars`.
   Test: `test_gap_between_train_and_test_exists`.
2. **NaN / inf prices are accepted silently.** `walk_forward` completes with NaN or inf in `close`
   (inf also emits a numpy RuntimeWarning). Proposal: at the top of `walk_forward`, raise
   `ValueError("insufficient/invalid data: NaN or inf in OHLCV")` if
   `not np.isfinite(df[["open","high","low","close"]].to_numpy()).all()`.
   Tests: `test_nan_values_flagged`, `test_inf_values_flagged`.
3. **Fractional-year windows crash.** `config.py` accepts `train_years`/`test_years` > 0, but
   `pd.DateOffset(years=0.5)` raises dateutil's "Non-integer years" error. Proposal: either
   require integers in config validation, or use `pd.DateOffset(months=round(12*x))`.
   Test: `test_fractional_year_windows_supported`.
4. (Not xfail, noted) Empty input raises `ValueError` only incidentally via "Indicators never
   warm up"; `make_folds` on an empty index raises a bare `IndexError`, and on too-short data
   returns `[]` (`walk_forward` turns that into a clear `ValueError`). Proposal: an explicit
   minimum-observation check (e.g. 20 bars) with an "insufficient data" message.

## Env note
The system Python here has no pandas; tests were run in a throwaway venv
(`/tmp/wfvenv`, pandas/numpy/pyyaml/pytest from `agentic/requirements.txt`).
