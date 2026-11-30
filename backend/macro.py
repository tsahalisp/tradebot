"""FRED macro indicators + yield curve for EdgeDesk Investing.

Key resolution mirrors llm.py: env FRED_API_KEY, else macOS Keychain
(service FRED_API_KEY, account doros). No key => {present: false} so the panel
degrades cleanly instead of erroring.
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.parse
import urllib.request

_BASE = "https://api.stlouisfed.org/fred/series/observations"

# series_id -> (label, kind): level | pct(already %) | yoy(compute % change)
INDICATORS = {
    "UNRATE": ("Unemployment", "pct"),
    "CPIAUCSL": ("CPI YoY", "yoy"),
    "CPILFESL": ("Core CPI YoY", "yoy"),
    "FEDFUNDS": ("Fed funds", "pct"),
    "T10Y2Y": ("10Y-2Y spread", "pct"),
    "INDPRO": ("Industrial prod.", "level"),
    "RSAFS": ("Retail sales $M", "level"),
    "GDPC1": ("Real GDP $B", "level"),
}
CURVE = [("1M", "DGS1MO"), ("3M", "DGS3MO"), ("6M", "DGS6MO"), ("1Y", "DGS1"),
         ("2Y", "DGS2"), ("3Y", "DGS3"), ("5Y", "DGS5"), ("7Y", "DGS7"),
         ("10Y", "DGS10"), ("20Y", "DGS20"), ("30Y", "DGS30")]


def _key():
    k = os.getenv("FRED_API_KEY")
    if k:
        return k.strip()
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-s", "FRED_API_KEY", "-a", "doros", "-w"],
            capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:
        return None


def available() -> bool:
    return _key() is not None


def _obs(series_id: str, key: str, limit: int = 14):
    """Latest observations (desc). Returns list of (date, float) newest-first."""
    q = urllib.parse.urlencode({"series_id": series_id, "api_key": key,
                                "file_type": "json", "sort_order": "desc",
                                "limit": limit})
    try:
        with urllib.request.urlopen(f"{_BASE}?{q}", timeout=10) as r:
            data = json.load(r)
        out = []
        for o in data.get("observations", []):
            try:
                out.append((o["date"], float(o["value"])))
            except (ValueError, KeyError):
                continue
        return out
    except Exception:
        return []


def indicators() -> dict:
    key = _key()
    if not key:
        return {"present": False, "note": "Add a free FRED_API_KEY (Keychain "
                "service FRED_API_KEY / account doros) to light up macro."}
    rows = []
    for sid, (label, kind) in INDICATORS.items():
        obs = _obs(sid, key, limit=14)
        if not obs:
            continue
        if kind == "yoy" and len(obs) >= 13:
            latest = (obs[0][1] / obs[12][1] - 1) * 100
            prev = (obs[1][1] / obs[13][1] - 1) * 100 if len(obs) >= 14 else None
            val, delta, unit = latest, (latest - prev if prev is not None else None), "%"
        else:
            latest = obs[0][1]
            prev = obs[1][1] if len(obs) >= 2 else None
            val = latest
            delta = (latest - prev) if prev is not None else None
            unit = "%" if kind == "pct" else ""
        rows.append({"id": sid, "label": label, "value": round(val, 2),
                     "delta": round(delta, 2) if delta is not None else None,
                     "unit": unit})
    return {"present": True, "indicators": rows}


def yield_curve() -> dict:
    key = _key()
    if not key:
        return {"present": False}
    pts = []
    for label, sid in CURVE:
        obs = _obs(sid, key, limit=3)
        if obs:
            pts.append({"maturity": label, "yield": round(obs[0][1], 2)})
    inverted = bool(pts) and pts[-1]["yield"] < pts[0]["yield"]
    return {"present": True, "points": pts, "inverted": inverted}
