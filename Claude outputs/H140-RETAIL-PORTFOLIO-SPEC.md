# H140 — Does a diversified portfolio of public intraday structures work on ES?

**Status: REGISTERED, AWAITING SIGN-OFF. NOT RUN.**
Drafted 2026-09-21. Nothing in this document may change after Peter signs off
and the first backtest runs.

## Why this exists

The claim under test is Peter's, in his words: *"even if there is multiple
diversified, surely there is something."* That is a real argument, it has an
empirical answer, and the apparatus to answer it already exists and is paid for.

The counter-argument is H136, which tested exactly this shape on a different
family (momentum and carry, equity and crypto) and returned NOT CONFIRMED on all
four gates. But H136's sleeves were machine-generated from a hypothesis pipeline
that is **structurally incapable of proposing anything outside equity and
crypto** (`ideas.py:34`, `VALID_UNIVERSES = {"equity", "crypto"}`), and none of
them were intraday. So H136 does not settle the question for hand-picked,
published, intraday structures. H140 does.

## The correction that motivated the key gate

H136 was re-derived from source on 2026-09-21 because two reported figures
looked suspiciously alike. The re-derivation found a recording error:

| Quantity | Previously stated | **Actual, re-derived** |
|---|---|---|
| Equal-weight portfolio holdout Sharpe | +0.037 | **+0.037** — correct |
| Holdout average pairwise correlation | +0.04 | **+0.106** — *wrong, was not near zero* |
| Sleeve holdout Sharpes | "all ≈ +0.037" | **−0.325 to +0.442**, mean **+0.061** |

This matters, because with non-zero average correlation diversification does not
scale as `S̄·√N`. It **saturates**:

> For N equally-weighted sleeves with mean Sharpe `S̄` and mean pairwise
> correlation `ρ̄`, portfolio Sharpe is
> `S_p = S̄·√N / √(1 + (N−1)ρ̄)`, which as N → ∞ converges to **`S̄/√ρ̄`**.

For H136's measured family: `0.061 / √0.106` = **0.19**. No number of sleeves
from that family ever produces a portfolio Sharpe above about 0.19, against a
firm noise ceiling of 1.869 over the same holdout and an SPY buy-and-hold that
returned +8.91% while the portfolio returned −0.04%.

That ceiling — the value diversification converges to, not the value ten sleeves
happen to hit — is the number that actually answers the question, so it is
gate 5 below.

---

## Data and engine — all already owned, $0 additional spend

| | |
|---|---|
| Bars | `~/polytail/firm/data/es_1m_continuous_v.csv`, 1,608,271 audited 1-min bars with volume |
| Coverage | 2010-06-08 .. 2026-09-18, 66 rolls, 0 ties, 0 duplicate timestamps |
| Eligible sessions | as `orb.sessions()` returns them — early closes, missing minutes, missing previous close and contract-roll sessions excluded, unchanged |
| Session window | RTH, minutes 570..955 ET |
| Costs | 1 tick slippage per side ($12.50) + $1.25 commission per side = **$27.50 per round trip**, identical to `orb.py` |
| Stops | conservative: if a bar's range touches the stop, the stop is assumed filled at the stop before any favourable excursion in that bar |
| Position | one contract, at most one trade per sleeve per session, flat by 15:55 ET |

## Split

**65% train / 35% holdout, by date**, matching the existing `orb.py` convention.
Approximately 2,632 train and 1,417 holdout sessions (~5.6 holdout years); the
exact counts are recorded at run time and do not change the gates.

The holdout is opened **once, ever.** A failed holdout does not get a second
rule, a second split, or a second look.

---

## The ten mechanisms

One representative per mechanism. **One parameter set each, fixed below, taken
from convention or published literature — no grid, no sweep.** That discipline
is what makes this ten trials instead of ten thousand.

| # | Mechanism | Rule, fixed | Parameters |
|---|---|---|---|
| 1 | **Opening-range breakout** | first 1-min close outside the 09:30–10:00 range, entry next-minute open, stop at opposite boundary, time exit 15:55 | OR 30 min, breakout window 10:00–12:00 |
| 2 | **VWAP reversion** | fade price N sd from session VWAP (uses the new volume column) | band 2.0 sd, stop 3.5 sd, min 30 bars |
| 3 | **Intraday momentum** | sign of open→14:30 return predicts 14:30→close (Gao, Han, Li & Zhou) | enter 14:30 ET, no threshold |
| 4 | **Gap fill** | fade the open gap vs prior settlement, target prior settlement | gap > 0.25%, stop 1.0× gap |
| 5 | **Prior-day high/low breakout** | first close through prior session's high or low | stop at the opposite prior-day level, time exit |
| 6 | **Opening drive continuation** | direction of the first 5-min bar persists | entry 09:35, stop = first-bar range, time exit |
| 7 | **Midday mean reversion** | fade the 09:30–11:30 move during 11:30–13:30 | entry 11:30, target 50% retrace, stop 1.0× move |
| 8 | **Volatility expansion (NR7)** | narrowest range of last 7 sessions → next-session breakout | range of prior session, stop opposite side |
| 9 | **Intraday compression breakout** | break of a 30-min inside-range after 12:00 | 30-min consolidation, stop opposite side |
| 10 | **Prior-settlement reversion** | fade the open's distance from prior settlement, target settlement | entry 09:30, stop 1.0× distance |

