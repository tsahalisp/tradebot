"""Failure-mode tests for the backtester core. Test-only: no existing module is modified.

Engine under test : backend/backtest.py  (evaluate_pos: closes + position list -> returns/equity/metrics)
CLI / file ingest : agentic/backtest.py  (argparse CLI) + agentic/core/data.py (load_csv)
All data is synthetic, fixed-seed, written under tmp_path. No network, no live code.
Tests marked xfail(strict=True) document REAL gaps; the code is deliberately not fixed.
Proposed fixes: docs/backtester_gaps_2026-12-24.md. Benchmark: SPY-like random walk / buy & hold.
"""
import importlib.util
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
BACKEND, AGENTIC = REPO / "backend", REPO / "agentic"


def _load(name, path, syspath):
    sys.path.insert(0, str(syspath))
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(syspath))


bt = _load("backend_backtest", BACKEND / "backtest.py", BACKEND)
data = _load("agentic_core_data", AGENTIC / "core" / "data.py", AGENTIC)
CLI = AGENTIC / "backtest.py"


def spy_like(n=300, seed=0, drift=0.0, vol=0.01):
    rng = np.random.default_rng(seed)
    return list(100 * np.exp(np.cumsum(rng.normal(drift, vol, n))))


@pytest.fixture
def capture(monkeypatch):
    """Capture the (equity, rets) series the engine hands to compute_metrics."""
    seen = {}
    real = bt.compute_metrics

    def spy(equity, rets, pos, trades, granularity, buy_hold):
        seen.update(equity=list(equity), rets=list(rets))
        return real(equity, rets, pos, trades, granularity, buy_hold)
    monkeypatch.setattr(bt, "compute_metrics", spy)
    return seen


# ---------- (1) positions use only prior-day signals ----------
@pytest.mark.parametrize("fee_bps", [0.0, 10.0])
def test_returns_match_independent_numpy_recompute(capture, fee_bps):
    closes = np.array(spy_like(400, seed=1))
    pos = np.random.default_rng(2).integers(0, 2, len(closes))
    bt.evaluate_pos(list(closes), [int(p) for p in pos], fee_bps)
    fee = fee_bps / 1e4
    r = pos[:-1] * (closes[1:] / closes[:-1] - 1)          # signal at t earns return t -> t+1
    turn = np.abs(np.diff(pos))                            # turnover paid on bars 1..n-2
    r[1:] -= fee * turn[:len(r) - 1]
    assert np.allclose(capture["rets"], r, rtol=0, atol=1e-12)
    assert np.allclose(capture["equity"], np.r_[1.0, np.cumprod(1 + r)], rtol=1e-12)


def test_signal_at_t_earns_only_return_t_plus_1(capture):
    closes = spy_like(60, seed=3)
    pos = [0] * 60
    pos[30] = 1
    bt.evaluate_pos(closes, pos, 0.0)
    rets = np.array(capture["rets"])
    assert rets[30] == pytest.approx(closes[31] / closes[30] - 1)
    assert np.count_nonzero(rets) == 1                     # nothing earned on t-1 or t


def test_strategy_positions_are_causal():
    """Changing prices after bar k must not change any position at or before k."""
    closes = spy_like(200, seed=4)
    k = 120
    altered = closes[:k + 1] + [c * 3 for c in closes[k + 1:]]
    for name, fn in bt.REGISTRY.items():
        assert fn(closes)[:k + 1] == fn(altered)[:k + 1], name


# ---------- (2) pure-noise placebo vs SPY-like benchmark ----------
def test_noise_placebo_has_no_excess_return_over_100_seeds(capture):
    excess = []
    for seed in range(120):
        closes = spy_like(500, seed=seed)                  # driftless SPY-like benchmark
        pos = [int(p) for p in np.random.default_rng(10_000 + seed).integers(0, 2, len(closes))]
        bt.evaluate_pos(closes, pos, 0.0)
        bench = np.diff(closes) / np.array(closes[:-1])
        exposure = np.mean(pos[:-1])
        excess.append(np.mean(capture["rets"]) - exposure * bench.mean())
    excess = np.array(excess)
    se = excess.std(ddof=1) / math.sqrt(len(excess))
    assert abs(excess.mean()) < 3 * se, f"mean daily excess {excess.mean():.2e} vs se {se:.2e}"


def test_noise_placebo_loses_after_fees(capture):
    free, paid = [], []
    for seed in range(100):
        closes = spy_like(500, seed=seed)
        pos = [int(p) for p in np.random.default_rng(20_000 + seed).integers(0, 2, len(closes))]
        bt.evaluate_pos(closes, pos, 0.0); free.append(np.sum(capture["rets"]))
        bt.evaluate_pos(closes, pos, 10.0); paid.append(np.sum(capture["rets"]))
    assert np.mean(paid) < np.mean(free)


