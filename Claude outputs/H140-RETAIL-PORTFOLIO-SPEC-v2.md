# H140 v2 — Does a fixed ten-sleeve portfolio of public intraday structures meet preregistered criteria on ES?

**Status: REGISTERED, AWAITING SIGN-OFF. NOT RUN.**
v1 drafted 2026-09-21. v2 same day, after external review. Nothing may change
after sign-off.

## What changed from v1, and why

v1 was reviewed by an independent model. Six objections, all sustained. The
title changed too: v1 asked whether *diversification works*, which ten sleeves
cannot answer. v2 asks whether *this fixed portfolio meets its criteria on this
period*, which they can.

| # | Objection | Disposition |
|---|---|---|
| 1 | The `S̄/√ρ̄` cap assumes equal sleeve volatility and that future sleeves preserve `S̄` and `ρ̄`; ten sleeves establish neither | **Sustained.** G5 demoted from gate to conditional diagnostic. See §6 |
| 2 | The holdout is not untouched — prior ES research used these dates | **Sustained.** Exposure documented in §2; strongest claim reserved for forward-only data |
| 3 | Rules underspecified; sleeves 4 and 10 substantially overlap | **Sustained.** All rules frozen in §4; 4 and 10 merged, replaced; independence now measured, not claimed |
| 4 | G3 has no capital definition, so "beats SPY total return" is irreproducible | **Sustained.** Frozen in §5.G3 |
| 5 | A calibration control should require *reproduction*, not a negative result | **Sustained.** Now an exact-match reproduction of H133-ES. §5.G0 |
| 6 | `√(2 ln N)` is a heuristic, not a calibrated test; it specifies no false-positive rate | **Sustained.** Replaced by Deflated Sharpe Ratio as the gate; the heuristic is reported as disclosed sensitivity. §5.G2 |

One correction I owe on the record: I told Peter that H136's family had "no N"
at which diversification succeeds. That was overreach for exactly the reason in
objection 1. The corrected statement is conditional and appears in §6.

---

## 1. Question

> Does the fixed ten-sleeve equal-weight portfolio specified in §4 meet the
> preregistered criteria in §5, on the evaluation period defined in §3?

A FAIL rejects **this portfolio under these rules on this period.** It does not
establish that public intraday structures in general are futile, and the
document may not be cited as if it did.

A PASS supports forward-only paper testing and nothing further. Its evidential
strength is limited by §2.

## 2. Prior exposure of the evaluation data — stated, not waved away

The evaluation period is **not untouched.** Honest inventory:

| Prior work | What it saw | Overlaps the holdout? |
|---|---|---|
| H133-ES (ORB) | full 2010-2026, 4 registered gates + 9 neighbourhood cells | **Yes, entirely** |
| Gamma screen | 495 ES sessions | Partly |
| Volume-profile feasibility + tick validation | 4,049 sessions descriptive; 62 sessions print-level | **Yes** |
| Engine calibration (SPY buy-and-hold) | same window | Yes |

Consequences, accepted in advance:

- **Sleeve 1 is contaminated by construction.** It is the H133-ES structure and
  its result over this period is already known. It is retained only as the
  reproduction control (§5.G0) and is included in the portfolio because removing
  it after knowing it fails would itself be a selection choice.
- The holdout is a **quasi-holdout**: previously examined historical data, not
  virgin data. The word "confirmed" is not available to this run.
- **The only genuinely untouched data is forward.** §7 therefore makes
  forward-only evaluation the real confirmation and this run a screen.
- **The sleeve list is itself a selected sample.** These ten are famous, and
  famous means published, which means they survived someone's selection. That
  biases results *upward*, which makes a FAIL more credible than a PASS.

## 3. Data, engine, evaluation period

| | |
|---|---|
| Bars | `~/polytail/firm/data/es_1m_continuous_v.csv` — 1,608,271 audited 1-min bars with volume, 2010-06-08 .. 2026-09-18, 66 rolls, 0 ties, 0 duplicate timestamps |
| Volume column validation | print-vs-bar volume agreement, median relative error 0.0, max 6.7e-06 — **on 62 of 4,049 sessions only.** Sleeves 2 and 10 depend on volume and inherit that limitation |
| Session eligibility | `orb.sessions()` unchanged — scheduled early closes, missing minutes, missing previous close, contract-roll sessions excluded |
| Session window | RTH, minutes 570..955 ET |
| Split | **65% train / 35% holdout by date**, on the eligible-session list. Exact counts recorded at run time |
| Holdout openings | **one, ever** |
| Costs | 1 tick slippage per side ($12.50) + $1.25 commission per side = **$27.50 per round trip**, identical to `orb.py` |
| Intrabar convention | inherited verbatim from `orb.py`: if a bar's range touches the stop, the stop is assumed filled **at the stop**, before any favourable excursion in that bar. A stop that **gaps through** fills **at the bar open**, with slippage. If a bar could touch both stop and target, **the stop wins** |
| Position | 1 contract per sleeve, at most one round trip per sleeve per session, flat by 15:55 ET (minute 955) |
| No-trade days | contribute **$0.00** to that sleeve's daily series and are **included** in every Sharpe, bootstrap and drawdown calculation. They are not dropped |
| "Prior settlement" | **the prior eligible session's 15:59 ET close** from this dataset, explicitly **not** CME official settlement, which is not carried by `ohlcv-1m` |

