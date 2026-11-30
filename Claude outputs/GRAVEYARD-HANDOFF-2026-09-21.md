# Graveyard — handoff, 21 September 2026

Markets research. Read this top to bottom before touching anything; most of what
looks like an open question below was closed today, and reopening it is the
specific failure mode this project exists to prevent.

**Graveyard** = the markets research programme (ES futures, equities, crypto, Pine).
**EdgeBot** = Peter's separate sports-betting web app, which also contains his
Polymarket bot, cross-market work and player props. They share a bank account and
nothing else. Sports CLV is not evidence for an ES strategy.

---

## 1. Working rules — these are Peter's, not suggestions

- **Register before you look.** Sample size, threshold and direction written down
  before the data is inspected.
- **The verdict is the decision.** No goalpost moves, no "it just needs size",
  no second holdout, no re-tuning a buried rule.
- **Quarantine, never delete.** Failed work stays on disk with its verdict.
- **No confabulation.** Read the actual code before patching it. A grounded
  "I don't know" beats a polished wrong answer.
- **Targeted edits only.** Never rewrite a whole file when a patch will do.
- **Autonomous by default.** Edit files, run checks, show the diff and the
  verification output. Stop only for irreversible or paid actions.
- **Visuals first**, and **every deliverable ends with an evidence table**
  (what was checked, how, result). Plain-English summary for big tasks only.
- **Budget: $500 total.** First paid research capped at $50 per item, only after
  a precise quote and a written test spec. **Spent to date: $96.53.**
- Never send EdgeBot strategy/edge logic to external models; abstract it.
- API keys live in files. Never print them.

---

## 2. Current state

### Confirmed and live — exactly one thing

**H137** — a timing/pricing edge in thin bookmaker-quoted markets (EdgeBot side).

| | |
|---|---|
| n | 216 |
| Mean CLV | +5.04 (sd 7.553) |
| **t-statistic on CLV** | **+9.80** |
| 95% CI | [+4.10, +6.10] |
| Realised P&L | +$718 |
| t-statistic on P&L | 0.98 — **not** significant |
| True ROI band | +0.5% to +3% |
| Rate | ~1.1 bets/day → **~$400/yr** |

**The constraint is throughput, not edge.** Proving a 2% ROI edge from P&L alone
needs ~10,000 bets ≈ 24.9 years. CLV converges ~23× faster, which is why it is
the measure that matters.

**H139** is the registered forward-only successor. Evaluates **once at n=150**.
Currently n=0. Do not peek, do not evaluate early.

### Buried today

| Hypothesis | Result |
|---|---|
| **H141 — crypto TS trend** | **FAIL.** See §3. Family closed |
| **Volume profile on 1-min bars** | **FAIL.** 22.6% vs an 80% registered bar |
| H133-ES (ORB, 16.07 yrs) | NOT CONFIRMED, 4/4 gates. *Holdout was **+$32,840, Sharpe +0.267** — positive but CI [−0.47, +1.01], P(>0.5)=0.259* |
| H138 (MOVE) | −$1,022; stopped firing 2026-07-24 |
| H90, and 117 graveyard hypotheses | **0 of 117 beat SPY** on a paired difference |

### Registered, not run

- **H140** — ten-sleeve intraday portfolio on ES. v2 spec, awaiting Peter's
  sign-off. **G3 is blocked** until the benchmark is rebuilt (§5).
- **H142** — SPX open-interest walls as intraday reference levels. Spec
  registered *before* data; purchase in flight (§4).

---

## 3. H141 — the big result. Do not reopen.

One engine, one window (2018-02 → 2026-08, 8.53y), one 126-day trend rule,
biweekly rebalance, 223 rebalances in both arms. **Only the universe changed.**

| | hindsight 30 | **point-in-time** |
|---|---:|---:|
| Annualised return | +22.07% | **−7.50%** |
| Sharpe | +0.661 | **+0.120** |
| Max drawdown | 63.2% | 81.1% |
| **Growth of $1** | **5.48×** | **0.51×** |

vs SPY, paired difference, `fill_flat=True`, 2000 bootstraps:

| arm | diff-sharpe | 95% CI | ann diff |
|---|---:|---|---:|
| hindsight 30 | −0.040 | [−0.520, +0.460] | −5.13% |
| **point-in-time** | **−0.352** | [−0.826, +0.112] | **−19.38%** |

Registered FAIL condition: *point estimate below +0.20, or annualised excess
below +8%.* Result **−0.352 and −19.38%.** Both tripped.

