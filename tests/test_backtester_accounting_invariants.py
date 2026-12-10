"""Accounting invariants for the backtester core (returns, turnover, cost, sizing, input hygiene).

Targets (read-only, nothing modified):
  backend/backtest.py   evaluate_pos()   position list x closes -> metrics (the return/cost loop)
  agentic/core/risk.py  RiskManager.position_size()   sizing + max_position_pct cap
  agentic/core/execution.py PaperBroker  slippage + commission
  agentic/core/data.py  load_csv()       file ingest (needs pandas; skipped if absent)
All data is synthetic, fixed-seed, and built in-test or in tmp_path. No network.
evaluate_pos only returns summary metrics, so per-day returns/equity are captured by wrapping
backtest.compute_metrics (observation only; behaviour unchanged).
Tests marked xfail document REAL gaps; the code is deliberately not fixed here.
See docs/backtester_accounting_gaps_2026-12-10.md for the proposed fixes.
"""
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))
import backtest as bt  # noqa: E402  (backend/backtest.py)


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


risk_mod = _load("ag_risk", "agentic/core/risk.py")
exec_mod = _load("ag_execution", "agentic/core/execution.py")


# ── helpers ──────────────────────────────────────────────────────────────────
def spy_like(n=300, seed=7, drift=0.0004, vol=0.01):
    """Seeded geometric random walk standing in for SPY daily closes."""
    r = np.random.default_rng(seed).normal(drift, vol, n)
    return list(100.0 * np.exp(np.cumsum(r)))


@pytest.fixture
def run(monkeypatch):
    """run(closes, pos, fee_bps) -> (metrics, trades, equity, rets) with equity/rets captured."""
    def _run(closes, pos, fee_bps=0.0):
        cap = {}
        real = bt.compute_metrics

        def spy(equity, rets, *a, **k):
            cap["equity"], cap["rets"] = list(equity), list(rets)
            return real(equity, rets, *a, **k)
        monkeypatch.setattr(bt, "compute_metrics", spy)
        m, trades = bt.evaluate_pos(closes, pos, fee_bps)
        return m, trades, np.array(cap["equity"]), np.array(cap["rets"])
    return _run


def bh_return(closes):
    c = np.asarray(closes, float)
    return float(np.prod(1 + np.diff(c) / c[:-1]) - 1)      # independent of backtest code


# ── (1) zero cost + constant 1.0 == buy and hold ─────────────────────────────
def test_constant_one_zero_cost_equals_buy_and_hold(run):
    closes = spy_like()
    m, _, equity, _ = run(closes, [1.0] * len(closes), fee_bps=0.0)
    expected = bh_return(closes)
    assert equity[-1] / equity[0] - 1 == pytest.approx(expected, rel=1e-12)
    assert m["total_return_pct"] == pytest.approx(round(expected * 100, 2), abs=1e-9)
    assert m["buy_hold_return_pct"] == m["total_return_pct"]
    assert m["alpha_vs_hold_pct"] == 0.0


# ── (2) placebo: noise signal has no excess return over the benchmark ────────
def test_noise_placebo_signal_has_no_excess_over_benchmark(run):
    rng = np.random.default_rng(123)
    log_r = rng.normal(0, 0.01, 500)
    log_r -= log_r.mean()                                    # exactly driftless benchmark
    closes = list(100 * np.exp(np.cumsum(np.r_[0.0, log_r])))
    excess = []
    for _ in range(300):
        pos = list(rng.integers(0, 2, len(closes)).astype(float))   # independent coin-flip long/flat
        m, _, equity, _ = run(closes, pos, fee_bps=0.0)
        excess.append(equity[-1] / equity[0] - 1 - bh_return(closes))
    excess = np.array(excess)
    t = excess.mean() / (excess.std(ddof=1) / math.sqrt(len(excess)))
    assert abs(t) < 3, f"placebo shows excess return vs benchmark: mean {excess.mean():.4f}, t={t:.2f}"


# ── (3) turnover and cost from position changes ──────────────────────────────
def _pos_path(n, seed=5):
    rng = np.random.default_rng(seed)
    return list(np.round(rng.uniform(0, 1.5, n), 2))        # fractional, changes nearly every day


def test_net_equals_gross_minus_cost_times_turnover_each_day(run):
    closes = spy_like(120)
    pos = _pos_path(len(closes))
    fee = 10.0
    _, _, _, rets = run(closes, pos, fee_bps=fee)
    c, p = np.asarray(closes), np.asarray(pos)
    gross = p[:-1] * (c[1:] / c[:-1] - 1)
    turnover = np.r_[0.0, np.abs(np.diff(p))[: len(gross) - 1]]   # day 0 handled in the xfail below
    np.testing.assert_allclose(rets, gross - fee / 1e4 * turnover, atol=1e-14)


def test_no_position_change_means_no_cost(run):
    closes = spy_like(60)
    _, _, _, rets = run(closes, [0.7] * len(closes), fee_bps=50.0)
    c = np.asarray(closes)
    # only the (separately xfailed) opening trade could be charged; days 1.. must be pure gross
    np.testing.assert_allclose(rets[1:], 0.7 * (c[2:] / c[1:-1] - 1), atol=1e-14)


