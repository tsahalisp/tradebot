"""ETF analysis for EdgeDesk Investing — returns, risk, holdings, peer cost.

Folded in from the Stock Market Analyst project; plain yfinance/pandas. Expense
ratios are normalized to a decimal FRACTION (yfinance netExpenseRatio is percent).
"""
from __future__ import annotations

# Curated peer groups + published net expense ratios (decimal fractions).
PEERS = {
    "US Large Blend": ["SPY", "VOO", "IVV", "SPLG", "ITOT", "VTI"],
    "Large Growth / Nasdaq": ["QQQ", "QQQM", "VUG", "SCHG", "VGT"],
    "US Small Cap": ["IWM", "VB", "IJR", "SCHA"],
    "Dividend": ["SCHD", "VYM", "DVY", "VIG", "DGRO"],
    "Total International": ["VXUS", "VEA", "EFA", "IEFA"],
    "Emerging Markets": ["VWO", "IEMG", "EEM"],
    "Aggregate Bonds": ["BND", "AGG", "SCHZ"],
    "Sector Technology": ["XLK", "VGT", "SMH", "SOXX"],
    "Gold": ["GLD", "IAU", "GLDM", "SGOL"],
    "SPDR Sectors": ["XLK", "XLF", "XLV", "XLE", "XLI", "XLY", "XLP",
                     "XLU", "XLRE", "XLB", "XLC"],
}
KNOWN_EXPENSE = {
    "SPY": 0.000945, "VOO": 0.0003, "IVV": 0.0003, "SPLG": 0.0002,
    "ITOT": 0.0003, "VTI": 0.0003, "QQQ": 0.0020, "QQQM": 0.0015,
    "VUG": 0.0004, "SCHG": 0.0004, "VGT": 0.0009, "IWM": 0.0019,
    "VB": 0.0005, "IJR": 0.0006, "SCHA": 0.0004, "SCHD": 0.0006,
    "VYM": 0.0006, "DVY": 0.0038, "VIG": 0.0006, "DGRO": 0.0008,
    "VXUS": 0.0005, "VEA": 0.0003, "EFA": 0.0033, "IEFA": 0.0007,
    "VWO": 0.0007, "IEMG": 0.0009, "EEM": 0.0070, "BND": 0.0003,
    "AGG": 0.0003, "SCHZ": 0.0003, "SMH": 0.0035, "SOXX": 0.0035,
    "GLD": 0.0040, "IAU": 0.0025, "GLDM": 0.0010, "SGOL": 0.0017,
    "XLK": 0.0009, "XLF": 0.0009, "XLV": 0.0009, "XLE": 0.0009,
    "XLI": 0.0009, "XLY": 0.0009, "XLP": 0.0009, "XLU": 0.0009,
    "XLRE": 0.0009, "XLB": 0.0009, "XLC": 0.0009,
}


def _expense_fraction(info: dict):
    ner = info.get("netExpenseRatio")
    if isinstance(ner, (int, float)):
        return ner / 100.0
    ar = info.get("annualReportExpenseRatio")
    return ar if isinstance(ar, (int, float)) else None


def _group_for(ticker: str):
    best = None
    for name, members in PEERS.items():
        if ticker in members and (best is None or len(members) < len(PEERS[best])):
            best = name
    return best


def _risk(closes):
    """0-100 (higher = more aggressive) from annualized vol + max drawdown."""
    import numpy as np
    if closes is None or len(closes) < 20:
        return None, None, None
    import pandas as pd
    s = pd.Series([float(c) for c in closes])
    rets = s.pct_change().dropna()
    vol = float(rets.std() * np.sqrt(252)) if len(rets) > 5 else float("nan")
    peak = s.cummax()
    dd = float(abs((s / peak - 1).min()))
    comps = []
    if vol == vol:
        comps.append(max(0, min(100, (vol - 0.05) / 0.35 * 100)))
    if dd == dd:
        comps.append(max(0, min(100, dd / 0.5 * 100)))
    score = round(sum(comps) / len(comps)) if comps else None
    return score, (round(vol * 100, 1) if vol == vol else None), round(dd * 100, 1)


def _risk_label(score):
    if score is None:
        return "n/a"
    for hi, lbl in [(20, "Conservative"), (40, "Moderate"), (60, "Balanced"),
                    (80, "Aggressive"), (101, "Very aggressive")]:
        if score < hi:
            return lbl
    return "Very aggressive"


def details(ticker: str) -> dict:
    import yfinance as yf
    t = yf.Ticker(ticker)
    try:
        info = t.info or {}
    except Exception:
        info = {}
    exp = _expense_fraction(info) or KNOWN_EXPENSE.get(ticker)
    out = {
        "ticker": ticker,
        "name": info.get("shortName") or info.get("longName") or ticker,
        "category": info.get("category"),
        "is_etf": info.get("quoteType") == "ETF",
        "expense_ratio": exp,
        "price": info.get("navPrice") or info.get("previousClose"),
        "ytd_return": info.get("ytdReturn"),
        "three_year_return": info.get("threeYearAverageReturn"),
        "five_year_return": info.get("fiveYearAverageReturn"),
        "beta3y": info.get("beta3Year") or info.get("beta"),
        "yield": info.get("yield"),
        "holdings": [], "sectors": [],
    }
    try:
        fd = t.funds_data
        th = fd.top_holdings
        if th is not None and not th.empty:
            col = "Holding Percent" if "Holding Percent" in th.columns else th.columns[-1]
            for sym, row in th.iterrows():
                out["holdings"].append({"symbol": str(sym),
                    "name": str(row.get("Name", sym)),
                    "weight_pct": round(float(row.get(col, 0) or 0) * 100, 2)})
        sw = fd.sector_weightings
        if isinstance(sw, dict):
            out["sectors"] = [{"sector": k.replace("_", " ").title(),
                               "weight_pct": round(float(v) * 100, 2)}
                              for k, v in sw.items() if v]
            out["sectors"].sort(key=lambda x: x["weight_pct"], reverse=True)
    except Exception:
        pass
    # risk from 3y history
    try:
        from datasource import get_closes_many
        closes = get_closes_many([ticker], limit=760).get(ticker)
    except Exception:
        closes = None
    score, vol, dd = _risk(closes)
    out["risk"] = {"score": score, "label": _risk_label(score),
                   "vol_pct": vol, "max_drawdown_pct": dd}
    out["peers"] = _peer_table(ticker, exp)
    return out


def _peer_table(ticker: str, cur_exp) -> dict:
    """Peers sorted by expense; flag the cheapest + $ savings on $100K."""
    group = _group_for(ticker)
    if not group:
        return {"group": None, "rows": [], "cheaper": None}
    rows = []
    for p in PEERS[group]:
        er = KNOWN_EXPENSE.get(p)
        if er is not None:
            rows.append({"ticker": p, "expense_ratio": er,
                         "annual_cost_100k": round(er * 100_000)})
    rows.sort(key=lambda r: r["expense_ratio"])
    cheaper = None
    if rows and cur_exp:
        cheapest = rows[0]
        if cheapest["ticker"] != ticker:
            bps = (cur_exp - cheapest["expense_ratio"]) * 10_000
            if bps > 0.05:
                cheaper = {"ticker": cheapest["ticker"],
                           "bps": round(bps, 1),
                           "dollars_100k": round((cur_exp - cheapest["expense_ratio"]) * 100_000)}
    return {"group": group, "rows": rows, "cheaper": cheaper}
