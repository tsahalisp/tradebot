"""Walk-forward testing, the shuffled-data test, and the locked holdout.

Walk-forward (rolling):
    pick the best params on years 1-3  -> trade year 4 with them, untouched
    pick the best params on years 2-4  -> trade year 5
    ...
    glue the traded years together = the honest out-of-sample result.

Shuffled-data test:
    Shuffle the ORDER of the bars (each bar keeps its own gap, range and
    close-to-close move, so volatility and drift survive, but any pattern
    linking one bar to the next is destroyed). Run the WHOLE walk-forward,
    including the parameter search, on each shuffled copy. The p-value is the
    share of shuffles that did as well as the real data. Because the search
    is repeated on every shuffle, picking the best of N settings is already
    priced in; no separate correction is needed.

Holdout:
    The last `holdout_years` are never touched by walk-forward or the plain
    backtest. validate.py --holdout trades them once, and logs that it did.
"""
from __future__ import annotations

import itertools
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import resolve
from .engine import Engine
from .execution import PaperBroker
from .financing import excess_sharpe
from .indicators import add_indicators
from .journal import Journal


# ── building blocks ──────────────────────────────────────────────────────────
def grid_combos(grid: dict) -> list[dict]:
    if not grid:
        return [{}]
    keys = list(grid)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(grid[k] for k in keys))]


