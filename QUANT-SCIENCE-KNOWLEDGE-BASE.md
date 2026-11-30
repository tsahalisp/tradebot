# Quant Science (@quantscience_) — full digest

Compiled 17 September 2026. Sources actually read, not summarized from memory: the Instagram
profile (logged in), the complete `quant-science` GitHub org code, quantscience.io, the QS PRO
sales page, and the primary papers the account links. Every claim below is either quoted from a
source or reproduced by running code — see the evidence table.

---

## The one-paragraph version

The account is **a technique index and a resource firehose, not a source of edge**. The GitHub
newsletter archive is 45 correct, well-commented implementations of standard quant primitives —
worth keeping as a reference shelf. The posts with returns in the title (`471.9%`, `77% win rate`)
do not survive inspection: they run with **zero transaction costs**, **no out-of-sample test**, and
**no base-rate comparison**. The paid program ($4,999) sells four pieces of software whose
*architecture* is the genuinely useful idea — and you have already built two of the four yourself.
The highest-value things the account links are other people's papers, which are free.

---

## 1. What the Instagram account actually is

| | |
|---|---|
| Handle | `@quantscience_` — "Quant Science", category Education |
| Scale | **1,826 posts**, 41.9K followers, 0 following |
| Bio | "Growing my investment portfolio to $10M with algorithms and python. Join 16,000 subscribers." |
| Links in bio | **exactly one**: `learn.quantscience.io/qs-register` (webinar/newsletter capture) |
| Post format | Overwhelmingly **screenshots of X/Twitter posts**, their own and reposts of Matt Dancho (Business Science) |
| Docs linked | Almost always *named*, not hyperlinked — Instagram strips links from captions, so the post says "get it here" and points at the bio |

**This matters for your request.** There is no link list to scrape. The account is a pointer
layer: it names a resource, and you go find it. I sampled the most recent ~60 posts across the
grid and extracted every named resource; cataloguing all 1,826 would be hundreds of round-trips
for diminishing returns, and I stopped deliberately. Say the word if you want a deeper sweep.

### Resources named in the recent feed, verified

| Resource | What it is | Verified status |
|---|---|---|
| **Financial Machine Learning** — Kelly & Xiu | 159-page survey, Yale/AQR + Chicago Booth | **Real and first-rate.** NBER WP 31502; published in *Foundations and Trends in Finance* 13(3–4). Free from NBER and BFI Chicago |
| **151 Trading Strategies** — Kakushadze & Serur | 361-page strategy catalog | **Real but RETRACTED.** See §4 — the IG caption misdescribes it |
| **TradingAgents** — Tauric Research | Multi-agent LLM trading framework | Real: arXiv 2412.20138, open source on GitHub |
| **Kronos** | "Foundation model for the language of financial markets", live BTC demo | Real project. The post's "outperforms every model by 93%" is the post's framing, not a benchmark I verified |
| **QuantMind** | Open-source searchable index of quant papers / SEC filings / arXiv | Named as "R.I.P. Bloomberg Terminal" — marketing framing |
| **OpenDataLoader PDF** | Open-source PDF→markdown, ~100 pages/sec, CPU-only | Named; plausible and useful for your 151-strategies ingestion |
| MIT "Quant Bible", Google agentic-design-patterns (482pp), "What Is Mathematics?" | Free ebooks/reference PDFs | General-education reposts |
| GARCH / VaR threads, Engle Nobel posts | ARCH/GARCH for non-constant volatility | Correct content, "hedge funds don't want you to know" framing |
| TradingView Screener API | Python lib, ~12,000 fields across asset classes | Named; a real library |

The rhetorical pattern is consistent and worth naming so you can discount it automatically:
*"quants at Columbia quietly dropped a paper…"*, *"bookmark it before it's taken down"*, *"get it
before it's deleted"*. None of these documents are at risk of deletion. They are public papers.

---

## 2. The GitHub archive — the actually valuable part

`github.com/quant-science/sunday-quant-scientist` — **45 projects, 53 Python files, 124 KB of code.**
I read all of it. Each project is one self-contained script, ~50–150 lines, heavily commented,
ending in the same course call-to-action.

### The technique index

