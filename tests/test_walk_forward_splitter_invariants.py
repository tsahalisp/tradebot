"""Invariants of the walk-forward splitter in agentic/core/validation.py.

Covers make_folds() and walk_forward(): train/test ordering, fold overlap,
per-fold fitting (no look-ahead), a noise placebo vs a SPY-like benchmark, and
insufficient-data handling. Synthetic fixed-seed data only; no network.

Known gaps (real code, not fixed here) are xfail(strict=True) and described in
docs/walk_forward_splitter_gaps_2026-12-01.md.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1] / "agentic"
sys.path.insert(0, str(ROOT))

from core.config import load_raw  # noqa: E402
from core.data import synthetic_random_walk  # noqa: E402
from core.validation import make_folds, walk_forward, run_window  # noqa: E402

STRATEGY = ROOT / "strategies" / "ibs_meanrev.yaml"


@pytest.fixture
def raw(tmp_path):
    # tmp_path copy so nothing under the repo is ever touched by the tests
    p = tmp_path / "strategy.yaml"
    p.write_text(STRATEGY.read_text())
    r = load_raw(p)
    r["validation"]["grid"] = {"ibs_entry": [0.2, 0.3]}   # small grid: fast
    r["validation"]["min_trades"] = 3
    return r


@pytest.fixture(scope="module")
def df():
    return synthetic_random_walk(n_bars=1800, seed=11)   # ~7.1 years, 3 folds at 3y/1y


def _folds(df, train=3.0, test=1.0, start_i=200):
    return make_folds(df.index, start_i, train, test)


# ── (1) test starts strictly after train ends ───────────────────────────────
@pytest.mark.parametrize("train,test", [(3, 1), (2, 1), (1, 1), (1, 2)])
def test_test_window_starts_strictly_after_train(df, train, test):
    folds = _folds(df, train, test, start_i=0)
    assert folds, "expected at least one fold"
    for f in folds:
        assert f.train[0] <= f.train[1] < f.test[0] <= f.test[1] < len(df)
        assert df.index[f.test[0]] > df.index[f.train[1]]


def test_no_train_trade_extends_into_test_window(df, raw):
    """No purge/embargo parameter exists; the equivalent protection is that run_window
    force-closes at the window end, so no train position (label) reaches test bars."""
    from core.config import resolve
    from core.indicators import add_indicators
    cfg = resolve(raw, {"ibs_entry": 0.3})
    bars = add_indicators(df, cfg["indicators"])
    for f in _folds(df):
        eng = run_window(cfg, bars, *f.train)
        assert all(t["exit_time"] <= df.index[f.train[1]] for t in eng.trades)


def test_walk_forward_reports_test_after_train(df, raw):
    for row in walk_forward(raw, df)["folds"]:
        tr_end = pd.Timestamp(row["train"].split(" to ")[1])
        te_start = pd.Timestamp(row["test"].split(" to ")[0])
        assert te_start > tr_end


@pytest.mark.xfail(strict=True, reason="no purge/embargo gap exists: test starts on the bar right after "
                   "train ends (see docs/walk_forward_splitter_gaps_2026-12-01.md)")
def test_gap_between_train_and_test_exists(df):
    for f in _folds(df):
        assert f.test[0] - f.train[1] > 1


# ── (2) test windows do not overlap, chronological ──────────────────────────
@pytest.mark.parametrize("train,test", [(3, 1), (2, 1), (1, 1)])
def test_test_windows_disjoint_and_ordered(df, train, test):
    folds = _folds(df, train, test, start_i=0)
    assert len(folds) >= 2
    assert [f.n for f in folds] == list(range(1, len(folds) + 1))
    for a, b in zip(folds, folds[1:]):
        assert a.test[1] < b.test[0]
        assert a.test[0] < b.test[0]
        assert a.train[0] < b.train[0]


def test_walk_forward_oos_curve_is_monotonic_unique(df, raw):
    idx = walk_forward(raw, df)["oos_equity"].index
    assert idx.is_monotonic_increasing and idx.is_unique


# ── (3) per-fold fit uses only that fold's train data ───────────────────────
def _fold_fields(w, k):
    return w["folds"][:k], w["train_scores"][:k]


def test_future_rows_do_not_change_earlier_folds(df, raw):
    full = walk_forward(raw, df)
    assert len(full["folds"]) >= 2
    k = 1
    te_end = pd.Timestamp(full["folds"][k - 1]["test"].split(" to ")[1])
    trunc = walk_forward(raw, df[df.index <= te_end])
    rows_f, sc_f = _fold_fields(full, k)
    rows_t, sc_t = _fold_fields(trunc, k)
    assert rows_f == rows_t
    np.testing.assert_array_equal(sc_f, sc_t)


def test_corrupting_future_rows_does_not_change_earlier_folds(df, raw):
    full = walk_forward(raw, df)
    te_end = pd.Timestamp(full["folds"][0]["test"].split(" to ")[1])
    bad = df.copy()
    rng = np.random.default_rng(5)
    fut = bad.index > te_end
    for c in ("open", "high", "low", "close"):
        bad.loc[fut, c] = bad.loc[fut, c].to_numpy() * rng.uniform(0.5, 2.0, fut.sum())
    bad.loc[fut, "high"] = bad.loc[fut, ["open", "high", "low", "close"]].max(axis=1)
    bad.loc[fut, "low"] = bad.loc[fut, ["open", "high", "low", "close"]].min(axis=1)
    other = walk_forward(raw, bad)
    assert full["folds"][0] == other["folds"][0]


def test_test_window_data_does_not_change_fold_fit(df, raw):
    """Params and train score of fold 1 must not move when fold 1's TEST rows change."""
    full = walk_forward(raw, df)
    row = full["folds"][0]
    t0, t1 = (pd.Timestamp(s) for s in row["test"].split(" to "))
    bad = df.copy()
    m = (bad.index >= t0) & (bad.index <= t1)
    bad.loc[m, ["open", "high", "low", "close"]] *= 1.3
    other = walk_forward(raw, bad)["folds"][0]
    assert other["chosen_params"] == row["chosen_params"]
    assert other["train_score"] == row["train_score"]


