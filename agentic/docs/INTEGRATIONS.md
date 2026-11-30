# Integration points

Nothing here is wired up yet. Each section says where the hook is in the code and
what has to be true before you turn it on.

The rule for all three: **the engine doesn't change.** Data comes in as an OHLCV
row, orders go out through a `Broker`. Everything in between (signals, risk,
journal) is already shared by the backtest and the bot.

---

## 1. TradingView alerts (webhook in)

**Use it for:** letting a Pine script decide, and having the bot handle sizing,
risk limits and logging. Or just to receive closed bars from TradingView.

**Hook:** a small web server that turns a webhook into either a bar
(`Bot.on_new_bar`) or a direct signal.

TradingView alert message (set in the alert dialog, "Message" box):

```json
{
  "secret": "{{your-shared-secret}}",
  "symbol": "{{ticker}}",
  "time": "{{timenow}}",
  "open": {{open}}, "high": {{high}}, "low": {{low}}, "close": {{close}}, "volume": {{volume}}
}
```

Minimal receiver (FastAPI, which `backend/` already uses):

```python
# webhook.py  (sketch; not included on purpose)
from fastapi import FastAPI, HTTPException, Request
import pandas as pd, os
from bot import Bot
from core.config import load_strategy

app = FastAPI()
bot = Bot(load_strategy("strategies/ibs_meanrev.yaml"), mode="alert", run_dir=...)

@app.post("/tv")
async def tv(req: Request):
    msg = await req.json()
    if msg.get("secret") != os.environ["TV_SECRET"]:
        raise HTTPException(403)
    row = pd.Series({k: float(msg[k]) for k in ("open", "high", "low", "close", "volume")})
    bot.on_new_bar(pd.Timestamp(msg["time"]), row)
    return {"ok": True}
```

Things to get right:
- TradingView only posts to ports 80/443, so you need a public HTTPS URL
  (a reverse proxy, or a tunnel like Cloudflare Tunnel / ngrok for testing).
- Check the shared secret on every request; webhooks are public endpoints.
- Fire the alert **once per bar close**, not "once per bar" (which fires intrabar).
- Deduplicate on `time`. TradingView retries, and a double-processed bar double-counts.
- Bot state lives in memory. Before relying on this, persist positions and reload
  them on restart (see "Known gaps" in the README).

---

## 2. Broker API (orders out)

**Hook:** `core/execution.py` → `LiveBroker`. Implement the four methods the
engine calls: `market_at_open`, `market_at_close`, `check_stop`, `check_target`.

Notes per broker:

| | Alpaca | Interactive Brokers |
|---|---|---|
| Python lib | `alpaca-py` | `ib_async` (successor to `ib_insync`) |
| Paper account | Yes, separate keys and base URL | Yes, separate login, port 7497 |
| Bracket orders | `OrderClass.BRACKET` (entry + stop + target) | Parent order + two child orders with OCA group |
| Fractional shares | Yes (not with brackets) | Limited |
| Gotcha | PDT rule under $25k for day trades | TWS/Gateway must be running and logged in |

How a live adapter should differ from the paper broker:
- **Place stops at the broker, not in Python.** Send a bracket/OCO order at entry.
  If your process dies, the broker-side stop still protects you. `check_stop`
  then just polls order status.
- **Reconcile on startup.** Read open positions and orders from the broker and
  refuse to start if they don't match the journal.
- **Use the paper endpoint first,** and run it alongside alert mode for a few weeks
  to compare paper fills with the backtest's assumed fills.
- **Keep a kill switch.** A file like `KILL` in the run folder that makes the loop
  flatten and exit is simpler and more reliable than anything clever.
- Keys go in environment variables or the macOS Keychain, never in the YAML or the repo.

---

## 3. Market data (bars in)

**Hook:** `bot.py` → `LiveFeed.bars()`. Yield `(timestamp, row)` where `row`
has `open, high, low, close, volume`, **once per completed bar**.

Options:
- **File-based (backtests):** any CSV with `timestamp,open,high,low,close,volume`.
  `core/data.load_csv` validates it (duplicates, NaN, high < low, etc.).
  The repo's `backend/datasource.py` can pull daily bars from yfinance/Coinbase;
  save them with `df.to_csv(...)` and point `--data` at the file.
- **Polling an API:** every N seconds ask for the latest bars, emit a bar only when
  a new one has *closed*. Alpaca's bars endpoint and IBKR `reqHistoricalData`
  with `keepUpToDate=True` both work.
- **Streaming:** websocket trade/bar streams (Alpaca, Polygon, Databento). Build
  bars yourself or subscribe to their bar channel.
- **TradingView webhook:** see section 1.

Things to get right:
- Never feed the bot a bar that is still forming. A signal computed on a
  half-finished bar is look-ahead in the live system.
- Use the same session definition as your backtest data (regular hours vs.
  extended hours change daily highs, lows and IBS).
- Timezones: store bar times in exchange time (America/New_York for US stocks)
  or UTC, consistently. `time_filter.session` compares against the bar timestamp.
- Adjusted vs. unadjusted prices: backtest on split/dividend-adjusted data,
  but size live orders on the real (unadjusted) price.
