from datetime import date, datetime
from pathlib import Path

import pytest

from research_desk import config, db
from research_desk.services import seed, sync
from research_desk.sources import amfi, http, mfapi, nse

FIX = Path(__file__).parent / "fixtures"
read = lambda name: (FIX / name).read_text()


def test_amfi():
    rows = amfi.parse_navall(read("navall.txt"))
    assert len(rows) == 1
    assert rows[0]["nav"] == 96.15 and rows[0]["date"] == "2026-12-03"
    assert rows[0]["name"].endswith("Direct Growth")
    with pytest.raises(ValueError):
        amfi.parse_navall("<html>blocked</html>")


def test_mfapi_sorted_and_tolerant():
    import json

    assert mfapi.parse_history(json.loads(read("mfapi.json"))) == [("2026-12-02", 95.8), ("2026-12-03", 96.15)]


def test_bhav_filters_series_and_rejects_stale():
    rows = nse.parse_bhav(read("bhav.csv"), date(2026, 12, 3))
    assert [r["symbol"] for r in rows] == ["HDFCBANK", "DLF"]
    assert rows[0]["delivery_pct"] == 60.0 and rows[1]["delivery_pct"] is None
    with pytest.raises(nse.StaleFile):
        nse.parse_bhav(read("bhav.csv"), date(2026, 12, 4))


def test_index_file():
    rows = nse.parse_index_close(read("indices.csv"), date(2026, 12, 3))
    assert rows == [{"name": "Nifty 50", "date": "2026-12-03", "close": 105.0, "change_pct": 5.0, "pe": 20.5, "pb": 3.1, "div_yield": 1.2}]


def test_last_complete_day():
    at = lambda *a: sync.last_complete_day(datetime(*a, tzinfo=config.IST))
    assert at(2026, 12, 4, 18, 0) == date(2026, 12, 4)
    assert at(2026, 12, 4, 9, 0) == date(2026, 12, 3)
    assert at(2026, 12, 6, 20, 0) == date(2026, 12, 4)  # Sunday


def test_price_sync_is_idempotent_and_records_missing_days():
    calls = []

    def fetch(url):
        calls.append(url)
        if "03122026" in url:
            return read("bhav.csv")
        raise http.NotFound(url)

    first = sync.sync_prices(days=2, fetch=fetch, pause=0, today=date(2026, 12, 3))
    assert first == "loaded 1 days, 1 with no file"
    sync.sync_prices(days=2, fetch=fetch, pause=0, today=date(2026, 12, 3))
    with db.session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM price_eod").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM missing_day").fetchone()[0] == 1


def test_sync_stops_when_source_is_down():
    def fetch(url):
        raise http.FetchError("blocked")

    with pytest.raises(ValueError, match="3 failures"):
        sync.sync_prices(days=10, fetch=fetch, pause=0, today=date(2026, 12, 3))


def test_nav_history_refetched_after_a_gap():
    with db.session() as conn:
        ident = seed.upsert_instrument(conn, {"kind": "mf", "name": "F", "isin": "INF879O01027"})
        conn.executemany("INSERT INTO mf_nav VALUES (?, date('2025-01-01', ?), 1)", [(ident, "+%d day" % i) for i in range(250)])
        assert not sync._needs_history(conn, ident)
        conn.execute("INSERT INTO mf_nav VALUES (?, '2026-12-03', 2)", (ident,))
        assert sync._needs_history(conn, ident)


def test_nav_sync_flags_wrong_isin():
    with db.session() as conn:
        seed.upsert_instrument(conn, {"kind": "mf", "name": "PPFAS", "isin": "INF879O01027"})
        seed.upsert_instrument(conn, {"kind": "mf", "name": "Unknown", "isin": "INF111111111"})
    with pytest.raises(ValueError, match="Unknown not found"):
        sync.sync_nav_latest(fetch=lambda url: read("navall.txt"))
    with db.session() as conn:
        assert conn.execute("SELECT nav FROM mf_nav").fetchone()[0] == 96.15


@pytest.mark.parametrize("row, accepted", [
    ("127042;INF247L01445;-;Motilal Oswal Midcap Fund;;;122.4803;02-Dec-2026", True),
    ("127042;INF247L01445;-;Motilal Oswal Midcap Fund;Regular;Growth;108.0;02-Dec-2026", False),
    ("127042;INF247L01445;-;Motilal Oswal Midcap Fund - Regular Plan;;;108.0;02-Dec-2026", False),
    ("127042;INF000000001;INF247L01445;Motilal Oswal Midcap Fund;;;30.0;02-Dec-2026", False),
])
def test_scheme_with_blank_plan_and_option(row, accepted):
    text = "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date\n" + row
    with db.session() as conn:
        seed.upsert_instrument(conn, {"kind": "mf", "name": "Motilal", "isin": "INF247L01445"})
    if accepted:
        assert sync.sync_nav_latest(fetch=lambda url: text) == "updated 1 funds"
    else:
        with pytest.raises(ValueError, match="check the ISIN"):
            sync.sync_nav_latest(fetch=lambda url: text)
