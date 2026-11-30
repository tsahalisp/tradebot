# agentic: rule-based trading bot skeleton

A small, readable base for a trading bot: YAML strategy files, one decision loop
shared by the bot and the backtester, risk limits that can't be skipped, and a
full audit trail. Paper and alert modes only. There is no live order path on purpose.

> This lives in `tradebot`, the classroom. Results here carry no verdict weight.
> A real research question still gets registered in `polytail/firm` first.

## Quick start

```bash
cd ~/Code/tradebot/agentic
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

.venv/bin/python backtest.py                 # example strategy on synthetic sample data
.venv/bin/python bot.py --mode alert         # replay the same data through the live loop
.venv/bin/python bot.py --once               # "is there a signal on the latest bar?"
```

The first run writes `data/sample_daily.csv`: ten years of a **driftless random
walk**. The example strategy should lose a little on it (costs). If you ever see a
clear profit on random data, the engine or the strategy is cheating.

## Layout

```
agentic/
├── bot.py                  # orchestration: feed → engine.on_bar → state snapshot
├── backtest.py             # same engine over history + report.png + reality checks
├── core/
│   ├── config.py           # load YAML, fill defaults, reject unknown keys
│   ├── data.py             # CSV loader + validator, synthetic random walk
│   ├── indicators.py       # sma ema rsi atr ibs highest lowest pct_change
│   ├── signals.py          # evaluate_entry / evaluate_exit  → BUY | SELL | NONE
│   ├── risk.py             # daily loss halt, position limits, sizing, equity
│   ├── execution.py        # PaperBroker, AlertBroker, LiveBroker (stub)
│   ├── engine.py           # the per-bar decision loop
│   └── journal.py          # events.jsonl, trades.csv, bot.log, performance stats
├── strategies/
│   └── ibs_meanrev.yaml    # example + commented template for every field
├── docs/INTEGRATIONS.md    # TradingView webhooks, broker APIs, live data
├── data/                   # your CSVs (git-ignored)
├── logs/<run>/             # bot runs: bot.log, events.jsonl, trades.csv, state.json
└── backtests/<run>/        # summary.json, trades.csv, equity.csv, events.jsonl, report.png
```

`signals.py` is named with an `s` because `signal` is a standard-library module.

## How one bar is processed

```
bar i closes
 ├─ 1. fill orders queued last bar at bar i OPEN (+ slippage, commission)
 ├─ 2. stops / targets vs bar i HIGH-LOW (stop wins if both hit; gaps fill at the open)
 ├─ 3. mark to market → daily loss limit hit? → halt for the day + flatten
 ├─ 4. exit rules, time stop, session flatten → queue exit for bar i+1 open
 └─ 5. entry signal on bar i CLOSE → risk gate → size → queue entry for bar i+1 open
```

A signal can only ever trade at the next bar's open. That removes the most
common backtest look-ahead bug by construction, not by being careful.

## Signals

`evaluate_entry(bars, i, cfg)` returns:

```json
{"signal": "BUY", "confidence": 0.97, "reason": "BUY: ibs < 0.2 & close > sma200",
 "timestamp": "...", "symbol": "SPY", "price": 105.1,
 "checks": {"long": [{"rule": "ibs < 0.2", "left": 0.006, "right": 0.2, "passed": true}, ...]}}
```

Every bar's evaluation goes to `events.jsonl` with a decision of `taken`,
`rejected` (with the risk/sizing reason) or `none` (with the rules that failed).

## Risk rules

| Rule | Config | Behaviour |
|---|---|---|
| Max daily loss | `risk.max_daily_loss_pct` / `_usd` | Equity (incl. open P&L) down past the limit → flatten, no new entries until the next date |
| Concurrent positions | `risk.max_concurrent_positions` | Signals beyond the limit are logged as rejected |
| Trades per day | `risk.max_trades_per_day` | Same |
| Position size | `sizing.method` | `risk_pct`: shares = equity × risk% ÷ stop distance. Also `fixed_shares`, `pct_equity` |
| Size cap | `sizing.max_position_pct` | Never more than this share of equity in one position |

## Customising

- **New strategy:** copy `strategies/ibs_meanrev.yaml`, change `indicators`,
  `entry`, `exit`. Conditions are `[left, op, right]` with `< <= > >= ==
  crosses_above crosses_below`. Run `backtest.py --strategy strategies/yours.yaml`.
- **New indicator:** add `f(df, **params) -> Series` to `core/indicators.py`,
  register it in `INDICATORS`, use it by name in YAML. Only read rows ≤ i.
- **Logic YAML can't express:** write a function with the same signature as
  `evaluate_entry` and call it from `Engine._evaluate_entry`. Keep the output dict.
- **Your own data:** `--data path.csv` with columns
  `timestamp,open,high,low,close,volume`. Bad bars (high < low, NaN, duplicates)
  raise an error instead of silently producing a wrong backtest.
- **Intraday:** set `timeframe`, `time_filter.session: "09:45-15:30"` and
  `flatten_at: "15:55"`. The daily loss limit resets when the date changes.

## What the backtest report shows

`report.png`: equity vs buy-and-hold, drawdown, R-multiple distribution, realized
P&L by year, the move after each signal vs. the move after an average bar
(false signals = went the wrong way), and net P&L at 0×/1×/2×/4× slippage.
`summary.json` has the numbers, including a t-stat of mean R. With ~100 trades,
|t| < 2 means you can't tell the result from luck.

## Known gaps (on purpose, for now)

- **No live broker or live feed.** Stubs and notes are in `docs/INTEGRATIONS.md`.
- **No restart recovery.** `state.json` is written every bar but not reloaded.
  Needed before running anything unattended.
- **One symbol per strategy file.** Multi-symbol = one bot per symbol, or extend
  `Engine` to hold a dict of frames.
- **Whole shares only,** and no borrow cost on shorts.
- **Stops are checked on bar high/low.** On daily bars that's coarse; the
  intrabar path is unknown, so the engine assumes the worst case.
