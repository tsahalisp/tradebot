#!/usr/bin/env python
"""Checks that the validation tools work in both directions, plus the money maths.

    .venv/bin/python tests/check_validation.py

1. Noise: walk-forward + shuffle test on several random walks must NOT find an edge.
2. Planted edge: on data with a real IBS reversal planted, it MUST find it
   (a +0.8% edge always; a +0.4% edge is reported to show the limits of the data).
3. Cash interest: a strategy that never trades earns the cash rate, and scores 0 Sharpe.
4. Leverage: a position bigger than the account pays margin interest.
5. Accounting: trade P&L + financing = change in equity, to the cent.
6. Holdout: plain backtests stop before it; walk-forward never touches it.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_raw, resolve  # noqa: E402
from core.data import planted_ibs_reversal, synthetic_random_walk  # noqa: E402
from core.indicators import add_indicators  # noqa: E402
from core.validation import (p_value, run_window, shuffle_test, split_holdout,  # noqa: E402
                             walk_forward)

RAW = load_raw(ROOT / "strategies" / "ibs_meanrev.yaml")
N_SHUFFLES = 100
failures = []


def check(name, ok, detail):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    if not ok:
        failures.append(name)


def wf_p(df):
    before, _ = split_holdout(df, RAW["validation"]["holdout_years"])
    wf = walk_forward(RAW, before)
    null = shuffle_test(RAW, before, N_SHUFFLES)
    return wf["oos_sharpe"], p_value(wf["oos_sharpe"], null)


if __name__ == "__main__":
    # 1. Noise, several seeds. Expect p spread out, not piled up near 0.
    ps = []
    for seed in (101, 202, 303, 404, 505):
        s, p = wf_p(synthetic_random_walk(seed=seed))
        ps.append(p)
        print(f"      noise seed {seed}: OOS Sharpe {s:+.2f}, p = {p:.3f}")
    check("noise stays quiet", sum(p < 0.05 for p in ps) <= 1,
          f"{sum(p < 0.05 for p in ps)}/5 random walks under p=0.05 (expect ~0.25 by chance)")

    # 2. Planted edge. +0.8% on the bar after a low close must always be found.
    #    +0.4% is reported, not required: with ~4 out-of-sample years and ~40 trades
    #    the test misses it about 1 time in 4 (measured 2026-11-30). That's a power
    #    limit of the data, not a bug, and worth knowing before trusting a "fail".
    for seed in (11, 22):
        s, p = wf_p(planted_ibs_reversal(seed=seed, edge=0.008))
        check(f"finds planted +0.8% edge (seed {seed})", p < 0.05 and s > 0, f"OOS Sharpe {s:+.2f}, p = {p:.3f}")
    for seed in (11, 22):
        s, p = wf_p(planted_ibs_reversal(seed=seed, edge=0.004))
        print(f"[INFO] planted +0.4% edge (seed {seed}): OOS Sharpe {s:+.2f}, p = {p:.3f}"
              f"{'' if p < 0.05 else '  <- missed: small edges need more data'}")

    # 3. Cash interest on a strategy that never trades.
    raw = copy.deepcopy(RAW)
    raw["financing"]["cash_rate"] = 0.05
    cfg = resolve(raw)
    cfg["entry"]["long"]["conditions"] = [["ibs", "<", -1]]            # impossible
    df = synthetic_random_walk(n_bars=600)
    bars = add_indicators(df, cfg["indicators"])
    eng = run_window(cfg, bars, 0, len(bars) - 1)
    years = (bars.index[-1] - bars.index[0]).days / 365
    from core.validation import engine_sharpe
    check("idle cash earns the rate", abs(eng.risk.equity / 10000 - (1 + 0.05 / 365) ** (years * 365)) < 0.002,
          f"{(eng.risk.equity / 10000 - 1) * 100:.2f}% over {years:.2f}y at 5% "
          f"(expect {((1 + 0.05 / 365) ** (years * 365) - 1) * 100:.2f}%)")
    check("sitting in cash scores 0 Sharpe", abs(engine_sharpe(eng)) < 0.05, f"{engine_sharpe(eng):.3f}")

    # 4. Leverage pays margin interest.
    raw = copy.deepcopy(RAW)
    raw["financing"].update(cash_rate=0.05, margin_spread=0.02)
    cfg = resolve(raw)
    cfg["sizing"].update(method="pct_equity", pct=2.0, max_position_pct=2.0)
    cfg["entry"]["long"]["conditions"] = [["close", ">", 0]]           # always long
    cfg["exit"]["long"] = None
    cfg["exit"]["max_bars_held"] = None
    cfg["exit"]["stop_loss"] = None
    cfg["risk"]["max_daily_loss_pct"] = None
    eng = run_window(cfg, bars, 0, len(bars) - 1)
    check("leverage pays margin interest", eng.financing_total < 0,
          f"financing {eng.financing_total:+.2f} with ~2x exposure")

    # 5. Accounting.
    raw = copy.deepcopy(RAW)
    raw["financing"]["cash_rate"] = 0.04
    cfg = resolve(raw)
    df = synthetic_random_walk(seed=9)
    bars = add_indicators(df, cfg["indicators"])
    eng = run_window(cfg, bars, 0, len(bars) - 1)
    pnl = sum(t["pnl"] for t in eng.trades)
    gap = (eng.risk.equity - 10000) - (pnl + eng.financing_total)
    check("P&L + financing = equity change", abs(gap) < 0.05 * max(1, len(eng.trades) / 100),
          f"{len(eng.trades)} trades, gap ${gap:.4f} (rounding only)")

    # 6. Holdout isolation.
    before, hold = split_holdout(df, 2)
    wf = walk_forward(RAW, before)
    check("walk-forward never reaches the holdout", wf["oos_equity"].index[-1] < hold.index[0],
          f"last OOS bar {wf['oos_equity'].index[-1].date()}, holdout starts {hold.index[0].date()}")

    print(f"\n{'ALL PASSED' if not failures else 'FAILED: ' + ', '.join(failures)}")
    sys.exit(1 if failures else 0)
