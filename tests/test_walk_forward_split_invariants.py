"""Invariants of the walk-forward fold builder (agentic/core/validation.py: make_folds,
walk_forward) and of the CSV loader that feeds it (agentic/core/data.py: load_csv).

Run:  python -m pytest tests/test_walk_forward_split_invariants.py

Offline, fixed seeds, files only under tmp_path. Cases the real code fails are
xfail(strict=True) with the reason; proposed fixes are in
docs/walk_forward_split_gaps_2026-12-17.md. Nothing under agentic/ is modified.
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

AGENTIC = Path(__file__).resolve().parents[1] / "agentic"
sys.path.insert(0, str(AGENTIC))

from core.config import load_raw  # noqa: E402
from core.data import load_csv, synthetic_random_walk  # noqa: E402
from core.validation import make_folds, walk_forward  # noqa: E402

TRAIN_Y, TEST_Y = 3, 1
START_I = 200
N_SEEDS = 120


def _index(seed: int = 1, n: int = 2520) -> pd.DatetimeIndex:
    return synthetic_random_walk(seed=seed, n_bars=n).index


@pytest.fixture(scope="module")
def idx() -> pd.DatetimeIndex:
    return _index()


@pytest.fixture(scope="module")
def folds(idx):
    f = make_folds(idx, START_I, TRAIN_Y, TEST_Y)
    assert len(f) >= 4, "fixture must yield several folds"
    return f


# ── (1) train strictly before test; embargo/purge ───────────────────────────
def test_test_starts_strictly_after_train_ends(idx, folds):
    for f in folds:
        assert f.train[0] <= f.train[1] < f.test[0] <= f.test[1], f
        assert idx[f.train[1]] < idx[f.test[0]], f
        assert set(range(f.train[0], f.train[1] + 1)).isdisjoint(range(f.test[0], f.test[1] + 1))


def test_train_window_is_the_requested_length(idx, folds):
    for f in folds:
        span = idx[f.train[1]] - idx[f.train[0]]
        assert abs(span.days - TRAIN_Y * 365.25) < 10, f


def test_gap_between_train_and_test_is_constant_and_nonnegative(folds):
    gaps = {f.test[0] - f.train[1] - 1 for f in folds}
    assert len(gaps) == 1 and min(gaps) >= 0, gaps


@pytest.mark.xfail(strict=True, reason="make_folds has no embargo/purge parameter; test starts the bar right "
                   "after train, so labels spanning the boundary can leak (see docs gap #1)")
def test_embargo_parameter_is_respected(idx):
    params = inspect.signature(make_folds).parameters
    kw = next((k for k in params if k in ("embargo", "purge", "gap", "embargo_bars")), None)
    assert kw is not None, "no embargo/purge parameter on make_folds"
    for f in make_folds(idx, START_I, TRAIN_Y, TEST_Y, **{kw: 5}):
        assert f.test[0] - f.train[1] - 1 >= 5


# ── (2) test folds: no overlap, contiguous, time-ordered, cover OOS range ───
def test_test_folds_do_not_overlap_and_are_in_order(folds):
    for a, b in zip(folds, folds[1:]):
        assert a.test[1] < b.test[0], (a, b)
        assert a.n + 1 == b.n


def test_test_folds_cover_oos_range_without_holes(idx, folds):
    assert folds[0].test[0] == folds[0].train[1] + 1
    for a, b in zip(folds, folds[1:]):
        assert b.test[0] == a.test[1] + 1, "hole between consecutive test folds"
    # last fold ends at the data end, or leaves < half a test period unused (stub rule)
    left = (idx[-1] - idx[folds[-1].test[1]]).days
    assert left < 0.5 * TEST_Y * 365.25 + 7


def test_each_test_fold_is_about_test_years_long(idx, folds):
    for f in folds[:-1]:
        span = idx[f.test[1]] - idx[f.test[0]]
        assert abs(span.days - TEST_Y * 365.25) < 10, f


# ── (3) no look-ahead: truncating after a fold's test end changes nothing ───
def test_truncating_after_test_end_leaves_that_fold_identical(idx, folds):
    for f in folds:
        cut = idx[: f.test[1] + 1]
        again = make_folds(cut, START_I, TRAIN_Y, TEST_Y)
        match = [g for g in again if g.n == f.n]
        assert match and match[0] == f, (f, again)
        # and every earlier fold is unaffected too
        assert [g for g in again if g.n <= f.n] == [g for g in folds if g.n <= f.n]


# ── (4) placebo: noise signal through the folds vs a SPY-like benchmark ─────
def _placebo_excess(seed: int) -> float:
    """Mean per-fold OOS excess return of a random long/flat signal over an
    exposure-matched (50%) benchmark, using the real fold boundaries."""
    df = synthetic_random_walk(seed=seed, n_bars=2520, daily_vol=0.01)
    spy = df["close"].pct_change().fillna(0.0).to_numpy() + 0.0003   # SPY-like drift
    rng = np.random.default_rng(10_000 + seed)
    pos = rng.integers(0, 2, len(df)).astype(float)
    pos = np.r_[0.0, pos[:-1]]                                       # trade next bar: no look-ahead
    out = []
    for f in make_folds(df.index, START_I, TRAIN_Y, TEST_Y):
        sl = slice(f.test[0], f.test[1] + 1)
        strat = np.prod(1 + pos[sl] * spy[sl]) - 1
        bench = np.prod(1 + 0.5 * spy[sl]) - 1
        out.append(strat - bench)
    return float(np.mean(out))


def test_placebo_signal_has_no_oos_excess_over_benchmark():
    ex = np.array([_placebo_excess(s) for s in range(N_SEEDS)])
    assert len(ex) >= 100
    t = ex.mean() / (ex.std(ddof=1) / np.sqrt(len(ex)))
    assert abs(t) < 3.0, f"placebo mean excess {ex.mean():+.4%} (t={t:+.2f}) over {len(ex)} seeds"


# ── (5) insufficient data is refused, not computed ──────────────────────────
@pytest.mark.parametrize("n", [0, 5, 19])
def test_fewer_than_20_rows_produce_no_folds(n):
    assert n == 0 or make_folds(_index(n=n), min(1, n - 1), TRAIN_Y, TEST_Y) == []


def test_too_few_rows_for_requested_folds_raises_not_computes():
    raw = load_raw(AGENTIC / "strategies" / "ibs_meanrev.yaml")
    df = synthetic_random_walk(seed=3, n_bars=500)      # ~2y: cannot hold 3y train + 1y test
    with pytest.raises(ValueError):
        walk_forward(raw, df)
    assert make_folds(df.index, 1, TRAIN_Y, TEST_Y) == []


def test_walk_forward_on_under_20_rows_raises():
    raw = load_raw(AGENTIC / "strategies" / "ibs_meanrev.yaml")
    with pytest.raises(ValueError):
        walk_forward(raw, synthetic_random_walk(seed=3, n_bars=19))


@pytest.mark.xfail(strict=True, reason="refusal message never says 'insufficient data'; callers cannot tell it "
                   "from a config error (see docs gap #2)")
def test_insufficient_data_is_labelled_as_such():
    raw = load_raw(AGENTIC / "strategies" / "ibs_meanrev.yaml")
    with pytest.raises(ValueError, match="(?i)insufficient data"):
        walk_forward(raw, synthetic_random_walk(seed=3, n_bars=19))


# ── (6) bad values in a CSV raise and name the file ─────────────────────────
def _csv(tmp_path: Path, name: str = "bars.csv", n: int = 60, mutate=None) -> Path:
    df = synthetic_random_walk(seed=5, n_bars=n).reset_index()
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%d")
    if mutate:
        df = mutate(df)
    p = tmp_path / name
    df.to_csv(p, index=False)
    return p


def _set(row, col, val):
    def m(df):
        df.loc[row, col] = val
        return df
    return m


def _dup(df):
    df.loc[10, "timestamp"] = df.loc[9, "timestamp"]
    return df


def _swap(df):
    a, b = df.iloc[20].copy(), df.iloc[21].copy()
    df.iloc[20], df.iloc[21] = b, a
    return df


def test_clean_csv_loads(tmp_path):
    assert len(load_csv(_csv(tmp_path))) == 60


def _raises_naming(path: Path):
    with pytest.raises(Exception) as ei:
        load_csv(path)
    assert path.name in str(ei.value) or str(path) in str(ei.value), f"error does not name file: {ei.value}"


def _raises(path: Path):
    with pytest.raises(Exception):
        load_csv(path)


def test_nan_price_raises(tmp_path):
    _raises(_csv(tmp_path, mutate=_set(5, "close", np.nan)))


def test_duplicate_dates_raise(tmp_path):
    _raises(_csv(tmp_path, mutate=_dup))


def test_empty_file_raises(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_text("")
    _raises(p)


@pytest.mark.xfail(strict=True, reason="load_csv's ValueErrors name the file only in the column checks; "
                   "'Bad bar data' (NaN/duplicate) and pandas EmptyDataError do not (docs gap #3)")
@pytest.mark.parametrize("kind", ["nan", "dup", "empty"])
def test_errors_name_the_file(tmp_path, kind):
    if kind == "empty":
        p = tmp_path / "empty.csv"
        p.write_text("")
    else:
        p = _csv(tmp_path, name=f"{kind}.csv", mutate=_set(5, "close", np.nan) if kind == "nan" else _dup)
    _raises_naming(p)


def test_inf_price_raises(tmp_path):
    # raises only incidentally (inf close > high trips the OHLC consistency check)
    _raises(_csv(tmp_path, mutate=_set(5, "close", np.inf)))


@pytest.mark.xfail(strict=True, reason="validate_bars has no isfinite check; inf volume passes silently "
                   "(docs gap #4)")
def test_inf_volume_raises(tmp_path):
    _raises(_csv(tmp_path, mutate=_set(5, "volume", np.inf)))


@pytest.mark.xfail(strict=True, reason="load_csv does sort_index(), so out-of-order dates are silently "
                   "re-ordered instead of flagged (docs gap #5)")
def test_non_monotonic_dates_are_flagged(tmp_path):
    _raises(_csv(tmp_path, mutate=_swap))


# ── (7) missing / malformed input is never silently skipped ─────────────────
def test_missing_file_raises_and_names_it(tmp_path):
    p = tmp_path / "nope.csv"
    with pytest.raises(FileNotFoundError) as ei:
        load_csv(p)
    assert "nope.csv" in str(ei.value)


def test_missing_date_column_raises_naming_file(tmp_path):
    p = tmp_path / "nodate.csv"
    p.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="nodate.csv"):
        load_csv(p)


def test_missing_price_column_raises_naming_file(tmp_path):
    p = tmp_path / "nocols.csv"
    p.write_text("date,open,close\n2020-01-01,1,1\n")
    with pytest.raises(ValueError, match="nocols.csv"):
        load_csv(p)


def test_garbage_dates_raise(tmp_path):
    p = tmp_path / "junk.csv"
    p.write_text("date,open,high,low,close,volume\nnot-a-date,1,1,1,1,1\n")
    _raises(p)


def test_cli_missing_data_file_exits_nonzero_not_silent(tmp_path):
    import validate                                   # agentic/validate.py
    with pytest.raises((FileNotFoundError, SystemExit)) as ei:
        validate.main(["--data", str(tmp_path / "missing.csv"), "--shuffles", "0"])
    if isinstance(ei.value, SystemExit):
        assert ei.value.code not in (0, None)


def test_cli_malformed_data_file_exits_nonzero_not_silent(tmp_path):
    import validate
    p = tmp_path / "bad.csv"
    p.write_text("x,y\n1,2\n")
    with pytest.raises((ValueError, SystemExit)) as ei:
        validate.main(["--data", str(p), "--shuffles", "0"])
    if isinstance(ei.value, SystemExit):
        assert ei.value.code not in (0, None)