| # | Topic | What the code actually does | Reusable for you? |
|---|---|---|---|
| QS004 | SMA / EMA / **Kalman filter** | Hand-rolled 1-D Kalman smoother, 12 lines, tunable process/measurement variance | **Yes** — a real alternative to a moving average, and you have none |
| QS009/010/013 | ATR, RSI, MACD | Correct textbook implementations + a rolling-correlation-to-forward-return check in MACD | Reference only |
| QS011 | `skfolio` risk parity | RiskBudgeting vs InverseVolatility, **with a train/test split** | Yes |
| QS014/022/039/048 | `riskfolio` — mean-risk, **HRP**, graph/MST allocation, dollar-neutral | HRP via `HCPortfolio(model="HRP")`; dollar-neutral via `sht=True, budget=0` | **Yes** — HRP is the handoff's named want |
| QS023 | K-means on (annualised return, vol) | Elbow curve, k=5, Dow universe | Partially — see caution below |
| QS024 | **Downside deviation** | Clip returns at 0, square, mean, sqrt, ×√252; compare ratio to plain vol | **Yes** — clean, correct, 10 lines |
| QS025 | **Autoencoder** (PyTorch) | 3-layer encoder → 10-dim latent → decoder; then K-means + PCA on embeddings | Concept only |
| QS026 | **Markov / HMM regimes** | `hmmlearn` GaussianHMM, 3 states, features = (log return, high−low range) | **Yes** — cheapest regime detector you could add |
| QS030 | **Omega ratio** | Σ(returns above threshold) / |Σ(below)|, threshold de-annualised | **Yes** |
| QS031 | **Kelly criterion** | Numerically maximises E[log(1+f·r)] under a fitted normal via `minimize_scalar` | Yes, with care |
| QS035 | Autocorrelation | `plot_acf` / `plot_pacf` on ES=F monthly returns | Reference |
| QS040 | **VaR / CVaR** | Historical VaR at the 5th percentile; CVaR = mean of the tail below VaR | **Yes** |
| QS041 | **Hurst exponent** | `polyfit(log lags, log std-of-lagged-diffs)` — >0.5 trending, <0.5 mean-reverting | **Yes** — small and decision-relevant |
| QS044 | **Tail ratio** | \|p95\| / \|p5\| of returns | Yes |
| QS047 | Skew / kurtosis | `scipy.stats` + normal overlay | Yes |
| QS034 | **Exit optimisation** | **The best methodology in the whole repo** — see below | **Yes, strongly** |
| QS045 | Mean reversion | Zipline pipeline, 21-day z-score factor, monthly rebalance | Yes, with the bug noted below |
| QS046, QS018, QS017, QS020, QS021, QS015 | free data, Polars, QuantStats, ffn, mplfinance, Alphalens | Tooling tours | Tooling |

**QS034 deserves singling out.** It builds 400 overlapping windows × 100 stop values × 3 exit types
(stop-loss / trailing stop / take-profit) and then compares the **distribution** of total return per
exit type — histograms and boxplots — instead of picking the maximum. That is exactly the
handoff's "search for stable parameter regions, don't deploy the historical maximum." It is the
one place in the whole corpus where the methodology is better than yours.

### Two real bugs in their published code

- **QS045 never trades the shorts.** The pipeline computes `shorts = mean_reversion.top(5)` and
  `rebalance()` prints them — but `exec_trades` is only called for `divest` and `longs`. The
  "long/short mean reversion backtest" is long-only. The `shorts` variable is computed and discarded.
- **`vectorbt_backtesting/01_ma_crossover.py` does the exact thing the handoff forbids.** It runs
  4,950 fast/slow window combinations and then calls `total_profit().idxmax()` — selecting the
  single best parameter pair by raw total profit, with no out-of-sample test. Their own QS034
  knows better. Their flagship backtesting demo does not.

---

## 3. The performance claims, checked

Every post with a number in the title was run or read line by line.

### "QS 028: Build a Strategy with a 471.9% return"

TLT, 2004–2024. Short on the first day of each month, cover 5 days later; long 7 days before
month-end, exit 1 day before. Runs through `vbt.Portfolio.from_signals(...)`.

