#!/usr/bin/env python
"""Walk-forward + shuffled-data test, and the one-time holdout.

    python validate.py                          # walk-forward + 200 shuffles on the sample data
    python validate.py --data data/SPY.csv      # your data
    python validate.py --shuffles 1000          # more shuffles = finer p-value (slower)
    python validate.py --holdout                # LAST STEP, ONCE: trade the locked holdout years

Before running, write down in the strategy file (validation block):
the grid of settings to try, how they are picked (objective), and the window
sizes. Changing them after seeing a result and rerunning turns the out-of-sample
years into training data, which is the problem this script exists to prevent.

Output (backtests/<strategy>_validate_<time>/):
  summary.json     folds, chosen params, stitched out-of-sample stats, p-value
  folds.csv        one row per walk-forward year
  oos_trades.csv   every out-of-sample trade
  oos_equity.csv   the stitched out-of-sample equity curve
  validate.png     stitched equity vs buy & hold, train vs test per fold,
                   real result vs the shuffled-data distribution, settings stability

Holdout: the result is appended to HOLDOUT_LOG.jsonl (tracked in git). A second
--holdout run for the same strategy name and data is refused unless you pass
--reopen-holdout, and the log records that you did.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core.config import load_raw, resolve  # noqa: E402
from core.data import load_csv, synthetic_random_walk, write_sample_csv  # noqa: E402
from core.journal import performance_stats  # noqa: E402
from core.validation import (holdout_test, p_value, shuffle_test, split_holdout,  # noqa: E402
                             walk_forward)

SAMPLE_CSV = ROOT / "data" / "sample_daily.csv"
HOLDOUT_LOG = ROOT / "HOLDOUT_LOG.jsonl"
BLUE, ORANGE, GRAY, INK, MUTED, SURFACE = "#2a78d6", "#eb6834", "#8a8984", "#0b0b0b", "#52514e", "#fcfcfb"


def _style(plt):
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#d8d7d2", "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.titlecolor": INK,
                         "axes.titleweight": "bold", "axes.titlesize": 10, "axes.titlelocation": "left",
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                         "grid.color": "#ecebe7", "grid.linewidth": 0.6, "axes.axisbelow": True,
                         "figure.facecolor": SURFACE, "axes.facecolor": SURFACE})


def _bh_curve(bars: pd.DataFrame, index: pd.DatetimeIndex, start: float) -> pd.Series:
    c = bars["close"].reindex(index)
    return c / c.iloc[0] * start


def _cash_curve(wf, start: float) -> pd.Series:
    """What the account would be worth sitting in cash over the same dates."""
    idx = wf["oos_equity"].index
    days = np.r_[0.0, np.diff(idx.as_unit("ns").asi8) / 86_400e9]
    prev = idx[np.r_[0, np.arange(len(idx) - 1)]]
    return pd.Series(start * np.cumprod(1 + wf["rates"].annual_array(prev) * days / 365.0), index=idx)


def make_chart(path: Path, raw, wf, null, p, label: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _style(plt)
    fig, ax = plt.subplots(2, 2, figsize=(13, 8.5))
    start = raw["account"]["starting_equity"]
    eq = wf["oos_equity"]
    obj = raw["validation"]["objective"]

    # 1. Stitched out-of-sample equity vs buy & hold over the same dates
    a = ax[0, 0]
    bh = _bh_curve(wf["bars"], eq.index, start)
    a.plot(eq.index, eq.values, color=BLUE, lw=1.6, label="Walk-forward (out-of-sample only)")
    a.plot(bh.index, bh.values, color=ORANGE, lw=1.2, label="Buy & hold")
    cash = _cash_curve(wf, start)
    a.plot(cash.index, cash.values, color=GRAY, lw=1.2, ls="--", label="Cash only (the bar to beat)")
    for f in wf["folds"][1:]:
        a.axvline(pd.Timestamp(f["test"].split(" to ")[0]), color=GRAY, lw=0.6, ls=":")
    a.set_title(f"Out-of-sample: {(eq.iloc[-1] / start - 1) * 100:+.1f}% | cash "
                f"{(cash.iloc[-1] / start - 1) * 100:+.1f}% | buy & hold {(bh.iloc[-1] / start - 1) * 100:+.1f}%")
    a.set_ylabel("Account value ($)")
    a.legend(frameon=False, loc="upper left", fontsize=8)

    # 2. Train score vs test score per fold: the overfitting gap
    a = ax[0, 1]
    folds = wf["folds"]
    x = np.arange(len(folds))
    tr = [f["train_score"] if f["train_score"] is not None else 0 for f in folds]
    te = [f["test_score"] for f in folds]
    a.bar(x - 0.18, tr, width=0.34, color="#86b6ef", label="Train (best of grid)")
    a.bar(x + 0.18, te, width=0.34, color=BLUE, label="Test (next year, untouched)")
    a.axhline(0, color=INK, lw=0.8)
    a.set_xticks(x, [f["test"][:4] for f in folds])
    a.set_xlabel("Test year starting")
    a.set_ylabel(obj)
    a.set_title("Picked on the past vs. how it did next")
    a.legend(frameon=False, fontsize=8)

    # 3. Real result vs shuffled data
    a = ax[1, 0]
    real = wf["oos_sharpe"]
    if null is not None and len(null):
        a.hist(null, bins=30, color=GRAY, alpha=0.6, edgecolor=SURFACE, label=f"{len(null)} shuffled copies")
        a.axvline(real, color=BLUE, lw=2, label=f"Real data: {real:.2f}")
        a.set_title(f"Shuffled-data test: p = {p:.3f} "
                    f"({'beats' if p < 0.05 else 'does not beat'} noise at 5%)")
        a.legend(frameon=False, fontsize=8)
    else:
        a.set_title("Shuffled-data test skipped (--shuffles 0)")
    a.set_xlabel("Out-of-sample Sharpe above cash (whole procedure rerun on each copy)")
    a.set_ylabel("Copies")

    # 4. Settings stability: train score of every combo in every fold
    a = ax[1, 1]
    ts = np.where(np.isfinite(wf["train_scores"]), wf["train_scores"], np.nan)
    im = a.imshow(ts.T, aspect="auto", cmap="Blues", interpolation="nearest")
    a.set_xticks(x, [f["test"][:4] for f in folds])
    keys = list(wf["combos"][0])
    a.set_yticks(range(len(wf["combos"])), [" / ".join(str(v) for v in c.values()) or "default"
                                             for c in wf["combos"]], fontsize=8)
    a.set_ylabel(" / ".join(keys) or "settings")
    for fi, f in enumerate(folds):
        if f["chosen_params"] is not None:
            k = wf["combos"].index(f["chosen_params"])
            a.add_patch(plt.Rectangle((fi - 0.5, k - 0.5), 1, 1, fill=False, ec=ORANGE, lw=2))
    a.grid(False)
    fig.colorbar(im, ax=a, fraction=0.04, label=f"train {obj}")
    a.set_title("Train score per setting (orange = chosen). Want: a broad dark band")

    fig.suptitle(f"{raw['name']} walk-forward on {label}  |  {raw['validation']['train_years']}y train, "
                 f"{raw['validation']['test_years']}y test", x=0.01, ha="left", fontsize=12,
                 fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def run_holdout(raw, df, before, hold, data_path, data_label, reopen: bool) -> None:
    if hold.empty:
        sys.exit("validation.holdout_years is 0, so there is no holdout to open.")
    data_id = _sha(data_path) if data_path else data_label
    prior = []
    if HOLDOUT_LOG.exists():
        prior = [json.loads(line) for line in HOLDOUT_LOG.read_text().splitlines() if line.strip()]
    same = [r for r in prior if r["strategy"] == raw["name"] and r["data_id"] == data_id]
    if same and not reopen:
        last = same[-1]
        sys.exit(f"Holdout for '{raw['name']}' on this data was already opened on {last['opened_at']} "
                 f"(result: {json.dumps(last['stats'])}).\nThat result is the verdict. Use --reopen-holdout "
                 f"only if you accept that the holdout is no longer unseen; it will be logged.")

    res = holdout_test(raw, before, hold)
    eng = res["engine"]
    eq = pd.Series({t: v for t, v, *_ in eng.equity_curve})
    stats = performance_stats(pd.DataFrame(eng.trades), eq, eng.start_equity, eng.rates, eng.financing_total)
    bh = (hold["close"].iloc[-1] / hold["close"].iloc[0] - 1) * 100
    rec = {
        "opened_at": datetime.now().isoformat(timespec="seconds"), "strategy": raw["name"],
        "strategy_file_sha": _sha(Path(raw["_source"])), "data": data_label, "data_id": data_id,
        "reopened": bool(same), "chosen_params": res["chosen_params"],
        "train_window": res["train_window"], "holdout_window": res["holdout_window"],
        "stats": {k: stats.get(k) for k in ("trades", "return_pct", "sharpe_excess", "max_drawdown_pct",
                                             "win_rate_pct", "expectancy_r", "t_stat_mean_r")},
        "buy_and_hold_return_pct": round(bh, 2),
    }
    with HOLDOUT_LOG.open("a") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")
    print(json.dumps(rec, indent=2, default=str))
    print(f"\nLogged to {HOLDOUT_LOG}. This is the verdict; don't re-tune and rerun.")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategy", default=str(ROOT / "strategies" / "ibs_meanrev.yaml"))
    ap.add_argument("--data", default=None, help="OHLCV CSV (default: data/sample_daily.csv)")
    ap.add_argument("--synthetic", action="store_true", help="use a fresh driftless random walk")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--shuffles", type=int, default=None, help="override validation.shuffles (0 = skip)")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--holdout", action="store_true", help="trade the locked holdout years (once)")
    ap.add_argument("--reopen-holdout", action="store_true")
    args = ap.parse_args(argv)

    raw = load_raw(args.strategy)
    resolve(raw)                                    # fail fast on config errors
    data_path = None
    if args.synthetic:
        df, label = synthetic_random_walk(seed=args.seed), f"SYNTHETIC random walk (seed {args.seed})"
    else:
        data_path = Path(args.data) if args.data else SAMPLE_CSV
        if not data_path.exists() and data_path == SAMPLE_CSV:
            write_sample_csv(SAMPLE_CSV)
        df = load_csv(data_path)
        label = "SYNTHETIC random walk (sample)" if data_path == SAMPLE_CSV else f"{raw['symbol']} ({data_path.name})"

    before, hold = split_holdout(df, raw["validation"]["holdout_years"])
    if args.holdout:
        run_holdout(raw, df, before, hold, data_path, label, args.reopen_holdout)
        return

    wf = walk_forward(raw, before)
    n = raw["validation"]["shuffles"] if args.shuffles is None else args.shuffles
    null, p = None, None
    if n > 0:
        print(f"Shuffled-data test: rerunning the whole walk-forward on {n} shuffled copies...")
        null = shuffle_test(raw, before, n, args.workers,
                            progress=lambda k, tot: print(f"  {k}/{tot}", flush=True))
        p = p_value(wf["oos_sharpe"], null)

    run_dir = ROOT / "backtests" / f"{raw['name']}_validate_{datetime.now():%Y%m%d_%H%M%S}"
    run_dir.mkdir(parents=True, exist_ok=True)
    trades, eq = wf["oos_trades"], wf["oos_equity"]
    stats = performance_stats(trades, eq, raw["account"]["starting_equity"], wf["rates"], wf["financing"])
    bh = _bh_curve(wf["bars"], eq.index, 1.0)
    summary = {
        "strategy": raw["name"], "data": label,
        "walk_forward_period": [str(eq.index[0].date()), str(eq.index[-1].date())],
        "holdout_locked": [str(hold.index[0].date()), str(hold.index[-1].date())] if len(hold) else None,
        "settings": {k: raw["validation"][k] for k in ("train_years", "test_years", "objective", "min_trades", "grid")},
        "folds": wf["folds"],
        "out_of_sample": stats,
        "buy_and_hold_same_period_pct": round((bh.iloc[-1] - 1) * 100, 2),
        "cash_only_same_period_pct": round((_cash_curve(wf, 1.0).iloc[-1] - 1) * 100, 2),
        "shuffle_test": None if null is None else {
            "copies": int(len(null)), "real_oos_sharpe": round(wf["oos_sharpe"], 3), "p_value": round(p, 4),
            "null_mean": round(float(null.mean()), 3), "null_95th": round(float(np.percentile(null, 95)), 3)},
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    pd.DataFrame(wf["folds"]).to_csv(run_dir / "folds.csv", index=False)
    trades.to_csv(run_dir / "oos_trades.csv", index=False)
    eq.to_csv(run_dir / "oos_equity.csv", header=True)
    make_chart(run_dir / "validate.png", raw, wf, null, p, label)

    print(json.dumps(summary, indent=2, default=str))
    print(f"\nChart: {run_dir / 'validate.png'}")
    if len(hold):
        print(f"Holdout {hold.index[0].date()} to {hold.index[-1].date()} is still locked. "
              f"Open it once, at the very end, with --holdout.")


if __name__ == "__main__":
    main()
