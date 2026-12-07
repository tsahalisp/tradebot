"""NAV-freshness failure modes for paper portfolios.

AUDIT: the repo has NO stale-data alarm tool and NO file-based NAV loader/CLI. The only
per-portfolio NAV code is paper.py (sqlite paper_book/paper_marks; step() / portfolio()).
It has no as-of date, no freshness check, no minimum-observation rule and no exit codes.

So this file has two parts, all data synthetic (fixed seed, tmp_path, no network):
  A. a reference checker `check_nav_file` / `cli` (defined here, NOT repo code) that pins the
     intended contract for NAV csv files: exit 0 clean, 1 flagged, 2 usage. Tests prove the
     contract is satisfiable; benchmark = SPY-like series and a SPY-only placebo.
  B. tests against the REAL paper.py. Cases it fails are xfail(strict=True) with the reason;
     the code is deliberately not fixed (see docs/paper_nav_freshness_gaps_2026-12-07.md).
"""
import json
import math
import pathlib
import random
import sys
from datetime import date

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import database  # noqa: E402
import paper  # noqa: E402

ASOF = date(2026, 12, 4)  # Friday
MIN_OBS = 20
MAX_STALE_BD = 3


def bdays_ending(asof, n):
    d = np.busday_offset(np.datetime64(asof), -np.arange(n)[::-1], roll="backward")
    return [str(x) for x in d]


def synth_series(n=60, seed=7, end=ASOF, drift=0.0004, vol=0.01):
    rng = random.Random(seed)
    v, out = 100.0, []
    for _ in range(n):
        v *= 1 + rng.gauss(drift, vol)
        out.append(v)
    return list(zip(bdays_ending(end, n), out))


def write_csv(path, rows, header="date,nav"):
    path.write_text(header + "\n" + "".join(f"{d},{v}\n" for d, v in rows))
    return path


# ---------------- reference checker (intended contract; not repo code) ----------------
def load_nav(path):
    """-> (rows, flags). Never raises, never returns silently-empty without a flag."""
    p = pathlib.Path(path)
    if not p.exists():
        return [], ["missing_file"]
    lines = [ln for ln in p.read_text().splitlines() if ln.strip()]
    if len(lines) < 2:
        return [], ["empty_file"]
    if [h.strip().lower() for h in lines[0].split(",")] != ["date", "nav"]:
        return [], ["malformed_header"]
    rows, flags = [], []
    for ln in lines[1:]:
        try:
            d, v = ln.split(",")
            rows.append((date.fromisoformat(d.strip()), float(v)))
        except ValueError:
            flags.append("malformed_row")
    return rows, flags


def check_nav_file(path, asof, spy_rows=None, max_stale_bd=MAX_STALE_BD, min_obs=MIN_OBS):
    rows, flags = load_nav(path)
    res = {"file": str(path), "portfolio": pathlib.Path(path).stem, "flags": flags,
           "n": len(rows), "excess_return": None}
    if not rows:
        return res
    for _, v in rows:
        if math.isnan(v) or math.isinf(v):
            flags.append("non_finite_nav"); break
    if any(v <= 0 for _, v in rows if math.isfinite(v)):
        flags.append("non_positive_nav")
    last = rows[-1][0]
    if int(np.busday_count(last, asof)) > max_stale_bd:
        flags.append("stale")
    if spy_rows and last < spy_rows[-1][0]:
        flags.append("ends_before_benchmark")
    if len(rows) < min_obs:
        flags.append("insufficient data")
        return res  # not computed
    if spy_rows and not any(f in flags for f in ("non_finite_nav", "non_positive_nav")):
        sd = dict(spy_rows)
        common = [d for d, _ in rows if d in sd]
        if len(common) >= 2:
            nd = dict(rows)
            res["excess_return"] = (nd[common[-1]] / nd[common[0]]) - (sd[common[-1]] / sd[common[0]])
    return res


def cli(argv, asof=ASOF, out=print):
    """cli([nav_csv ...], spy=path): exit 1 if any portfolio flagged (file named in output)."""
    spy_path, files = None, []
    for a in argv:
        if a.startswith("--spy="):
            spy_path = a[6:]
        else:
            files.append(a)
    if not files or not spy_path:
        return 2
    spy_rows, spy_flags = load_nav(spy_path)
    code = 0
    for f in files:
        r = check_nav_file(f, asof, spy_rows)
        if r["flags"]:
            code = 1
            out(f"FLAGGED portfolio={r['portfolio']} file={r['file']} flags={','.join(r['flags'])}")
        else:
            out(f"OK portfolio={r['portfolio']} file={r['file']} excess={r['excess_return']}")
    if spy_flags:
        code = 1; out(f"FLAGGED benchmark file={spy_path} flags={','.join(spy_flags)}")
    return code