**Why:** the crypto universe in `firm/config.py` is a hand-written list of 30
coins written in 2026 and backtested from 2015. Census of the Binance archive:
**734 USDT symbols ever listed, 243 (33.1%) delisted, 214 of them after ≥12
months of trading** — and **0 of the firm's 27 present names are dead.** A 0%
death rate drawn from a 33% population is a selection, not a sample.

**Consequence:** the nine graveyard near-misses (H63, H98, H120, H105, H34, H29,
H68) are annotated **explained-by-survivorship**, not unresolved. H63's famous
−0.018 lower bound was a near miss on an artefact.

**Forbidden:** re-tuning lookback, rebalance period, top-N, or venue.

**Boundary, stated in the verdict:** the hindsight arm is a *control*, not a
reproduction of H63 (which used Yahoo data, 2015–2026, fixed 30 names). Three
caveats — generous delisting treatment, a price-only SPY benchmark, one venue —
all point the same way and make the FAIL more credible, not less.

---

## 4. H142 — in flight right now

Spec: `graveyard/gamma/H142-GAMMA-LEVELS-SPEC.md`, registered before purchase.

**Question:** do the strikes with the largest call and put open interest act as
intraday reference levels on ES?

**Deliberately excludes** Black-Scholes, implied volatility, and any dealer
positioning sign convention — because the volume-profile failure showed that an
unobservable required assumption can dominate the answer. Stage 1 tests only
what is directly measured: where open interest actually sits.

| | |
|---|---|
| Data | `OPRA.PILLAR`, `statistics` (`OPEN_INTEREST = 9`) + `definition`, `SPX.OPT` |
| Window | 2025-09-18 → 2026-09-18 |
| Quoted | $26.37 + $3.98 = **$30.35** |
| Download | **chunked by month** — a single 2.5 GB stream 504s at the gateway |
| Status at handoff | definitions through 2026-02 done, ~$1.67 charged so far |

**Control is a permutation test**, not random levels: hold session *t*'s price
path, substitute another session's walls, 200 permutations, seed 20260921.

**PASS needs both:** p < 0.05 two-sided against the permutation distribution
**and** median reaction ≥ 0.55 ES points (one round trip). A detectable effect
smaller than its trading cost is a FAIL — the volume-profile work already
produced that shape and it must not count as a pass.

**Next steps:** finish the download, parse `statistics` for
`stat_type == OPEN_INTEREST`, join to `definition` for strike/expiry/right, build
the two levels per session from the **prior** session's OI, basis-adjust
(`ES 15:59 close − SPX close`, SPX pulled free), then run the permutation test.

---

## 5. Open defects — real, unfixed

1. **`benchmark_bars.csv` `adj_close` is price-only despite its name.** Verified:
   the file implies **8.93% CAGR over 19.9y** against SPY's true ~10.3–10.8%
   total return. **Every "beats SPY" test in this project has been against an
   understated SPY.** That makes the negatives stronger, but it blocks H140's G3
   and must be fixed before the benchmark-as-gate constitution change Peter
   approved.
2. **`h133_verdict.py` gate 4 still calls the unfixed comparison path** —
   prints `benchmark_bars_dropped: 49`, `fill_flat: false`, `ann_benchmark
   15.59%`. The corrected number lives only in `regate4.py`. Verdict unchanged.
3. **`h133_verdict.py` gate 5 crashes** without `ORB_CALENDAR=session_calendar_full`.
4. **The `research/` folder is not under version control** — `orb.py`, all the
   H133-ES work, the volume-profile module and its verdict. Managed by
   `.bak-TIMESTAMP` copies. `polytail/` *is* a git repo; `research/` is not.
5. **14 of 131 hypotheses were never parsed** by the graveyard review (H1–H5 and
   others predate the spec format). Never checked.
6. **`ideas.py:34` `VALID_UNIVERSES = {"equity","crypto"}`** — the generator is
   structurally incapable of proposing anything else. The one thing that ever
   worked was in a market it cannot reach.

---

## 6. Constitution change Peter approved — with a prerequisite

Make `spy_buyhold` on a paired difference a **gate**, not a report. Keep the
absolute gate too; require both.

**Do not implement until defect #1 is fixed.** Making a gate out of a benchmark
that understates SPY by ~1.5%/yr bakes a permanent handicap in Peter's favour
into the constitution.

---

## 7. Infrastructure

**Divergence alarm is live and local.** `com.edgebot.alarm` launchd agent, runs
09:10 daily plus at load. Verified: `launchctl list` shows exit 0, last run
`2026-09-21T16:12:08Z rc=0 QUIET`.