Sleeve 1 is deliberately the same structure as H133-ES, which returned NOT
CONFIRMED on all four gates with all nine neighbourhood cells negative. It is
included as a **calibration control**: if the harness reports sleeve 1 as
profitable, the harness is broken and the whole run is void.

---

## Gates — all five must pass

Evaluated on the **holdout only**, on the equal-weight portfolio of all ten
sleeves, with no sleeve dropped after the fact.

> **G1 — Positive.** Portfolio holdout Sharpe > 0 **and** net P&L > 0.
>
> **G2 — Beats the noise ceiling.** Portfolio holdout Sharpe >
> `sqrt(2·ln 10)/sqrt(Y_holdout)` ≈ **0.905** at Y ≈ 5.6 years.
>
> **G3 — Beats doing nothing.** Portfolio holdout Sharpe and total return both
> exceed SPY buy-and-hold over the identical window, with the same fill model.
> This is the gate H133-ES failed and the one most often skipped.
>
> **G4 — Not a fluke of clustering.** Circular block bootstrap on the holdout
> daily P&L, 10,000 resamples, block length 21 sessions: the 95% CI on the mean
> excludes zero.
>
> **G5 — Diversification cap.** The measured `S̄/√ρ̄` on the holdout exceeds the
> G2 ceiling, where `S̄` is the mean sleeve holdout Sharpe and `ρ̄` the mean
> pairwise holdout correlation. **This is the gate that answers the actual
> question**: G1–G4 say whether *these ten* worked; G5 says whether *any number*
> of sleeves from this family could.

### A judgment call, stated so it can be rejected

G2 uses **fresh N = 10**, not the cumulative firm trial count (~1,151, which
would set the bar at ≈1.583). The justification: these ten are hand-picked from
public literature and named in advance, not drawn from the search that produced
the 1,141 cells, so charging them that history double-counts. **A reviewer may
reasonably reject this.** The cumulative-N figure is computed and reported
alongside, so both readings are visible and the stricter one can be applied
after the fact by anyone who disagrees — but G2 as written is the binding gate.

---

## Reported, not gated

- Per-sleeve train and holdout Sharpe, and the train→holdout decay of each
- Full pairwise holdout correlation matrix
- Leave-one-out portfolio Sharpe on the holdout
- Trade counts, win rates, max drawdown per sleeve and for the portfolio
- Portfolio Sharpe as a function of N, for N = 2..10, against the `S̄/√ρ̄` cap
- Whether any sleeve clears its **own** per-sleeve noise ceiling

## Outcomes

**PASS (all five).** A diversified portfolio of public intraday structures beats
both the noise ceiling and buy-and-hold on sixteen years of audited data. Peter
was right, the arena conclusion was too strong, and the next step is
forward-only paper deployment with a registered stopping rule — not live money,
and not a parameter sweep.

**FAIL.** Recorded in `VERDICTS.md` and the family is closed: no re-running with
different parameters, no dropping the weak sleeves and re-testing the rest, no
second holdout. If G5 in particular fails, that is the general answer — the
diversification argument does not rescue this family at any N, and no further
variant of it is worth building.

**Either way, strategy trials consumed: 10.** They are added to the firm ledger
before the result is read.

---

## What this costs

$0. The data is bought, the engine is calibrated against an independent platform
to three decimals (+12.74% vs +12.68% on SPY buy-and-hold, Sharpe 0.790 vs
0.787), and three of the ten sleeves already have working implementations.
Estimated build: sleeves 4–10, the portfolio harness, and a test file per sleeve.

## Sign-off

Peter signs off on this document **before any backtest runs.** Changes after
sign-off invalidate the registration and the run starts over.

- [ ] Ten mechanisms and their fixed parameters accepted
- [ ] 65/35 date split accepted
- [ ] Five gates accepted, including the fresh-N judgment call in G2
- [ ] One-holdout-opening rule accepted