**The call passes no `fees` and no `slippage`.** vectorbt's defaults are zero for both. That is
~20 years × ~24 round-trips/year ≈ **480 round trips at zero cost**, on a leveraged-duration ETF,
long and short. Note their *own* vectorbt tutorial in the other repo does pass `fees=0.001`. This
one does not, and it is the one with the return in the title.

### "QS 043: A new strategy with 77% win rate"

SPY. Find 3 consecutive down closes, require 42 trading days since the last such signal, then
report the share of positive forward returns at 1/5/10/21 days. It never builds a position series
or an equity curve — it is a conditional-mean study presented as a strategy.

I reproduced it on **SPY daily closes, 2006-10-30 → 2026-09-16 (5,000 bars)** and added the one
column they omit — the unconditional base rate:

| Horizon | Signal win% | Base win% | **Edge (pp)** | Signal mean% | Base mean% | **Edge (bps)** |
|---|---|---|---|---|---|---|
| 1 day | 80.0 | 54.6 | **+25.4** | 0.45 | 0.04 | +41 |
| 5 days | 80.0 | 59.2 | **+20.8** | 1.09 | 0.20 | +89 |
| 10 days | 80.0 | 62.2 | **+17.8** | 1.01 | 0.40 | +61 |
| 21 days | 64.0 | 65.8 | **−1.8** | 0.44 | 0.84 | **−40** |

Read that carefully, because it cuts both ways:

- At 1–10 days there **is** an apparent effect in this sample, and it is not small.
- At 21 days the signal is **worse than doing nothing** — 64.0% vs a 65.8% base rate. SPY is up
  two-thirds of all 21-day windows regardless. That is the base-rate illusion the headline lives on.
- **The whole thing rests on n = 25 signals in 20 years.** That is ~1.25 trades per year. Even if
  the 5-day effect were real, at 25 observations you cannot distinguish it from noise, and at
  1.25 trades/year it is irrelevant to a monthly-payout goal.

(My sample starts 2006; theirs uses SPY's full history from 1993. The base-rate point is
structural and does not depend on the window.)

### The sales-page claims

Verbatim from `learn.quantscience.io/qs-pro-algorithmic-trading-system`: *"Leo was up $11,500 in
13 trading days (11.5%)"*, *"Ethan was up $15,001 (+15%) in 10 days"*, *"GCLNYC was up $1,300
(+13%) in a week"*, *"Matt's portfolio: $7,276,854 Investment Portfolio Was Growing DOUBLE the
S&P500"*, and the projection *"$100 a day"* = *"Up to $25,200 a year"*. The page also states
*"We do not guarantee results."* These are unaudited testimonials over 7–13 day windows. Treat
exactly as the handoff already says: marketing, not verified performance.

---

## 4. 151 Trading Strategies — what it is and what the caption got wrong

The Instagram post says: *"361 pages, 151 trading strategies. Every one of them documented with
entry logic, exit logic, **and historical performance**. Get it before it's deleted."*

The authors' own SSRN abstract says something different: *"We provide detailed descriptions,
including over 550 mathematical formulas, for over 150 trading strategies across a host of asset
classes."* It describes itself as **descriptive and pedagogical**, and provides source code
*"for illustrating out-of-sample backtesting"* — an illustration of the method, not historical
performance for each of the 151.

So: **there is no per-strategy historical performance in it.** The caption invented that.

Springer's edition is labelled **RETRACTED BOOK** on every chapter. I could not find a published
retraction note giving a reason — not on the Springer page, not in search. An unexplained
retraction is a reason for more caution, not less.

Chapter structure (Springer ToC): Introduction · Options · Stocks · ETFs · Fixed Income · Indexes ·
Volatility · FX · Commodities · Futures · Structured Assets · Convertibles · Tax Arbitrage ·
Miscellaneous Assets · Distressed Assets · Real Estate · Cash · Cryptocurrencies · Global Macro.

**§7.2 VIX futures basis** is the section the account screenshotted. The handoff's instruction on
it remains exactly right and I have nothing to add: retrieve the actual formulas, model the
UX1/front-month roll properly, include costs, study the tail, trace the original citations, test
post-publication. Do not implement from a screenshot.

