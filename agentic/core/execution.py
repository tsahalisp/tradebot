"""Execution layer. The engine never prices a fill itself; it asks a Broker.

    PaperBroker  - simulated fills with slippage + commission (backtest and paper mode)
    AlertBroker  - PaperBroker that also emits a human-readable alert per order
                   (pipe it to Discord/Telegram/email in emit_alert)
    LiveBroker   - deliberately unimplemented stub showing the methods a real
                   broker adapter must provide. See docs/INTEGRATIONS.md.

Fill model (PaperBroker), chosen to be pessimistic rather than flattering:
  * market orders fill at the bar OPEN after the signal bar, plus slippage
  * stops fill at the stop price, or at the open if the bar gaps through it
  * targets need price to trade THROUGH the level (high > target), not touch it;
    filling a limit just because price touched it is a classic backtest lie
  * if one bar hits both stop and target, the stop wins (we can't see the path)
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class Fill:
    price: float
    qty: int
    fee: float
    kind: str      # "market_open", "stop", "target", "market_close"


class Broker:
    name = "base"

    def __init__(self, costs: dict):
        self.costs = costs

    def _fee(self, qty: int) -> float:
        c = self.costs
        return max(qty * c.get("commission_per_share", 0.0), c.get("min_commission", 0.0)) if qty else 0.0

    def _slip(self, price: float, buying: bool) -> float:
        bps = self.costs.get("slippage_bps", 0.0) / 10_000
        return price * (1 + bps) if buying else price * (1 - bps)

    # The engine calls these. A live adapter would send orders here instead.
    def market_at_open(self, buying: bool, qty: int, bar) -> Fill:
        raise NotImplementedError

    def market_at_close(self, buying: bool, qty: int, bar) -> Fill:
        raise NotImplementedError

    def check_stop(self, side: str, stop: float, qty: int, bar) -> Fill | None:
        raise NotImplementedError

    def check_target(self, side: str, target: float, qty: int, bar) -> Fill | None:
        raise NotImplementedError


class PaperBroker(Broker):
    name = "paper"

    def market_at_open(self, buying, qty, bar):
        return Fill(self._slip(bar["open"], buying), qty, self._fee(qty), "market_open")

    def market_at_close(self, buying, qty, bar):
        return Fill(self._slip(bar["close"], buying), qty, self._fee(qty), "market_close")

    def check_stop(self, side, stop, qty, bar):
        if stop is None:
            return None
        if side == "long" and bar["low"] <= stop:
            px = min(bar["open"], stop)          # gap down through the stop fills at the open
            return Fill(self._slip(px, buying=False), qty, self._fee(qty), "stop")
        if side == "short" and bar["high"] >= stop:
            px = max(bar["open"], stop)
            return Fill(self._slip(px, buying=True), qty, self._fee(qty), "stop")
        return None

    def check_target(self, side, target, qty, bar):
        if target is None:
            return None
        if side == "long":
            if bar["open"] >= target:
                return Fill(bar["open"], qty, self._fee(qty), "target")
            if bar["high"] > target:
                return Fill(target, qty, self._fee(qty), "target")
        else:
            if bar["open"] <= target:
                return Fill(bar["open"], qty, self._fee(qty), "target")
            if bar["low"] < target:
                return Fill(target, qty, self._fee(qty), "target")
        return None


class AlertBroker(PaperBroker):
    """Simulates fills like PaperBroker but also announces every order.

    You still place the real order by hand. This is the mode to run first.
    """
    name = "alert"

    def __init__(self, costs, emit=print):
        super().__init__(costs)
        self.emit = emit

    def emit_alert(self, text: str) -> None:
        # Swap `emit` for a webhook/Telegram/Discord sender. Keep it one line.
        self.emit(f"[ALERT] {text}")

    def market_at_open(self, buying, qty, bar):
        f = super().market_at_open(buying, qty, bar)
        self.emit_alert(f"{'BUY' if buying else 'SELL'} {qty} @ market (open ~{f.price:.2f})")
        return f


class LiveBroker(Broker):
    """Template for a real broker adapter. Intentionally does nothing.

    To implement (see docs/INTEGRATIONS.md for Alpaca / IBKR notes):
      * market_at_open  -> submit a market (or marketable limit) order, wait for
                           the fill, return Fill(avg_price, filled_qty, fee, ...)
      * check_stop/target -> place native bracket/OCO orders at entry instead and
                           poll their status here; never emulate stops client-side
                           in live trading (your process can die)
      * reconcile()     -> on startup, read positions from the broker and refuse
                           to run if they disagree with the bot's journal
    """
    name = "live"

    def __init__(self, costs, **credentials):
        raise NotImplementedError(
            "LiveBroker is a template. Run in paper/alert mode, and wire a broker "
            "adapter only after the strategy has passed paper trading.")


def make_broker(mode: str, costs: dict) -> Broker:
    if mode == "paper":
        return PaperBroker(costs)
    if mode == "alert":
        return AlertBroker(costs)
    if mode == "live":
        return LiveBroker(costs)
    raise ValueError(f"Unknown broker mode '{mode}' (paper | alert | live)")


def is_nan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))
