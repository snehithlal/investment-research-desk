import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from research_desk import calc, db
from research_desk.api import app
from research_desk.services import explore, sync
from research_desk.sources import amfi

HEADER = "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date"
TODAY = date(2026, 12, 3)


def amfi_file():
    return "\n".join([
        HEADER, "", "Open Ended Schemes(Equity Scheme - Flexi Cap Fund)", "", "Alpha Mutual Fund", "",
        "101;INF000000101;-;Alpha Flexi Cap Fund;Direct;Growth;200.0;03-Dec-2026",
        "102;INF000000102;-;Beta Flexi Cap Fund;Direct Plan;Growth Option;150.0;03-Dec-2026",
        "103;INF000000103;-;Alpha Flexi Cap Fund;Regular;Growth;180.0;03-Dec-2026",
        "104;INF000000104;INF000000105;Alpha Growth Fund;Direct;IDCW;20.0;03-Dec-2026",
        "106;INF000000106;-;Gamma Flexi Cap Fund;;;90.0;03-Dec-2026",
        "", "Open Ended Schemes(Debt Scheme - Short Duration Fund)", "", "Beta Mutual Fund", "",
        "201;INF000000201;-;Beta Short Term Fund - Direct Plan - Growth;;;55.0;03-Dec-2026",
        "", "Close Ended Schemes(Income)", "",
        "301;INF000000301;-;Old Closed Fund;Direct;Growth;12.0;03-Dec-2026",
    ])


def steady(years, annual, dip=0.0):
    """Daily NAVs growing at `annual` percent, with an optional fall half way through."""
    days = [TODAY - timedelta(days=i) for i in range(int(years * 365.25) + 5, -1, -1)]
    days = [d for d in days if d.weekday() < 5]
    out, middle = [], len(days) // 2
    for i, day in enumerate(days):
        value = 100 * (1 + annual / 100) ** ((day - days[0]).days / 365.25)
        if dip and middle <= i < middle + 120:
            value *= 1 - dip * (1 - abs(i - middle - 60) / 60)
        out.append((day.isoformat(), value))
    return out


def payload(series):
    return json.dumps({"data": [{"date": date.fromisoformat(d).strftime("%d-%m-%Y"), "nav": str(v)} for d, v in series]})


SERIES = {"101": steady(8, 14), "102": steady(8, 9, dip=0.3), "106": steady(2, 20), "201": steady(8, 7)}


def fake(url):
    return payload(SERIES[url.rsplit("/", 1)[1]])


@pytest.fixture
def catalogue():
    explore.refresh_catalogue(fetch=lambda url: amfi_file())
    explore.start_download(["101", "102", "106", "201"], background=False, fetch=fake, pause=0)


def test_catalogue_keeps_only_open_direct_growth(catalogue):
    with db.session() as conn:
        rows = {r["code"]: r for r in explore.search(conn, "")}
    assert set(rows) == {"101", "102", "106", "201"}
    assert rows["101"]["category"] == "Equity - Flexi Cap"
    assert rows["201"]["fund_house"] == "Beta Mutual Fund"
    assert rows["106"]["plan_status"] == "unstated"
    assert rows["201"]["plan_status"] == "direct_growth"


def test_fund_with_growth_in_its_name_is_not_taken_for_a_growth_option():
    scheme = amfi.parse_navall(amfi_file())[3]
    assert scheme["base_name"] == "Alpha Growth Fund"
    assert amfi.plan_status(scheme) == "other"


def test_search_matches_every_word(catalogue):
    with db.session() as conn:
        assert [r["code"] for r in explore.search(conn, "beta short")] == ["201"]


def test_volatility_and_jump():
    assert calc.volatility([100.0] * 100) == 0
    assert calc.has_jump([10, 10.1, 20]) and not calc.has_jump([10, 10.5])


def test_ranking_prefers_higher_steadier_fund(catalogue):
    with db.session() as conn:
        result = explore.rank(conn, "Equity - Flexi Cap", 5, explore.DEFAULT_WEIGHTS, unstated=True)
    assert [r["code"] for r in result["ranked"]] == ["101", "102"]
    assert result["ranked"][0]["score"] == 100 and result["ranked"][1]["score"] == 0
    assert result["ranked"][0]["window_return"] == pytest.approx(14, abs=0.2)
    assert result["ranked"][1]["worst_fall"] < -20
    assert result["others"][0]["code"] == "106"
    assert "Less than 5 years" in result["others"][0]["why"]
    assert result["ranked"][0]["reasons"][0] == "Ranks 1 of 2 on your weights"