def test_cost_scales_with_trade_size(run):
    closes = [100.0] * 30                                    # flat prices -> return == -cost only
    pos = [0.0] * 10 + [1.0] * 10 + [0.0] * 10 + [0.5] * 0
    _, _, _, rets = run(closes, pos, fee_bps=10.0)
    assert rets[10] == pytest.approx(-0.001)                 # |0->1| * 10bps
    assert rets[20] == pytest.approx(-0.001)                 # |1->0| * 10bps
    pos2 = [0.0] * 10 + [0.5] * 20
    _, _, _, rets2 = run(closes, pos2, fee_bps=10.0)
    assert rets2[10] == pytest.approx(-0.0005)               # half size, half cost


@pytest.mark.xfail(strict=True, reason="GAP: evaluate_pos charges no cost for the opening position (i=0); "
                   "turnover from flat at day 0 is ignored, so always-long strategies pay zero entry cost")
def test_opening_position_pays_entry_cost(run):
    closes = [100.0] * 20
    _, _, _, rets = run(closes, [1.0] * 20, fee_bps=10.0)
    assert rets[0] == pytest.approx(-0.001)


# ── (4) equity sanity and limits ─────────────────────────────────────────────
def test_equity_finite_and_positive_on_clean_long_only_path(run):
    closes = spy_like()
    _, _, equity, _ = run(closes, _pos_path(len(closes)), fee_bps=10.0)
    assert np.isfinite(equity).all() and (equity > 0).all()


@pytest.mark.xfail(strict=True, reason="GAP: 3x leverage on a -40% day drives equity negative; evaluate_pos "
                   "neither clamps at zero nor flags it (metrics have no ruin/negative-equity field)")
def test_negative_equity_is_clamped_or_flagged(run):
    closes = [100.0] * 25 + [60.0] + [61.0] * 10             # -40% gap
    m, _, equity, _ = run(closes, [3.0] * len(closes), fee_bps=0.0)
    assert (equity > 0).all() or any("ruin" in k or "negative" in k or "flag" in k for k in m)


@pytest.mark.xfail(strict=True, reason="GAP: evaluate_pos accepts any position size; no leverage limit is "
                   "enforced or flagged (only the vol_target strategy self-caps)")
def test_leverage_limit_enforced_on_arbitrary_positions():
    closes = spy_like(60)
    try:
        m, _ = bt.evaluate_pos(closes, [25.0] * len(closes))
    except ValueError:
        return                                               # rejecting is acceptable
    assert any("lever" in k or "flag" in k or "warn" in k for k in m)


def test_vol_target_strategy_respects_its_cap():
    from strategies import vol_target
    closes = spy_like(400, seed=2, vol=0.004)               # calm tape pushes toward the cap
    pos = vol_target(closes, target=0.12, cap=1.5)
    assert max(pos) <= 1.5 and min(pos) >= 0.0


@pytest.mark.parametrize("method,extra", [("fixed_shares", {"shares": 10_000}),
                                          ("pct_equity", {"pct": 5.0}),
                                          ("risk_pct", {"risk_pct": 0.5})])
def test_position_size_never_exceeds_max_position_pct(method, extra):
    cfg = {"sizing": {"method": method, "max_position_pct": 0.25, **extra}}
    rm = risk_mod.RiskManager(cfg, equity=100_000.0)
    shares, why = rm.position_size(ref_price=50.0, stop_dist=0.5)
    assert 0 <= shares <= math.floor(100_000 * 0.25 / 50.0)
    assert "capped" in why


def test_position_size_zero_when_equity_nonpositive():
    cfg = {"sizing": {"method": "pct_equity", "pct": 0.1, "max_position_pct": 0.5}}
    rm = risk_mod.RiskManager(cfg, equity=-5_000.0)
    shares, _ = rm.position_size(50.0, None)
    assert shares == 0


def test_paper_broker_costs_from_fill_price_and_quantity():
    b = exec_mod.PaperBroker({"slippage_bps": 10.0, "commission_per_share": 0.01, "min_commission": 1.0})
    bar = {"open": 100.0, "close": 101.0, "high": 102.0, "low": 99.0}
    buy, sell = b.market_at_open(True, 50, bar), b.market_at_open(False, 50, bar)
    assert buy.price == pytest.approx(100.1) and sell.price == pytest.approx(99.9)
    assert buy.fee == 1.0                                    # min commission floor beats 50 * 0.01
    assert b.market_at_open(True, 500, bar).fee == pytest.approx(5.0)
    assert b.market_at_open(True, 0, bar).fee == 0.0


# ── (5) fewer than 20 observations ───────────────────────────────────────────
def test_run_backtest_refuses_short_history(monkeypatch):
    bars = [{"c": 100.0 + i, "t": i, "v": 1.0} for i in range(19)]
    monkeypatch.setattr(bt, "get_bars", lambda *a, **k: bars)
    out = bt.run_backtest("SPY", "1d", "buy_hold")
    assert "error" in out and "metrics" not in out


