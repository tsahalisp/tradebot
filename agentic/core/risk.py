"""Risk and position management.

RiskManager answers three questions before any order exists:
  1. May we trade at all right now?   (daily loss halt, trade count, position limit)
  2. Where is the stop / target?      (from the strategy's exit block)
  3. How many shares?                 (fixed, % of equity, or risk-based)

It also tracks equity, so it is the single source of truth for "how much
money do we have and how much did we lose today".
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date


@dataclass
class DayState:
    day: date
    start_equity: float
    realized_pnl: float = 0.0
    trades_opened: int = 0
    halted: bool = False
    halt_reason: str = ""


@dataclass
class RiskManager:
    cfg: dict
    equity: float                      # cash + open P&L, updated every bar
    cash: float = field(init=False)
    peak_equity: float = field(init=False)
    today: DayState | None = None

    def __post_init__(self):
        self.cash = self.equity
        self.peak_equity = self.equity

    # ── day bookkeeping ──────────────────────────────────────────────────────
    def start_bar(self, bar_day: date) -> None:
        """Roll the daily counters when the calendar date changes."""
        if self.today is None or self.today.day != bar_day:
            self.today = DayState(day=bar_day, start_equity=self.equity)

    def daily_loss_limit_usd(self) -> float:
        r = self.cfg["risk"]
        limits = []
        if r.get("max_daily_loss_pct"):
            limits.append(self.today.start_equity * r["max_daily_loss_pct"])
        if r.get("max_daily_loss_usd"):
            limits.append(float(r["max_daily_loss_usd"]))
        return min(limits) if limits else math.inf

    def check_daily_loss(self) -> bool:
        """Halt for the rest of the day once equity is down past the limit.

        Uses equity (realized + open P&L), so a big open loser counts too.
        Returns True if this call caused the halt.
        """
        if self.today.halted:
            return False
        day_pnl = self.equity - self.today.start_equity
        limit = self.daily_loss_limit_usd()
        if day_pnl <= -limit:
            self.today.halted = True
            self.today.halt_reason = f"daily loss {day_pnl:,.2f} hit limit -{limit:,.2f}"
            return True
        return False

    # ── pre-trade gate ───────────────────────────────────────────────────────
    def can_open(self, open_positions: int) -> tuple[bool, str]:
        r = self.cfg["risk"]
        if self.today.halted:
            return False, f"halted for the day ({self.today.halt_reason})"
        if open_positions >= r["max_concurrent_positions"]:
            return False, f"max concurrent positions ({r['max_concurrent_positions']}) reached"
        if self.today.trades_opened >= r["max_trades_per_day"]:
            return False, f"max trades per day ({r['max_trades_per_day']}) reached"
        if self.equity <= 0:
            return False, "account equity is zero or negative"
        return True, ""

    # ── stop / target placement ──────────────────────────────────────────────
    def stop_distance(self, ref_price: float, bar_row) -> float | None:
        """Distance from entry to stop, in price units. None = no stop."""
        sl = self.cfg["exit"]["stop_loss"]
        if not sl:
            return None
        if sl["type"] == "atr":
            v = float(bar_row[sl.get("column", "atr14")])
            return None if math.isnan(v) or v <= 0 else v * sl["multiple"]
        if sl["type"] == "pct":
            return ref_price * sl["value"]
        if sl["type"] == "points":
            return float(sl["value"])
        raise ValueError(f"Unknown stop_loss type {sl['type']}")

    def levels(self, side: str, fill_price: float, stop_dist: float | None) -> tuple[float | None, float | None]:
        """Stop and take-profit prices for a fill."""
        sign = 1 if side == "long" else -1
        stop = fill_price - sign * stop_dist if stop_dist else None
        target = None
        tp = self.cfg["exit"]["take_profit"]
        if tp:
            if tp["type"] == "r_multiple" and stop_dist:
                target = fill_price + sign * stop_dist * tp["value"]
            elif tp["type"] == "pct":
                target = fill_price * (1 + sign * tp["value"])
            elif tp["type"] == "points":
                target = fill_price + sign * tp["value"]
        return stop, target

    # ── sizing ───────────────────────────────────────────────────────────────
    def position_size(self, ref_price: float, stop_dist: float | None) -> tuple[int, str]:
        """Whole shares to trade. Returns (shares, explanation)."""
        s = self.cfg["sizing"]
        method = s["method"]
        if method == "fixed_shares":
            shares, why = int(s["shares"]), f"fixed {s['shares']} shares"
        elif method == "pct_equity":
            shares = math.floor(self.equity * s["pct"] / ref_price)
            why = f"{s['pct']:.0%} of equity ${self.equity:,.0f} / ${ref_price:,.2f}"
        elif method == "risk_pct":
            if not stop_dist:
                return 0, "risk_pct sizing needs a stop distance (indicator still warming up?)"
            risk_usd = self.equity * s["risk_pct"]
            shares = math.floor(risk_usd / stop_dist)
            why = f"risk ${risk_usd:,.2f} ({s['risk_pct']:.1%}) / stop dist ${stop_dist:,.2f}"
        else:
            raise ValueError(method)

        cap = math.floor(self.equity * s["max_position_pct"] / ref_price)
        if shares > cap:
            shares, why = cap, why + f"; capped at {s['max_position_pct']:.0%} of equity = {cap} sh"
        return max(shares, 0), why

    # ── accounting ───────────────────────────────────────────────────────────
    def on_trade_opened(self) -> None:
        self.today.trades_opened += 1

    def on_cash_flow(self, amount: float) -> None:
        """Positive = cash in (sale proceeds), negative = cash out (purchase, fees)."""
        self.cash += amount

    def on_trade_closed(self, pnl: float) -> None:
        self.today.realized_pnl += pnl

    def mark(self, open_value: float) -> None:
        """Equity = cash + market value of open positions (shorts carry negative value)."""
        self.equity = self.cash + open_value
        self.peak_equity = max(self.peak_equity, self.equity)
