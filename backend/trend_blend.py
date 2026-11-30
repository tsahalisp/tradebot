"""Evaluate diversified trend-following the RIGHT way: as a diversifier.

Standalone it lags SPY in a bull market. The real question: does a SPY + trend
blend beat SPY (and 60/40) on Sharpe/drawdown, and does trend add crisis alpha?
"""
import math
import statistics

import numpy as np
import pandas as pd
import yfinance as yf

TKS = ["SPY", "EFA", "EEM", "TLT", "GLD", "DBC", "VNQ"]
FEE = 0.0005


def stats(rets):
    mu, sd = statistics.mean(rets), statistics.pstdev(rets)
    sh = mu / sd * math.sqrt(12) if sd else 0
    eq = peak = 1.0
    mdd = 0.0
    for x in rets:
        eq *= (1 + x)
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    cagr = (eq ** (12 / len(rets)) - 1) * 100
    return cagr, sd * math.sqrt(12) * 100, sh, mdd * 100


def line(name, rets):
    c, v, s, d = stats(rets)
    print(f"  {name:20} CAGR {c:5.1f}%  vol {v:4.1f}%  Sharpe {s:.2f}  maxDD {d:6.1f}%", flush=True)


def main():
    data = yf.download(TKS, period="max", interval="1d", auto_adjust=True,
                       progress=False, group_by="ticker")
    px = pd.DataFrame({t: data[t]["Close"] for t in TKS if t in data}).dropna()
    rets = px.pct_change().fillna(0)
    vold = rets.rolling(63).std() * math.sqrt(252)
    mpx = px.resample("ME").last()
    mret = mpx.pct_change()
    volm = vold.resample("ME").last()
    trendm = mpx / mpx.shift(12) - 1
    idx = mpx.index

    port, wprev = [], pd.Series(0.0, index=TKS)
    for j in range(12, len(idx) - 1):
        sig = (trendm.iloc[j] > 0).astype(float)
        iv = 1.0 / volm.iloc[j].replace(0, np.nan)
        raw = (sig * iv).fillna(0.0)
        s = raw.sum()
        w = raw / s if s > 0 else raw * 0.0
        turn = float((w - wprev).abs().sum())
        port.append(float((w * mret.iloc[j + 1]).sum()) - FEE * turn)
        wprev = w

    n = len(port)
    spy = mret["SPY"].iloc[13:13 + n].tolist()
    sixty = (0.6 * mret["SPY"] + 0.4 * mret["TLT"]).iloc[13:13 + n].tolist()
    corr = np.corrcoef(port, spy)[0, 1]
    print(f"Trend vs SPY: {n} months | correlation {corr:+.2f}", flush=True)
    line("SPY", spy)
    line("60/40", sixty)
    line("Trend (standalone)", port)
    print("  --- SPY + Trend blends ---", flush=True)
    for b in (0.9, 0.8, 0.7, 0.6, 0.5):
        combo = [b * spy[i] + (1 - b) * port[i] for i in range(n)]
        line(f"{int(b*100)}% SPY/{int((1-b)*100)}% Trend", combo)
    order = sorted(range(n), key=lambda i: spy[i])
    w10 = order[:max(1, n // 10)]
    print(f"  In SPY worst decile ({len(w10)} mo): SPY avg "
          f"{statistics.mean([spy[i] for i in w10])*100:+.1f}%  Trend avg "
          f"{statistics.mean([port[i] for i in w10])*100:+.1f}%", flush=True)


if __name__ == "__main__":
    main()