## 4. The ten sleeves — every free choice frozen

One parameter set each. No grid, no sweep. Where v1 said "sd" or "retrace" or
"inside range" without definition, v2 defines it.

| # | Mechanism | Frozen rule |
|---|---|---|
| 1 | **Opening-range breakout** *(reproduction control)* | Exactly `orb.py`: OR = 09:30–09:59; first 1-min **close** outside it during 10:00–11:59; entry at the **next minute's open**; stop at the opposite OR boundary; exit 15:55. No target |
| 2 | **VWAP reversion** | Session VWAP over typical price `(h+l+c)/3` weighted by bar volume, **cumulative from 09:30, reset daily**. Dispersion = running **population** sd of (close − VWAP) over the same cumulative window. No trading before bar 30. Entry when |close − VWAP| > **2.0** sd; short if above, long if below. Stop **3.5** sd from entry, target = VWAP. Bands recomputed each bar; **entry level fixed at fill**. One entry per session |
| 3 | **Intraday momentum** | Sign of (14:29 close − 09:30 open). Enter at **14:30 open** in that direction, exit **15:55 open**. No stop, no target, no threshold |
| 4 | **Open-gap reversion** | *(v1 sleeves 4 and 10 merged — they were one mechanism.)* Gap = 09:30 open − prior session 15:59 close. Trade only if \|gap\| > **0.25%** of prior close. Enter at 09:30 open against the gap; target = prior close; stop = **1.0 × gap** beyond the open. Exit 15:55 if neither hit |
| 5 | **Prior-day high/low breakout** | Prior eligible session's RTH high and low. First 1-min **close** through either, any time 09:30–14:00. Entry next minute's open. Stop at the **opposite** prior-day level. Exit 15:55 |
| 6 | **Opening drive continuation** | Direction of the 09:30–09:34 five-minute bar. Enter **09:35 open**. Stop = that bar's range, beyond entry. Exit 15:55. Skipped if the 5-min bar's range is 0 |
| 7 | **Midday mean reversion** | Move = 11:29 close − 09:30 open. Enter **11:30 open** against it. Target = 50% retrace of that move measured from the 11:30 open. Stop = 1.0 × \|move\| beyond entry. Exit 13:30 open if neither hit |
| 8 | **Volatility expansion (NR7)** | Prior session's RTH range is the **strict** minimum of the last 7 eligible sessions. **Ties break to no-trade.** Then: first 1-min close beyond prior session's high or low, 09:30–14:00, entry next minute's open, stop at the opposite prior-session level, exit 15:55 |
| 9 | **Intraday compression breakout** | Rolling 30-minute window 12:00–15:00: high and low of the **preceding 30 completed 1-min bars**. Fire when a close exits that window **and** the window's range is below the **20th percentile** of that session's prior 30-min window ranges. Entry next minute's open; stop at the opposite window edge; exit 15:55. One entry per session |
| 10 | **Relative-volume day type** | *(replaces the merged sleeve; volume-driven, distinct input class.)* `RV` = cumulative RTH volume 09:30–10:59 ÷ the **median** of the same measure over the prior 20 eligible sessions. If `RV ≥ 1.30`: enter **11:00 open** in the direction of (10:59 close − 09:30 open). If `RV ≤ 0.80`: enter against it. Otherwise no trade. Stop = 1.0 × \|09:30–10:59 move\|. Exit 15:55 |

**Independence is measured, not claimed.** Ten names are not ten mechanisms.
The full pairwise holdout correlation matrix and the effective number of
independent sleeves, `N_eff = (Σλᵢ)² / Σλᵢ²` from the correlation matrix
eigenvalues, are reported in §6. Sleeves 1, 5, 8 and 9 are all breakouts and are
expected to correlate; the point is to measure how much.

## 5. Gates

Evaluated on the **holdout**, on the equal-weight portfolio of all ten sleeves.
No sleeve may be dropped, reweighted or re-parameterised at any point.

**G0 — Reproduction control (run first; a failure voids the run).**
Sleeve 1, restricted to H133-ES's dates, rules and costs, must reproduce H133-ES
**exactly**: identical trade count and identical net P&L to the cent. It is the
same code path (`orb.run()`), so anything other than an exact match means the
data, calendar or harness differs from what H133-ES used, and every other number
in this run is uninterpretable. *(v1 asked only that sleeve 1 be unprofitable.
That was not a validation.)*

