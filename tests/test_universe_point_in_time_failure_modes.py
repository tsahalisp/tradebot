"""Failure-mode tests for point-in-time universe construction.

Code under test: backend/universe.py (members_asof / ever_members / fetch_history)
and backend/momentum_pit.py (the only consumer; main() is the CLI-like entry).
All data is synthetic (fixed seed, tmp_path); network modules are stubbed so a
test can never touch the network. The as-of date is injected as an argument.
Tests marked xfail(strict=True) document REAL gaps; the code is deliberately not
fixed here (see docs/universe_point_in_time_gaps_2026-12-23.md).
"""
import importlib
import json
import math
import random
import statistics
import sys
import types
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
import universe as U  # noqa: E402

SEED = 1223


# ---------------------------------------------------------------- synthetic data
def history():
    """current = A..E + NEW(added 2021-06-15) ; GONE removed 2021-03-10."""
    return {
        "current": ["A", "B", "C", "D", "E", "NEW"],
        "changes": [
            {"date": "2021-06-15", "add": "NEW", "remove": "OLDX"},
            {"date": "2021-03-10", "add": None, "remove": "GONE"},
            {"date": "2019-01-02", "add": "E", "remove": "ZED"},
        ],
        "fetched": "2026-12-23",
    }


def write_cache(tmp_path, monkeypatch, payload, name="sp500_history.json"):
    p = tmp_path / name
    p.write_text(payload if isinstance(payload, str) else json.dumps(payload))
    monkeypatch.setattr(U, "CACHE", str(p))
    return p


class _NoNet:
    """Stub `requests`: any network use is a loud failure, never a real call."""
    @staticmethod
    def get(*a, **k):
        raise RuntimeError("network disabled in tests")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setitem(sys.modules, "requests", _NoNet)


# ------------------------------------------------------------ (1) no look-ahead
def test_asof_contains_only_members_on_date_and_no_later_adds():
    d = history()
    m = U.members_asof("2021-01-01", d)
    assert m == {"A", "B", "C", "D", "E", "GONE", "OLDX"}
    assert "NEW" not in m                      # added after D: must never appear
    m2 = U.members_asof("2018-12-31", d)
    assert "E" not in m2 and "ZED" in m2       # E joined 2019-01-02


def test_added_name_appears_from_effective_date():
    d = history()
    assert "NEW" not in U.members_asof("2021-06-14", d)
    assert "NEW" in U.members_asof("2021-06-15", d)


# ------------------------------------------------------ (2) delisting / survivorship
def test_delisted_name_present_before_and_absent_after():
    d = history()
    assert "GONE" in U.members_asof("2021-03-09", d)
    assert "GONE" in U.ever_members(d)                 # survivors-only would drop it
    assert "GONE" not in U.members_asof("2021-03-10", d)
    assert "GONE" not in U.members_asof("2025-01-01", d)
    assert "GONE" not in d["current"]                  # proves it is reconstructed


# ------------------------------------------- (3) truncating rows after D is a no-op
def test_truncating_consistent_snapshot_after_D_is_identical():
    """Cut the log at D and re-snapshot `current` as of the cut: as-of-D unchanged."""
    d = history()
    D = "2021-01-01"
    full = U.members_asof(D, d)
    cut = {"current": sorted(full),
           "changes": [c for c in d["changes"] if c["date"] <= D]}
    assert U.members_asof(D, cut) == full


@pytest.mark.xfail(strict=True, reason="members_asof reconstructs backward from today's "
                   "`current`; dropping change rows after D (keeping current) resurrects "
                   "later adds -> as-of-D depends on post-D rows. See gaps doc #1.")
def test_truncating_change_rows_after_D_leaves_universe_identical():
    d = history()
    D = "2021-01-01"
    full = U.members_asof(D, d)
    cut = {"current": d["current"],
           "changes": [c for c in d["changes"] if c["date"] <= D]}
    assert U.members_asof(D, cut) == full