- Runner: `polytail/firm/alarm_cron.sh`
- Status (one grep-able line/day): `~/.edgebot/alarm.status`
- Full output: `~/.edgebot/alarm.log`
- macOS notification fires **only when not QUIET**

A missed run is detectable — if the last status line is days old, the alarm
itself stopped, which is the actual H138 failure mode. `tail -1` catches it.

The cloud scheduled task was **deleted**: it could not reach the local DB and had
already fired once in the cloud producing a meaningless result. `alarm.py` makes
zero network calls; it never belonged in the cloud.

---

## 8. File map

```
~/polytail/                        git repo
  firm/                            registry, engine, verdicts
    HYPOTHESES.md  VERDICTS.md  CONSTITUTION.md  GRAVEYARD-REVIEW.md
    benchmark.py   bootstrap.py  eventgate.py  betsize.py  alarm.py
    h133_verdict.py  blast_radius.py  direct_h63.py  regate4.py
    alarm_cron.sh                  ← launchd runner
    config.py                      ← line 20-47: the hand-picked crypto universe
    data/es_1m_continuous.csv      audited, 1,608,271 bars, 2010-06→2026-09
    data/es_1m_continuous_v.csv    same + volume column (ES_WITH_VOLUME=1)
    data/dbn/                      17 raw yearly archives — INCLUDE OVERNIGHT
    data/dbn_trades/               ESU6 prints, 19.8M records, $34.26
    teach/es-replay.html           practice terminal + School panel, 53 gates
  graveyard/
    crypto/  census.py fetch_klines.py h141.py smoke.py H141-VERDICT.md
             H141-SURVIVORSHIP-SPEC.md  bars/ (733 symbols)
    gamma/   H142-GAMMA-LEVELS-SPEC.md  buy_opra.py  data/

~/.codex/.chatgpt-projects/g-p-6aa7fc.../research/    NOT under git
    orb.py  session_calendar_full.py  volume_profile.py  tick_validate.py
    bar_resolution_probe.py  VOLUME-PROFILE-TICK-VERDICT.md
    VOLUME-PROFILE-BOUNDS-SPEC.md   (registered, unfunded)
```

Run anything touching `orb.py` with `ORB_CALENDAR=session_calendar_full`.
Python: `~/polytail/.venv-dbn/bin/python` (3.12.13, has pandas/numpy/databento).
The Linux VM behind `device_bash` **cannot** run that venv — use Desktop
Commander for anything needing it, and for `~/.edgebot/` which is outside the
connected folders.

---

## 9. The highest-value unused asset

**ES overnight research.** `data/dbn/*.dbn.zst` includes overnight sessions; the
RTH filter was applied when the continuous CSV was built, not when the data was
bought. Every ES result so far is RTH-only, minutes 570–955.

Flagged independently by an external review the same day. Costs **$0** — it needs
a causal roll series built from the raw archives and **one** registered
timed-window hypothesis. Not a sweep of thirty clock windows, which is how that
question usually gets ruined.

---

## 10. Spend ledger

| Item | Cost |
|---|---|
| ES 1-minute continuous, 16.07 years | $31.91 |
| ESU6 trade prints, 1 quarter | $34.26 |
| SPX open interest + definitions (in flight) | ~$30.36 |
| **Total** | **~$96.53 of $500** |

Rejected on evidence, not taste: `ohlcv-1s` 16 years ($619.38 — even 1-second
bars fail the volume-profile bar at 76.9%), SPY options ($159.77/yr vs SPX's
$26.37 for the same thing), TradingView Essential ($155/yr for 26 sessions of
1-minute ES).

---

## 11. Things a fresh session will be tempted to do — don't

- **Re-run a buried hypothesis with different parameters.** H141, volume profile,
  H133-ES, the gamma regime screen and the equity programme are closed.
- **Build a gamma tool in Pine Script.** Pine cannot fetch an options chain —
  verified. Every free "gamma" script on TradingView is either manual input or
  an OHLCV proxy. Peter's decision: skip it.
- **Treat a quiet alarm as confirmation.** It deliberately never emits one.
- **Evaluate H139 before n=150.**
- **Trust a screenshot.** Three trading accounts were reviewed today; all three
  had *more comments than likes* (comment-to-unlock funnels) and all three quoted
  a metric that cannot go down — entry-to-*peak* returns, or a win rate with no
  average-loss beside it.
- **Assume my own notes are right.** Two were wrong today: the H136 correlation
  was +0.106, not +0.04; and H133-ES's holdout was *positive*. Both were caught
  by re-deriving from source. Re-derive.
