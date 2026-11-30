"""The decision loop for ONE bar. bot.py, backtest.py and validate.py all drive
this class, so every test runs the exact code the bot runs.

Order of operations on bar i (timestamps in brackets):

  0. [open i]   credit/charge financing for the time since bar i-1
                (interest on idle cash, margin interest, short borrow fee)
  1. [open i]   fill orders queued at the close of bar i-1
  2. [during i] check stops / targets against the bar's high and low
  3. [close i]  mark to market, enforce the daily loss limit (halt + flatten)
  4. [close i]  rule exits, time stops, end-of-session flatten -> queue for open i+1
  5. [close i]  evaluate the entry signal -> risk gate -> size -> queue for open i+1

A signal on bar i can only ever trade at bar i+1's open. That one rule
removes the most common backtest look-ahead bug by construction.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .execution import Broker, Fill
from .financing import RateSource, accrual
from .journal import Journal
from .risk import RiskManager
from .signals import BarView, evaluate_entry, evaluate_exit


@dataclass
class Position:
    trade_id: int
    side: str                  # "long" | "short"
    qty: int
    entry_time: pd.Timestamp
    entry_price: float
    stop: float | None
    target: float | None
    initial_risk_usd: float | None
    entry_fee: float
    confidence: float
    reason: str
    bars_held: int = 0
    mae: float = 0.0           # worst open P&L per share seen (<= 0)
    mfe: float = 0.0           # best open P&L per share seen (>= 0)

    @property
    def sign(self) -> int:
        return 1 if self.side == "long" else -1


@dataclass
class PendingOrder:
    action: str                # "enter" | "exit"
    side: str
    qty: int
    stop_dist: float | None = None
    signal: dict | None = None
    position: Position | None = None
    reason: str = ""


class Engine:
    def __init__(self, cfg: dict, bars: pd.DataFrame, broker: Broker, journal: Journal):
        self.cfg, self.broker, self.journal = cfg, broker, journal
        self.start_equity = float(cfg["account"]["starting_equity"])
        self.risk = RiskManager(cfg, equity=self.start_equity)
        self.rates = RateSource(cfg["financing"])
        self.positions: list[Position] = []
        self.pending: list[PendingOrder] = []
        self.equity_curve: list[tuple] = []     # (timestamp, equity, cash, open positions)
        self.signals_seen: list[dict] = []
        self.trades: list[dict] = []            # closed trades, same rows as trades.csv
        self.financing_total = 0.0
        self._next_id = 1
        self._last_ts: pd.Timestamp | None = None
        self._short_value = 0.0
        self.set_bars(bars)

    def set_bars(self, bars: pd.DataFrame) -> None:
        """Give the engine a new (longer) history. The bot calls this each bar."""
        self.bars = bars
        self.view = BarView(bars)

    def _row(self, i: int) -> dict:
        return {c: a[i] for c, a in self.view.cols.items()}

    # ── public ───────────────────────────────────────────────────────────────
    def on_bar(self, i: int) -> None:
        bar = self._row(i)
        ts = self.view.index[i]
        self._accrue(ts)                                # 0
        self.risk.start_bar(ts.date())

        self._fill_pending(bar, ts)                     # 1
        self._intrabar_exits(bar, ts)                   # 2
        self._mark(bar)                                 # 3
        if self.risk.check_daily_loss():
            self.journal.event("halt", ts, reason=self.risk.today.halt_reason)
            self.journal.log.warning("HALT   %s %s; flattening", str(ts)[:16], self.risk.today.halt_reason)
            for p in list(self.positions):
                self._close(p, self.broker.market_at_close(p.side == "short", p.qty, bar), ts, "daily_loss_halt")
            self._mark(bar)
        self._queue_rule_exits(bar, ts, i)              # 4
        self._evaluate_entry(bar, ts, i)                # 5
        self._last_ts = ts
        self.equity_curve.append((ts, self.risk.equity, self.risk.cash, len(self.positions)))

    def close_all(self, i: int, reason: str = "end_of_data") -> None:
        """Flatten at bar i's close (end of a backtest or a validation window)."""
        bar, ts = self._row(i), self.view.index[i]
        for p in list(self.positions):
            self._close(p, self.broker.market_at_close(p.side == "short", p.qty, bar), ts, reason)
        self.pending.clear()
        self._mark(bar)
        if self.equity_curve and self.equity_curve[-1][0] == ts:
            self.equity_curve[-1] = (ts, self.risk.equity, self.risk.cash, 0)

    # ── steps ────────────────────────────────────────────────────────────────
    def _accrue(self, ts) -> None:
        if self._last_ts is None:
            return
        years = (ts - self._last_ts).total_seconds() / (365 * 86400)
        if years <= 0:
            return
        amt = accrual(self.risk.cash, self._short_value, self.rates.annual(self._last_ts), years,
                      self.cfg["financing"])
        if amt:
            self.risk.on_cash_flow(amt)
            self.financing_total += amt

    def _fill_pending(self, bar, ts) -> None:
        orders, self.pending = self.pending, []
        for o in orders:
            if o.action == "exit":
                if o.position in self.positions:
                    fill = self.broker.market_at_open(o.position.side == "short", o.position.qty, bar)
                    self._close(o.position, fill, ts, o.reason)
                continue
            fill = self.broker.market_at_open(o.side == "long", o.qty, bar)
            stop, target = self.risk.levels(o.side, fill.price, o.stop_dist)
            risk_usd = o.stop_dist * o.qty if o.stop_dist else None
            pos = Position(self._next_id, o.side, o.qty, ts, fill.price, stop, target, risk_usd,
                           fill.fee, o.signal["confidence"], o.signal["reason"])
            self._next_id += 1
            self.positions.append(pos)
            self.risk.on_cash_flow(-pos.sign * fill.price * fill.qty - fill.fee)
            self.risk.on_trade_opened()
            self.journal.event("fill_entry", ts, trade_id=pos.trade_id, side=pos.side, qty=pos.qty,
                               price=fill.price, fee=fill.fee, stop=stop, target=target)
            self.journal.log.info("OPEN   %-5s %s qty=%d @ %.2f stop=%s target=%s", pos.side, str(ts)[:16],
                                  pos.qty, fill.price, _fmt(stop), _fmt(target))

    def _intrabar_exits(self, bar, ts) -> None:
        for p in list(self.positions):
            # Track excursions before deciding the exit, for MAE/MFE stats.
            worst = (bar["low"] - p.entry_price) if p.side == "long" else (p.entry_price - bar["high"])
            best = (bar["high"] - p.entry_price) if p.side == "long" else (p.entry_price - bar["low"])
            p.mae, p.mfe = min(p.mae, worst), max(p.mfe, best)

            fill = self.broker.check_stop(p.side, p.stop, p.qty, bar)       # stop first: pessimistic
            if fill is None:
                fill = self.broker.check_target(p.side, p.target, p.qty, bar)
            if fill is not None:
                self._close(p, fill, ts, fill.kind)

    def _queue_rule_exits(self, bar, ts, i) -> None:
        tf = self.cfg["time_filter"]
        for p in list(self.positions):
            p.bars_held += 1
            if tf.get("flatten_at") and ts.strftime("%H:%M") >= tf["flatten_at"]:
                self._close(p, self.broker.market_at_close(p.side == "short", p.qty, bar), ts, "session_flatten")
                continue
            hit, why = evaluate_exit(self.view, i, p.side, self.cfg)
            max_bars = self.cfg["exit"]["max_bars_held"]
            if not hit and max_bars and p.bars_held >= max_bars:
                hit, why = True, f"time stop ({max_bars} bars)"
            if hit:
                self.pending.append(PendingOrder("exit", p.side, p.qty, position=p, reason=why))
                self.journal.event("exit_queued", ts, trade_id=p.trade_id, reason=why)

    def _evaluate_entry(self, bar, ts, i) -> None:
        sig = evaluate_entry(self.view, i, self.cfg)
        if sig["signal"] == "NONE":
            self.journal.signal(sig, "none")
            return
        side = "long" if sig["signal"] == "BUY" else "short"
        pending_entries = sum(1 for o in self.pending if o.action == "enter")
        exiting = sum(1 for o in self.pending if o.action == "exit")
        ok, why = self.risk.can_open(len(self.positions) - exiting + pending_entries)
        if not ok:
            self.journal.signal(sig, "rejected", detail=f"risk: {why}")
            self.signals_seen.append({**sig, "taken": False, "i": i})
            return
        stop_dist = self.risk.stop_distance(bar["close"], bar)
        qty, sizing_note = self.risk.position_size(bar["close"], stop_dist)
        if qty <= 0:
            self.journal.signal(sig, "rejected", detail=f"size 0: {sizing_note}")
            self.signals_seen.append({**sig, "taken": False, "i": i})
            return
        self.pending.append(PendingOrder("enter", side, qty, stop_dist=stop_dist, signal=sig))
        self.journal.signal(sig, "taken", detail=f"qty={qty} ({sizing_note}); fills next open",
                            qty=qty, stop_distance=stop_dist)
        self.signals_seen.append({**sig, "taken": True, "i": i})

    # ── helpers ──────────────────────────────────────────────────────────────
    def _mark(self, bar) -> None:
        open_value = sum(p.sign * p.qty * bar["close"] for p in self.positions)
        self._short_value = sum(p.qty * bar["close"] for p in self.positions if p.side == "short")
        self.risk.mark(open_value)

    def _close(self, p: Position, fill: Fill, ts, reason: str) -> None:
        self.positions.remove(p)
        self.risk.on_cash_flow(p.sign * fill.price * fill.qty - fill.fee)
        gross = p.sign * (fill.price - p.entry_price) * p.qty
        fees = p.entry_fee + fill.fee
        pnl = gross - fees
        self.risk.on_trade_closed(pnl)
        per_share_risk = (p.initial_risk_usd / p.qty) if p.initial_risk_usd else None
        row = {
            "trade_id": p.trade_id, "strategy": self.cfg["name"], "symbol": self.cfg["symbol"],
            "side": p.side, "qty": p.qty, "entry_time": p.entry_time, "entry_price": round(p.entry_price, 4),
            "exit_time": ts, "exit_price": round(fill.price, 4), "stop": _r(p.stop), "target": _r(p.target),
            "initial_risk_usd": _r(p.initial_risk_usd), "pnl": round(pnl, 2),
            "r_multiple": round(pnl / p.initial_risk_usd, 3) if p.initial_risk_usd else None,
            "fees": round(fees, 2), "bars_held": p.bars_held, "exit_reason": reason,
            "mae_r": round(p.mae / per_share_risk, 3) if per_share_risk else None,
            "mfe_r": round(p.mfe / per_share_risk, 3) if per_share_risk else None,
            "signal_confidence": p.confidence, "signal_reason": p.reason,
        }
        self.trades.append(row)
        self.journal.trade(row)


def _r(x):
    return None if x is None else round(float(x), 4)


def _fmt(x):
    return "-" if x is None else f"{x:.2f}"
