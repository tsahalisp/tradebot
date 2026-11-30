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

.venv/bin/python backtest.py                 # one run with fixed settings (does it work at all?)
.venv/bin/python validate.py                 # walk-forward + shuffled-data test (is it real?)
.venv/bin/python validate.py --holdout       # the final exam, ONCE
.venv/bin/python bot.py --mode alert         # replay through the live loop
.venv/bin/python bot.py --once               # "is there a signal on the latest bar?"
.venv/bin/python tests/check_validation.py   # proves the tools: quiet on noise, finds a planted edge
```

The first run writes `data/sample_daily.csv`: ten years of a **driftless random
walk**. The example strategy should lose a little on it (costs). If you ever see a
clear profit on random data, the engine or the strategy is cheating.

## Layout

```
agentic/
├── bot.py                  # orchestration: feed → engine.on_bar → state snapshot
├── backtest.py             # same engine over history + report.png + reality checks
├── validate.py             # walk-forward, shuffled-data test, one-time holdout
├── HOLDOUT_LOG.jsonl       # every holdout ever opened (created on first --holdout; commit it)
├── core/
│   ├── config.py           # load YAML, fill defaults, reject unknown keys
│   ├── data.py             # CSV loader + validator, synthetic random walk
│   ├── indicators.py       # sma ema rsi atr ibs highest lowest pct_change
│   ├── signals.py          # evaluate_entry / evaluate_exit  → BUY | SELL | NONE
│   ├── risk.py             # daily loss halt, position limits, sizing, equity
│   ├── execution.py        # PaperBroker, AlertBroker, LiveBroker (stub)
│   ├── financing.py        # interest on cash, margin interest, short borrow fee
│   ├── validation.py       # walk_forward, shuffle_test, holdout_test
│   ├── engine.py           # the per-bar decision loop
│   └── journal.py          # events.jsonl, trades.csv, bot.log, performance stats
├── tests/check_validation.py
├── strategies/
│   └── ibs_meanrev.yaml    # example + commented template for every field
├── docs/INTEGRATIONS.md    # TradingView webhooks, broker APIs, live data
├── data/                   # your CSVs (git-ignored)
├── logs/<run>/             # bot runs: bot.log, events.jsonl, trades.csv, state.json
└── backtests/<run>/        # summary.json, trades.csv, equity.csv, events.jsonl, report.png
```

`signals.py` is named with an `s` because `signal` is a standard-library module.

## Testing a strategy: the order to do it in

1. **Write the rules before looking.** In the strategy file, fill in `params`
   (the numbers you might tune) and the `validation` block: which values to try
   (`grid`), how to pick (`objective`), window sizes. For a real research idea,
   register it in `polytail/firm/HYPOTHESES.md` with its pass bar first.
2. **`backtest.py`** once, to check the rules do what you meant. It stops before
   the holdout years automatically. Don't tune off this result.
3. **`validate.py`** is the real test:
   - **Walk-forward:** picks the best settings on 3 past years, trades the next
     year untouched, rolls forward a year, repeats. The traded years glued
     together are the out-of-sample result. Every year is tested once, with
     settings chosen only from earlier data.
   - **Shuffled-data test:** shuffles the order of the bars (same moves, same
     volatility, no patterns) and reruns the whole walk-forward, settings search
     included, 200 times. p = the share of shuffles that did as well as the real
     data. Under 0.05 means noise rarely does this well.
   - **Chart:** out-of-sample equity vs cash and buy & hold; train vs test score
     per year (a big drop = overfitting); real result vs the shuffled ones; and a
     heatmap of every setting in every year (want a broad dark band, not one cell).
4. **`validate.py --holdout`**, once, at the very end. Picks settings on the 3
   years before the holdout and trades the holdout. The result is logged in
   `HOLDOUT_LOG.jsonl` and a second run is refused. That result is the verdict.

What the checks showed (`tests/check_validation.py`): on 5 random walks the test
never called noise an edge. It always found a planted +0.8% edge, but missed a
+0.4% edge 1 time in 4: with ~4 out-of-sample years and ~40 trades, small edges
can hide. A "fail" on a short history means "not shown", not "proven absent".

## Money: costs, cash interest, leverage

- Commission and slippage on every fill (`costs`).
- Idle cash earns `financing.cash_rate` (or a daily rate CSV such as FRED DTB3).
- Negative cash (leverage) pays cash rate + `margin_spread`; shorts pay
  `short_borrow_fee`.
- Sharpe is reported **above the cash rate** (`sharpe_excess`), so sitting in
  cash scores 0. Every chart shows a cash-only line: that's the bar to beat.

## How one bar is processed

```
bar i closes
 ├─ 0. credit / charge financing since the last bar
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
- **Walk-forward picks from a grid you define.** It can't tell you the grid
  itself was chosen after peeking at a chart. That part is on you (step 1).
- **The shuffle test destroys all patterns, including trends.** A trend-following
  strategy is compared against "no trends at all"; that's the right question,
  but know that's what it asks.
- **No restart recovery.** `state.json` is written every bar but not reloaded.
  Needed before running anything unattended.
- **One symbol per strategy file.** Multi-symbol = one bot per symbol, or extend
  `Engine` to hold a dict of frames.
- **Whole shares only,** and no borrow cost on shorts.
- **Stops are checked on bar high/low.** On daily bars that's coarse; the
  intrabar path is unknown, so the engine assumes the worst case.
