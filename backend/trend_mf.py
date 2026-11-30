"""Diversified trend-following + inverse-vol risk weighting (managed-futures lite).

Survivorship-free: trades liquid cross-asset ETFs (they don't get delisted).
Each month, hold assets in a 12-month uptrend, weighted by 1/volatility (risk
parity), fully in cash when nothing trends up. Long/flat, no leverage. Compares
to SPY, 60/40, and equal-weight buy-&-hold.
"""
import math
import statistics

import numpy as np
import pandas as pd
import yfinance as yf

TKS = ["SPY", "EFA", "EEM", "TLT", "GLD", "DBC", "VNQ"]
FEE = 0.0005


def metrics(rets, name):
    mu, sd = statistics.mean(rets), statistics.pstdev(rets)
    sh = mu / sd * math.sqrt(12) if sd else 0
    eq = peak = 1.0
    mdd = 0.0
    for x in rets:
        eq *= (1 + x)
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    cagr = (eq ** (12 / len(rets)) - 1) * 100 if rets else 0
    print(f"  {name:16} CAGR {cagr:5.1f}%  vol {sd*math.sqrt(12)*100:4.1f}%  "
          f"Sharpe {sh:.2f}  maxDD {mdd*100:6.1f}%", flush=True)
    return mu, sd


def main():
    data = yf.download(TKS, period="max", interval="1d", auto_adjust=True,
                       progress=False, group_by="ticker")
    px = pd.DataFrame({t: data[t]["Close"] for t in TKS if t in data}).dropna()
    rets = px.pct_change().fillna(0)
    vold = rets.rolling(63).std() * math.sqrt(252)      # daily-based realized vol
    mpx = px.resample("ME").last()
    mret = mpx.pct_change()
    volm = vold.resample("ME").last()
    trendm = mpx / mpx.shift(12) - 1                     # 12-month trend
    idx = mpx.index

    port, wprev = [], pd.Series(0.0, index=TKS)
    for j in range(12, len(idx) - 1):
        sig = (trendm.iloc[j] > 0).astype(float)
        iv = 1.0 / volm.iloc[j].replace(0, np.nan)
        raw = (sig * iv).fillna(0.0)
        s = raw.sum()
        w = raw / s if s > 0 else raw * 0.0             # all cash if nothing trends up
        turn = float((w - wprev).abs().sum())
        pr = float((w * mret.iloc[j + 1]).sum()) - FEE * turn
        port.append(pr)
        wprev = w

    n = len(port)
    spy = mret["SPY"].iloc[13:13 + n].tolist()
    sixty = (0.6 * mret["SPY"] + 0.4 * mret["TLT"]).iloc[13:13 + n].tolist()
    ew = mret[TKS].mean(axis=1).iloc[13:13 + n].tolist()
    print(f"Diversified trend-following — {n} months ({idx[13].date()} to {idx[13+n-1].date()})", flush=True)
    tm, _ = metrics(port, "TREND+riskwt")
    metrics(spy, "SPY (buy&hold)")
    metrics(sixty, "60/40")
    metrics(ew, "equal-weight 7")
    diff = [port[i] - spy[i] for i in range(n)]
    t = statistics.mean(diff) / (statistics.pstdev(diff) / math.sqrt(n))
    print(f"  TREND minus SPY: {statistics.mean(diff)*12*100:+.1f}%/yr  t={t:.2f}  "
          f"{'SIGNIFICANT' if abs(t) > 2 else 'not sig'}", flush=True)


if __name__ == "__main__":
    main()