@pytest.mark.xfail(strict=True, reason="GAP: evaluate_pos computes Sharpe/return on any length (even 5 bars); "
                   "the 35-bar guard lives only in run_backtest and its error text is 'not enough bars', "
                   "not an explicit 'insufficient data' marker; walk-forward callers use evaluate() directly")
def test_evaluate_pos_marks_short_series_insufficient_data():
    closes = spy_like(12)
    m, _ = bt.evaluate_pos(closes, [1.0] * 12)
    assert m is None or "insufficient" in str(m).lower()


# ── (6) bad inputs: NaN / inf / empty / misaligned ───────────────────────────
def _flagged(fn):
    """True if fn raises or returns metrics that are finite-and-flagged/None."""
    try:
        m, _ = fn()
    except (ValueError, TypeError, IndexError, ZeroDivisionError):
        return True
    if m is None:
        return True
    bad = any(isinstance(v, float) and not math.isfinite(v) for v in m.values())
    return not bad and any("flag" in k or "invalid" in k or "warn" in k for k in m)


@pytest.mark.xfail(strict=True, reason="GAP: NaN close flows through; total_return_pct becomes NaN with no flag/raise")
def test_nan_close_raises_or_flagged():
    closes = spy_like(60); closes[30] = float("nan")
    assert _flagged(lambda: bt.evaluate_pos(closes, [1.0] * 60))


@pytest.mark.xfail(strict=True, reason="GAP: inf close flows through to NaN/inf metrics with no flag/raise")
def test_inf_close_raises_or_flagged():
    closes = spy_like(60); closes[30] = float("inf")
    assert _flagged(lambda: bt.evaluate_pos(closes, [1.0] * 60))


@pytest.mark.xfail(strict=True, reason="GAP: empty input returns an all-zero 'successful' metrics dict instead of raising/flagging")
def test_empty_input_raises_or_flagged():
    assert _flagged(lambda: bt.evaluate_pos([], []))


def test_positions_shorter_than_prices_raises():
    with pytest.raises(IndexError):
        bt.evaluate_pos(spy_like(40), [1.0] * 30)


@pytest.mark.xfail(strict=True, reason="GAP: positions longer than prices (misaligned) are silently truncated")
def test_positions_longer_than_prices_raises_or_flagged():
    assert _flagged(lambda: bt.evaluate_pos(spy_like(40), [1.0] * 50))


# --- file ingest (agentic loader): needs pandas ---
@pytest.fixture
def pd_data():
    pytest.importorskip("pandas", reason="pandas not installed; file-ingest checks skipped")
    global pd, data_mod
    import pandas as pd
    data_mod = _load("ag_data", "agentic/core/data.py")


def _csv(tmp_path, name, mutate=None, n=40):
    df = data_mod.synthetic_random_walk(n_bars=n, seed=3)
    if mutate:
        df = mutate(df)
    p = tmp_path / name
    df.to_csv(p)
    return p


def test_clean_csv_loads(tmp_path, pd_data):
    p = _csv(tmp_path, "SPY_clean.csv")
    assert len(data_mod.load_csv(p)) == 40


def _raises_naming_file(p):
    try:
        data_mod.load_csv(p)
    except Exception as e:  # noqa: BLE001 - any raise counts; the message must name the file
        assert p.name in str(e), f"error does not name the file: {e}"
        return
    pytest.fail("bad input accepted silently")


_X = pytest.mark.xfail(strict=False, reason="GAP: validate_bars()/load_csv raise (or accept) without naming the "
                       "file in the message; pandas errors for empty files don't either")


@_X
def test_csv_nan_names_file(tmp_path, pd_data):
    _raises_naming_file(_csv(tmp_path, "SPY_nan.csv", lambda d: d.assign(close=d.close.where(d.index != d.index[5]))))


@_X
def test_csv_inf_names_file(tmp_path, pd_data):
    _raises_naming_file(_csv(tmp_path, "SPY_inf.csv", lambda d: d.assign(close=d.close.where(d.index != d.index[5], np.inf))))


@_X
def test_csv_empty_names_file(tmp_path, pd_data):
    p = tmp_path / "SPY_empty.csv"
    p.write_text("")
    _raises_naming_file(p)


@_X
def test_csv_header_only_names_file(tmp_path, pd_data):
    p = tmp_path / "SPY_header.csv"
    p.write_text("date,open,high,low,close,volume\n")
    _raises_naming_file(p)


@_X
def test_csv_duplicate_dates_names_file(tmp_path, pd_data):
    _raises_naming_file(_csv(tmp_path, "SPY_dup.csv", lambda d: pd.concat([d, d.iloc[[3]]])))


@_X
def test_csv_shuffled_dates_flagged_naming_file(tmp_path, pd_data):
    # load_csv silently sorts; misordered dates should at least be flagged with the file name
    _raises_naming_file(_csv(tmp_path, "SPY_shuffled.csv", lambda d: d.sample(frac=1, random_state=1)))
