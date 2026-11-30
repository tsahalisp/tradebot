"""Walk-forward / out-of-sample validation. Optimize a strategy's params on the
in-sample window, then measure how those SAME params do on data they never saw.
The gap between in-sample and out-of-sample alpha is the overfitting penalty —
the single most important quant lesson (Module 7)."""
from datasource import get_bars
from backtest import evaluate

GRIDS = {
    "buy_hold": [{}],
    "sma_cross": [{"fast": f, "slow": s} for f in (5, 10, 20, 50) for s in (30, 50, 100, 200) if f < s],
    "zscore_meanrev": [{"n": n, "entry": e} for n in (10, 20, 30) for e in (-1.0, -1.5, -2.0)],
    "ts_momentum": [{"lookback": lb} for lb in (63, 126, 189, 252)],
    "donchian": [{"n": n, "exit_n": x} for n in (20, 40, 55) for x in (10, 20)],
    "sma200_filter": [{"n": n} for n in (100, 150, 200)],
    "seasonal_lowvol": [{"vol_lookback": vl, "vol_mult": vm}
                        for vl in (15, 20, 30) for vm in (1.0, 1.1, 1.2)],
    "vol_target": [{"target": t, "cap": c}
                   for t in (0.10, 0.12, 0.15) for c in (1.0, 1.5)],
}


def validate(product="SPY", strategy="sma_cross", split=0.7, fee_bps=10.0):
    bars = get_bars(product, "1d", 8000)   # full history: validate across market cycles, not one lucky regime
    g = "1d_24x7" if product.upper().endswith("-USD") else "1d"   # crypto trades 365 days/yr (metrics D-1)
    closes = [b["c"] for b in bars]
    dates = [b.get("t") for b in bars]
    volume = [b.get("v", 0.0) for b in bars]
    if len(closes) < 120:
        return {"error": "not enough bars for a train/test split"}
    k = int(len(closes) * split)
    is_closes, oos_closes = closes[:k], closes[k:]
    is_dates, oos_dates = dates[:k], dates[k:]
    is_vol, oos_vol = volume[:k], volume[k:]
    grid = GRIDS.get(strategy, [{}])

    # Select params by SHARPE (risk-adjusted) — more robust than raw return, which
    # over-fits to a few lucky high-return param sets and unfairly damns overlays.
    best_params, best_m = None, None
    for params in grid:
        m, _ = evaluate(is_closes, strategy, fee_bps, dates=is_dates, volume=is_vol, **params, granularity=g)
        if m is None:
            continue
        if best_m is None or m["sharpe"] > best_m["sharpe"]:
            best_params, best_m = params, m
    if best_m is None:
        return {"error": "no valid params"}
    oos_m, _ = evaluate(oos_closes, strategy, fee_bps, dates=oos_dates, volume=oos_vol, **best_params, granularity=g)
    # Buy & hold on each window = the honest risk-adjusted benchmark.
    bh_is, _ = evaluate(is_closes, "buy_hold", fee_bps, granularity=g)
    bh_oos, _ = evaluate(oos_closes, "buy_hold", fee_bps, granularity=g)

    is_a, oos_a = best_m["alpha_vs_hold_pct"], oos_m["alpha_vs_hold_pct"]
    is_sa = round(best_m["sharpe"] - bh_is["sharpe"], 2)
    oos_sa = round(oos_m["sharpe"] - bh_oos["sharpe"], 2)
    dd, bh_dd = oos_m["max_drawdown_pct"], bh_oos["max_drawdown_pct"]
    gap = round(is_sa - oos_sa, 2)

    ctx = (f"OOS Sharpe {oos_m['sharpe']} vs buy&hold {bh_oos['sharpe']} (Δ{oos_sa:+.2f}); "
           f"OOS max drawdown {dd}% vs {bh_dd}%; raw-return alpha {oos_a:+.1f}%.")
    if oos_sa > 0.1:
        verdict = (f"Edge HELD out-of-sample on a RISK-ADJUSTED basis. {ctx} A better Sharpe with a "
                   f"smaller drawdown is a real edge even when raw return is given up.")
    elif oos_sa > -0.1:
        verdict = (f"Edge INCONCLUSIVE out-of-sample. {ctx} In-sample Sharpe edge was Δ{is_sa:+.2f}; it "
                   f"didn't clearly survive — likely curve-fit or too small to distinguish from noise.")
    else:
        verdict = (f"NEGATIVE out-of-sample. {ctx} The tuned params hurt risk-adjusted performance on "
                   f"unseen data — the in-sample Sharpe edge (Δ{is_sa:+.2f}) was a mirage.")
    return {
        "product": product, "strategy": strategy, "split": split,
        "best_params_in_sample": best_params, "selected_by": "sharpe",
        "in_sample": {"bars": len(is_closes), "alpha_vs_hold_pct": is_a,
                      "return_pct": best_m["total_return_pct"], "sharpe": best_m["sharpe"],
                      "sharpe_vs_hold": is_sa, "max_drawdown_pct": best_m["max_drawdown_pct"]},
        "out_of_sample": {"bars": len(oos_closes), "alpha_vs_hold_pct": oos_a,
                          "return_pct": oos_m["total_return_pct"], "sharpe": oos_m["sharpe"],
                          "sharpe_vs_hold": oos_sa, "max_drawdown_pct": dd,
                          "buy_hold_sharpe": bh_oos["sharpe"], "buy_hold_max_drawdown_pct": bh_dd},
        "overfit_gap_pct": gap, "overfit_gap_sharpe": gap,
        "verdict": verdict,
        "lesson": ("Judge a strategy on the right axis: raw return flatters return-seekers and damns risk "
                   "overlays. Out-of-sample Sharpe + drawdown vs buy & hold is the honest, general test."),
    }
