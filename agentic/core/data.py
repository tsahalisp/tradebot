"""Market data in, as a pandas DataFrame indexed by timestamp.

Columns: open, high, low, close, volume. That's the whole contract; any data
source (CSV, broker API, TradingView export) only needs to produce this shape.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED = ["open", "high", "low", "close", "volume"]


def load_csv(path: str | Path) -> pd.DataFrame:
    """Read an OHLCV CSV. Accepts a `timestamp`, `date`, `datetime` or `time` column."""
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    ts_col = next((c for c in ("timestamp", "datetime", "date", "time") if c in df.columns), None)
    if ts_col is None:
        raise ValueError(f"{path}: need a timestamp/date column, got {list(df.columns)}")
    df[ts_col] = pd.to_datetime(df[ts_col])
    df = df.set_index(ts_col).sort_index()
    df.index.name = "timestamp"
    if "volume" not in df.columns:
        df["volume"] = 0
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    df = df[REQUIRED].astype(float)
    validate_bars(df)
    return df


def validate_bars(df: pd.DataFrame) -> None:
    """Catch the data bugs that quietly wreck backtests."""
    problems = []
    if df.index.has_duplicates:
        problems.append(f"{df.index.duplicated().sum()} duplicate timestamps")
    if df[REQUIRED[:4]].isna().any().any():
        problems.append("NaN prices")
    if (df["high"] < df[["open", "close", "low"]].max(axis=1) - 1e-9).any():
        problems.append("high below open/close/low on some bars")
    if (df["low"] > df[["open", "close", "high"]].min(axis=1) + 1e-9).any():
        problems.append("low above open/close/high on some bars")
    if (df[REQUIRED[:4]] <= 0).any().any():
        problems.append("non-positive prices")
    if problems:
        raise ValueError("Bad bar data: " + "; ".join(problems))


def synthetic_random_walk(n_bars: int = 2520, start_price: float = 100.0, daily_vol: float = 0.012,
                          seed: int = 7, start: str = "2015-01-02") -> pd.DataFrame:
    """Daily OHLCV with zero edge by construction (driftless geometric random walk).

    Use it to dry-run a strategy: any profit here, after costs, is a bug in the
    engine (look-ahead, optimistic fills), not an edge.
    """
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(start=start, periods=n_bars)
    # Open gaps from prior close, then the intraday path from open to close.
    gap = rng.normal(0, daily_vol * 0.3, n_bars)
    body = rng.normal(0, daily_vol * 0.95, n_bars)
    closes = np.empty(n_bars)
    opens = np.empty(n_bars)
    prev = start_price
    for i in range(n_bars):
        opens[i] = prev * np.exp(gap[i])
        closes[i] = opens[i] * np.exp(body[i])
        prev = closes[i]
    wick_up = np.abs(rng.normal(0, daily_vol * 0.5, n_bars))
    wick_dn = np.abs(rng.normal(0, daily_vol * 0.5, n_bars))
    highs = np.maximum(opens, closes) * np.exp(wick_up)
    lows = np.minimum(opens, closes) * np.exp(-wick_dn)
    vol = rng.integers(50_000_000, 120_000_000, n_bars).astype(float)
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes, "volume": vol},
                        index=pd.DatetimeIndex(idx, name="timestamp"))


def write_sample_csv(path: str | Path, **kwargs) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    synthetic_random_walk(**kwargs).round(4).to_csv(path)
    return path


def planted_ibs_reversal(n_bars: int = 2520, edge: float = 0.004, start_price: float = 100.0,
                         daily_vol: float = 0.012, seed: int = 7, start: str = "2015-01-02") -> pd.DataFrame:
    """Random walk with a KNOWN edge planted: after a bar closes near its low
    (IBS < 0.2), the next bar's open-to-close move gets +`edge` on average.

    Used only to check that validation finds a real effect when one exists.
    A test that can't find a planted edge is useless; one that finds edges in
    pure noise is worse.
    """
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(start=start, periods=n_bars)
    o, h, l, c = (np.empty(n_bars) for _ in range(4))
    prev, prev_ibs = start_price, 0.5
    for i in range(n_bars):
        o[i] = prev * np.exp(rng.normal(0, daily_vol * 0.3))
        drift = edge if prev_ibs < 0.2 else 0.0
        c[i] = o[i] * np.exp(rng.normal(drift, daily_vol * 0.95))
        h[i] = max(o[i], c[i]) * np.exp(abs(rng.normal(0, daily_vol * 0.5)))
        l[i] = min(o[i], c[i]) * np.exp(-abs(rng.normal(0, daily_vol * 0.5)))
        prev_ibs = (c[i] - l[i]) / (h[i] - l[i]) if h[i] > l[i] else 0.5
        prev = c[i]
    vol = rng.integers(50_000_000, 120_000_000, n_bars).astype(float)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": vol},
                        index=pd.DatetimeIndex(idx, name="timestamp"))
