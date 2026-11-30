"""Point-in-time (survivorship-reduced) 12-1 momentum test on the S&P 500.

At each month, rank ONLY stocks that were index members on that date (via
universe.members_asof) and had price data, then hold the top quintile next month.
Prices cached to ~/.tradebot/sp500_monthly.parquet so re-runs are instant.
"""
import math
import os
import statistics
import sys

import pandas as pd
import yfinance as yf

import universe as U

CACHE = os.path.expanduser("~/.tradebot/sp500_monthly.csv")
d = U.fetch_history()
ev = U.ever_members(d)


def load_prices():
    if os.path.exists(CACHE):
        return pd.read_csv(CACHE, index_col=0, parse_dates=True)
    frames = {}
    CH = 120
    for i in range(0, len(ev), CH):
        chunk = ev[i:i + CH]
        try:
            data = yf.download(chunk, period="max", interval="1mo",
                               auto_adjust=True, progress=False, group_by="ticker")
        except Exception:
            continue
        for t in chunk:
            try:
                s = data[t]["Close"].dropna()
                if len(s) > 24:
                    frames[t] = s
            except Exception:
                pass
        print(f"  downloaded {min(i + CH, len(ev))}/{len(ev)}", flush=True)
    px = pd.DataFrame(frames)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    px.to_csv(CACHE)
    return px


def rep(s, n):
    mu, sd = statistics.mean(s), statistics.pstdev(s)
    sh = mu / sd * math.sqrt(12) if sd else 0
    eq = peak = 1.0
    mdd = 0.0
    for x in s:
        eq *= (1 + x)
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    print(f"  {n:14} ret/yr {mu*12*100:6.1f}%  Sharpe {sh:.2f}  maxDD {mdd*100:6.1f}%", flush=True)


def main():
    px = load_prices()
    print(f"price panel: {px.shape[0]} months x {px.shape[1]} tickers "
          f"(of {len(ev)} ever-members)", flush=True)
    mom = px.shift(1) / px.shift(13) - 1
    # hygiene: a >75% one-month move on an S&P name is almost always a data error
    # (ticker reuse, split glitch, gap after a listing hole) — exclude it.
    ret = px.pct_change().where(lambda x: x.abs() < 0.75)
    mom = mom.where(mom.abs() < 5.0)
    idx = px.index
    minpx = 2.0
    top, bot, ew = [], [], []
    for j in range(13, len(idx) - 1):
        date = pd.Timestamp(idx[j]).date().isoformat()
        mem = U.members_asof(date, d)
        row = mom.iloc[j].dropna()
        pxrow = px.iloc[j]
        row = row[[t for t in row.index if t in mem and pxrow.get(t, 0) > minpx]]
        if len(row) < 20:
            continue
        q = max(1, len(row) // 5)
        r = row.sort_values()
        win, los = r.index[-q:], r.index[:q]
        nxt = ret.iloc[j + 1]
        tw, tl = nxt[win].dropna(), nxt[los].dropna()
        al = nxt[list(row.index)].dropna()
        if len(tw) and len(tl):
            top.append(tw.mean()); bot.append(tl.mean()); ew.append(al.mean())
    print(f"POINT-IN-TIME momentum — months tested {len(top)}", flush=True)
    rep(top, "WINNERS"); rep(bot, "LOSERS"); rep(ew, "universe EW")
    ls = [top[i] - bot[i] for i in range(len(top))]
    mu, sd = statistics.mean(ls), statistics.pstdev(ls)
    t = mu / (sd / math.sqrt(len(ls)))
    lo = [top[i] - ew[i] for i in range(len(top))]
    muo = statistics.mean(lo)
    to = muo / (statistics.pstdev(lo) / math.sqrt(len(lo)))
    print(f"  LONG-SHORT (win-los): {mu*12*100:.1f}%/yr  t={t:.2f}  "
          f"{'SIGNIFICANT' if abs(t) > 2 else 'not sig'}", flush=True)
    print(f"  WINNERS-minus-EW (long-only): {muo*12*100:.1f}%/yr  t={to:.2f}  "
          f"{'SIGNIFICANT' if abs(to) > 2 else 'not sig'}", flush=True)


if __name__ == "__main__":
    main()