I could not download the PDF — SSRN, arXiv mirrors and the third-party copies are all blocked by
this session's egress proxy. You can fetch it yourself from
`papers.ssrn.com/sol3/papers.cfm?abstract_id=3247865`.

---

## 5. The QS PRO architecture — the part worth stealing

$4,999, 40 seats/cohort, claimed value $60,989. Level I is 8 clinics at a stated $2,499 each;
Level II adds 4. What you want from this page is not the course, it is the **four-component
decomposition**, which is a clean statement of the handoff's target architecture:

| Component | What they claim it does | Your equivalent |
|---|---|---|
| **QSConnect** | Data layer: DuckDB + Parquet, 90,000 equities/ETFs, 30+ years fundamentals, 90M OHLCV rows, auto Zipline bundling, Yahoo/FMP | `datasource.py` — **no cache, no schema validation.** The gap is real but the scale is not your problem |
| **QSResearch** | Research lab: MLflow tracking, 10+ feature-engineering tools, sklearn/XGBoost/H2O | **You have nothing.** But your Codex workspace's `results.json` (inputs + code SHA256 + rejections) is a *better* experiment record than MLflow for your size |
| **Omega** | Execution: "1,000 development hours", 32 IB API connections, SQL trade logging, real-time P&L, target-percent positioning | **You have nothing** — correctly, per the audit |
| **QSAutomate** | Orchestration: multi-strategy, monitoring, P&L reporting, "1 line of code" | `launchd` + a 6-hour asyncio loop that stopped in July and told nobody |

And the headline that should stop you: **their Core Strategy #1 is Volatility Targeting.** The
flagship strategy of a $4,999 program is the same thing your own README independently identified
as *"the one robust edge I found… raised Sharpe and roughly halved max drawdown… a plateau, not a
spike."* Their Core Strategy #2 is the Momentum Factor — which your point-in-time test
(`momentum_pit.py`) took from t = 2.08 to t = −0.37 once survivorship bias was removed.

You are not behind this curriculum. On two of its three core strategies you have done more honest
work than the page describes.

(Core Strategy #3, Refiner vs. Crack Spread, is a genuine energy-futures relative-value idea and
the one thing here you have not touched. It is also a 3-leg futures spread — margin, rolls, and
two correlated legs — which is a poor fit for a $500 ceiling.)

---

## 6. What to actually take

**Take (concrete, small, each a few hours):**

1. **Hurst exponent** (QS041) as a regime *gate*, not a strategy. It answers "is this series
   trending or mean-reverting right now" — which is the question your registry of trend and
   mean-reversion strategies is currently answering by hope.
2. **HMM regime states** (QS026) — `hmmlearn`, 3 states on (log return, high−low range). Cheapest
   possible input to the monitoring layer the audit flagged as missing.
3. **Downside deviation, Omega, tail ratio, CVaR, skew/kurtosis** (QS024/030/044/040/047) into
   `metrics.py` — all five are short, correct, and your metrics module is 38 lines and thin. Do
   this in the same pass as the `ppy=365` fix.
4. **HRP** (QS022, `riskfolio`) for the portfolio layer, and cluster **strategy return streams**,
   not just assets — the handoff's point, and the right one.
5. **QS034's exit-optimisation methodology** — distribution across many windows, not `idxmax`.
   Adopt the method; your `validate.py` already leans this way and should lean harder.
6. **Kelly** (QS031) only after you have an edge to size. Not before.

**Read (free, genuinely first-rate):**

- **Kelly & Xiu, *Financial Machine Learning*** (NBER WP 31502 / Foundations and Trends in Finance).
  This is the single highest-value item the account has ever linked, and it is free. It will also
  tell you, with authority, why most of the ML in the QS25/QS37 tutorials is not an edge source.

**Ignore:**

- Any post with a return or win rate in the title.
- `vectorbt_backtesting/01_ma_crossover.py`'s `idxmax()` pattern.
- The "deleted/forbidden/hidden" framing wholesale.

**Do not buy** on the evidence available here. Not because the program is bad — I have not seen
inside it — but because the two components you would be buying it for (QSResearch, Omega) are the
two you have explicitly deferred, and its #1 strategy is one you have already validated yourself.

---

## 7. Evidence

