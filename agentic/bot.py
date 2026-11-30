#!/usr/bin/env python
"""Main orchestration script: the bot's decision loop.

    python bot.py --strategy strategies/ibs_meanrev.yaml --data data/sample_daily.csv
    python bot.py ... --mode alert          # print an alert per order (default: paper)
    python bot.py ... --once                # evaluate only the latest bar, print the signal, exit
    python bot.py ... --speed 0.05          # seconds between replayed bars (watch it run)

How the loop works
------------------
A *feed* hands the bot one finished bar at a time. For each bar the bot:
  1. appends it to history and recomputes indicators (causal, so this matches live)
  2. calls engine.on_bar(), which fills queued orders, manages stops, enforces
     risk limits, and evaluates the next signal (see core/engine.py)
  3. writes a state snapshot (positions, equity) so you can see what it thinks

Swap ReplayFeed for a live feed (see docs/INTEGRATIONS.md) and the rest of the
loop is unchanged. There is no live broker here on purpose: modes are paper
(simulated fills) and alert (simulated fills + an alert you act on by hand).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Iterator

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core.config import load_strategy  # noqa: E402
from core.data import load_csv, write_sample_csv  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.execution import make_broker  # noqa: E402
from core.indicators import add_indicators  # noqa: E402
from core.journal import Journal, performance_stats  # noqa: E402
from core.signals import evaluate_entry  # noqa: E402

SAMPLE_CSV = ROOT / "data" / "sample_daily.csv"


# ── Feeds ────────────────────────────────────────────────────────────────────
class ReplayFeed:
    """Replays a CSV bar by bar, as if each bar had just closed."""

    def __init__(self, df: pd.DataFrame, speed: float = 0.0):
        self.df, self.speed = df, speed

    def bars(self) -> Iterator[tuple[pd.Timestamp, pd.Series]]:
        for ts, row in self.df.iterrows():
            yield ts, row
            if self.speed:
                time.sleep(self.speed)


class LiveFeed:
    """Placeholder. Implement bars() to yield (timestamp, OHLCV row) as each bar closes.

    Options: poll a broker/data API every N seconds and emit when a new bar
    completes, or receive TradingView webhooks (docs/INTEGRATIONS.md).
    """

    def bars(self):
        raise NotImplementedError("Wire a live data source here; see docs/INTEGRATIONS.md")


# ── Bot ──────────────────────────────────────────────────────────────────────
class Bot:
    def __init__(self, cfg: dict, mode: str, run_dir: Path, quiet: bool = False):
        self.cfg = cfg
        self.run_dir = run_dir
        self.journal = Journal(run_dir, quiet=quiet)
        self.broker = make_broker(mode, cfg["costs"])
        self.history = pd.DataFrame(columns=["open", "high", "low", "close", "volume"], dtype=float)
        self.engine: Engine | None = None

    def on_new_bar(self, ts, row) -> None:
        self.history.loc[ts] = row[["open", "high", "low", "close", "volume"]].astype(float).values
        bars = add_indicators(self.history, self.cfg["indicators"])
        if self.engine is None:
            self.engine = Engine(self.cfg, bars, self.broker, self.journal)
        else:
            self.engine.set_bars(bars)
        self.engine.on_bar(len(bars) - 1)
        self._snapshot(ts)

    def _snapshot(self, ts) -> None:
        e = self.engine
        state = {
            "as_of_bar": str(ts), "written_at": datetime.now().isoformat(timespec="seconds"),
            "equity": round(e.risk.equity, 2), "cash": round(e.risk.cash, 2),
            "halted_today": e.risk.today.halted, "halt_reason": e.risk.today.halt_reason,
            "open_positions": [{"id": p.trade_id, "side": p.side, "qty": p.qty, "entry": p.entry_price,
                                "stop": p.stop, "target": p.target, "bars_held": p.bars_held}
                               for p in e.positions],
            "queued_orders": [{"action": o.action, "side": o.side, "qty": o.qty, "reason": o.reason
                               or (o.signal or {}).get("reason")} for o in e.pending],
        }
        (self.run_dir / "state.json").write_text(json.dumps(state, indent=2, default=str))

    def run(self, feed) -> dict:
        for ts, row in feed.bars():
            self.on_new_bar(ts, row)
        trades = pd.read_csv(self.run_dir / "trades.csv")
        eq = pd.Series({t: v for t, v, *_ in self.engine.equity_curve})
        stats = performance_stats(trades, eq, self.cfg["account"]["starting_equity"],
                                  self.engine.rates, self.engine.financing_total)
        self.journal.log.info("DONE   %s", json.dumps(stats))
        self.journal.close()
        return stats


def run_once(cfg: dict, df: pd.DataFrame) -> dict:
    """Evaluate only the most recent bar. Good for cron jobs or an agent asking 'anything now?'."""
    bars = add_indicators(df, cfg["indicators"])
    sig = evaluate_entry(bars, len(bars) - 1, cfg)
    sig.pop("checks", None)
    return sig


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategy", default=str(ROOT / "strategies" / "ibs_meanrev.yaml"))
    ap.add_argument("--data", default=str(SAMPLE_CSV), help="OHLCV CSV (default: synthetic sample)")
    ap.add_argument("--mode", choices=["paper", "alert"], default="paper")
    ap.add_argument("--once", action="store_true", help="evaluate the last bar only and exit")
    ap.add_argument("--speed", type=float, default=0.0, help="seconds to sleep between replayed bars")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--include-holdout", action="store_true",
                    help="replay through the locked holdout years too (spends them)")
    args = ap.parse_args(argv)

    cfg = load_strategy(args.strategy)
    if args.data == str(SAMPLE_CSV) and not SAMPLE_CSV.exists():
        write_sample_csv(SAMPLE_CSV)
        print(f"Wrote synthetic sample data to {SAMPLE_CSV}")
    df = load_csv(args.data)

    if args.once:
        print(json.dumps(run_once(cfg, df), indent=2))
        return

    # Replaying history: stop before the locked holdout years, same as backtest.py.
    if not args.include_holdout:
        from core.validation import split_holdout
        df, hold = split_holdout(df, cfg["validation"]["holdout_years"])
        if len(hold):
            print(f"Replay stops before holdout {hold.index[0].date()} to {hold.index[-1].date()} "
                  f"(--include-holdout to override)")

    run_dir = ROOT / "logs" / f"{cfg['name']}_{args.mode}_{datetime.now():%Y%m%d_%H%M%S}"
    stats = Bot(cfg, args.mode, run_dir, quiet=args.quiet).run(ReplayFeed(df, args.speed))
    print(json.dumps(stats, indent=2))
    print(f"Logs: {run_dir}")


if __name__ == "__main__":
    main()