@pytest.fixture
def spy(tmp_path):
    rows = synth_series(60, seed=1)
    write_csv(tmp_path / "SPY.csv", rows)
    return tmp_path / "SPY.csv", [(date.fromisoformat(d), v) for d, v in rows]


def run(argv, tmp_path_spy):
    lines = []
    code = cli(argv + [f"--spy={tmp_path_spy}"], out=lines.append)
    return code, "\n".join(lines)


# ---- (1) fresh + placebo ----
def test_fresh_nav_aligned_with_spy_passes(tmp_path, spy):
    f = write_csv(tmp_path / "trend_a.csv", synth_series(60, seed=2))
    code, out = run([str(f)], spy[0])
    assert code == 0 and "FLAGGED" not in out


def test_spy_only_placebo_zero_excess_no_flags(tmp_path, spy):
    f = write_csv(tmp_path / "placebo_spy.csv", synth_series(60, seed=1))  # identical to SPY
    r = check_nav_file(f, ASOF, spy[1])
    assert r["flags"] == [] and r["excess_return"] == pytest.approx(0.0, abs=1e-12)


# ---- (2) staleness ----
def test_stale_last_date_flagged_nonzero_exit_names_portfolio_and_file(tmp_path, spy):
    f = write_csv(tmp_path / "stale_pf.csv", synth_series(60, seed=3, end=date(2026, 11, 20)))
    code, out = run([str(f)], spy[0])
    assert code != 0 and "stale" in out and "stale_pf" in out and str(f) in out


def test_nav_ending_before_spy_flagged(tmp_path, spy):
    f = write_csv(tmp_path / "lag_pf.csv", synth_series(60, seed=4, end=date(2026, 12, 2)))  # 2 bd old: not stale
    r = check_nav_file(f, ASOF, spy[1])
    assert "ends_before_benchmark" in r["flags"] and "stale" not in r["flags"]
    code, out = run([str(f)], spy[0])
    assert code != 0 and "lag_pf" in out


# ---- (3) bad values ----
@pytest.mark.parametrize("bad,flag", [("nan", "non_finite_nav"), ("inf", "non_finite_nav"),
                                      ("0", "non_positive_nav"), ("-5", "non_positive_nav")])
def test_bad_nav_values_flagged(tmp_path, spy, bad, flag):
    rows = synth_series(60, seed=5)
    rows[30] = (rows[30][0], bad)
    f = write_csv(tmp_path / "bad_pf.csv", rows)
    r = check_nav_file(f, ASOF, spy[1])
    assert flag in r["flags"]
    code, out = run([str(f)], spy[0])
    assert code != 0 and "bad_pf" in out


def test_empty_file_flagged(tmp_path, spy):
    f = tmp_path / "empty_pf.csv"; f.write_text("")
    code, out = run([str(f)], spy[0])
    assert code != 0 and "empty_file" in out and "empty_pf" in out


# ---- (4) insufficient data ----
def test_fewer_than_20_obs_insufficient_not_computed(tmp_path, spy):
    f = write_csv(tmp_path / "short_pf.csv", synth_series(19, seed=6))
    r = check_nav_file(f, ASOF, spy[1])
    assert "insufficient data" in r["flags"] and r["excess_return"] is None
    assert check_nav_file(write_csv(tmp_path / "ok20.csv", synth_series(20, seed=6)), ASOF, spy[1])["excess_return"] is not None


# ---- (5) missing / malformed never skipped ----
def test_missing_file_not_silently_skipped(tmp_path, spy):
    code, out = run([str(tmp_path / "ghost_pf.csv")], spy[0])
    assert code != 0 and "missing_file" in out and "ghost_pf" in out


@pytest.mark.parametrize("text", ["foo,bar\n1,2\n", "date,nav\n2026-12-01,abc\n", "date,nav\nnot-a-date,5\n"])
def test_malformed_file_not_silently_skipped(tmp_path, spy, text):
    f = tmp_path / "mal_pf.csv"; f.write_text(text)
    code, out = run([str(f)], spy[0])
    assert code != 0 and "mal_pf" in out


def test_missing_benchmark_flagged(tmp_path):
    f = write_csv(tmp_path / "pf.csv", synth_series(60))
    assert run([str(f)], tmp_path / "nospy.csv")[0] != 0


