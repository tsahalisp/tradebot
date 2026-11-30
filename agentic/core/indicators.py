"""Indicator library. Each function takes the OHLCV frame and returns a Series.

Every value at row i uses only rows <= i (no centred windows, no shift(-1)),
so a signal on bar i's close never sees the future.

Add a new indicator: write a function with signature f(df, **params) -> Series
and register it in INDICATORS. Then reference it by name in the YAML.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(df, length: int = 20, source: str = "close"):
    return df[source].rolling(length, min_periods=length).mean()


def ema(df, length: int = 20, source: str = "close"):
    return df[source].ewm(span=length, adjust=False, min_periods=length).mean()


def rsi(df, length: int = 14, source: str = "close"):
    delta = df[source].diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100.0).where(gain.notna())


def atr(df, length: int = 14):
    prev_close = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"],
                    (df["high"] - prev_close).abs(),
                    (df["low"] - prev_close).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()


def ibs(df):
    rng = (df["high"] - df["low"]).replace(0, np.nan)
    return ((df["close"] - df["low"]) / rng).fillna(0.5)


def highest(df, length: int = 20, source: str = "high"):
    return df[source].rolling(length, min_periods=length).max()


def lowest(df, length: int = 20, source: str = "low"):
    return df[source].rolling(length, min_periods=length).min()


def pct_change(df, length: int = 1, source: str = "close"):
    return df[source].pct_change(length)


INDICATORS = {
    "sma": sma, "ema": ema, "rsi": rsi, "atr": atr, "ibs": ibs,
    "highest": highest, "lowest": lowest, "pct_change": pct_change,
}


def add_indicators(df: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """Return a copy of df with one column per entry in the YAML `indicators` block."""
    out = df.copy()
    for name, params in (spec or {}).items():
        params = dict(params)
        kind = params.pop("type")
        if kind not in INDICATORS:
            raise ValueError(f"Indicator '{name}': unknown type '{kind}'. Known: {sorted(INDICATORS)}")
        if name in out.columns:
            raise ValueError(f"Indicator name '{name}' clashes with an existing column")
        out[name] = INDICATORS[kind](out, **params)
    return out
