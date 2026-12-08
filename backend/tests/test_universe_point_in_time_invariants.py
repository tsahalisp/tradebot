"""Point-in-time invariants for the universe tooling (backend/universe.py, momentum_pit.py).

All data is synthetic (tmp_path, fixed seeds); requests/yfinance are stubbed so nothing
touches the network. Tests marked xfail(strict=True) document REAL gaps; the code is
deliberately not fixed (see docs/universe_pit_gaps_2026-12-08.md).
Benchmark: a placebo random-membership universe vs a SPY-like series must show no edge.
"""
import json
import math
import random
import statistics
import sys
import types

import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import universe as U  # noqa: E402

CURRENT = ["AAA", "BBB", "NEW1", "NEW2"]
CHANGES = [  # NEW1 added 2021-03-01 (nobody removed); GONE removed 2020-06-15 for BBB's slot
    {"date": "2020-06-15", "add": "BBB", "remove": "GONE"},
    {"date": "2021-03-01", "add": "NEW1", "remove": None},
    {"date": "2022-09-30", "add": "NEW2", "remove": "DEAD"},
]


def hist(current=None, changes=None):
    return {"current": list(CURRENT if current is None else current),
            "changes": [dict(c) for c in (CHANGES if changes is None else changes)],
            "fetched": "2026-12-08"}


@pytest.fixture
def no_net(monkeypatch, tmp_path):
    """Point the cache at tmp_path and make any network attempt fail loudly."""
    cache = tmp_path / "sp500_history.json"
    monkeypatch.setattr(U, "CACHE", str(cache))
    calls = []

    def boom(*a, **k):
        calls.append(a)
        raise RuntimeError("network blocked in tests")
    monkeypatch.setitem(sys.modules, "requests", types.SimpleNamespace(get=boom))
    try:
        import pandas  # noqa: F401
    except ImportError:  # fetch_history imports it before parsing; never reached past get()
        monkeypatch.setitem(sys.modules, "pandas", types.SimpleNamespace())
    return cache, calls


# ---- (1) no lookahead -------------------------------------------------------------
def test_asof_on_change_date_counts_change_as_effective():
    assert "NEW1" in U.members_asof("2021-03-01", hist())
    assert "NEW1" not in U.members_asof("2021-02-28", hist())


def test_future_rows_for_unrelated_names_do_not_change_universe_at_D():
    base = U.members_asof("2020-01-01", hist())
    extra = hist(current=CURRENT + ["ZZZ"],
                 changes=CHANGES + [{"date": "2025-01-01", "add": "ZZZ", "remove": None}])
    assert U.members_asof("2020-01-01", extra) == base


@pytest.mark.xfail(strict=True, reason="members_asof rebuilds the past by undoing changes "
                   "AFTER D from today's list; dropping post-D rows changes the result "
                   "(gap G1, docs/universe_pit_gaps_2026-12-08.md)")
def test_truncating_rows_after_D_gives_identical_universe():
    D = "2020-12-31"
    full = U.members_asof(D, hist())
    cut = hist(changes=[c for c in CHANGES if c["date"] <= D])
    assert U.members_asof(D, cut) == full


# ---- (2) survivorship ---------------------------------------------------------------
def test_removed_names_present_before_removal_absent_after():
    h = hist()
    assert {"GONE", "DEAD"} <= U.members_asof("2019-01-01", h)
    assert "GONE" not in U.members_asof("2020-06-15", h)
    assert "DEAD" in U.members_asof("2022-09-29", h)
    assert "DEAD" not in U.members_asof("2022-09-30", h)
    assert {"GONE", "DEAD"} <= set(U.ever_members(h))


def test_added_names_absent_before_add_date():
    h = hist()
    assert "NEW1" not in U.members_asof("2021-02-28", h)
    assert "NEW2" not in U.members_asof("2022-09-29", h)
    assert "NEW2" in U.members_asof("2022-09-30", h)
    assert "BBB" not in U.members_asof("2020-06-14", h)


# ---- (3) placebo vs SPY-like benchmark ------------------------------------------------
def test_placebo_random_membership_has_no_excess_return():
    rng = random.Random(1208)
    tickers = [f"T{i:03d}" for i in range(200)]
    months = [f"{2010 + m // 12}-{m % 12 + 1:02d}-28" for m in range(180)]
    rets = {t: [rng.gauss(0.008, 0.06) for _ in months] for t in tickers}
    spy = [statistics.mean(rets[t][m] for t in tickers) for m in range(len(months))]  # SPY-like EW
    # random add/remove log, then membership reconstructed through the real code
    changes = []
    cur = set(rng.sample(tickers, 100))
    out = [t for t in tickers if t not in cur]
    for m in reversed(range(0, len(months), 3)):
        a, r = rng.choice(out), rng.choice(sorted(cur))
        changes.append({"date": months[m], "add": a, "remove": r})
        cur.discard(a); cur.add(r); out.remove(a); out.append(r)  # walk back
    h = {"current": sorted(set(tickers) - set(out)), "changes": changes}
    excess = []
    for m, d in enumerate(months):
        mem = sorted(U.members_asof(d, h))
        assert mem
        excess.append(statistics.mean(rets[t][m] for t in mem) - spy[m])
    t_stat = statistics.mean(excess) / (statistics.stdev(excess) / math.sqrt(len(excess)))
    assert abs(t_stat) < 3.0, f"placebo shows excess return, t={t_stat:.2f}"


