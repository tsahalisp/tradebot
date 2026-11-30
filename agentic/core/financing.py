"""Interest on idle cash, margin interest on borrowed money, and short borrow fees.

Why it matters: a strategy that sits in cash 70% of the time would really earn
T-bill interest on that cash, and one that uses leverage would really pay for it.
Leaving both out flatters leveraged strategies and short-changes cautious ones.

Rates come from a constant (`financing.cash_rate`) or a CSV of daily rates
(`financing.cash_rate_csv`, e.g. FRED series DTB3 = 3-month T-bill).
The rate used for each interval is the last one known at the START of it.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


class RateSource:
    """Annual cash rate (as a fraction, 0.05 = 5%) at any timestamp."""

    def __init__(self, fin_cfg: dict):
        self.const = float(fin_cfg.get("cash_rate") or 0.0)
        self.dates: np.ndarray | None = None
        self.vals: np.ndarray | None = None
        path = fin_cfg.get("cash_rate_csv")
        if path:
            self._load(Path(path) if Path(path).is_absolute() else ROOT / path)

    def _load(self, path: Path) -> None:
        df = pd.read_csv(path)
        dates = pd.to_datetime(df.iloc[:, 0])
        vals = pd.to_numeric(df.iloc[:, 1], errors="coerce")   # FRED uses "." for holidays
        s = pd.Series(vals.values, index=dates).dropna().sort_index()
        if s.empty:
            raise ValueError(f"{path}: no numeric rates found")
        if s.median() > 0.5:                                    # FRED quotes percent (5.2 = 5.2%)
            s = s / 100.0
        self.dates = s.index.as_unit("ns").asi8   # pandas may parse to us; compare in ns
        self.vals = s.to_numpy(float)

    def annual(self, ts: pd.Timestamp) -> float:
        if self.dates is None:
            return self.const
        k = np.searchsorted(self.dates, ts.value, side="right") - 1
        return float(self.vals[max(k, 0)])

    def annual_array(self, index: pd.DatetimeIndex) -> np.ndarray:
        if self.dates is None:
            return np.full(len(index), self.const)
        k = np.searchsorted(self.dates, pd.DatetimeIndex(index).as_unit("ns").asi8, side="right") - 1
        return self.vals[np.clip(k, 0, None)]


def accrual(cash: float, short_value: float, annual_rate: float, years: float, fin_cfg: dict) -> float:
    """Cash flow for holding these balances for `years`. Positive = money in.

    free cash = cash minus short-sale proceeds (those are collateral, not yours)
      free > 0 earns the cash rate
      free < 0 is a margin loan and pays cash rate + margin_spread
    shorts also pay short_borrow_fee on their market value
    """
    free = cash - short_value
    if free >= 0:
        amt = free * annual_rate * years
    else:
        amt = free * (annual_rate + fin_cfg.get("margin_spread", 0.0)) * years
    amt -= short_value * fin_cfg.get("short_borrow_fee", 0.0) * years
    return amt


def excess_sharpe(timestamps, equity, start_equity: float, rates: RateSource) -> float:
    """Annualised Sharpe of per-bar returns ABOVE the cash rate.

    Using excess returns means sitting in cash scores 0, not a fake positive.
    """
    eq = np.asarray(equity, float)
    if len(eq) < 3:
        return 0.0
    idx = pd.DatetimeIndex(timestamps).as_unit("ns")   # asi8 below must be nanoseconds
    prev = np.r_[start_equity, eq[:-1]]
    r = eq / prev - 1.0
    days = np.r_[0.0, np.diff(idx.asi8) / 86_400e9]          # no accrual on the first bar
    prev_idx = idx[np.r_[0, np.arange(len(idx) - 1)]]
    rf = rates.annual_array(prev_idx) * days / 365.0
    ex = r - rf
    years = (idx[-1] - idx[0]).total_seconds() / (365.25 * 86400)
    if years <= 0:
        return 0.0
    sd = ex.std(ddof=1)
    if not np.isfinite(sd) or sd < 1e-12:
        return 0.0
    return float(ex.mean() / sd * math.sqrt(len(ex) / years))