def test_unstated_plans_are_left_out_unless_asked(catalogue):
    with db.session() as conn:
        result = explore.rank(conn, "Equity - Flexi Cap", 5, explore.DEFAULT_WEIGHTS)
    assert result["total"] == 2


def test_sip_backtest_matches_a_flat_and_a_doubling_fund():
    flat = [((TODAY - timedelta(days=i)).isoformat(), 10.0) for i in range(800, -1, -1)]
    result = calc.sip_backtest({"a": flat}, {"a": 1000}, 2)
    assert result["invested"] == result["months"] * 1000 == pytest.approx(result["value"])
    assert result["xirr"] == pytest.approx(0, abs=0.01)
    rising = steady(4, 12)
    grown = calc.sip_backtest({"a": rising}, {"a": 1000}, 3)
    assert grown["xirr"] == pytest.approx(12, abs=0.2)


def test_blended_index_of_flat_and_rising():
    flat = [("2026-01-01", 10.0), ("2026-01-02", 10.0)]
    rise = [("2026-01-01", 10.0), ("2026-01-02", 11.0)]
    assert calc.blended_index({"a": flat, "b": rise}, {"a": 1, "b": 1})[-1][1] == pytest.approx(105)


def test_plan_checks_and_results(catalogue):
    items = [{"code": "101", "monthly": 8000}, {"code": "102", "monthly": 2000}]
    with db.session() as conn:
        plan = explore.evaluate_plan(conn, items, 2, 0, (7, 10, 13))
    text = " ".join(c["text"] for c in plan["checks"])
    assert "under 3 years" in text and "2 funds are in" in text and "80%" in text
    assert plan["monthly"] == 10000 and plan["past"]["invested"] > 0
    assert plan["mix_fall"] < 0 and len(plan["growth"]) == 2


def test_track_adds_to_my_funds_without_renaming_existing(catalogue):
    with db.session() as conn:
        conn.execute("INSERT INTO instrument (kind, name, isin) VALUES ('mf', 'My Alpha', 'INF000000101')")
        done = explore.track(conn, [{"code": "101", "monthly": 4000}, {"code": "201", "monthly": 1000}])
        names = {r["isin"]: r for r in db.rows(conn, "SELECT * FROM instrument")}
        planned = db.rows(conn, "SELECT SUM(planned_amount) AS p, SUM(monthly_amount) AS m FROM sip")[0]
        navs = conn.execute("SELECT COUNT(*) FROM mf_nav").fetchone()[0]
    assert done == {"added": 1, "updated": 1}
    assert names["INF000000101"]["name"] == "My Alpha"
    assert names["INF000000201"]["asset_class"] == "debt_fund"
    assert planned == {"p": 5000, "m": 0} and navs > 1000


def test_daily_sync_fills_the_catalogue():
    sync.sync_nav_latest(fetch=lambda url: amfi_file())
    with db.session() as conn:
        assert explore.categories(conn)["total"] == 4


def test_auto_status_counts_funds_ready(catalogue):
    client = TestClient(app, base_url="http://127.0.0.1", headers={"X-Research-Desk": "1"})
    status = client.get("/api/auto/status").json()
    assert status["funds"] == 3 and status["ready"] == 3 and status["running"] is False


def test_api_flow(catalogue):
    client = TestClient(app, base_url="http://127.0.0.1")
    post = {"X-Research-Desk": "1"}
    assert client.get("/api/explore/categories").json()["total"] == 4
    ranked = client.post("/api/explore/rank", headers=post, json={"category": "Equity - Flexi Cap", "weights": explore.DEFAULT_WEIGHTS})
    assert ranked.status_code == 200 and len(ranked.json()["ranked"]) == 2
    assert client.put("/api/explore/basket", headers=post, json={"items": [{"code": "101", "monthly": 5000}]}).status_code == 200
    assert client.get("/api/explore/basket").json()[0]["monthly"] == 5000
    assert client.post("/api/explore/plan", headers=post, json={"items": [{"code": "101", "monthly": 5000}]}).json()["monthly"] == 5000
    assert client.get("/api/explore/fund/101").json()["metrics"]["5"]["window_return"] is not None
    assert client.get("/api/explore/fund/999").status_code == 400
    assert client.put("/api/explore/basket", json={"items": []}).status_code == 403


def test_old_download_is_asked_for_again_not_called_closed(catalogue):
    with db.session() as conn:
        conn.execute("DELETE FROM scheme_nav WHERE code = '102' AND date > '2026-09-01'")
        conn.execute("UPDATE scheme SET history_fetched = '2026-09-01' WHERE code = '102'")
        result = explore.rank(conn, "Equity - Flexi Cap", 5, explore.DEFAULT_WEIGHTS)
    assert result["pending"] == 1 and all(r["code"] != "102" for r in result["others"])