# ── (4) noise placebo vs SPY-like benchmark ─────────────────────────────────
def _sharpe(r):
    return float(np.mean(r) / np.std(r, ddof=1) * np.sqrt(252))


def test_noise_placebo_oos_sharpe_near_zero_vs_spy_like(raw):
    """Pick the best of 8 random-signal 'models' on each train window, trade it on the
    next test window, stitch. Pure noise must give OOS Sharpe ~0 and not beat the benchmark."""
    oos_sharpes, bench = [], []
    for seed in range(12):
        d = synthetic_random_walk(n_bars=2520, seed=100 + seed)
        ret = d["close"].pct_change().fillna(0).to_numpy()
        folds = make_folds(d.index, 0, 3, 1)
        rng = np.random.default_rng(1000 + seed)
        sigs = rng.choice([-1.0, 1.0], size=(8, len(d)))          # placebo signals
        oos = []
        for f in folds:
            tr = slice(f.train[0], f.train[1] + 1)
            best = max(range(8), key=lambda k: _sharpe(sigs[k, tr] * ret[tr]))
            te = slice(f.test[0], f.test[1] + 1)
            oos.append(sigs[best, te] * ret[te])
        oos = np.concatenate(oos)
        oos_sharpes.append(_sharpe(oos))
        bench.append(_sharpe(ret[folds[0].test[0]:]))
    # SPY-like benchmark: same-vol series with ~10%/yr drift (fixed seed)
    spy = np.random.default_rng(7).normal(0.10 / 252, 0.01, 2520)
    spy_sharpe = _sharpe(spy)
    mean_oos = float(np.mean(oos_sharpes))
    assert abs(mean_oos) < 0.4, f"placebo mean OOS Sharpe {mean_oos:.2f} not near zero"
    assert mean_oos < spy_sharpe, f"placebo {mean_oos:.2f} should not beat SPY-like {spy_sharpe:.2f}"
    assert max(oos_sharpes) < 1.5   # no single seed looks like a real edge


def test_real_walk_forward_on_noise_vs_spy_like(raw):
    """The actual harness (IBS strategy, param search) on driftless noise: mean OOS
    Sharpe over a few seeds stays near zero and below a SPY-like buy&hold Sharpe."""
    out = [walk_forward(raw, synthetic_random_walk(n_bars=1800, seed=s))["oos_sharpe"] for s in (1, 2, 3, 4)]
    spy = _sharpe(np.random.default_rng(7).normal(0.10 / 252, 0.01, 1800))
    assert abs(np.mean(out)) < 1.0, out
    assert np.mean(out) < spy


# ── (5) insufficient / bad data is flagged, not silently folded ─────────────
def test_empty_input_raises(raw, df):
    with pytest.raises(ValueError):
        walk_forward(raw, df.iloc[:0])


def test_window_larger_than_data_raises(raw, df):
    r = copy.deepcopy(raw)
    r["validation"]["train_years"] = 50
    with pytest.raises(ValueError, match="usable years"):
        walk_forward(r, df)


def test_make_folds_window_larger_than_data_gives_no_folds(df):
    assert make_folds(df.index, 0, 50, 1) == []


def test_make_folds_empty_index_raises():
    with pytest.raises(Exception):
        make_folds(pd.DatetimeIndex([]), 0, 3, 1)


def test_too_short_default_windows_raise(raw, df):
    with pytest.raises(ValueError):
        walk_forward(raw, df.iloc[:15])


def test_fewer_than_20_observations_flagged(raw, df):
    for n in (1, 5, 19):
        with pytest.raises(ValueError, match="(?i)usable years|never warm"):
            walk_forward(raw, df.iloc[:n])


@pytest.mark.xfail(strict=True, raises=ValueError, reason="fractional-year windows pass config validation but "
                   "crash in make_folds with an unhelpful dateutil error "
                   "(docs/walk_forward_splitter_gaps_2026-12-01.md)")
def test_fractional_year_windows_supported(df):
    assert make_folds(df.index, 0, 0.5, 0.25)


@pytest.mark.xfail(strict=True, reason="NaN in prices is not validated; walk_forward silently proceeds "
                   "(docs/walk_forward_splitter_gaps_2026-12-01.md)")
def test_nan_values_flagged(raw, df):
    bad = df.copy()
    bad.iloc[900, bad.columns.get_loc("close")] = np.nan
    with pytest.raises(ValueError):
        walk_forward(raw, bad)


@pytest.mark.xfail(strict=True, reason="inf in prices is not validated; walk_forward silently proceeds "
                   "(docs/walk_forward_splitter_gaps_2026-12-01.md)")
def test_inf_values_flagged(raw, df):
    bad = df.copy()
    bad.iloc[900, bad.columns.get_loc("close")] = np.inf
    with pytest.raises(ValueError):
        walk_forward(raw, bad)
