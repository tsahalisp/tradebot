"""Load a strategy YAML, fill defaults, and fail loudly on typos.

A typo like `max_daly_loss_pct` silently disabling a risk limit is the worst
kind of bug, so unknown keys raise instead of being ignored.

Tunable numbers live in a `params:` block and are referenced elsewhere as
"$name". Walk-forward validation swaps params from `validation.grid`;
everything else in the file stays fixed.

    load_strategy(path)       -> ready-to-run config (params filled in)
    load_raw(path)            -> config with "$name" placeholders still in it
    resolve(raw, {"x": 1})    -> ready-to-run config with params overridden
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
    "params": {},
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
    "financing": {
        "cash_rate": 0.0,
        "cash_rate_csv": None,
        "margin_spread": 0.015,
        "short_borrow_fee": 0.005,
    },
    "validation": {
        "train_years": 3,
        "test_years": 1,
        "holdout_years": 2,
        "objective": "sharpe",
        "min_trades": 10,
        "shuffles": 200,
        "grid": {},
    },
}

FREEFORM = {"indicators", "params", "grid"}     # user-defined keys allowed inside these
VALID_OPS = {"<", "<=", ">", ">=", "==", "crosses_above", "crosses_below"}
VALID_SIZING = {"fixed_shares", "pct_equity", "risk_pct"}
VALID_OBJECTIVES = {"sharpe", "expectancy_r", "net_pnl"}


class ConfigError(ValueError):
    pass


def _merge(defaults: dict, user: dict, path: str = "") -> dict:
    out = copy.deepcopy(defaults)
    for key, value in (user or {}).items():
        if key not in defaults:
            raise ConfigError(f"Unknown config key '{path}{key}'. Allowed: {sorted(defaults)}")
        if isinstance(defaults[key], dict) and isinstance(value, dict) and key not in FREEFORM:
            out[key] = _merge(defaults[key], value, f"{path}{key}.")
        else:
            out[key] = value
    return out


def _subst(node, params: dict, where: str = ""):
    """Replace "$name" strings with params[name], recursively."""
    if isinstance(node, dict):
        return {k: _subst(v, params, f"{where}{k}.") for k, v in node.items()}
    if isinstance(node, list):
        return [_subst(v, params, where) for v in node]
    if isinstance(node, str) and node.startswith("$"):
        name = node[1:]
        if name not in params:
            raise ConfigError(f"'{where.rstrip('.')}' uses ${name}, but params has no '{name}'")
        return params[name]
    return node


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


def _validate(cfg: dict) -> None:
    for side in ("long", "short"):
        _check_rule_block(cfg["entry"][side], f"entry.{side}")
        _check_rule_block(cfg["exit"][side], f"exit.{side}")
    if cfg["entry"]["long"] is None and cfg["entry"]["short"] is None:
        raise ConfigError("entry.long and entry.short are both null; the strategy can never trade")
    if cfg["sizing"]["method"] not in VALID_SIZING:
        raise ConfigError(f"sizing.method must be one of {sorted(VALID_SIZING)}")
    if cfg["sizing"]["method"] == "risk_pct" and not cfg["exit"]["stop_loss"]:
        raise ConfigError("sizing.method=risk_pct needs exit.stop_loss (the stop distance sets the size)")
    v = cfg["validation"]
    if v["objective"] not in VALID_OBJECTIVES:
        raise ConfigError(f"validation.objective must be one of {sorted(VALID_OBJECTIVES)}")
    bad = set(v["grid"]) - set(cfg["params"])
    if bad:
        raise ConfigError(f"validation.grid names {sorted(bad)}, which are not in params")
    for name, values in v["grid"].items():
        if not isinstance(values, list) or not values:
            raise ConfigError(f"validation.grid.{name} must be a non-empty list")
    if v["train_years"] <= 0 or v["test_years"] <= 0 or v["holdout_years"] < 0:
        raise ConfigError("validation: train_years/test_years must be > 0 and holdout_years >= 0")


def load_raw(path: str | Path) -> dict:
    with open(path) as fh:
        raw = yaml.safe_load(fh) or {}
    cfg = _merge(DEFAULTS, raw)
    cfg["_source"] = str(path)
    return cfg


def resolve(raw: dict, overrides: dict | None = None) -> dict:
    overrides = overrides or {}
    unknown = set(overrides) - set(raw["params"])
    if unknown:
        raise ConfigError(f"Overrides {sorted(unknown)} are not in params")
    params = {**raw["params"], **overrides}
    cfg = {}
    for key, value in raw.items():
        cfg[key] = value if key in ("params", "validation", "_source") else _subst(value, params, f"{key}.")
    cfg = copy.deepcopy(cfg)
    cfg["params"] = params
    _validate(cfg)
    return cfg


def load_strategy(path: str | Path) -> dict:
    return resolve(load_raw(path))