# ---- (4)/(6) bad / missing files must be flagged, naming the file ------------------------
def write(cache, obj, raw=None):
    cache.write_text(raw if raw is not None else json.dumps(obj))


def test_clean_file_loads_with_no_network(no_net):
    cache, calls = no_net
    write(cache, hist())
    assert U.fetch_history()["current"] == CURRENT and not calls


BAD = {
    "duplicate_current": hist(current=CURRENT + ["AAA"]),
    "nan_ticker": hist(changes=CHANGES + [{"date": "2023-01-01", "add": float("nan"), "remove": None}]),
    "inf_ticker": hist(changes=CHANGES + [{"date": "2023-01-01", "add": float("inf"), "remove": None}]),
    "empty_input": {"current": [], "changes": []},
    "non_monotonic_dates": hist(changes=[CHANGES[1], CHANGES[0], CHANGES[2]]),
}


def _flagged(cache, name):
    """True if loading raises or returns a flag mentioning the file; silent success -> False."""
    try:
        res = U.fetch_history()
    except Exception as e:  # noqa: BLE001 - any loud failure naming the file counts
        return cache.name in str(e) or str(cache) in str(e)
    return isinstance(res, dict) and any(k in res for k in ("flags", "warnings", "errors"))


@pytest.mark.parametrize("case", sorted(BAD))
@pytest.mark.xfail(strict=True, reason="fetch_history validates nothing (gap G2): bad content "
                   "is returned silently and the file is never named")
def test_bad_content_is_flagged_naming_file(no_net, case):
    cache, _ = no_net
    write(cache, BAD[case])
    assert _flagged(cache, case)


@pytest.mark.parametrize("raw", ["{not json", '{"current": ["AAA"], "chan', "", "[]", '{"changes": []}'])
@pytest.mark.xfail(strict=True, reason="malformed cache is swallowed by `except Exception: pass` "
                   "and falls through to a network refetch (gap G3)")
def test_malformed_file_never_silently_skipped(no_net, raw):
    cache, calls = no_net
    write(cache, None, raw=raw)
    try:
        U.fetch_history()
    except Exception as e:  # noqa: BLE001
        assert cache.name in str(e), f"error does not name the file: {e}"
        assert not calls, "silently skipped the bad file and went to the network"
    else:
        pytest.fail("malformed file accepted silently")


def test_missing_file_triggers_visible_fetch_attempt_not_empty_universe(no_net):
    cache, calls = no_net
    assert not cache.exists()
    with pytest.raises(RuntimeError, match="network blocked"):
        U.fetch_history()
    assert calls  # absent cache -> explicit refetch, never an empty universe


# ---- (5) <20 observations + price-file handling in momentum_pit (needs pandas) -----------
@pytest.fixture
def mp(monkeypatch, tmp_path):
    pytest.importorskip("pandas")
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(
        download=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("network blocked"))))
    monkeypatch.setattr(U, "fetch_history", lambda force=False: hist())
    sys.modules.pop("momentum_pit", None)
    import momentum_pit
    monkeypatch.setattr(momentum_pit, "CACHE", str(tmp_path / "px.csv"))
    return momentum_pit


def _panel(path, n_tickers, months=40, seed=7):
    rng = random.Random(seed)
    idx = [f"{2018 + m // 12}-{m % 12 + 1:02d}-28" for m in range(months)]
    lines = ["Date," + ",".join(f"S{i}" for i in range(n_tickers))]
    px = [50.0] * n_tickers
    for d in idx:
        px = [p * (1 + rng.gauss(0.01, 0.05)) for p in px]
        lines.append(d + "," + ",".join(f"{p:.4f}" for p in px))
    path.write_text("\n".join(lines))


@pytest.mark.xfail(strict=True, reason="months with <20 names are silently `continue`d and an "
                   "all-skipped run crashes in statistics; never marked 'insufficient data' (gap G4)")
def test_fewer_than_20_observations_marked_insufficient(mp, tmp_path, capsys):
    _panel(tmp_path / "px.csv", n_tickers=15)
    mp.ev[:] = [f"S{i}" for i in range(15)]
    mp.d = hist()
    try:
        mp.main()
    except Exception:  # noqa: BLE001
        pass
    assert "insufficient data" in capsys.readouterr().out.lower()


@pytest.mark.xfail(strict=True, reason="load_prices swallows every download error and writes an "
                   "EMPTY price cache instead of failing (gap G5)")
def test_missing_price_file_not_silently_replaced_by_empty_panel(mp, tmp_path):
    mp.ev[:] = ["AAA", "BBB"]
    with pytest.raises(Exception):
        mp.load_prices()
    assert not (tmp_path / "px.csv").exists()


@pytest.mark.xfail(strict=True, reason="load_prices returns NaN/inf prices from the CSV unflagged (gap G2)")
def test_nan_inf_prices_flagged_naming_file(mp, tmp_path):
    p = tmp_path / "px.csv"
    p.write_text("Date,AAA\n2020-01-31,10\n2020-02-29,inf\n2020-03-31,nan\n")
    with pytest.raises(Exception, match="px.csv"):
        mp.load_prices()
