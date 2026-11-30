"""Load a strategy YAML, fill defaults, and fail loudly on typos.

A typo like `max_daly_loss_pct` silently disabling a risk limit is the worst
kind of bug, so unknown keys raise instead of being ignored.
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

DEFAULTS: dict = {
    "name": "unnamed",
    "symbol": "SPY",
    "timeframe": "1d",
    "account": {"starting_equity": 10_000},
    "indicators": {},
    "entry": {"long": None, "short": None, "confidence": None, "min_confidence": 0.0},
    "exit": {
        "long": None,
        "short": None,
        "stop_loss": None,
        "take_profit": None,
        "max_bars_held": None,
    },
    "sizing": {
        "method": "risk_pct",
        "risk_pct": 0.01,
        "shares": 10,
        "pct": 0.25,
        "max_position_pct": 1.0,
    },
    "time_filter": {"days": ["Mon", "Tue", "Wed", "Thu", "Fri"], "session": None, "flatten_at": None},
    "risk": {
        "max_daily_loss_pct": 0.02,
        "max_daily_loss_usd": None,
        "max_concurrent_positions": 1,
        "max_trades_per_day": 3,
    },
    "costs": {"commission_per_share": 0.0, "min_commission": 0.0, "slippage_bps": 0.0},
}

VALID_OPS = {"<", "<=", ">", ">=", "==", "crosses_above", "crosses_below"}
VALID_SIZING = {"fixed_shares", "pct_equity", "risk_pct"}


class ConfigError(ValueError):
    pass


def _merge(defaults: dict, user: dict, path: str = "") -> dict:
    out = copy.deepcopy(defaults)
    for key, value in (user or {}).items():
        if key not in defaults:
            raise ConfigError(f"Unknown config key '{path}{key}'. Allowed: {sorted(defaults)}")
        # `indicators` is a free-form mapping; everything else merges recursively.
        if isinstance(defaults[key], dict) and isinstance(value, dict) and key != "indicators":
            out[key] = _merge(defaults[key], value, f"{path}{key}.")
        else:
            out[key] = value
    return out


def _check_rule_block(block, where: str) -> None:
    if block is None:
        return
    if block.get("mode", "all") not in ("all", "any"):
        raise ConfigError(f"{where}.mode must be 'all' or 'any'")
    for cond in block.get("conditions", []):
        if not (isinstance(cond, list) and len(cond) == 3):
            raise ConfigError(f"{where}: condition {cond!r} must be [left, op, right]")
        if cond[1] not in VALID_OPS:
            raise ConfigError(f"{where}: operator {cond[1]!r} not in {sorted(VALID_OPS)}")


def load_strategy(path: str | Path) -> dict:
    with open(path) as fh:
        raw = yaml.safe_load(fh) or {}
    cfg = _merge(DEFAULTS, raw)

    for side in ("long", "short"):
        _check_rule_block(cfg["entry"][side], f"entry.{side}")
        _check_rule_block(cfg["exit"][side], f"exit.{side}")
    if cfg["entry"]["long"] is None and cfg["entry"]["short"] is None:
        raise ConfigError("entry.long and entry.short are both null; the strategy can never trade")
    if cfg["sizing"]["method"] not in VALID_SIZING:
        raise ConfigError(f"sizing.method must be one of {sorted(VALID_SIZING)}")
    if cfg["sizing"]["method"] == "risk_pct" and not cfg["exit"]["stop_loss"]:
        raise ConfigError("sizing.method=risk_pct needs exit.stop_loss (the stop distance sets the size)")
    return cfg