def split_holdout(df: pd.DataFrame, years: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(everything before the holdout, the holdout). years=0 -> empty holdout."""
    if not years:
        return df, df.iloc[0:0]
    cut = df.index[-1] - pd.DateOffset(years=years)
    return df[df.index <= cut], df[df.index > cut]


def first_valid(bars: pd.DataFrame, indicator_names) -> int:
    """First row where every indicator has warmed up."""
    cols = [c for c in indicator_names if c in bars.columns]
    if not cols:
        return 1
    ok = bars[cols].notna().all(axis=1).to_numpy()
    if not ok.any():
        raise ValueError("Indicators never warm up on this data (too short?)")
    return int(np.argmax(ok))


def run_window(cfg: dict, bars: pd.DataFrame, i0: int, i1: int, journal: Journal | None = None) -> Engine:
    """Trade bars i0..i1 from a flat account, then close everything at i1."""
    eng = Engine(cfg, bars, PaperBroker(cfg["costs"]), journal or Journal(None))
    for i in range(i0, i1 + 1):
        eng.on_bar(i)
    eng.close_all(i1)
    return eng


def engine_sharpe(eng: Engine) -> float:
    ts = [t for t, *_ in eng.equity_curve]
    eq = [v for _, v, *_ in eng.equity_curve]
    return excess_sharpe(ts, eq, eng.start_equity, eng.rates)


def score(eng: Engine, objective: str, min_trades: int) -> float:
    if len(eng.trades) < min_trades:
        return -math.inf
    if objective == "sharpe":
        return engine_sharpe(eng)
    if objective == "expectancy_r":
        r = [t["r_multiple"] for t in eng.trades if t["r_multiple"] is not None]
        return float(np.mean(r)) if r else -math.inf
    if objective == "net_pnl":
        return eng.risk.equity - eng.start_equity
    raise ValueError(objective)


@dataclass
class Fold:
    n: int
    train: tuple[int, int]
    test: tuple[int, int]


def make_folds(index: pd.DatetimeIndex, start_i: int, train_years: float, test_years: float) -> list[Fold]:
    folds, t0, last = [], index[start_i], index[-1]
    while True:
        tr_end = t0 + pd.DateOffset(years=train_years)
        te_end = tr_end + pd.DateOffset(years=test_years)
        a = int(np.searchsorted(index, t0))
        b = int(np.searchsorted(index, tr_end)) - 1
        c = b + 1
        d = min(int(np.searchsorted(index, te_end)) - 1, len(index) - 1)
        if tr_end >= last or c >= len(index):
            break
        span_years = (index[d] - index[c]).days / 365.25
        if span_years < 0.5 * test_years:          # a stub of a fold says nothing
            break
        folds.append(Fold(len(folds) + 1, (a, b), (c, d)))
        t0 = t0 + pd.DateOffset(years=test_years)
    return folds


# ── walk-forward ─────────────────────────────────────────────────────────────
def walk_forward(raw: dict, df: pd.DataFrame) -> dict:
    """Rolling walk-forward over df (which must NOT include the holdout)."""
    v = raw["validation"]
    combos = grid_combos(v["grid"])
    cfgs = [resolve(raw, c) for c in combos]
    bars = [add_indicators(df, c["indicators"]) for c in cfgs]
    start_i = max(first_valid(b, c["indicators"]) for b, c in zip(bars, cfgs))
    folds = make_folds(df.index, start_i, v["train_years"], v["test_years"])
    if not folds:
        years = (df.index[-1] - df.index[start_i]).days / 365.25
        raise ValueError(f"Only {years:.1f} usable years before the holdout; need at least "
                         f"train_years + test_years/2 = {v['train_years'] + v['test_years'] / 2}")

    train_scores = np.full((len(folds), len(combos)), -math.inf)
    rows, test_engines = [], []
    for f in folds:
        for k, (c, b) in enumerate(zip(cfgs, bars)):
            train_scores[f.n - 1, k] = score(run_window(c, b, *f.train), v["objective"], v["min_trades"])
        row = train_scores[f.n - 1]
        if np.isfinite(row).any():
            best = int(np.argmax(row))
            test_cfg, chosen = cfgs[best], combos[best]
        else:                                        # nothing qualified: sit in cash this year
            best, chosen = 0, None
            test_cfg = resolve(raw, combos[0])
            test_cfg["risk"]["max_concurrent_positions"] = 0
        eng = run_window(test_cfg, bars[best], *f.test)
        test_engines.append(eng)
        idx = df.index
        rows.append({
            "fold": f.n,
            "train": f"{idx[f.train[0]].date()} to {idx[f.train[1]].date()}",
            "test": f"{idx[f.test[0]].date()} to {idx[f.test[1]].date()}",
            "chosen_params": chosen,
            "train_score": None if not np.isfinite(row).any() else round(float(row[best]), 3),
            "test_score": round(score(eng, v["objective"], 0), 3),
            "test_sharpe": round(engine_sharpe(eng), 2),
            "test_trades": len(eng.trades),
            "test_return_pct": round((eng.risk.equity / eng.start_equity - 1) * 100, 2),
        })

    # Stitch the test years: compound each year's per-bar returns into one curve.
    start = float(raw["account"]["starting_equity"])
    ts, rets = [], []
    for eng in test_engines:
        eq = np.array([e for _, e, *_ in eng.equity_curve])
        prev = np.r_[eng.start_equity, eq[:-1]]
        rets.append(eq / prev - 1)
        ts.extend(t for t, *_ in eng.equity_curve)
    r = np.concatenate(rets)
    oos_index = pd.DatetimeIndex(ts)
    oos_equity = pd.Series(start * np.cumprod(1 + r), index=oos_index, name="equity")
    trades = pd.DataFrame([t for e in test_engines for t in e.trades])
    rates = test_engines[0].rates

    return {
        "combos": combos, "folds": rows, "train_scores": train_scores,
        "oos_equity": oos_equity, "oos_trades": trades,
        "oos_sharpe": excess_sharpe(oos_index, oos_equity.values, start, rates),
        "financing": float(sum(e.financing_total for e in test_engines)),
        "rates": rates, "bars": bars[0], "start_i": start_i,
    }


# ── shuffled-data test ───────────────────────────────────────────────────────
def shuffle_bars(df: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Same bars, random order. Each bar keeps its open/high/low/close relative
    to the previous close, so the result is a valid, realistic-looking series
    with the same volatility and drift but no bar-to-bar pattern."""
    rng = np.random.default_rng(seed)
    c = df["close"].to_numpy()
    prev = c[:-1]
    rel = np.column_stack([df["open"].to_numpy()[1:] / prev, df["high"].to_numpy()[1:] / prev,
                           df["low"].to_numpy()[1:] / prev, c[1:] / prev])
    vol = df["volume"].to_numpy()[1:]
    order = rng.permutation(len(rel))
    rel, vol = rel[order], vol[order]
    closes = c[0] * np.cumprod(rel[:, 3])
    prev_new = np.r_[c[0], closes[:-1]]
    out = pd.DataFrame({
        "open": np.r_[df["open"].iloc[0], rel[:, 0] * prev_new],
        "high": np.r_[df["high"].iloc[0], rel[:, 1] * prev_new],
        "low": np.r_[df["low"].iloc[0], rel[:, 2] * prev_new],
        "close": np.r_[c[0], closes],
        "volume": np.r_[df["volume"].iloc[0], vol],
    }, index=df.index)
    return out


def _null_stat(args) -> float:
    raw, df, seed = args
    return walk_forward(raw, shuffle_bars(df, seed))["oos_sharpe"]


def shuffle_test(raw: dict, df: pd.DataFrame, n: int, workers: int | None = None, progress=None) -> np.ndarray:
    """Out-of-sample Sharpe of the full walk-forward on n shuffled copies of df."""
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    jobs = [(raw, df, 1000 + s) for s in range(n)]
    out = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for k, val in enumerate(ex.map(_null_stat, jobs, chunksize=max(1, n // (workers * 4)))):
            out.append(val)
            if progress and (k + 1) % max(1, n // 10) == 0:
                progress(k + 1, n)
    return np.array(out)


def p_value(real: float, null: np.ndarray) -> float:
    """Share of shuffles that did at least as well (with the +1 so it's never 0)."""
    return float((1 + np.sum(null >= real)) / (len(null) + 1))


# ── holdout ──────────────────────────────────────────────────────────────────
def holdout_test(raw: dict, before: pd.DataFrame, hold: pd.DataFrame) -> dict:
    """Choose params on the last train_years before the holdout, trade the holdout once."""
    v = raw["validation"]
    full = pd.concat([before, hold])
    combos = grid_combos(v["grid"])
    cfgs = [resolve(raw, c) for c in combos]
    bars = [add_indicators(full, c["indicators"]) for c in cfgs]
    start_i = max(first_valid(b, c["indicators"]) for b, c in zip(bars, cfgs))
    h0 = len(before)
    t0 = int(np.searchsorted(full.index, full.index[h0] - pd.DateOffset(years=v["train_years"])))
    t0 = max(t0, start_i)
    scores = [score(run_window(c, b, t0, h0 - 1), v["objective"], v["min_trades"]) for c, b in zip(cfgs, bars)]
    best = int(np.argmax(scores))
    eng = run_window(cfgs[best], bars[best], h0, len(full) - 1)
    return {
        "chosen_params": combos[best], "train_score": round(float(scores[best]), 3),
        "train_window": f"{full.index[t0].date()} to {full.index[h0 - 1].date()}",
        "holdout_window": f"{full.index[h0].date()} to {full.index[-1].date()}",
        "engine": eng, "bars": bars[best], "h0": h0,
    }
