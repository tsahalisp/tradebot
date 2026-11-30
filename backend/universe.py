"""Point-in-time S&P 500 membership — the survivorship-bias fix.

Reconstructs which tickers were IN the index on any past date (including names
later removed) by walking Wikipedia's change log backward from today's members.
Cached to ~/.tradebot/sp500_history.json so it fetches once.

HONEST LIMITS (free data): the change log depth caps how far back membership is
reliable, and yfinance lacks price history for fully delisted/acquired names, so
this is survivorship-REDUCED, not a perfect CRSP-style universe. It still removes
the biggest bias: ranking a stock in years before it ever entered the index.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from io import StringIO

CACHE = os.path.expanduser("~/.tradebot/sp500_history.json")
_UA = {"User-Agent": "Mozilla/5.0 (Macintosh) TradeBot/1.0"}
_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"


def _norm(t):
    return str(t).strip().upper().replace(".", "-")


def _parse_date(s):
    s = str(s).strip()
    for f in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            return _dt.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            continue
    return None


def fetch_history(force=False) -> dict:
    """{'current':[...], 'changes':[{date,add,remove}], 'fetched':...}, cached."""
    if not force and os.path.exists(CACHE):
        try:
            return json.load(open(CACHE))
        except Exception:
            pass
    import requests
    import pandas as pd
    r = requests.get(_URL, headers=_UA, timeout=20)
    tabs = pd.read_html(StringIO(r.text))
    cur, ch = tabs[0], tabs[1]
    current = sorted({_norm(x) for x in cur["Symbol"].tolist()})
    ch.columns = [" ".join(str(x) for x in c).strip() if isinstance(c, tuple) else str(c)
                  for c in ch.columns]

    def col(frag):
        for c in ch.columns:
            if frag.lower() in c.lower():
                return c
        return None
    dcol, acol, rcol = col("Effective Date"), col("Added Ticker"), col("Removed Ticker")
    changes = []
    for _, row in ch.iterrows():
        d = _parse_date(row.get(dcol, ""))
        if not d:
            continue
        a = _norm(row.get(acol, "")) if acol else ""
        rm = _norm(row.get(rcol, "")) if rcol else ""
        changes.append({"date": d,
                        "add": a if a and a != "NAN" else None,
                        "remove": rm if rm and rm != "NAN" else None})
    data = {"current": current, "changes": changes,
            "fetched": _dt.date.today().isoformat()}
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(data, open(CACHE, "w"))
    return data


def members_asof(date_iso: str, d: dict = None) -> set:
    """Set of index members on `date_iso`, by undoing changes newer than it."""
    d = d or fetch_history()
    members = set(d["current"])
    for c in sorted(d["changes"], key=lambda x: x["date"], reverse=True):
        if c["date"] <= date_iso:
            break
        if c["add"]:
            members.discard(c["add"])   # wasn't a member before it was added
        if c["remove"]:
            members.add(c["remove"])     # was still a member before removal
    return members


def ever_members(d: dict = None) -> list:
    """Every ticker that was in the index at any point we can see."""
    d = d or fetch_history()
    s = set(d["current"])
    for c in d["changes"]:
        if c["add"]:
            s.add(c["add"])
        if c["remove"]:
            s.add(c["remove"])
    return sorted(s)


def coverage(d: dict = None) -> dict:
    d = d or fetch_history()
    dates = [c["date"] for c in d["changes"]]
    return {"current": len(d["current"]), "ever": len(ever_members(d)),
            "changes": len(d["changes"]),
            "log_from": min(dates) if dates else None,
            "log_to": max(dates) if dates else None}
