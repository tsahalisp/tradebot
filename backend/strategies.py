"""Strategy interface: f(closes, **params) -> position series (0=flat, 1=long).
Both below are PLACEHOLDERS to exercise the harness — replace with your real edge.
No look-ahead: position[i] uses only data through bar i; the backtester realizes it
into bar i+1's return.
"""
import statistics


def _sma(values, n):
    out, s = [None] * len(values), 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def sma_cross(closes, fast=10, slow=30):
    f, s = _sma(closes, int(fast)), _sma(closes, int(slow))
    pos = [0] * len(closes)
    for i in range(len(closes)):
        if f[i] is not None and s[i] is not None:
            pos[i] = 1 if f[i] > s[i] else 0
    return pos


def zscore_meanrev(closes, n=20, entry=-1.0, exit=0.0):
    n = int(n); pos = [0] * len(closes)
    for i in range(len(closes)):
        if i >= n:
            w = closes[i - n + 1:i + 1]
            m, sd = statistics.mean(w), statistics.pstdev(w)
            z = (closes[i] - m) / sd if sd > 0 else 0.0
            prev = pos[i - 1]
            if prev == 0 and z <= entry:
                pos[i] = 1
            elif prev == 1 and z >= exit:
                pos[i] = 0
            else:
                pos[i] = prev
    return pos


REGISTRY = {"sma_cross": sma_cross, "zscore_meanrev": zscore_meanrev}


def buy_hold(closes, **kw):
    """Own it and wait. The benchmark every active strategy must beat."""
    return [1] * len(closes)


REGISTRY["buy_hold"] = buy_hold

# What each strategy TEACHES — used by the professor layer to turn a backtest into a lesson.
META = {
    "buy_hold": {
        "school": "Passive indexing / compounding",
        "champions": "Jack Bogle (index funds), Warren Buffett (\"buy wonderful companies, hold\")",
        "idea": "Capture the market's long-run upward drift at near-zero cost; let compounding work.",
        "works_when": "Over long horizons in growing markets; it is the hardest baseline to beat after fees.",
        "fails_when": "Deep, long drawdowns test your stomach — you eat the full fall.",
        "diy": "Buy a low-cost broad index (e.g., an S&P 500 fund), add regularly, hold for years, ignore noise.",
        "horizon": "Long term",
    },
    "sma_cross": {
        "school": "Trend following (technical)",
        "champions": "Jesse Livermore, Richard Donchian, the Turtles (managed-futures trend)",
        "idea": "Ride sustained moves: go long when a fast average crosses above a slow average, step aside when it crosses below.",
        "works_when": "Strong, persistent trends — it cuts losers and lets winners run.",
        "fails_when": "Choppy, sideways markets — it whipsaws, paying fees on false signals.",
        "diy": "Plot a 50-day vs 200-day moving average (the \"golden/death cross\"); hold while fast>slow, reduce when fast<slow.",
        "horizon": "Medium term (swing/position)",
    },
    "zscore_meanrev": {
        "school": "Mean reversion (statistical)",
        "champions": "Ed Thorp, statistical-arbitrage desks",
        "idea": "Prices overshoot then snap back: buy when price is unusually far below its recent average (low z-score), exit as it normalizes.",
        "works_when": "Range-bound, liquid markets where extremes revert.",
        "fails_when": "Strong trends or regime breaks — 'cheap' keeps getting cheaper.",
        "diy": "Measure how many standard deviations price sits from its 20-day average; nibble on big negative deviations, trim back near the mean. Always cap risk.",
        "horizon": "Short term",
    },
}


def ts_momentum(closes, lookback=126):
    """Time-series momentum: long while the trailing-`lookback` return is positive."""
    lookback = int(lookback); pos = [0] * len(closes)
    for i in range(len(closes)):
        if i >= lookback:
            pos[i] = 1 if closes[i] > closes[i - lookback] else 0
    return pos


def donchian(closes, n=20, exit_n=10):
    """Turtle breakout: buy an n-day high, exit on an exit_n-day low."""
    n, exit_n = int(n), int(exit_n); pos = [0] * len(closes)
    for i in range(len(closes)):
        if i < n:
            continue
        prior_high = max(closes[i - n:i]); prior_low = min(closes[i - exit_n:i])
        prev = pos[i - 1]
        if prev == 0 and closes[i] > prior_high:
            pos[i] = 1
        elif prev == 1 and closes[i] < prior_low:
            pos[i] = 0
        else:
            pos[i] = prev
    return pos


def sma200_filter(closes, n=200):
    """Faber trend filter: hold while price is above its long-term average, else cash."""
    s = _sma(closes, int(n)); pos = [0] * len(closes)
    for i in range(len(closes)):
        if s[i] is not None:
            pos[i] = 1 if closes[i] > s[i] else 0
    return pos


REGISTRY.update({"ts_momentum": ts_momentum, "donchian": donchian, "sma200_filter": sma200_filter})