# --------------------------------------------- shared synthetic panel + placebo (4)
def make_panel(n_months=300, n_names=40, mu=0.007, sigma=0.05):
    rng = random.Random(SEED)
    names = [f"T{i:02d}" for i in range(n_names)]
    dates = [f"{2000 + i // 12}-{i % 12 + 1:02d}-28" for i in range(n_months)]
    rets = {t: [rng.gauss(mu, sigma) for _ in dates] for t in names}
    # churn: second half of names join at month 60, first 5 leave at month 200
    changes = [{"date": dates[min(60, len(dates) - 1)], "add": t, "remove": None} for t in names[20:]]
    changes += [{"date": dates[min(200, len(dates) - 1)], "add": None, "remove": t} for t in names[:5]]
    current = sorted(set(names) - set(names[:5]))
    return names, dates, rets, {"current": current, "changes": changes}


def test_random_placebo_universe_has_no_excess_return_vs_spy_like_benchmark():
    names, dates, rets, d = make_panel()
    rng = random.Random(SEED + 1)
    excess = []
    for j in range(61, len(dates) - 1):
        mem = sorted(U.members_asof(dates[j], d))
        assert len(mem) >= 20
        pick = rng.sample(mem, 10)                       # random placebo, no signal
        port = statistics.mean(rets[t][j + 1] for t in pick)
        bench = statistics.mean(rets[t][j + 1] for t in names)  # SPY-like EW index
        excess.append(port - bench)
    t = statistics.mean(excess) / (statistics.pstdev(excess) / math.sqrt(len(excess)))
    assert abs(t) < 3.0, f"placebo shows spurious edge, t={t:.2f}"


# ------------------------------------------------- momentum_pit CLI-ish harness
def load_momentum_pit(tmp_path, monkeypatch, hist, prices_csv=None):
    """Import backend/momentum_pit.py with fetch_history + yfinance stubbed."""
    yf = types.ModuleType("yfinance")
    yf.download = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("network disabled"))
    monkeypatch.setitem(sys.modules, "yfinance", yf)
    monkeypatch.setattr(U, "fetch_history", lambda force=False: hist)
    monkeypatch.delitem(sys.modules, "momentum_pit", raising=False)
    mp = importlib.import_module("momentum_pit")
    p = tmp_path / "sp500_monthly.csv"
    if prices_csv is not None:
        p.write_text(prices_csv)
    monkeypatch.setattr(mp, "CACHE", str(p))
    return mp, p


def prices_csv(names, dates, rets, n_months=None):
    n_months = n_months or len(dates)
    lines = ["Date," + ",".join(names)]
    px = {t: 100.0 for t in names}
    for i in range(n_months):
        for t in names:
            px[t] *= 1 + rets[t][i]
        lines.append(dates[i] + "," + ",".join(f"{px[t]:.6f}" for t in names))
    return "\n".join(lines) + "\n"


# ----------------------------------------------- (5) < 20 observations
@pytest.mark.xfail(strict=True, reason="momentum_pit.main() silently `continue`s when <20 "
                   "names, prints 'months tested 0', then crashes in statistics.mean([]); "
                   "never marks 'insufficient data'. See gaps doc #2.")
def test_fewer_than_20_observations_marked_insufficient_and_not_computed(
        tmp_path, monkeypatch, capsys):
    names, dates, rets, _ = make_panel(n_months=40, n_names=10)
    hist = {"current": names, "changes": []}
    mp, _p = load_momentum_pit(tmp_path, monkeypatch, hist,
                               prices_csv(names, dates, rets))
    mp.main()
    out = capsys.readouterr().out.lower()
    assert "insufficient data" in out
    assert "sharpe" not in out and "significant" not in out  # nothing computed


def test_twenty_or_more_names_are_computed(tmp_path, monkeypatch, capsys):
    """Benchmark: a healthy panel runs end to end and reports."""
    names, dates, rets, d = make_panel(n_months=120, n_names=40)
    hist = {"current": names, "changes": []}
    mp, _p = load_momentum_pit(tmp_path, monkeypatch, hist,
                               prices_csv(names, dates, rets))
    mp.main()
    assert "LONG-SHORT" in capsys.readouterr().out