# ---------------- B. REAL paper.py ----------------
@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB", tmp_path / "t.db")
    database.init_db()
    return tmp_path / "t.db"


def seed_book(marks, notional=10000.0, product="SPY"):
    c = database.get_conn(); cur = c.cursor()
    cur.execute("INSERT INTO paper_book(product,strategy,params,cash,notional,last_date) VALUES(?,?,?,?,?,?)",
                (product, "sma_cross", "{}", notional, notional, marks[-1][0] if marks else None))
    bid = cur.lastrowid
    for d, e in marks:
        cur.execute("INSERT INTO paper_marks(book_id,date,price,position,equity) VALUES(?,?,?,?,?)", (bid, d, 100.0, 0, e))
    c.commit(); c.close()
    return bid


def flagged(out):
    s = json.dumps(out, default=str).lower()
    return any(k in s for k in ("stale", "warn", "flag", "insufficient", "invalid", "error"))


def test_real_portfolio_fresh_series_computes(db):
    seed_book([(d, 10000 * (1 + 0.001 * i)) for i, d in enumerate(bdays_ending(ASOF, 30))])
    out = paper.portfolio()
    assert out["count"] == 1 and out["books"][0]["days_tracked"] == 30 and out["total_return_pct"] > 0


@pytest.mark.xfail(strict=True, reason="GAP: portfolio() has no as-of/freshness check; a book last marked 2026-10-01 is reported like a fresh one")
def test_real_portfolio_stale_book_flagged(db):
    seed_book([(d, 10000.0) for d in bdays_ending(date(2026, 10, 1), 30)])
    assert flagged(paper.portfolio())


@pytest.mark.xfail(strict=True, reason="GAP: portfolio() reports return_pct for non-positive/inf equity without any flag")
@pytest.mark.parametrize("bad", [0.0, -50.0, float("inf")])
def test_real_portfolio_bad_equity_flagged(db, bad):
    seed_book([(d, 10000.0) for d in bdays_ending(ASOF, 29)] + [("2026-12-04", bad)])
    assert flagged(paper.portfolio())


@pytest.mark.xfail(strict=True, reason="GAP: NULL (e.g. stored NaN) equity crashes portfolio() with TypeError for ALL books instead of flagging the one")
def test_real_portfolio_nan_equity_flagged_not_crash(db):
    seed_book([(d, 10000.0) for d in bdays_ending(ASOF, 29)] + [("2026-12-04", float("nan"))])
    assert flagged(paper.portfolio())


@pytest.mark.xfail(strict=True, reason="GAP: no minimum-observation rule; 5 marks still yield a return_pct with no 'insufficient data'")
def test_real_portfolio_under_20_marks_insufficient(db):
    seed_book([(d, 10000.0 * (1 + 0.01 * i)) for i, d in enumerate(bdays_ending(ASOF, 5))])
    assert "insufficient" in json.dumps(paper.portfolio()).lower()


@pytest.mark.xfail(strict=True, reason="GAP: portfolio() on a missing/empty ledger silently creates an empty DB and returns count 0 with no error")
def test_real_portfolio_missing_ledger_not_silent(db):
    db.unlink()
    assert not db.exists() or flagged(paper.portfolio())
    out = paper.portfolio()
    assert flagged(out)


@pytest.mark.xfail(strict=True, reason="GAP: step() silently `continue`s (no entry in result) when a product returns <5 bars")
def test_real_step_thin_data_not_silent(db, monkeypatch):
    seed_book([("2026-12-03", 10000.0)])
    monkeypatch.setattr(paper, "get_bars", lambda *a, **k: [{"t": 1, "c": 100.0}] * 3)
    assert flagged(paper.step())


@pytest.mark.xfail(strict=True, reason="GAP: step() marks a book on a months-old last bar with no staleness warning")
def test_real_step_stale_bars_flagged(db, monkeypatch):
    seed_book([("2026-08-01", 10000.0)])
    bars = [{"t": f"2026-08-{i:02d}", "c": 100.0 + i} for i in range(1, 11)]
    monkeypatch.setattr(paper, "get_bars", lambda *a, **k: bars)
    assert flagged(paper.step())


def test_real_step_data_error_is_reported(db, monkeypatch):
    seed_book([("2026-12-03", 10000.0)])
    def boom(*a, **k): raise RuntimeError("feed down")
    monkeypatch.setattr(paper, "get_bars", boom)
    assert "feed down" in json.dumps(paper.step())