META.update({
    "ts_momentum": {
        "school": "Time-series momentum (the momentum factor)",
        "champions": "Jegadeesh & Titman (academic), Cliff Asness / AQR (practitioner)",
        "idea": "Buy what has been rising over the past 6-12 months; on average, momentum persists.",
        "works_when": "Trending markets, and broadly across many assets and eras.",
        "fails_when": "Sharp V-reversals and crashes ('momentum crashes').",
        "diy": "Stay long while the 6-month return is positive; step aside when it turns negative.",
        "horizon": "Medium/long term",
    },
    "donchian": {
        "school": "Breakout trend-following (the Turtles)",
        "champions": "Richard Donchian; Richard Dennis & the Turtle Traders",
        "idea": "Buy a fresh N-day high (a breakout), exit on an M-day low; ride the move that follows.",
        "works_when": "Clean breakouts that keep running.",
        "fails_when": "Choppy ranges that fake breakouts then reverse (whipsaw).",
        "diy": "Buy when price closes above its 20-day high; sell when it closes below its 10-day low.",
        "horizon": "Medium term",
    },
    "sma200_filter": {
        "school": "Trend-filtered holding / tactical risk management",
        "champions": "Meb Faber ('A Quantitative Approach to Tactical Asset Allocation')",
        "idea": "Hold while price is above its 200-day average; move to cash when below - similar upside, far smaller drawdowns.",
        "works_when": "Avoiding the worst of bear markets (cuts drawdown).",
        "fails_when": "Whipsaws near the average; lags sharp V-recoveries.",
        "diy": "Stay invested while price > 200-day MA; sell to cash when it breaks below; buy back when it reclaims.",
        "horizon": "Long term (risk-managed)",
    },
})


def seasonal_lowvol(closes, dates=None, volume=None, vol_lookback=20, vol_mult=1.1, **params):
    """Turn-of-year seasonality, gated by a calm-volatility regime + a volume
    'reflection' spike. Long only inside ~Dec 18 -> Jan 5 when trailing vol sits
    below its 1-year baseline and volume confirms; flat otherwise. No look-ahead:
    every input at bar i uses only data through bar i.
    """
    import statistics
    n = len(closes)
    pos = [0] * n
    if not dates or n < 30:
        return pos
    vl = int(vol_lookback)
    rets = [0.0] * n
    for i in range(1, n):
        rets[i] = (closes[i] / closes[i - 1] - 1.0) if closes[i - 1] else 0.0

    def in_window(d):
        try:
            mo, da = int(d[5:7]), int(d[8:10])
        except Exception:
            return False
        return (mo == 12 and da >= 18) or (mo == 1 and da <= 5)

    for i in range(n):
        if not (dates[i] and in_window(dates[i])):
            continue
        if i < vl + 5:
            continue
        cur_vol = statistics.pstdev(rets[i - vl + 1:i + 1])
        hist = rets[max(1, i - 252):i + 1]
        base_vol = statistics.pstdev(hist) if len(hist) > 5 else cur_vol
        calm = cur_vol <= base_vol
        vol_ok = True
        if volume and i >= vl:
            avg_v = sum(volume[i - vl + 1:i + 1]) / vl
            vol_ok = (volume[i] >= float(vol_mult) * avg_v) if avg_v > 0 else True
        pos[i] = 1 if (calm and vol_ok) else 0
    return pos


REGISTRY["seasonal_lowvol"] = seasonal_lowvol

META["seasonal_lowvol"] = {
    "school": "Calendar seasonality + volatility-regime filter",
    "champions": "Rozeff & Kinney (turn-of-year effect); Haugen & Baker (low-volatility anomaly)",
    "idea": "Lean long only into the turn-of-year window, and only when the tape is calm and volume confirms a turning point - two documented effects stacked.",
    "works_when": "Quiet Decembers with a tax-loss-reversal / Santa-rally drift.",
    "fails_when": "Crowding and alpha decay: the January effect has weakened for decades as it became famous. High-vol year-ends break it.",
    "diy": "In the last two weeks of December, if the market has been calm and volume ticks up, a small long into early January has historically had a mild edge - but confirm it still exists out-of-sample before trusting it.",
    "horizon": "Short term (seasonal window)",
}


def vol_target(closes, target=0.12, cap=1.5, lookback=20, **params):
    """Volatility targeting (Moreira-Muir): scale exposure inversely to recent
    realized volatility so risk stays roughly constant. Continuous position in
    [0, cap] - the first fractional-position strategy. De-levers into high-vol
    regimes (which tend to precede drawdowns) and re-risks when the tape is calm.
    Uses only data through bar i (realized vol from the trailing `lookback`).
    """
    import statistics
    import math
    n = len(closes)
    pos = [0.0] * n
    lb = int(lookback)
    rets = [0.0] * n
    for i in range(1, n):
        rets[i] = (closes[i] / closes[i - 1] - 1.0) if closes[i - 1] else 0.0
    for i in range(n):
        if i < lb:
            continue
        rv = statistics.pstdev(rets[i - lb + 1:i + 1]) * math.sqrt(252)
        pos[i] = min(float(cap), float(target) / rv) if rv > 0 else float(cap)
    return pos


REGISTRY["vol_target"] = vol_target

META["vol_target"] = {
    "school": "Volatility targeting / risk management (managed volatility)",
    "champions": "Moreira & Muir ('Volatility-Managed Portfolios'); risk-parity desks (AQR, Bridgewater)",
    "idea": "Keep RISK constant instead of dollars constant: hold more when the tape is calm, less when it is stormy. High volatility clusters and tends to precede weak returns, so de-levering into it lifts risk-adjusted return.",
    "works_when": "Almost everywhere as a risk overlay - it raises Sharpe and roughly halves drawdowns, most of all on volatile assets.",
    "fails_when": "It gives up some raw return in exchange (you are not always fully invested), and it whipsaws exposure if vol is noisy. Not an alpha source - a risk manager.",
    "diy": "Estimate recent volatility (e.g., 20-day). If it is above your target, size down; if below, size up (to a cap). Rebalance the exposure as vol changes.",
    "horizon": "Any (overlay on a long position)",
}
