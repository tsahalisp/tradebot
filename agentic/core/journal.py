"""Logging and audit trail.

Three outputs per run, all in one run folder:
  events.jsonl  - every signal (taken or rejected), order, fill, halt. Append-only.
  trades.csv    - one row per closed trade: entry, exit, P&L, R, strategy, reason.
  bot.log       - human-readable console log (also printed to the terminal).

`performance_stats(trades, equity)` turns those into win rate, largest
win/loss, daily and weekly totals, drawdown, etc.
"""
from __future__ import annotations

import csv
import json
import logging
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

TRADE_FIELDS = [
    "trade_id", "strategy", "symbol", "side", "qty",
    "entry_time", "entry_price", "exit_time", "exit_price",
    "stop", "target", "initial_risk_usd", "pnl", "r_multiple", "fees",
    "bars_held", "exit_reason", "mae_r", "mfe_r", "signal_confidence", "signal_reason",
]


def make_logger(run_dir: Path, name: str = "bot", quiet: bool = False) -> logging.Logger:
    logger = logging.getLogger(f"{name}.{run_dir.name}")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)-5s %(message)s", "%H:%M:%S")
    fh = logging.FileHandler(run_dir / "bot.log")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    if not quiet:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    logger.propagate = False
    return logger


class Journal:
    def __init__(self, run_dir: str | Path | None, quiet: bool = False, log_all_signals: bool = True):
        """run_dir=None gives a silent journal (no files) for validation's many inner runs."""
        self.enabled = run_dir is not None
        if not self.enabled:
            self.log = logging.getLogger("agentic.null")
            self.log.handlers[:] = [logging.NullHandler()]
            self.log.setLevel(logging.CRITICAL + 1)
            self.log.propagate = False
            return
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.log = make_logger(self.run_dir, quiet=quiet)
        self.log_all_signals = log_all_signals
        self._events = open(self.run_dir / "events.jsonl", "a")
        self._trades_path = self.run_dir / "trades.csv"
        new = not self._trades_path.exists()
        self._trades_fh = open(self._trades_path, "a", newline="")
        self._trades = csv.DictWriter(self._trades_fh, fieldnames=TRADE_FIELDS)
        if new:
            self._trades.writeheader()

    def event(self, kind: str, bar_time, **data) -> None:
        if not self.enabled:
            return
        rec = {"logged_at": datetime.now().isoformat(timespec="seconds"),
               "bar_time": str(bar_time), "event": kind, **data}
        self._events.write(json.dumps(rec, default=_jsonable) + "\n")

    def signal(self, sig: dict, decision: str, **extra) -> None:
        """decision: 'taken', 'rejected', or 'none'. Every signal gets a reason."""
        if not self.enabled:
            return
        if sig["signal"] == "NONE" and decision == "none" and not self.log_all_signals:
            return
        self.event("signal", sig["timestamp"], decision=decision, **sig, **extra)
        if sig["signal"] != "NONE" or "rejected" in sig["reason"]:
            self.log.info("SIGNAL %-4s %s conf=%.2f [%s] %s%s", sig["signal"], sig["timestamp"][:16],
                          sig["confidence"], decision.upper(), sig["reason"],
                          f" | {extra['detail']}" if extra.get("detail") else "")

    def trade(self, row: dict) -> None:
        if not self.enabled:
            return
        self._trades.writerow({k: row.get(k) for k in TRADE_FIELDS})
        self._trades_fh.flush()
        self.event("trade_closed", row["exit_time"], **row)
        self.log.info("CLOSE  %-5s %s qty=%d entry=%.2f exit=%.2f pnl=%+.2f (%+.2fR) %s",
                      row["side"], str(row["exit_time"])[:16], row["qty"], row["entry_price"],
                      row["exit_price"], row["pnl"], row["r_multiple"] or 0, row["exit_reason"])

    def close(self) -> None:
        if not self.enabled:
            return
        self._events.close()
        self._trades_fh.close()


def _jsonable(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if math.isnan(o) else float(o)
    if isinstance(o, (pd.Timestamp, datetime)):
        return o.isoformat()
    return str(o)


def performance_stats(trades: pd.DataFrame, equity: pd.Series, starting_equity: float,
                      rates=None, financing: float = 0.0) -> dict:
    """Headline numbers. `equity` is per-bar account equity indexed by timestamp.

    sharpe_excess is the Sharpe of returns above the cash rate (0 for sitting in cash).
    financing is the net of cash interest earned minus margin/borrow costs paid.
    """
    from .financing import excess_sharpe
    out: dict = {"trades": int(len(trades))}
    final = float(equity.iloc[-1]) if len(equity) else starting_equity
    out["net_pnl"] = round(final - starting_equity, 2)
    out["return_pct"] = round((final / starting_equity - 1) * 100, 2)
    dd = equity / equity.cummax() - 1 if len(equity) else pd.Series([0.0])
    out["max_drawdown_pct"] = round(float(dd.min()) * 100, 2)

    daily = equity.resample("1D").last().dropna()
    rets = daily.pct_change().dropna()
    if rates is not None and len(equity) > 2:
        # Above-cash Sharpe. A raw Sharpe would count interest on idle cash as skill.
        out["sharpe_excess"] = round(excess_sharpe(equity.index, equity.values, starting_equity, rates), 2)
    else:
        out["sharpe_daily_252"] = round(float(rets.mean() / rets.std() * math.sqrt(252)), 2) if rets.std() > 0 else None
    out["financing"] = round(financing, 2)

    if len(trades):
        pnl = trades["pnl"].astype(float)
        wins, losses = pnl[pnl > 0], pnl[pnl <= 0]
        out.update({
            "win_rate_pct": round(len(wins) / len(pnl) * 100, 1),
            "avg_win": round(wins.mean(), 2) if len(wins) else 0.0,
            "avg_loss": round(losses.mean(), 2) if len(losses) else 0.0,
            "largest_win": round(pnl.max(), 2),
            "largest_loss": round(pnl.min(), 2),
            "profit_factor": round(wins.sum() / -losses.sum(), 2) if losses.sum() < 0 else None,
            "expectancy_usd": round(pnl.mean(), 2),
            "expectancy_r": round(trades["r_multiple"].astype(float).mean(), 3),
            "avg_bars_held": round(trades["bars_held"].astype(float).mean(), 1),
            "total_fees": round(trades["fees"].astype(float).sum(), 2),
            "exit_reasons": trades["exit_reason"].value_counts().to_dict(),
        })
        # t-stat of mean R: how far the average trade is from zero in standard errors.
        r = trades["r_multiple"].astype(float)
        out["t_stat_mean_r"] = round(float(r.mean() / (r.std() / math.sqrt(len(r)))), 2) if len(r) > 1 and r.std() > 0 else None
    return out


def period_totals(trades: pd.DataFrame, freq: str = "W") -> pd.Series:
    """Realized P&L summed by exit date. freq: 'D' daily, 'W' weekly, 'YE' yearly."""
    if trades.empty:
        return pd.Series(dtype=float)
    t = trades.copy()
    t["exit_time"] = pd.to_datetime(t["exit_time"])
    return t.set_index("exit_time")["pnl"].astype(float).resample(freq).sum()