# ---------- (3) flat portfolio returns exactly zero ----------
def test_flat_portfolio_returns_exactly_zero(capture):
    closes = spy_like(250, seed=5)
    m, trades = bt.evaluate_pos(closes, [0] * len(closes), 25.0)
    assert capture["rets"] == [0.0] * (len(closes) - 1)
    assert capture["equity"] == [1.0] * len(closes)
    assert m["total_return_pct"] == 0.0 and m["num_trades"] == 0 and trades == []


# ---------- (4) < 20 observations -> 'insufficient data', not computed ----------
def _insufficient(result):
    return "insufficient" in str(result).lower()


@pytest.mark.xfail(strict=True, reason="evaluate_pos has no minimum-observation guard: computes metrics on 19 bars")
def test_evaluate_pos_under_20_obs_marked_insufficient():
    closes = spy_like(19, seed=6)
    try:
        res = bt.evaluate_pos(closes, [1] * 19, 10.0)
    except ValueError as e:
        assert "insufficient" in str(e).lower()
        return
    assert _insufficient(res) and not (res[0] or {}).get("sharpe")


def test_run_backtest_refuses_short_history(monkeypatch):
    bars = [{"t": i, "c": c, "v": 1.0} for i, c in enumerate(spy_like(19, seed=7))]
    monkeypatch.setattr(bt, "get_bars", lambda *a, **k: bars)   # no network
    out = bt.run_backtest("SPY", "1d", "buy_hold")
    assert "error" in out and "metrics" not in out


@pytest.mark.xfail(strict=True, reason="run_backtest's guard is 35 bars with message 'not enough bars', not 'insufficient data'")
def test_run_backtest_short_history_message_says_insufficient_data(monkeypatch):
    bars = [{"t": i, "c": c, "v": 1.0} for i, c in enumerate(spy_like(19, seed=7))]
    monkeypatch.setattr(bt, "get_bars", lambda *a, **k: bars)
    assert "insufficient data" in bt.run_backtest("SPY", "1d", "buy_hold")["error"].lower()


# ---------- (5) NaN/inf, empty, duplicate / non-monotonic dates, misalignment ----------
def _raises_or_flags(fn):
    try:
        res = fn()
    except Exception:
        return True
    return _insufficient(res) or "error" in str(res).lower()


@pytest.mark.xfail(strict=True, reason="evaluate_pos propagates NaN/inf into metrics silently")
@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_engine_rejects_nan_inf_prices(bad):
    closes = spy_like(60, seed=8)
    closes[30] = bad
    assert _raises_or_flags(lambda: bt.evaluate_pos(closes, [1] * 60, 10.0))


@pytest.mark.xfail(strict=True, reason="evaluate_pos on empty input returns metrics instead of raising")
def test_engine_rejects_empty_input():
    assert _raises_or_flags(lambda: bt.evaluate_pos([], [], 10.0))


@pytest.mark.xfail(strict=True, reason="evaluate() accepts dates but never validates them (dup / non-monotonic ignored)")
@pytest.mark.parametrize("kind", ["duplicate", "non_monotonic"])
def test_engine_rejects_bad_dates(kind):
    closes = spy_like(60, seed=9)
    dates = list(range(60))
    dates[30] = 29 if kind == "duplicate" else 5
    assert _raises_or_flags(lambda: bt.evaluate(closes, "buy_hold", 10.0, dates=dates))


def test_engine_rejects_signals_shorter_than_prices():
    closes = spy_like(60, seed=10)
    with pytest.raises(Exception):
        bt.evaluate_pos(closes, [1] * 50, 10.0)


@pytest.mark.xfail(strict=True, reason="signals longer than prices are silently truncated")
def test_engine_rejects_signals_longer_than_prices():
    closes = spy_like(60, seed=10)
    assert _raises_or_flags(lambda: bt.evaluate_pos(closes, [1] * 70, 10.0))


# ---- file-level (agentic load_csv + real CLI exit code) ----
def write_csv(path, rows=None, header="date,open,high,low,close,volume", n=40):
    if rows is None:
        px = spy_like(n, seed=11)
        rows = [f"{d:%Y-%m-%d},{p},{p * 1.01},{p * 0.99},{p},1000"
                for d, p in zip(pd.bdate_range("2020-01-01", periods=n), px)]
    path.write_text("\n".join([header, *rows]) + "\n")
    return path


def run_cli(path):
    return subprocess.run([sys.executable, str(CLI), "--data", str(path)], capture_output=True,
                          text=True, cwd=path.parent, timeout=120)