**G1 — Positive.** Portfolio holdout Sharpe > 0 **and** net P&L > 0.

**G2 — Survives multiplicity, calibrated.** **Deflated Sharpe Ratio > 0.95** on
the portfolio's holdout **daily** P&L series (zeros included).
`DSR = PSR(SR*)` with `SR* = √V · bracket(N)`, where `V` is the sample variance
of the ten sleeves' **train-set daily** Sharpes — train, so the holdout does not
set its own bar — `bracket(N)` is the Bailey–López de Prado expected-maximum
constant, and **N = 10**.
Reported alongside, **not gating**: DSR at N = 1,151 (cumulative firm trials),
and the `√(2 ln N)/√Y` heuristic at both N. *(v1 gated on the heuristic. It
specifies no false-positive rate and ignores dependence among trials, so it is a
sensitivity measure, not a test.)*

**G3 — Beats doing nothing.** Both of:
(a) portfolio holdout **Sharpe** > SPY buy-and-hold Sharpe over the identical
dates; (b) portfolio holdout **total return** > SPY buy-and-hold total return.
Frozen so (b) is reproducible: notional **$25,000 per sleeve, $250,000 for the
portfolio**, fixed, **no compounding**, **no collateral interest**, daily return
= daily $ P&L ÷ notional. SPY = **adjusted close, dividends reinvested**, from
`benchmark_bars.csv` via `benchmark.compare(..., fill_flat=True)`, one round trip
charged at entry and exit, same first and last dates, same eligible-session
calendar.

**G4 — Not an artefact of clustering.** Circular block bootstrap on the
portfolio's holdout daily P&L: **block length 21 sessions, 10,000 resamples,
two-sided 95%, seed 20260921**, zeros for no-trade days included. The CI on the
mean must exclude zero. Implementation: existing `bootstrap.py`, `stat="mean"`.

All of G0–G4 must pass.

## 6. Reported, never gating

- Per-sleeve train and holdout Sharpe, and each sleeve's train→holdout decay
- Full pairwise holdout correlation matrix, `ρ̄`, and **`N_eff`**
- Leave-one-out portfolio Sharpe on the holdout
- Trade counts, win rates, max drawdown, per sleeve and portfolio
- Portfolio Sharpe as a function of N for N = 2..10
- Whether any individual sleeve clears its own per-sleeve DSR
- **Conditional diversification illustration.** If, and only if, `ρ̄ > 0`:
  `S_p(N) = S̄·√N / √(1 + (N−1)ρ̄)` with limit `S̄/√ρ̄`.
  This is reported **with its assumptions printed beside it**: equal sleeve
  volatilities, equal weights, a single average correlation standing in for the
  matrix, and — the load-bearing one — that hypothetical additional sleeves
  would preserve the measured `S̄` and `ρ̄`. **Ten sleeves cannot establish
  that**, so the limit is an illustration of what the cap would be *if the
  family were homogeneous*, and is not evidence about any portfolio other than
  this one.
  If `ρ̄ ≤ 0` the formula is not defined for large N (a valid correlation matrix
  requires `ρ̄ ≥ −1/(N−1)`), and the line is printed as **"not applicable,
  ρ̄ ≤ 0"** rather than as a number.

## 7. Outcomes

**PASS (G0–G4).** Licenses one thing: **forward-only paper evaluation**,
registered separately, with its stopping rule and n declared before it starts.
Because of §2 it does not license the word "confirmed," and it does not license
live capital.

**FAIL.** Recorded in `VERDICTS.md`. This portfolio, under these rules, on this
period, is closed: no re-parameterising, no dropping weak sleeves and retesting
the rest, no second split, no second holdout. It does **not** close "public
intraday structures" as a category, and must not be cited that way.

**Either way: 10 strategy trials**, added to the firm ledger before the result
is read.

## 8. Cost

$0. Data owned, engine calibrated against an independent platform to three
decimals (SPY buy-and-hold +12.74% vs +12.68%, Sharpe 0.790 vs 0.787).
Sleeves 1, 2 and 3 have existing implementations; 4–10 are new. Every sleeve
gets a test file with a hand-computed known answer before it is run on real data.

## 9. Sign-off

- [ ] §2 prior-exposure statement accepted, and the "quasi-holdout, not confirmed" limit accepted
- [ ] §4 ten sleeves and their frozen parameters accepted
- [ ] §5 gates accepted — G0 reproduction, G2 DSR-not-heuristic, G3 frozen capital
- [ ] §6 diversification cap accepted as conditional illustration only, not a gate
- [ ] §3 one-holdout-opening rule accepted
- [ ] §7 FAIL clause accepted, including the limit on what a FAIL may be cited for