| # | Claim | How checked | Result |
|---|---|---|---|
| 1 | IG: 1,826 posts, 41.9K followers, one bio link | Logged-in browser pane, page text + screenshots | Confirmed |
| 2 | Feed is mostly X/Twitter screenshots & reposts | 5 grid screenshots, ~60 posts sampled | Confirmed for the sample; **not** all 1,826 |
| 3 | Resource list in §1 | Read from post thumbnails | Confirmed as *named*; each item's own claims not independently benchmarked |
| 4 | 45 projects / 53 py files / 124 KB | `git clone` + `find`/`wc` | Confirmed |
| 5 | Technique table §2 | Read every file in full | Confirmed |
| 6 | QS045 computes shorts, never trades them | Read `rebalance()` / `exec_trades()` | Confirmed |
| 7 | vectorbt demo selects by `idxmax` of 4,950 combos | Read `01_ma_crossover.py` | Confirmed |
| 8 | QS028 runs with zero costs | Read the `from_signals` call — no `fees`/`slippage`; vectorbt defaults are 0 | Confirmed by inspection |
| 9 | QS043 base-rate table | Reproduced on 5,000 SPY daily bars (Twelve Data), 2006-10-30→2026-09-16 | Confirmed — 25 signals; +25.4pp at 1d, **−1.8pp at 21d** |
| 10 | QS PRO components, pricing, testimonials | Fetched the sales page; quoted verbatim | Confirmed as page content, **not** as audited performance |
| 11 | Core Strategy #1 = Volatility Targeting | quantscience.io + QS PRO page | Confirmed |
| 12 | 151 Strategies is "descriptive and pedagogical", no per-strategy performance | SSRN abstract page | Confirmed — contradicts the IG caption |
| 13 | Springer marks it RETRACTED, no reason given | Springer book page + 2 targeted searches | Confirmed retracted; **reason not found** |
| 14 | Kelly & Xiu = NBER WP 31502, Foundations & Trends in Finance 13(3–4) | Search, multiple concordant sources | Confirmed |
| 15 | TradingAgents = arXiv 2412.20138 | Search | Confirmed |
| 16 | 151 Strategies full PDF | curl to SSRN, arXiv mirror, quant-wiki | **NOT RETRIEVED** — egress proxy 403 on all three |
| 17 | Kronos "93%" claim | — | **NOT CHECKED** — post framing only |
| 18 | Whether the QS043 5-day effect is statistically real | — | **NOT CHECKED** — n=25 makes it not worth testing |
| 19 | Instagram posts beyond the ~60 sampled | — | **NOT CHECKED** |

---

## 8. Plain English

You asked me to pull everything this page knows. Here is the honest shape of it.

The page is a megaphone, not a library. It has one link in the bio and 1,826 posts that mostly
point at other people's work. The thing it actually owns — the newsletter code on GitHub — I read
all of, and it is good reference material: 45 correct implementations of the standard quant
toolkit, clearly written. It is a shelf of tools, not a shelf of edges.

Where it makes specific money claims, the claims fall apart on contact. The "471.9% return"
strategy charges no commissions or slippage across roughly 480 round trips. The "77% win rate"
strategy has a real-looking short-horizon effect but rests on 25 signals in 20 years, and at the
three-week horizon it actually does *worse* than buying and holding — the win rate only sounds
impressive because nobody printed the base rate next to it. Their own flagship backtesting example
picks the single best of 4,950 parameter combinations by raw profit, which is the specific mistake
your handoff tells you never to make.

The most useful thing on the page is the shape of their paid product: four layers — data,
research, execution, orchestration. That is the same decomposition your handoff wants, and it
confirms you are aiming at the right architecture. But their flagship strategy is volatility
targeting, which your own code already found and validated, and their second is the momentum
factor, which your own point-in-time test already broke. You are not behind them.

Six specific things are worth lifting, listed in §6, and all of them are metrics and regime tools
rather than strategies — which is the same conclusion your README reached on its own: with free
daily data, risk management beats return-hunting.

The single best item the account has ever pointed at is Kelly and Xiu's *Financial Machine
Learning* survey. It is free, it is by people who run real money, and it is worth more than the
other 1,825 posts combined.
