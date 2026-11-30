# Instagram saved posts — digest (v2, deep pass)

17 September 2026. Read from Peter's logged-in account, `@peter_tsahalis` → Saved → All posts.
Supersedes the v1 digest.

**Coverage:** 60 post IDs inventoried; **43 opened and read in full**. I stopped going back at
~12 August 2026 because the trading signal had clearly run out — by late August the saves are music,
sneakers, fitness and general AI. I skipped nine 2025-era saves (`DV*`/`DW*`/`DX*`/`DY*`/`DZ*`
shortcodes) for the same reason.

**The video limit:** still no audio or video. It barely mattered — see §2.

---

## 1. The finding: one account is worth all the others combined

`mirkovicdev` — **Antonije Mirkovic**, MSc Mathematics and Physics, 305K followers. He sells a
course (QuantFrame), but the two pinned posts on his profile are **fully readable carousels that
need no comment, no DM and no purchase**, and between them they are the best free quant-learning
artifact in this whole research thread.

### 1a. Four repositories — all verified to exist

The caption says "comment REPO." You don't need to; the carousel names all four.

| # | Repo | What it is |
|---|---|---|
| 1 | [`wilsonfreitas/awesome-quant`](https://github.com/wilsonfreitas/awesome-quant) | The master list. ~150 free tools, libraries and resources for quants, by category |
| 2 | [`LechGrzelak/Computational-Finance-Course`](https://github.com/LechGrzelak/Computational-Finance-Course) | **A full university course, free.** 14 lectures, each with YouTube video + PDF notes + Python code. Based on Oosterlee & Grzelak, *Mathematical Modeling and Computation in Finance* (World Scientific, 2019) |
| 3 | [`stefan-jansen/machine-learning-for-trading`](https://github.com/stefan-jansen/machine-learning-for-trading) | Code for the book, 3rd ed. 150+ runnable notebooks: sourcing data → alpha factor research → backtesting → deep learning |
| 4 | [`cantaro86/Financial-Models-Numerical-Methods`](https://github.com/cantaro86/Financial-Models-Numerical-Methods) | Interactive notebooks on the maths behind derivatives pricing: Black-Scholes, SDEs, Merton and Heston jump models, vol calibration, the Kalman filter, American options |

Grzelak's lecture list, from the screenshot: asset classes → stock/options/stochastics → option
pricing and simulation in Python → implied volatility → jump processes → affine jump diffusion →
stochastic volatility models → Fourier transformation for option pricing → Monte Carlo → Monte
Carlo for Heston → hedging and Monte Carlo Greeks → forward-start options and Bates → exotics →
summary.

Also visible on the ML-for-Trading slide, and directly relevant to you: **MFE/MAE** — Maximum
Favorable / Adverse Excursion, introduced by John Sweeney in *Campaign Trading* (1996). Your
handoff lists MAE/MFE in its metrics section and your `metrics.py` doesn't have them.

### 1b. A nine-stage quant maths roadmap, with the reasoning

The second pinned post. Also fully readable. This is the one to actually use — you're a finance
major at Moore aiming at quant, and this is the gap map.

| Stage | Sources | The line worth keeping | Time |
|---|---|---|---|
| **0. Foundations** | Simmons, *Precalculus Mathematics in a Nutshell*; Paul's Online Math Notes | "None of it is hard, it just has to be automatic" | weeks–months |
| **1. Calculus** | Stewart, *Early Transcendentals*; MIT OCW 18.01 + 18.02 | "**Itô's lemma is a second-order Taylor expansion. Delta and gamma are the first two terms. Newton's method is the first.**" | 3–4 mo |
| **2. Linear Algebra** | Strang, *Introduction to Linear Algebra* 5e; MIT OCW 18.06 | "Least squares is a projection and PCA is an eigendecomposition." **Do it before probability — covariance doesn't mean anything without it** | 2–3 mo |
| **3. Probability** | Blitzstein & Hwang, *Introduction to Probability* 2e; Harvard Stat 110. **For interviews: Xinfeng Zhou, *A Practical Guide to Quantitative Finance Interviews* (the green book)** | "Overlearn conditional expectation. E[X\|Y] is not a formula, it's a projection" | — |
| **4. Statistical Inference** | Wasserman, *All of Statistics*; McElreath, *Statistical Rethinking* 2e; Särkkä, *Bayesian Filtering and Smoothing* | "**Two hundred monthly returns, not two hundred thousand ticks, and shrinkage is what keeps you from trading noise**" | 3–4 mo |
| **5. Computational Methods** | Süli & Mayers, *An Introduction to Numerical Analysis*; Glasserman, *Monte Carlo Methods in Financial Engineering* | "Never invert a matrix, solve the system instead. Check the condition number — a result that looks wrong is usually conditioning rather than a bug." **Do this before stochastic calculus** | 2–3 mo |
| **6. Optimization** | Nocedal & Wright, *Numerical Optimization* 2e; Boyd & Vandenberghe, *Convex Optimization* | "**Mean-variance optimization is a quadratic program, and the reason it produces insane weights is that the covariance matrix was estimated, not handed to you**" | 1–2 mo |
| **7. Stochastic Processes** | Tsay, *Analysis of Financial Time Series* 3e; Shreve, *Stochastic Calculus for Finance II*; Björk, *Arbitrage Theory in Continuous Time* 2e | "Measure theory is the second pass through this, not the prerequisite" | 4–6 mo |
| **8. Pricing & the Vol Surface** | Gatheral, *The Volatility Surface*; Bergomi, *Stochastic Volatility Modeling* | "Black-Scholes is not the destination, it's the reference point… every model after it is a different way of being wrong more usefully" | 2–3 mo |

Two of these land directly on work you've already done. **Stage 6** explains exactly why your
`autoportfolio` equal-weighting and any future mean-variance step will misbehave — and why HRP
(which sidesteps inverting an estimated covariance matrix) is the right instinct. **Stage 4** is
the statistical argument for the sample-size discipline your ES and gamma screens already apply.

And the green book (Stage 3) is the standard prep text for the SIG-style assessments you're
pointed at.

---

## 2. What the saved folder is, measured over 43 posts

| Genre | Count | Information content |
|---|---|---|
| **Comment-to-unlock funnels** | 14 | The caption is the whole public payload |
| Off-topic (music, sneakers, fitness, sports, real estate, general AI, SWE) | 13 | — |
| `quantscience_` carousels | 8 | Covered in the previous knowledge base |
| Career / recruiting | 4 | Relevant to you, not to the bot |
| **Genuinely substantive** | 4 | mirkovicdev, quantpad ×2, Scrapling |

**The video limit cost almost nothing.** The audio in a comment-gated Reel is the pitch, not the
method. The two posts that carried real content — mirkovicdev's carousels — carried it as *text in
images*, which I can read. That's the tell for which accounts are worth your time: the ones whose
substance survives being written down.

**What I did not do:** comment any unlock keyword. That posts publicly as you. For mirkovicdev it's
unnecessary — the carousel names everything and I've verified all four repos.

---

## 3. Second pass — the flagged accounts, checked

| Account | Who | Verdict |
|---|---|---|
| **`mirkovicdev`** | Antonije Mirkovic, MSc Maths & Physics, 305K. Sells QuantFrame | **Follow.** Pinned posts are free and excellent. HFTENGINE (below) is genuinely open |
| **`deltatrendtrading`** | **Thomas Skinner**, Columbia, founder of QuantPad, 117K | **Legit founder account.** Product is paid; see §4 |
| **`nickelninjatrades`** | Nick Ireland, 23.8K. "7+ Years Day Trading… I Help Traders Master Options with Gamma Exposure" | **Not a research lead** — see below |
| **`not.a.lil.fish`** | "Lil Fish", "AI pioneer", "I teach traders to build ai systems", joinoceanfrontai.com | **Skip** — see below |
| `jackroberts___` | Claude Skills + dev tooling | One real find: Scrapling (§5) |
| `luke.stne` | Quant recruiting content | Career-track lead (§5) |
| `lucas_lalk`, `gobi_automates`, `quantbryan`, `jamesmbuilds`, `angus.sewell`, `kai.codess`, `ayoships` | Funnels / general dev / AI | Nothing |

### `nickelninjatrades` — closer to your thesis than anyone, and still not usable

His profile and grid: *"Gamma Levels, EMAs, Volume, PA Candlesticks, Gamma Exposure System"*,
*"Why I stopped trading price action"*, *"One ticker, one strategy, one timeframe."* Highlights are
**Wins 💰 / My story / Client Wins**.

So: gamma levels combined with EMAs, volume and candlestick reading, taught through a coaching
funnel. The *concept* is the same family as your parked GEX screen. The *method* is discretionary —
"gamma levels plus price action plus judgement" has no falsifiable rule in it, which means there is
nothing to backtest and nothing to reject.

You already ran the rigorous version: 18 negative-GEX days out of 495 sessions, +$2,817.50 against
−$41,745.00 on the rest, longest gap 321 days, two of four qualifying months negative. That is more
evidence than this account will ever give you, and you already wrote down the right conclusion.
**Leave it parked.**

### `not.a.lil.fish` — the one good line doesn't redeem it

Its caption *"Information without implementation is entertainment"* is a good line, and a commenter
made a genuinely sharp point about sample length (below). But the profile is an AI-mentorship funnel
— highlights are **Free Value / Ai Mentorship / Testimonials ($1,324)** — and the grid includes a
post captioned **BINARY**. Binary options plus a mentorship funnel is where I'd stop.

---

## 4. QuantPad — still the one product lead

`quantpad.ai`, by Thomas Skinner (Columbia). Claims: 40+ futures markets, 8,000+ US equities, full
OPRA equity + CME futures options chains, OHLCV from 1-second to monthly, tick trades, L1 quotes,
**L2 order-book depth**, FRED + EDGAR. Futures history ~16 years; US equities trades only 12 months.
`import quantpad_data`, REST API, and **MCP integration with Claude Code**.

Relevant because your silver-data question is open, the Databento question is unanswered, and CME
futures options + L2 depth with 16 years of history is exactly the shape of what the ES/MES work
needs.

**Pricing still unknown** — their `/pricing` page 404s. The homepage says only *"Every paid plan
includes a monthly usage allowance"* with top-ups *"at provider cost — no markup."* Not free. Get a
real quote before it enters the $500 ledger.

The endorsement worth more than the ad, from their own comments:

> "You've made it a 5-minute job to take an 'influencer' strategy transcript, optimise it in-sample,
> clean test it OOS, and then (usually) discard it." — `saucebook56`

---

## 5. Everything else worth keeping

**[`mirkovicdev/HFTENGINE`](https://github.com/mirkovicdev/HFTENGINE)** (carried over from v1, still
the best single artifact): replays real Binance order-book data tick by tick, models queue position
and latency. Measured, from a 25-minute BTCUSDT session: spread is one tick **99.7%** of the time;
retail 0.02% maker fee = **154 ticks per fill**; **24%** of post-only orders rejected in flight from
a European laptop; **no P&L shown, deliberately**. Its upstream,
[`nkaz001/hftbacktest`](https://github.com/nkaz001/hftbacktest), is the mature free event-driven
simulator your architecture diagram has an empty box for.

**[Scrapling](https://github.com/D4Vinci/Scrapling)** (`D4Vinci/Scrapling`) — adaptive Python
scraping framework with **self-healing selectors**: when a page's layout changes, it re-finds the
element instead of breaking. Verified real. Directly applicable to two brittle spots in your repo:
`universe.py` parses Wikipedia's S&P 500 change-log tables by column-name guessing, and
`screener.py` parses House Clerk PTR PDFs. Both break silently when the source moves.

**Quant recruiting** (`luke.stne`) — offers "24 niche quant firms, 10 email templates, and the
automated method." Comment-gated. Career-track, not bot-track, but it's the one saved post aimed at
something you're actually doing this year.

### Comments that beat their posts

> "Set it to live and see how fast it decays. People don't seem to understand that all these
> publications are **PUBLIC**. Which means quant funds have made sure they will decay. Papers are
> great for research and finding ideas for your own thesis but will never work live on their own."
> — `ramijz`, on a "build a trading bot with AI" post

> "Doesn't exist a 'magic' number of minimum data… if you are trying a model that tries to discover
> an edge about microstructure, 10 years is probably too much time, because 10 years ago HFTs had
> another way to work than today!" — `brunodanielborges`

> "Engle was responsible for **ARCH**. It was **Bollerslev** who generalized it to GARCH."
> — `jordan_fraserr`, correcting a `quantscience_` post

---

## 6. What to actually do

1. **Clone the four repos.** Zero cost, zero risk. `Computational-Finance-Course` and
   `Financial-Models-Numerical-Methods` are the two that close gaps you actually have.
2. **Add MFE/MAE to `metrics.py`** in the same pass as the `ppy=365` fix. Sweeney's definitions are
   two lines each and your handoff already asks for them.
3. **Print the roadmap.** Stages 2→3→4 in that order is the specific correction to a
   finance-major's default path, and stage 6 tells you why your portfolio layer will misbehave
   before you build it.
4. **Price QuantPad.** One email. It either fits the $50 research cap or it doesn't.
5. **Consider Scrapling** for `universe.py` — but only after the P0 defects, and only if the
   Wikipedia parse has actually broken on you.
6. **Do not** un-park the gamma work on the strength of two Reels.

---

## 7. Evidence

| # | Claim | How checked | Result |
|---|---|---|---|
| 1 | 60 IDs inventoried, 43 read in full | Scroll+read_page passes; navigate+get_page_text per post | Confirmed |
| 2 | Signal runs out by mid-August | The 43 read, in date order | Confirmed for this sample |
| 3 | Genre counts (§2) | The 43 read | Confirmed |
| 4 | Four repos named in mirkovicdev's carousel | Clicked through all 6 slides, screenshotted each | Confirmed — no comment needed |
| 5 | All four repos exist | `git ls-remote` on each | **Confirmed — 4/4 EXISTS** |
| 6 | Grzelak = full course, 14 lectures, video+PDF+code | Read the repo README shown in the slide | Confirmed as shown in-image |
| 7 | Nine-stage roadmap, books and quotes | Clicked through all 9 slides, screenshotted each | Confirmed — quotes transcribed from the images |
| 8 | HFTENGINE numbers | `git clone` + README (v1) | Confirmed |
| 9 | Scrapling is real | Search; `D4Vinci/Scrapling` | Confirmed |
| 10 | nickelninjatrades = discretionary + coaching | Profile bio, highlights, grid text | Confirmed from profile; **individual posts not read** |
| 11 | not.a.lil.fish = mentorship funnel, BINARY post | Profile bio, highlights, grid | Confirmed from profile |
| 12 | deltatrendtrading = Thomas Skinner, Columbia, QuantPad founder | Profile bio | Confirmed as self-described; **credentials not independently verified** |
| 13 | QuantPad pricing | `/pricing` fetch | **NOT RETRIEVED — 404** |
| 14 | Star counts / activity of the four repos | — | **NOT CHECKED** — existence only |
| 15 | Spoken content of any Reel | — | **NOT ACCESSIBLE** |
| 16 | The ~17 posts past the 43 read + the `Audio` collection | — | **NOT CHECKED** |
| 17 | Any comment-gated DM payload | — | **NOT OBTAINED** — commenting posts publicly as you |
| 18 | Whether the roadmap's time estimates are realistic | — | **NOT ASSESSED** — they are his |

---

## 8. Plain English

Going deeper paid off once, and it paid off big.

Forty-three of your saved posts, and thirty-nine of them are funnels, off-topic, or things you
already have. Fourteen are the same trick — a talking head telling you to comment a keyword so a bot
can DM you a link. Not hearing the audio cost me nothing there, because the audio is the pitch.

But `mirkovicdev` is different. He sells a course like everyone else, and his two pinned posts are
still the most valuable free thing I've found across all three of these research passes: four GitHub
repositories that between them are a real quant education — including Lech Grzelak's fourteen-lecture
computational finance course with videos, notes and Python for every topic — and a nine-stage maths
roadmap that says not just what to read but what order and why. I read both carousels slide by slide
without commenting on anything, and I checked all four repos exist. They do.

Two lines from that roadmap are worth the whole exercise. "Itô's lemma is a second-order Taylor
expansion; delta and gamma are the first two terms." And: mean-variance optimization produces insane
weights because the covariance matrix was estimated, not handed to you — which is the reason your
instinct toward HRP is right, explained properly.

The one account closest to your own research, `nickelninjatrades`, trades gamma exposure for a
living and teaches it. But his method is gamma levels plus moving averages plus candlesticks plus
judgement, sold through a coaching funnel, and there is no rule in it you could test or reject. You
already ran the falsifiable version and got a real answer. He can't give you a better one.

