# Paper-portfolio NAV freshness: audit and gaps (2026-12-07)

## What exists
- **No** `tools/stale_data_alarm`, no file-based NAV loader, no CLI, no exit-code convention. A repo-wide grep for stale/fresh finds nothing relevant.
- The only per-portfolio NAV code is `backend/paper.py` on the sqlite ledger in `backend/database.py` (`paper_book`, `paper_marks`):
  `track()`, `step()` (marks on the latest daily bar, idempotent on `last_date`), `portfolio()`, `untrack()`. It is exposed through the `/paper/*` HTTP endpoints in `main.py`.
- `step()` surfaces a data-feed exception per book (`{"error": ...}`). Nothing else is checked.
- Existing tests: `backend/tests/test_data_loading_quality.py` covers datasource and holdings CSV ingest, not NAV freshness. 10 pass, 10 xfail.
- The reference checker and CLI inside the new test file are **test code** that pins the intended contract: exit 0 clean, 1 flagged, 2 usage, with the portfolio and file named in each line of output. They are not repo code.

## Gaps (each pinned by a strict-xfail test in `backend/tests/test_paper_nav_freshness_failure_modes.py`)
| # | Gap in real code | Proposed fix (not applied) |
|---|---|---|
| 1 | `portfolio()` has no as-of date or staleness. A book last marked months ago looks fresh. | Add `portfolio(asof=None, max_stale_bd=3)`. Compute `numpy.busday_count(last_mark_date, asof)` per book. Add `"stale": True` and a top-level `"warnings"` list that names the book. |
| 2 | Zero, negative or inf equity yields a `return_pct` with no flag. | Check `math.isfinite(e) and e > 0` on every mark. Flag the book `"invalid_nav"` and leave it out of the totals. |
| 3 | A NULL (stored NaN) equity makes `round(None)` raise `TypeError`, which kills the report for all books. | Wrap per book. On a bad value, emit `{"book_id": ..., "error": "invalid equity"}` and continue. |
| 4 | There is no minimum-observation rule. | If `nmarks < 20`, set `"status": "insufficient data"` and `return_pct = None`. |
| 5 | A missing or empty ledger: `init_db()` silently creates an empty DB, and `portfolio()` returns `count: 0` with no error. | Return a `"warnings": ["no active books / ledger just created"]` entry. For a CLI, exit non-zero. |
| 6 | `step()` silently `continue`s when a product returns fewer than 5 bars. The book is absent from the result. | Append `{"book_id": ..., "error": "insufficient bars"}`. |
| 7 | `step()` marks a book on a months-old last bar with no warning. | Compare the last bar date with the as-of date, and add `"stale_bar": True` to the stepped entry. |
| 8 | There is no benchmark comparison. No SPY-relative excess return or placebo is computed per book. | Add an `excess_vs_spy` field computed on common dates only. Flag the book `"ends_before_benchmark"` when its last mark is older than SPY's. |
| 9 | There is no CLI or exit-code convention for CI or night-shift use. | Add `tools/stale_data_alarm.py` with `--asof`, `--max-stale-bd`, `--min-obs` and `--spy`. Exit 0 for clean, 1 for any flag, 2 for usage. Print `FLAGGED portfolio=<name> file=<path> flags=...` for each flagged portfolio. |

Once a fix lands, its strict xfail will XPASS and fail the run. Remove the marker at that point.
