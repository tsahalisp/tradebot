"""Market Pulse data for EdgeDesk Investing — indices, sectors, movers.

Folded in from the Stock Market Analyst project, but rewritten as plain
yfinance/pandas (no Streamlit) so it can serve behind the TradeBot API (:8001).
Every function returns JSON-ready primitives and never raises to the caller.
"""
from __future__ import annotations

INDICES = {
    "^GSPC": "S&P 500", "^NDX": "Nasdaq 100", "^DJI": "Dow Jones",
    "^RUT": "Russell 2000", "^VIX": "VIX", "^TNX": "US 10Y",
    "GC=F": "Gold", "CL=F": "Crude WTI", "BTC-USD": "Bitcoin",
    "DX-Y.NYB": "US Dollar",
}
SECTORS = {
    "XLK": "Technology", "XLF": "Financials", "XLV": "Health Care",
    "XLE": "Energy", "XLI": "Industrials", "XLY": "Cons. Disc.",
    "XLP": "Cons. Staples", "XLU": "Utilities", "XLRE": "Real Estate",
    "XLB": "Materials", "XLC": "Comm. Svcs",
}
MOVERS_UNIVERSE = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "JPM",
    "V", "UNH", "XOM", "JNJ", "WMT", "PG", "HD", "COST", "ORCL", "BAC", "KO",
    "AMD", "NFLX", "CRM", "INTC", "DIS", "PFE", "NKE", "BA", "UBER", "PLTR",
]
NAMES = {
    "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "NVIDIA", "AMZN": "Amazon",
    "GOOGL": "Alphabet", "META": "Meta", "TSLA": "Tesla", "AVGO": "Broadcom",
    "JPM": "JPMorgan", "V": "Visa", "UNH": "UnitedHealth", "XOM": "Exxon",
    "JNJ": "J&J", "WMT": "Walmart", "PG": "P&G", "HD": "Home Depot",
    "COST": "Costco", "ORCL": "Oracle", "BAC": "Bank of America",
    "KO": "Coca-Cola", "AMD": "AMD", "NFLX": "Netflix", "CRM": "Salesforce",
    "INTC": "Intel", "DIS": "Disney", "PFE": "Pfizer", "NKE": "Nike",
    "BA": "Boeing", "UBER": "Uber", "PLTR": "Palantir",
}


def _pct_map(tickers: tuple) -> dict:
    """{ticker: {price, prev, change_pct}} from one bulk 5-day daily pull."""
    import yfinance as yf
    tickers = tuple(tickers)
    if not tickers:
        return {}
    try:
        raw = yf.download(list(tickers), period="5d", interval="1d",
                          group_by="ticker", progress=False, auto_adjust=True,
                          threads=True)
    except Exception:
        return {}
    single = len(tickers) == 1
    out = {}
    for tk in tickers:
        try:
            sub = raw if single else raw[tk]
            closes = sub["Close"].dropna()
        except Exception:
            continue
        if len(closes) < 1:
            continue
        price = float(closes.iloc[-1])
        prev = float(closes.iloc[-2]) if len(closes) >= 2 else price
        out[tk] = {"price": price, "prev": prev,
                   "change_pct": ((price - prev) / prev * 100.0) if prev else 0.0}
    return out


def pulse() -> dict:
    """Indices, sector performance, and top gainers/losers."""
    m = _pct_map(tuple(list(INDICES) + list(SECTORS) + MOVERS_UNIVERSE))
    indices = [{"ticker": t, "name": INDICES[t],
                "price": round(m[t]["price"], 2),
                "change_pct": round(m[t]["change_pct"], 2)}
               for t in INDICES if t in m]
    sectors = [{"ticker": t, "name": SECTORS[t],
                "change_pct": round(m[t]["change_pct"], 2)}
               for t in SECTORS if t in m]
    sectors.sort(key=lambda x: x["change_pct"], reverse=True)
    mv = [{"ticker": t, "name": NAMES.get(t, t),
           "price": round(m[t]["price"], 2),
           "change_pct": round(m[t]["change_pct"], 2)}
          for t in MOVERS_UNIVERSE if t in m]
    mv.sort(key=lambda x: x["change_pct"], reverse=True)
    return {"indices": indices, "sectors": sectors,
            "movers": {"gainers": mv[:6], "losers": mv[-6:][::-1]},
            "present": bool(indices)}


def market_news(limit: int = 12) -> dict:
    """Aggregated headlines across a few bellwethers (yfinance .news)."""
    import yfinance as yf
    seed = ["SPY", "AAPL", "MSFT", "NVDA", "JPM", "^GSPC"]
    items, seen = [], set()
    for tk in seed:
        try:
            raw = yf.Ticker(tk).news or []
        except Exception:
            continue
        for it in raw:
            c = it.get("content") if isinstance(it.get("content"), dict) else it
            title = c.get("title") or it.get("title")
            if not title or title in seen:
                continue
            seen.add(title)
            prov = (c.get("provider") or {}).get("displayName") if isinstance(c.get("provider"), dict) else it.get("publisher")
            items.append({"title": title, "provider": prov or "",
                          "summary": (c.get("summary") or it.get("summary") or "")[:200]})
    return {"items": items[:limit], "present": bool(items)}
