"""Signal generation: evaluate the strategy rules on one bar.

(Named signals.py, not signal.py, because `signal` is a Python standard-library
module and shadowing it causes confusing import errors.)

Contract:
    evaluate_entry(bars, i, cfg) -> Signal
    Signal = {signal: "BUY" | "SELL" | "NONE", confidence: 0-1, reason: str,
              checks: [per-condition detail], timestamp, price}

`bars` is the OHLCV frame with indicator columns already added; `i` is the
integer position of the bar that just closed. Only rows <= i are read.
BUY opens a long, SELL opens a short. Exits are a separate question
(evaluate_exit) so an exit rule can never be mistaken for a new short.
"""
from __future__ import annotations

import math
from typing import Any

import pandas as pd

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class BarView:
    """The bars as plain numpy arrays. Reading arr[i] is ~100x faster than
    df[col].iloc[i], which matters when validation runs the engine thousands of times."""

    def __init__(self, df: pd.DataFrame):
        self.index = df.index
        self.cols = {c: df[c].to_numpy(dtype=float) for c in df.columns}
        self.columns = list(self.cols)


def as_view(bars) -> BarView:
    return bars if isinstance(bars, BarView) else BarView(bars)


def _value(bars: BarView, ref: Any, i: int) -> float:
    """A condition operand is either a number or a column name."""
    if isinstance(ref, (int, float)):
        return float(ref)
    if ref not in bars.cols:
        raise KeyError(f"Condition references unknown column '{ref}'. Available: {bars.columns}")
    return float(bars.cols[ref][i])


def _check(bars: BarView, cond: list, i: int) -> dict:
    left, op, right = cond
    lv, rv = _value(bars, left, i), _value(bars, right, i)
    if math.isnan(lv) or math.isnan(rv):
        return {"rule": f"{left} {op} {right}", "left": None if math.isnan(lv) else round(lv, 6),
                "right": None if math.isnan(rv) else round(rv, 6), "passed": False,
                "note": "indicator warming up (NaN)"}
    if op in ("crosses_above", "crosses_below"):
        if i == 0:
            passed = False
        else:
            lp, rp = _value(bars, left, i - 1), _value(bars, right, i - 1)
            passed = (lp <= rp and lv > rv) if op == "crosses_above" else (lp >= rp and lv < rv)
    else:
        passed = {"<": lv < rv, "<=": lv <= rv, ">": lv > rv, ">=": lv >= rv, "==": lv == rv}[op]
    return {"rule": f"{left} {op} {right}", "left": round(lv, 6), "right": round(rv, 6), "passed": bool(passed)}


def evaluate_block(bars, block: dict | None, i: int) -> tuple[bool, list[dict]]:
    """Evaluate one {mode, conditions} block. Returns (passed, per-condition checks)."""
    bars = as_view(bars)
    if not block:
        return False, []
    checks = [_check(bars, c, i) for c in block.get("conditions", [])]
    combine = all if block.get("mode", "all") == "all" else any
    return (bool(checks) and combine(c["passed"] for c in checks)), checks


def time_filter_ok(ts: pd.Timestamp, tf: dict) -> tuple[bool, str]:
    day = DAY_NAMES[ts.dayofweek]
    if tf.get("days") and day not in tf["days"]:
        return False, f"day filter: {day} not in {tf['days']}"
    session = tf.get("session")
    if session:
        start, end = session.split("-")
        hhmm = ts.strftime("%H:%M")
        if not (start <= hhmm <= end):
            return False, f"session filter: {hhmm} outside {session}"
    return True, ""


def _confidence(bars: BarView, i: int, spec: dict | None, checks: list[dict]) -> float:
    """Linear map of one column to 0-1, or fraction of conditions passed if no spec."""
    if not spec:
        return sum(c["passed"] for c in checks) / len(checks) if checks else 0.0
    x = _value(bars, spec["column"], i)
    lo, hi = spec["at_zero"], spec["at_one"]
    if math.isnan(x) or hi == lo:
        return 0.0
    return float(min(1.0, max(0.0, (x - lo) / (hi - lo))))


def evaluate_entry(bars, i: int, cfg: dict) -> dict:
    bars = as_view(bars)
    ts = bars.index[i]
    base = {"timestamp": ts.isoformat(), "symbol": cfg["symbol"], "price": float(bars.cols["close"][i])}
    entry = cfg["entry"]

    long_ok, long_checks = evaluate_block(bars, entry["long"], i)
    short_ok, short_checks = evaluate_block(bars, entry["short"], i)
    checks = {"long": long_checks, "short": short_checks}

    if long_ok and short_ok:
        return {**base, "signal": "NONE", "confidence": 0.0, "checks": checks,
                "reason": "long and short rules both passed; ambiguous, skipped"}
    if not (long_ok or short_ok):
        failed = [c["rule"] for c in long_checks + short_checks if not c["passed"]]
        return {**base, "signal": "NONE", "confidence": 0.0, "checks": checks,
                "reason": "no entry: failed " + ", ".join(failed[:4])}

    side_checks = long_checks if long_ok else short_checks
    action = "BUY" if long_ok else "SELL"
    conf = _confidence(bars, i, entry.get("confidence"), side_checks)
    passed = " & ".join(c["rule"] for c in side_checks if c["passed"])

    ok, why = time_filter_ok(ts, cfg["time_filter"])
    if not ok:
        return {**base, "signal": "NONE", "confidence": conf, "checks": checks,
                "reason": f"{action} rules passed ({passed}) but rejected by {why}"}
    if conf < entry.get("min_confidence", 0.0):
        return {**base, "signal": "NONE", "confidence": conf, "checks": checks,
                "reason": f"{action} rejected: confidence {conf:.2f} < min {entry['min_confidence']}"}
    return {**base, "signal": action, "confidence": round(conf, 3), "checks": checks,
            "reason": f"{action}: {passed}"}


def evaluate_exit(bars, i: int, side: str, cfg: dict) -> tuple[bool, str]:
    """Rule-based exit for an open position on `side` ('long' or 'short')."""
    ok, checks = evaluate_block(bars, cfg["exit"][side], i)
    if ok:
        return True, "exit rule: " + " | ".join(c["rule"] for c in checks if c["passed"])
    return False, ""