# ------------------------------------------------ (6) bad files never skipped
def expect_loud_failure(fn, path):
    """Must raise (=> non-zero exit) and the message must name the file."""
    with pytest.raises((Exception, SystemExit)) as ei:
        fn()
    if isinstance(ei.value, SystemExit):
        assert ei.value.code not in (0, None)
    assert Path(path).name in str(ei.value), f"error does not name file: {ei.value!r}"


HIST_CASES = {
    "empty": "",
    "malformed": "{not json",
    "wrong_shape": json.dumps([1, 2, 3]),
    "nan_date": json.dumps({"current": ["A"], "changes": [{"date": "NaN", "add": "A", "remove": None}]}),
    "inf_date": json.dumps({"current": ["A"], "changes": [{"date": "inf", "add": None, "remove": "B"}]}),
    "duplicate_dates": json.dumps({"current": ["A"], "changes": [
        {"date": "2020-01-02", "add": "A", "remove": None},
        {"date": "2020-01-02", "add": "A", "remove": None}]}),
    "non_monotonic_dates": json.dumps({"current": ["A"], "changes": [
        {"date": "2020-05-01", "add": "A", "remove": None},
        {"date": "2020-01-01", "add": None, "remove": "B"},
        {"date": "2020-03-01", "add": "C", "remove": None}]}),
}


@pytest.mark.xfail(strict=True, reason="fetch_history swallows every cache error "
                   "(`except Exception: pass`), validates nothing, and falls through to "
                   "the network; errors never name the cache file. See gaps doc #3.")
@pytest.mark.parametrize("case", sorted(HIST_CASES))
def test_bad_history_cache_fails_loudly_and_names_file(case, tmp_path, monkeypatch):
    p = write_cache(tmp_path, monkeypatch, HIST_CASES[case])
    expect_loud_failure(lambda: U.members_asof("2020-06-01"), p)


def test_missing_history_cache_does_not_use_stale_data_silently(tmp_path, monkeypatch):
    """Missing cache => network path; with network down it must error, not return empty."""
    monkeypatch.setattr(U, "CACHE", str(tmp_path / "absent.json"))
    with pytest.raises(Exception):
        U.members_asof("2020-06-01")


def _good_hist_and_prices():
    names, dates, rets, _ = make_panel(n_months=40, n_names=25)
    return names, dates, rets, {"current": names, "changes": []}


def _mutate(csv, kind):
    head, *rows = csv.strip().split("\n")
    if kind == "nan":
        rows[10] = ",".join(rows[10].split(",")[:2] + ["nan"] + rows[10].split(",")[3:])
    elif kind == "inf":
        rows[10] = ",".join(rows[10].split(",")[:2] + ["inf"] + rows[10].split(",")[3:])
    elif kind == "duplicate_dates":
        rows[11] = rows[10].split(",")[0] + "," + rows[11].split(",", 1)[1]
    elif kind == "non_monotonic":
        rows[10], rows[11] = rows[11], rows[10]
    elif kind == "empty":
        return ""
    elif kind == "malformed":
        return head + "\n" + "x,y,z\n"
    return head + "\n" + "\n".join(rows) + "\n"


@pytest.mark.xfail(strict=True, reason="momentum_pit.load_prices/main read the price cache "
                   "with no validation: NaN/inf/duplicate/non-monotonic rows are silently "
                   "dropped or absorbed, empty/malformed files give errors not naming the "
                   "file. See gaps doc #4.")
@pytest.mark.parametrize("kind", ["nan", "inf", "duplicate_dates", "non_monotonic",
                                  "empty", "malformed"])
def test_bad_price_file_fails_loudly_and_names_file(kind, tmp_path, monkeypatch):
    names, dates, rets, hist = _good_hist_and_prices()
    bad = _mutate(prices_csv(names, dates, rets), kind)
    mp, p = load_momentum_pit(tmp_path, monkeypatch, hist, bad)
    expect_loud_failure(mp.main, p)