def mutate(path, fn):
    lines = path.read_text().splitlines()
    path.write_text("\n".join(fn(lines)) + "\n")
    return path


def good(tmp_path):
    return write_csv(tmp_path / "SPY_good.csv")


def test_clean_csv_loads_benchmark(tmp_path):
    df = data.load_csv(good(tmp_path))
    assert len(df) == 40 and df.index.is_monotonic_increasing


def named_failure(path, fn, expect_raise=True):
    with pytest.raises(Exception) as ei:
        fn(path)
    assert path.name in str(ei.value), f"error does not name the file: {ei.value}"


NAME_GAP = "load_csv errors do not name the offending file"


@pytest.mark.xfail(strict=True, reason=NAME_GAP)
def test_csv_nan_price_names_file(tmp_path):
    p = mutate(good(tmp_path), lambda L: L[:10] + [L[10].replace(L[10].split(",")[4], "")] + L[11:])
    named_failure(p, data.load_csv)


@pytest.mark.xfail(strict=True, reason="inf close is only caught incidentally (as a high<close OHLC error) and the error does not name the file")
def test_csv_inf_price_rejected(tmp_path):
    p = mutate(good(tmp_path), lambda L: L[:10] + [L[10].replace(L[10].split(",")[4], "inf")] + L[11:])
    named_failure(p, data.load_csv)


@pytest.mark.xfail(strict=True, reason="header-only CSV loads as empty frame without raising")
def test_csv_empty_rows_rejected(tmp_path):
    named_failure(write_csv(tmp_path / "empty_rows.csv", rows=[]), data.load_csv)


@pytest.mark.xfail(strict=True, reason=NAME_GAP)
def test_csv_zero_byte_names_file(tmp_path):
    p = tmp_path / "zero.csv"
    p.write_text("")
    named_failure(p, data.load_csv)


@pytest.mark.xfail(strict=True, reason=NAME_GAP)
def test_csv_duplicate_dates_names_file(tmp_path):
    p = mutate(good(tmp_path), lambda L: L[:11] + [L[10]] + L[11:])
    named_failure(p, data.load_csv)


@pytest.mark.xfail(strict=True, reason="non-monotonic dates are silently re-sorted by load_csv")
def test_csv_non_monotonic_dates_rejected(tmp_path):
    p = mutate(good(tmp_path), lambda L: L[:1] + L[1:6][::-1] + L[6:])
    named_failure(p, data.load_csv)


# ---------- (6) missing / malformed file never silently skipped ----------
def test_missing_file_raises_naming_file(tmp_path):
    named_failure(tmp_path / "nope_SPY.csv", data.load_csv)


def test_missing_file_cli_exits_nonzero_naming_file(tmp_path):
    p = tmp_path / "nope_SPY.csv"
    r = run_cli(p)
    assert r.returncode != 0 and p.name in r.stderr + r.stdout
    assert not (tmp_path / "backtests").exists()


def test_missing_column_names_file_and_column(tmp_path):
    p = write_csv(tmp_path / "nocol.csv", header="date,open,high,low,volume",
                  rows=["2020-01-01,1,1,1,1"])
    with pytest.raises(ValueError) as ei:
        data.load_csv(p)
    assert "nocol.csv" in str(ei.value) and "close" in str(ei.value)


def test_missing_date_column_names_file(tmp_path):
    p = write_csv(tmp_path / "nodate.csv", header="open,high,low,close,volume", rows=["1,1,1,1,1"])
    named_failure(p, data.load_csv)


@pytest.mark.xfail(strict=True, reason=NAME_GAP)
def test_non_numeric_price_names_file(tmp_path):
    p = mutate(good(tmp_path), lambda L: L[:10] + [L[10].replace(L[10].split(",")[4], "abc")] + L[11:])
    named_failure(p, data.load_csv)


@pytest.mark.parametrize("make", ["binary", "nonnumeric", "missing_col", "bad_ohlc"])
def test_cli_malformed_file_exits_nonzero(tmp_path, make):
    p = good(tmp_path)
    if make == "binary":
        p.write_bytes(b"\x00\xff\xfe\x00garbage\x80")
    elif make == "nonnumeric":
        mutate(p, lambda L: L[:5] + ["2020-02-01,a,b,c,d,e"] + L[5:])
    elif make == "missing_col":
        p.write_text("date,open\n2020-01-01,1\n")
    else:
        mutate(p, lambda L: L[:5] + ["2020-02-03,10,5,20,10,1"] + L[5:])
    r = run_cli(p)
    assert r.returncode != 0, "malformed file was silently accepted"
    assert not list((tmp_path / "backtests").glob("*")) if (tmp_path / "backtests").exists() else True
