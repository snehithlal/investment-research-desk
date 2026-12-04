import json

import pytest

from research_desk import db
from research_desk.services import backup, importer, portfolio, screener, seed, summarizer

PORTFOLIO = {
    "instruments": [
        {"kind": "mf", "name": "Fund A", "isin": "INF000000001", "asset_class": "equity_fund", "sip": 1000},
        {"kind": "mf", "name": "Fund B", "isin": "INF000000002", "asset_class": "debt_fund", "sip": 0},
        {"kind": "stock", "name": "HDFC Bank", "symbol": "HDFCBANK", "is_financial": 1, "asset_class": "stock", "holding": {"units": 10, "as_of": "2026-11-20"}},
    ],
    "settings": {"noted_totals": {"as_of": "2026-11-20", "mf_count": 2, "stock_count": 1, "mf_value": 5000, "mf_invested": 4000, "stock_value": 900}},
}


@pytest.fixture
def seeded(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(PORTFOLIO))
    seed.load(path)
    return path


def count(table):
    with db.session() as conn:
        return conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]


def test_seed_twice_does_not_duplicate(seeded):
    seed.load(seeded)
    assert count("instrument") == 3 and count("holding") == 1 and count("sip") == 2


def test_partial_holdings_never_replace_noted_totals(seeded):
    with db.session() as conn:
        conn.execute("INSERT INTO holding (instrument_id, noted_value, invested, as_of, source) VALUES (1, 100, 90, 'x', 'manual')")
        view = portfolio.overview(conn)
        assert view["value"]["amount"] == 5900
        assert view["mix_missing"] > 0
        assert not [a for a in view["alerts"] if a["type"] == "Concentration"]
        split = portfolio.allocate(conn, 1000)
        assert split["incomplete"] and all(r["current"] is None for r in split["rows"])
        conn.execute("INSERT INTO holding (instrument_id, noted_value, invested, as_of, source) VALUES (2, 200, 180, 'x', 'manual')")
        conn.execute("INSERT INTO price_eod (symbol, date, close) VALUES ('HDFCBANK', '2026-12-03', 70)")
        view = portfolio.overview(conn)
        assert view["value"]["amount"] == 1000 and view["fund_gain"] == 30
        assert [a for a in view["alerts"] if a["type"] == "Concentration"]
        assert not portfolio.allocate(conn, 1000)["incomplete"]


def test_import_holdings_preview_commit_repeat(seeded):
    content = b"Groww report,,,\nName: x,,,\nStock Name,ISIN,Quantity,Average Buy Price\nHDFC Bank,,12,\"1,000\"\nMystery Co,,5,10\nTotal,,,\n"
    parsed = importer.parse("h.csv", content, "holdings")
    assert [r["units"] for r in parsed["rows"]] == [12, 5] and len(parsed["skipped"]) == 1
    with db.session() as conn:
        result = importer.commit(conn, parsed, "holdings", "stock")
        assert result["added"] == 1 and result["unmatched"] == ["Mystery Co"]
        row = conn.execute("SELECT units, invested, source FROM holding WHERE instrument_id = 3").fetchone()
        assert tuple(row) == (12, 12000, "groww")


def test_clean_holdings_import_replaces_seeded_count_and_keeps_isin(seeded):
    parsed = importer.parse("h.csv", b"Stock Name,ISIN,Quantity\nHDFC BANK LTD,INE040A01034,12\nNew Co,INE000000009,1\n", "holdings")
    with db.session() as conn:
        result = importer.commit(conn, parsed, "holdings", "stock")
        assert result["added"] == 2 and result["needs_symbol"] == ["New Co"]
        assert conn.execute("SELECT isin FROM instrument WHERE id = 3").fetchone()[0] == "INE040A01034"
        noted = db.get_setting(conn, "noted_totals")
        assert "stock_count" not in noted and noted["mf_count"] == 2


def test_order_import_is_idempotent_and_keeps_twins(seeded):
    content = b"Date,Symbol,Type,Quantity,Price\n01-01-2026,HDFCBANK,BUY,1,100\n01-01-2026,HDFCBANK,BUY,1,100\n"
    parsed = importer.parse("o.csv", content, "orders")
    with db.session() as conn:
        assert importer.commit(conn, parsed, "orders", "stock")["added"] == 2
        assert importer.commit(conn, parsed, "orders", "stock") ["duplicates"] == 2


def test_xlsx_import():
    import io

    from openpyxl import Workbook

    book = Workbook()
    book.active.append(["Scheme Name", "Units", "Invested Value"])
    book.active.append(["Fund A", 10.5, 1000])
    buffer = io.BytesIO()
    book.save(buffer)
    assert importer.parse("h.xlsx", buffer.getvalue(), "holdings")["rows"][0]["units"] == 10.5


def test_screen_never_passes_missing_and_separates_banks():
    rules = db.DEFAULT_SETTINGS["screen_rules"]
    good = {"roce": 20, "debt_equity": 0.1, "profit_cagr_3y": 15, "pledge_pct": 0}
    assert screener.evaluate(good, rules, False)["status"] == "pass"
    assert screener.evaluate({**good, "pledge_pct": None}, rules, False)["status"] == "missing data"
    assert screener.evaluate({**good, "roce": 5}, rules, False)["status"] == "fail"
    assert screener.evaluate(good, rules, True)["status"] == "separate"


def test_backup_round_trip_and_bad_restore(seeded):
    saved = backup.snapshot()
    with db.session() as conn:
        conn.execute("DELETE FROM instrument")
    backup.restore(saved)
    assert count("instrument") == 3 and count("holding") == 1
    broken = json.loads(json.dumps(saved))
    broken["tables"]["sip"][0]["nonsense"] = 1
    with pytest.raises(backup.BackupError):
        backup.restore(broken)
    assert count("instrument") == 3 and count("sip") == 2


def test_encryption():
    blob = backup.encrypt({"secret": "HDFC"}, "correct horse")
    assert "HDFC" not in blob
    assert backup.decrypt(blob, "correct horse") == {"secret": "HDFC"}
    with pytest.raises(backup.BackupError):
        backup.decrypt(blob, "wrong passphrase")


def test_cloud_backup_with_fake_supabase(seeded, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test-key")
    stored = []

    def send(url, method="GET", data=None, **_):
        if method == "POST":
            stored.append(json.loads(data))
            return b"[]"
        if "select=payload" in url:
            return json.dumps([{"payload": stored[-1]["payload"]}]).encode()
        return b"[]"

    backup.cloud_push("a long passphrase", send)
    assert "HDFC" not in json.dumps(stored)
    assert backup.cloud_restore("a long passphrase", send).startswith("restored")


def test_summary_marks_unsupported_quotes(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    text = "Revenue grew on higher volumes. " * 20
    reply = {"content": [{"type": "text", "text": json.dumps({"revenue_drivers": [
        {"point": "Volumes", "quote": "Revenue grew on higher volumes."}, {"point": "Invented", "quote": "margins doubled"}]})}]}
    out = summarizer.summarise(text, send=lambda *a, **k: json.dumps(reply).encode())
    assert [i["verified"] for i in out["result"]["revenue_drivers"]] == [True, False]
    monkeypatch.delenv("LLM_PROVIDER")
    with pytest.raises(summarizer.SummaryError):
        summarizer.summarise(text)
