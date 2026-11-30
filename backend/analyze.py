"""Descriptive technical & fundamental scores (0-100) for a stock.

Folded in from the Stock Market Analyst project. NEUTRAL language only — these
are factual readouts, never buy/sell signals.
"""
from __future__ import annotations


def _clip(x):
    return max(0.0, min(100.0, x))


def _rsi(closes, period=14):
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0)); losses.append(max(-d, 0))
    ag = sum(gains[-period:]) / period
    al = sum(losses[-period:]) / period
    if al == 0:
        return 100.0
    rs = ag / al
    return 100 - 100 / (1 + rs)


def _rsi_bucket(r):
    if r is None:
        return "n/a"
    if r < 30: return "Oversold"
    if r < 45: return "Soft momentum"
    if r < 55: return "Neutral momentum"
    if r < 70: return "Firm momentum"
    return "Hot / stretched"


def technical(closes) -> dict:
    out = {"score": None, "buckets": {}, "drivers": []}
    if not closes or len(closes) < 20:
        return out
    price = closes[-1]
    sma50 = sum(closes[-50:]) / min(50, len(closes)) if len(closes) >= 50 else None
    sma200 = sum(closes[-200:]) / 200 if len(closes) >= 200 else None
    hi, lo = max(closes[-252:]), min(closes[-252:])
    rsi = _rsi(closes)
    subs = []
    if sma200:
        above = price >= sma200
        subs.append(70 if above else 30)
        out["buckets"]["Trend"] = "Above 200-day avg" if above else "Below 200-day avg"
        out["drivers"].append(f"Price {'above' if above else 'below'} 200DMA")
    if sma50 and sma200:
        subs.append(65 if sma50 >= sma200 else 35)
    if rsi is not None:
        subs.append(_clip((rsi - 30) / 40 * 100))
        out["buckets"]["Momentum"] = _rsi_bucket(rsi)
        out["drivers"].append(f"RSI(14) {rsi:.0f}")
    if hi > lo:
        pos = (price - lo) / (hi - lo) * 100
        subs.append(_clip(pos))
        out["buckets"]["52wk position"] = _pos_label(pos)
        out["drivers"].append(f"{pos:.0f}% up 52-wk range")
    if subs:
        out["score"] = round(sum(subs) / len(subs))
    return out


def _pos_label(p):
    if p < 20: return "Near 52-wk low"
    if p < 40: return "Lower third"
    if p < 60: return "Mid-range"
    if p < 80: return "Upper third"
    return "Near 52-wk high"


def _pe_label(pe):
    if not pe or pe <= 0: return "n/a"
    if pe < 15: return "Low multiple"
    if pe < 25: return "Moderate multiple"
    if pe < 40: return "Rich multiple"
    return "Very rich multiple"


def _beta_label(b):
    if b is None: return "n/a"
    if b < 0.8: return "Lower than market"
    if b <= 1.2: return "In line with market"
    return "Higher than market"


def fundamental(info: dict) -> dict:
    out = {"score": None, "buckets": {}, "drivers": []}
    if not info:
        return out
    subs = []
    roe = info.get("returnOnEquity")
    if roe is not None:
        subs.append(_clip(50 + roe * 150))
        out["buckets"]["Profitability"] = (
            "High returns" if roe >= 0.2 else "Solid returns" if roe >= 0.1
            else "Modest returns" if roe >= 0 else "Negative returns")
        out["drivers"].append(f"ROE {roe*100:.0f}%")
    margin = info.get("profitMargins")
    if margin is not None:
        subs.append(_clip(50 + margin * 200))
        out["drivers"].append(f"Net margin {margin*100:.0f}%")
    de = info.get("debtToEquity")
    if de is not None:
        subs.append(_clip(100 - de / 3))
        out["buckets"]["Leverage"] = (
            "Low leverage" if de < 50 else "Moderate leverage" if de < 100
            else "Elevated leverage" if de < 200 else "High leverage")
    growth = info.get("revenueGrowth")
    if growth is not None:
        subs.append(_clip(50 + growth * 250))
        out["drivers"].append(f"Rev growth {growth*100:.0f}%")
    out["buckets"]["Volatility"] = _beta_label(info.get("beta"))
    out["buckets"]["Valuation"] = _pe_label(info.get("trailingPE"))
    if subs:
        out["score"] = round(sum(subs) / len(subs))
    return out


def scores(ticker: str) -> dict:
    import yfinance as yf
    t = yf.Ticker(ticker)
    closes = []
    try:
        h = t.history(period="1y", interval="1d", auto_adjust=False)
        if h is not None and not h.empty:
            closes = [float(x) for x in h["Close"].dropna().tolist()]
    except Exception:
        pass
    try:
        info = t.info or {}
    except Exception:
        info = {}
    return {"ticker": ticker, "technical": technical(closes),
            "fundamental": fundamental(info)}
