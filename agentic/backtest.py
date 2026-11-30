#!/usr/bin/env python
"""Backtest runner. Drives the same Engine the live bot uses over historical bars.

    python backtest.py                                   # IBS example on the synthetic sample
    python backtest.py --data path/to/SPY_daily.csv      # your own CSV
    python backtest.py --synthetic --seed 3              # fresh random walk (should NOT make money)
    python backtest.py --start 2018-01-01 --end 2022-12-31

Writes backtests/<strategy>_<timestamp>/ containing:
  summary.json   headline stats, signal quality, cost sensitivity
  trades.csv     every trade (entry, exit, P&L, R, MAE/MFE, reasons)
  equity.csv     per-bar equity
  events.jsonl   every signal incl. rejected ones, with the reason
  report.png     equity vs buy & hold, drawdown, R distribution, by-year,
                 signal follow-through vs baseline, slippage sensitivity

Three reality checks are built in:
  * Signal follow-through: forward return after each signal vs. the average
    forward return on ALL bars. A signal is only useful if it beats the baseline.
    "False signals" = signals whose forward move went the wrong way.
  * Slippage sensitivity: the same run at 0x, 1x, 2x, 4x your slippage setting.
    An edge that disappears at 2x slippage is not an edge you can trade.
  * Random-walk dry run (--synthetic): on driftless noise the expected result
    after costs is a small loss. A clear profit there means the engine is lying.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core.config import load_strategy  # noqa: E402
from core.data import load_csv, synthetic_random_walk, write_sample_csv  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.execution import PaperBroker  # noqa: E402
from core.indicators import add_indicators  # noqa: E402
from core.journal import Journal, performance_stats, period_totals  # noqa: E402
from core.validation import split_holdout  # noqa: E402

SAMPLE_CSV = ROOT / "data" / "sample_daily.csv"


def run_backtest(cfg: dict, df: pd.DataFrame, run_dir: Path, quiet: bool = True):
    """One full pass. Returns (trades, equity, signals, engine)."""
    bars = add_indicators(df, cfg["indicators"])   # indicators are causal, so precomputing is safe
    journal = Journal(run_dir, quiet=quiet)
    engine = Engine(cfg, bars, PaperBroker(cfg["costs"]), journal)
    for i in range(len(bars)):
        engine.on_bar(i)
    engine.close_all(len(bars) - 1)
    journal.close()
    trades = pd.DataFrame(engine.trades, columns=pd.read_csv(run_dir / "trades.csv", nrows=0).columns)
    equity = pd.Series({t: v for t, v, *_ in engine.equity_curve}, name="equity")
    return trades, equity, pd.DataFrame(engine.signals_seen), engine


def signal_follow_through(bars: pd.DataFrame, signals: pd.DataFrame, horizon: int) -> dict:
    """Forward return from the next open to the close `horizon` bars later, signal bars vs all bars."""
    entry = bars["open"].shift(-1)
    exit_ = bars["close"].shift(-horizon)
    fwd = (exit_ / entry - 1).to_numpy()
    base = fwd[~np.isnan(fwd)]
    out = {"horizon_bars": horizon, "baseline_mean_pct": round(base.mean() * 100, 3),
           "baseline_up_pct": round((base > 0).mean() * 100, 1), "n_baseline": int(len(base))}
    if signals.empty:
        return {**out, "n_signals": 0}
    sign = np.where(signals["signal"] == "BUY", 1, -1)
    s_fwd = fwd[signals["i"].to_numpy()] * sign
    ok = ~np.isnan(s_fwd)
    s_fwd, sign = s_fwd[ok], sign[ok]
    out.update({
        "n_signals": int(ok.sum()),
        "n_taken": int(signals["taken"][ok].sum()),
        "signal_mean_pct": round(s_fwd.mean() * 100, 3),
        "signal_right_way_pct": round((s_fwd > 0).mean() * 100, 1),
        "false_signals": int((s_fwd <= 0).sum()),
        "edge_vs_baseline_pct": round((s_fwd.mean() - (base.mean() * sign.mean())) * 100, 3),
    })
    if len(s_fwd) > 1 and s_fwd.std() > 0:
        out["t_stat_vs_baseline"] = round(float((s_fwd.mean() - base.mean() * sign.mean())
                                                / (s_fwd.std() / np.sqrt(len(s_fwd)))), 2)
    out["_signal_fwd"] = s_fwd           # kept for the chart, dropped from summary.json
    out["_baseline_fwd"] = base
    return out


def slippage_sensitivity(cfg: dict, df: pd.DataFrame, run_dir: Path) -> list[dict]:
    base_bps = cfg["costs"]["slippage_bps"] or 2.0
    rows = []
    for mult in (0, 1, 2, 4):
        c = copy.deepcopy(cfg)
        c["costs"]["slippage_bps"] = base_bps * mult
        t, eq, _, e = run_backtest(c, df, run_dir / "sensitivity" / f"slip_{mult}x")
        st = performance_stats(t, eq, c["account"]["starting_equity"], e.rates, e.financing_total)
        rows.append({"multiplier": mult, "slippage_bps": c["costs"]["slippage_bps"],
                     "net_pnl": st["net_pnl"], "expectancy_r": st.get("expectancy_r")})
    return rows


# ── charts ───────────────────────────────────────────────────────────────────
BLUE, ORANGE, GRAY, INK, MUTED, SURFACE = "#2a78d6", "#eb6834", "#8a8984", "#0b0b0b", "#52514e", "#fcfcfb"


def make_report(path: Path, cfg, bars, trades, equity, follow, sens, stats, source: str = "") -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#d8d7d2", "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.titlecolor": INK,
                         "axes.titleweight": "bold", "axes.titlesize": 10, "axes.titlelocation": "left",
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": "#ecebe7", "grid.linewidth": 0.6,
                         "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "axes.axisbelow": True})
    fig, ax = plt.subplots(3, 2, figsize=(13, 11))
    start = cfg["account"]["starting_equity"]

    # 1. Equity vs buy & hold (same $ units, one axis)
    a = ax[0, 0]
    bh = bars["close"] / bars["close"].iloc[0] * start
    a.plot(equity.index, equity.values, color=BLUE, lw=1.6, label="Strategy")
    a.plot(bh.index, bh.values, color=ORANGE, lw=1.2, label="Buy & hold")
    from core.financing import RateSource
    idx = equity.index
    days = np.r_[0.0, np.diff(idx.as_unit("ns").asi8) / 86_400e9]
    rate = RateSource(cfg["financing"]).annual_array(idx[np.r_[0, np.arange(len(idx) - 1)]])
    cash = start * np.cumprod(1 + rate * days / 365.0)
    a.plot(idx, cash, color=GRAY, lw=1.2, ls="--", label="Cash only")
    a.set_title(f"Equity: strategy {stats['return_pct']:+.1f}% | cash {(cash[-1]/start-1)*100:+.1f}% | "
                f"buy & hold {(bh.iloc[-1]/start-1)*100:+.1f}%")
    a.set_ylabel("Account value ($)")
    a.legend(frameon=False, loc="upper left")

    # 2. Drawdown
    a = ax[0, 1]
    dd = (equity / equity.cummax() - 1) * 100
    a.fill_between(dd.index, dd.values, 0, color=BLUE, alpha=0.25, lw=0)
    a.plot(dd.index, dd.values, color=BLUE, lw=1)
    a.set_title(f"Drawdown (max {stats['max_drawdown_pct']:.1f}%)")
    a.set_ylabel("% below peak")

    # 3. Distribution of trade outcomes in R
    a = ax[1, 0]
    if len(trades) and trades["r_multiple"].notna().any():
        r = trades["r_multiple"].dropna()
        a.hist(r, bins=min(40, max(10, len(r) // 4)), color=BLUE, edgecolor=SURFACE, linewidth=1)
        a.axvline(0, color=INK, lw=0.8)
        a.axvline(r.mean(), color=ORANGE, lw=1.5, ls="--", label=f"mean {r.mean():+.3f}R")
        a.legend(frameon=False)
    a.set_title(f"Trade outcomes ({len(trades)} trades, win rate {stats.get('win_rate_pct', 0):.0f}%)")
    a.set_xlabel("R multiple (P&L / initial risk)")
    a.set_ylabel("Trades")

    # 4. P&L by year
    a = ax[1, 1]
    yearly = period_totals(trades, "YE")
    if len(yearly):
        labels = [str(d.year) for d in yearly.index]
        a.bar(labels, yearly.values, color=BLUE, width=0.6)
        a.axhline(0, color=INK, lw=0.8)
        for x, v in zip(labels, yearly.values):
            a.annotate(f"{v:+,.0f}", (x, v), ha="center", va="bottom" if v >= 0 else "top",
                       fontsize=8, color=MUTED, xytext=(0, 2 if v >= 0 else -2), textcoords="offset points")
    a.set_title("Realized P&L by year")
    a.set_ylabel("$")

    # 5. Signal follow-through vs baseline
    a = ax[2, 0]
    if follow.get("n_signals"):
        h = follow["horizon_bars"]
        a.hist(follow["_baseline_fwd"] * 100, bins=60, density=True, color=GRAY, alpha=0.45,
               label=f"All bars (mean {follow['baseline_mean_pct']:+.2f}%)")
        a.hist(follow["_signal_fwd"] * 100, bins=30, density=True, color=BLUE, alpha=0.75,
               label=f"After signal (mean {follow['signal_mean_pct']:+.2f}%)")
        a.axvline(0, color=INK, lw=0.8)
        a.legend(frameon=False, fontsize=8)
        a.set_title(f"{h}-bar move after signal vs. all bars "
                    f"({follow['signal_right_way_pct']:.0f}% right way, {follow['false_signals']} false)")
    else:
        a.set_title("No signals generated")
    a.set_xlabel("Forward return, signal direction (%)")
    a.set_ylabel("Density")

    # 6. Slippage sensitivity
    a = ax[2, 1]
    xs = [f"{r['multiplier']}x\n{r['slippage_bps']:.0f} bps" for r in sens]
    vals = [r["net_pnl"] for r in sens]
    a.bar(xs, vals, color=[BLUE if r["multiplier"] == 1 else "#86b6ef" for r in sens], width=0.55)
    a.axhline(0, color=INK, lw=0.8)
    for x, v in zip(xs, vals):
        a.annotate(f"{v:+,.0f}", (x, v), ha="center", va="bottom" if v >= 0 else "top", fontsize=8,
                   color=MUTED, xytext=(0, 2 if v >= 0 else -2), textcoords="offset points")
    a.set_title("Net P&L vs. slippage (dark bar = your setting)")
    a.set_ylabel("$")

    data_label = "SYNTHETIC random walk" if "synthetic" in source or "sample_daily" in source else cfg["symbol"]
    fig.suptitle(f"{cfg['name']} on {data_label} {cfg['timeframe']}  |  "
                 f"{bars.index[0]:%Y-%m-%d} to {bars.index[-1]:%Y-%m-%d}", x=0.01, ha="left",
                 fontsize=12, fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategy", default=str(ROOT / "strategies" / "ibs_meanrev.yaml"))
    ap.add_argument("--data", default=None, help="OHLCV CSV (default: data/sample_daily.csv)")
    ap.add_argument("--synthetic", action="store_true", help="use a fresh driftless random walk")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--horizon", type=int, default=None, help="bars for signal follow-through (default: max_bars_held or 5)")
    ap.add_argument("--verbose", action="store_true", help="print every signal and trade")
    ap.add_argument("--include-holdout", action="store_true",
                    help="also run over the locked holdout years (spends them: don't, until the end)")
    args = ap.parse_args(argv)

    cfg = load_strategy(args.strategy)
    if args.synthetic:
        df, source = synthetic_random_walk(seed=args.seed), f"synthetic random walk (seed {args.seed})"
    else:
        path = Path(args.data) if args.data else SAMPLE_CSV
        if not path.exists() and path == SAMPLE_CSV:
            write_sample_csv(SAMPLE_CSV)
        df, source = load_csv(path), str(path)
    # The most recent validation.holdout_years are locked for validate.py --holdout.
    # Looking at them here, even once, would spend them.
    hold_note = None
    if not args.include_holdout:
        df, hold = split_holdout(df, cfg["validation"]["holdout_years"])
        if len(hold):
            hold_note = f"{hold.index[0].date()} to {hold.index[-1].date()} (locked)"
            print(f"Skipping holdout {hold_note}. --include-holdout to override.")
    if args.start:
        df = df[df.index >= args.start]
    if args.end:
        df = df[df.index <= args.end]

    run_dir = ROOT / "backtests" / f"{cfg['name']}_{datetime.now():%Y%m%d_%H%M%S}"
    trades, equity, signals, engine = run_backtest(cfg, df, run_dir, quiet=not args.verbose)
    stats = performance_stats(trades, equity, cfg["account"]["starting_equity"], engine.rates,
                              engine.financing_total)

    horizon = args.horizon or cfg["exit"]["max_bars_held"] or 5
    follow = signal_follow_through(engine.bars, signals, horizon)
    sens = slippage_sensitivity(cfg, df, run_dir)
    bh_ret = (df["close"].iloc[-1] / df["close"].iloc[0] - 1) * 100

    summary = {
        "strategy": cfg["name"], "data": source, "bars": len(df),
        "period": [str(df.index[0].date()), str(df.index[-1].date())],
        "holdout_skipped": hold_note,
        "stats": stats, "buy_and_hold_return_pct": round(bh_ret, 2),
        "signal_follow_through": {k: v for k, v in follow.items() if not k.startswith("_")},
        "slippage_sensitivity": sens,
        "weekly_pnl_last_8": {str(k.date()): round(v, 2) for k, v in period_totals(trades, "W").tail(8).items()},
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    equity.to_csv(run_dir / "equity.csv", header=True)
    make_report(run_dir / "report.png", cfg, engine.bars, trades, equity, follow, sens, stats, source)

    print(json.dumps(summary, indent=2, default=str))
    print(f"\nReport: {run_dir / 'report.png'}")


if __name__ == "__main__":
    main()
