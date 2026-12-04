from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from research_desk import calc, categories, db
from research_desk.api import app
from research_desk.services import explore, guide

from .test_explore import HEADER, TODAY, payload, steady

# (code, heading, name, yearly growth, years of history)
FUNDS = [
    ("1", "Other Scheme - Index Funds", "Alpha Nifty 50 Index Fund", 11, 8),
    ("2", "Index Funds - Equity Funds", "Beta Nifty 50 Index Fund", 12, 8),
    ("3", "Index Funds - Equity Funds", "Beta Nifty Next 50 Index Fund", 30, 8),
    ("10", "Equity Scheme - Flexi Cap Fund", "Alpha Flexi Cap Fund", 15, 8),
    ("11", "Equity Schemes - Flexi Cap Fund", "Beta Flexi Cap Fund", 12, 8),
    ("12", "Equity Schemes - Flexi Cap Fund", "Gamma Flexi Cap Fund", 9, 8),
    ("20", "Equity Scheme - Mid Cap Fund", "Alpha Mid Cap Fund", 18, 8),
    ("21", "Equity Schemes - Mid Cap Fund", "Beta Mid Cap Fund", 14, 8),
    ("30", "Equity Scheme - Small Cap Fund", "Alpha Small Cap Fund", 16, 8),
    ("31", "Equity Schemes - Small Cap Fund", "Beta Small Cap Fund", 13, 8),
    ("40", "Debt Scheme - Short Duration Fund", "Alpha Short Term Fund", 7, 8),
    ("41", "Income/Debt Oriented Schemes - Short Term Fund", "Beta Short Term Fund", 6, 8),
    ("50", "Other Scheme - FoF Domestic", "Alpha Gold Fund", 14, 8),
    ("51", "Fund of Funds Scheme (Domestic) - Fund of Funds Scheme (Domestic)", "Beta Gold ETF FOF", 13, 8),
    ("52", "Other Scheme - FoF Domestic", "Beta Gold and Silver FOF", 40, 8),
]


def amfi():
    lines = [HEADER, ""]
    for code, heading, name, _, _ in FUNDS:
        lines += ["Open Ended Schemes(%s)" % heading, "", "Demo Mutual Fund", "",
                  "%s;INF%09d;-;%s;Direct;Growth;100.0;%s" % (code, int(code), name, TODAY.strftime("%d-%b-%Y"))]
    return "\n".join(lines)


def fake(url):
    code = url.rsplit("/", 1)[1]
    _, _, _, growth, years = next(f for f in FUNDS if f[0] == code)
    return payload(steady(years, growth))


@pytest.fixture
def market():
    explore.refresh_catalogue(fetch=lambda url: amfi())
    explore.update_all(fake, pause=0)


def hold(code, sip, name="Mine"):
    with db.session() as conn:
        cursor = conn.execute("INSERT INTO instrument (kind, name, isin, asset_class) VALUES ('mf', ?, ?, 'equity_fund')", (name, "INF%09d" % int(code)))
        conn.execute("INSERT INTO sip (instrument_id, monthly_amount) VALUES (?, ?)", (cursor.lastrowid, sip))


@pytest.mark.parametrize("raw, name, expected", [
    ("Equity Schemes - Large Cap Fund", "X", "Equity - Large Cap"),
    ("Equity Scheme - Large Cap Fund", "X", "Equity - Large Cap"),
    ("Equity Schemes - ELSS- Tax Saver Fund", "X", "Equity - ELSS"),
    ("Equity Schemes - Thematic Fund", "X", "Equity - Sectoral and thematic"),
    ("Hybrid Schemes - Balanced Advantage Fund/ Dynamic Asset Allocation", "X", "Hybrid - Balanced Advantage"),
    ("Hybrid Scheme - Dynamic Asset Allocation or Balanced Advantage", "X", "Hybrid - Balanced Advantage"),
    ("Income/Debt Oriented Schemes - Short Term Fund", "X", "Debt - Short Duration"),
    ("Income/Debt Oriented Schemes - Banking and PSU Debt Fund", "X", "Debt - Banking and PSU"),
    ("Debt Scheme - Banking and PSU Fund", "X", "Debt - Banking and PSU"),
    ("Other Scheme - Index Funds", "Alpha CRISIL IBX Gilt Index Fund", "Index - Debt index funds"),
    ("Other Scheme - Index Funds", "Alpha Nifty PSU Bank Index Fund", "Index - Equity index funds"),
    ("Other Scheme - FoF Domestic", "SBI GOLD FUND", "Gold - Gold funds of funds"),
    ("Other Scheme - FoF Domestic", "Alpha Multi Asset Gold FoF", "Fund of funds - Domestic"),
    ("Exchange Traded Funds (ETFs) - Gold ETF", "X", "ETF - Gold"),
    ("Other Scheme - Other  ETFs", "X", "ETF - Other"),
    ("Overseas Fund of Funds - Fund of Funds investing overseas", "X", "Fund of funds - Overseas"),
])
def test_both_amfi_spellings_become_one_category(raw, name, expected):
    assert categories.canonical(raw, name) == expected
    assert categories.canonical(expected, name) == expected


def test_saved_old_names_are_renamed():
    with db.session() as conn:
        conn.execute("INSERT INTO scheme (code, name, category, plan_status, nav, nav_date) VALUES ('9', 'X', 'Equity Schemes - Mid Cap Fund', 'direct_growth', 1, '2026-12-03')")
        assert explore.normalize_stored(conn) == 1 and explore.normalize_stored(conn) == 0


def test_shares_follow_target_mix_and_horizon_rules():
    targets = {"equity_fund": 50, "stock": 20, "debt_fund": 20, "metal_fund": 10}
    long, _ = guide.shares(targets, guide.DEFAULT_SPLIT, 10)
    assert long["debt"] == pytest.approx(25) and long["gold"] == pytest.approx(12.5)
    assert long["nifty"] == pytest.approx(62.5 * 0.35) and sum(long.values()) == pytest.approx(100)
    ticked, _ = guide.shares(targets, guide.DEFAULT_SPLIT, 10, ["small", "nifty", "nonsense"])
    assert list(ticked) == ["nifty", "small"] and ticked["nifty"] / ticked["small"] == pytest.approx(3.5)
    assert guide.shares(targets, guide.DEFAULT_SPLIT, 2, ["flexi"])[0] == {"flexi": 100.0}  # a tick wins over the rules
    equal, notes = guide.shares({"equity_fund": 100}, guide.DEFAULT_SPLIT, 10, ["flexi", "debt"])
    assert equal == {"flexi": 50.0, "debt": 50.0} and "equally" in notes[-1]
    medium, _ = guide.shares(targets, guide.DEFAULT_SPLIT, 4)
    assert "mid" not in medium and "small" not in medium and medium["nifty"] + medium["flexi"] == pytest.approx(40)
    assert sum(medium.values()) == pytest.approx(100)
    short, _ = guide.shares(targets, guide.DEFAULT_SPLIT, 2)
    assert short == {"debt": 100.0}
    money = guide.amounts(long, 30000)
    assert sum(money.values()) == 30000 and money["debt"] == 7500


def test_guide_scans_every_slot_without_being_asked(market):
    with db.session() as conn:
        page = guide.build(conn, 30000, 10, True)
    picks = {s["key"]: s["pick"]["name"] for s in page["slots"]}
    assert picks == {"nifty": "Beta Nifty 50 Index Fund", "flexi": "Alpha Flexi Cap Fund", "mid": "Alpha Mid Cap Fund",
                     "small": "Alpha Small Cap Fund", "debt": "Alpha Short Term Fund", "gold": "Alpha Gold Fund"}
    assert page["complete"] and sum(s["monthly"] for s in page["slots"]) == 30000
    flexi = next(s for s in page["slots"] if s["key"] == "flexi")
    assert flexi["compared"] == 3  # both AMFI spellings compared together
    assert page["mix"]["range"]["basis_years"] == 5 and len(page["mix"]["outcome"]["cases"]) == 4


def test_running_sip_is_kept_when_it_ranks_high_enough(market):
    hold("10", 5000, "My best flexi")
    hold("21", 4000, "My weaker mid")
    with db.session() as conn:
        page = guide.build(conn, None, 10, True)
        strict = guide.build(conn, None, 10, False)
    assert page["monthly"] == page["running"] == 9000
    flexi = next(s for s in page["slots"] if s["key"] == "flexi")
    assert flexi["reason"].startswith("You already pay into it")
    mid = next(s for s in page["slots"] if s["key"] == "mid")
    assert mid["pick"]["code"] == "20" and mid["yours"]["code"] == "21" and mid["yours"]["rank"] == 2
    standing = {f["name"]: f["standing"] for f in page["active"]}
    assert standing["My weaker mid"]["rank"] == 2 and standing["My weaker mid"]["of"] == 2
    assert {c["name"]: c["label"] for c in page["changes"]}["My weaker mid"] == "Not in this plan"
    assert all(s["reason"].startswith("Ranks 1") for s in strict["slots"])


def test_guide_waits_instead_of_picking_from_part_of_a_category(market):
    with db.session() as conn:
        conn.execute("UPDATE scheme SET history_fetched = NULL WHERE code = '12'")
        conn.execute("DELETE FROM scheme_nav WHERE code = '12'")
        page = guide.build(conn, 30000, 10, True)
    flexi = next(s for s in page["slots"] if s["key"] == "flexi")
    assert flexi["pick"] is None and flexi["pending"] == 1 and page["waiting"] == ["12"]
    assert not page["complete"] and page["mix"] is None and page["changes"] == []


def test_past_range_of_a_steady_fund_is_its_growth_rate():
    found = calc.past_range(steady(10, 12), 5)
    assert found["basis_years"] == 5 and found["loss_share"] == 0
    assert found["poor"] == pytest.approx(12, abs=0.2) and found["good"] == pytest.approx(12, abs=0.2)
    money = calc.outcome(found, 100000, 0, 5)
    assert money["cases"][1]["value"] == pytest.approx(100000 * 1.12 ** 5, rel=0.01)
    assert calc.past_range(steady(10, 12), 15)["basis_years"] == 7
    assert calc.past_range(steady(6, 12), 7)["basis_years"] == 3  # not enough 5-year stretches either
    assert calc.past_range(steady(4, 12), 10) is None  # too young to project


def test_calendar_year_returns():
    series = [("2023-12-29", 100.0), ("2024-06-28", 90.0), ("2024-12-31", 110.0), ("2025-12-31", 99.0), ("2026-03-02", 108.9)]
    years = calc.calendar_returns(series)
    assert [(y["year"], round(y["return"], 1), y["partial"]) for y in years] == [(2024, 10.0, False), (2025, -10.0, False), (2026, 10.0, True)]


def test_fund_outlook_and_api(market):
    client = TestClient(app, base_url="http://127.0.0.1", headers={"X-Research-Desk": "1"})
    view = client.get("/api/explore/fund/11/outlook?monthly=10000&years=5").json()
    assert view["available"] and view["standing"] == {**view["standing"], "rank": 2, "of": 3}
    assert view["compare"]["count"] == 3 and view["compare"]["middle"][0][1] == pytest.approx(100)
    assert view["outcome"]["put_in"] == 600000 and view["backtest"]["months"] >= 59
    page = client.get("/api/guide?years=10").json()
    assert page["monthly"] == guide.DEFAULT_MONTHLY and page["complete"]
    assert client.put("/api/guide/split", json={"nifty": 50, "flexi": 50, "mid": 0, "small": 0}).status_code == 200
    assert [s["key"] for s in client.get("/api/guide").json()["slots"]] == ["nifty", "flexi", "debt", "gold"]
    assert client.put("/api/guide/split", json={"nifty": 90, "flexi": 50, "mid": 0, "small": 0}).status_code == 400


def test_a_fund_with_no_history_does_not_block_its_category(market):
    from research_desk.sources import http

    with db.session() as conn:
        conn.execute("UPDATE scheme SET history_fetched = NULL WHERE code = '12'")
        conn.execute("DELETE FROM scheme_nav WHERE code = '12'")

    def missing(url):
        raise http.NotFound(url)

    explore.update_all(missing, pause=0)
    with db.session() as conn:
        page = guide.build(conn, 30000, 10, True)
    assert page["complete"] and next(s for s in page["slots"] if s["key"] == "flexi")["compared"] == 2


def test_your_fund_page_links_to_the_detailed_view(market):
    hold("20", 1000)
    client = TestClient(app, base_url="http://127.0.0.1")
    ident = client.get("/api/funds").json()[0]["id"]
    assert client.get("/api/funds/%d" % ident).json()["scheme_code"] == "20"


def test_debt_fund_with_a_sudden_jump_is_not_picked(market):
    with db.session() as conn:
        last = conn.execute("SELECT date FROM scheme_nav WHERE code = '40' ORDER BY date DESC LIMIT 1 OFFSET 200").fetchone()[0]
        conn.execute("UPDATE scheme_nav SET nav = nav * 1.05 WHERE code = '40' AND date >= ?", (last,))
        debt = next(s for s in guide.build(conn, 30000, 10, True)["slots"] if s["key"] == "debt")
    assert debt["pick"]["code"] == "41" and debt["skipped"] == 1 and "left out" in debt["reason"]


def test_tax_saver_index_fund_is_not_in_the_nifty_slot():
    assert categories.slot_of("Index - Equity index funds", "Alpha ELSS Tax Saver Nifty 50 Index Fund") is None
    assert categories.slot_of("Index - Equity index funds", "Alpha Index Fund - Nifty 50 Plan")["key"] == "nifty"
    assert categories.slot_of("Index - Equity index funds", "SBI NIFTY INDEX FUND")["key"] == "nifty"


@pytest.mark.parametrize("plan, option, isins, expected", [
    ("Direct Plan", "Cumulative", 1, "direct_growth"),     # how ICICI Prudential names growth
    ("Regular Plan", "Cumulative", 1, "other"),
    ("Direct Plan", "", 1, "unstated"),                    # as Tata Nifty 50 Index Fund is listed
    ("Direct Plan", "", 2, "other"),
    ("Direct Growth", "", 1, "direct_growth"),
    ("Direct Plan", "Monthly Income Distribution cum Capital Withdrawal", 2, "other"),
    ("Direct Plan", "IDCW", 1, "other"),
    ("Direct Plan", "Unclaimed Redemption Growth", 1, "other"),
])
def test_growth_option_spellings(plan, option, isins, expected):
    from research_desk.sources import amfi as source

    scheme = {"plan": plan, "option": option, "base_name": "Demo Nifty 50 Index Fund", "isins": ["INF000000001", "INF000000002"][:isins]}
    assert source.plan_status(scheme) == expected


def test_an_upgrade_asks_for_the_list_once(market):
    with db.session() as conn:
        assert explore.needs_new_list(conn) is True and explore.needs_new_list(conn) is False


def _client():
    return TestClient(app, base_url="http://127.0.0.1", headers={"X-Research-Desk": "1"})


def test_the_plan_needs_no_input_and_remembers_optional_choices(market):
    client = _client()
    first = client.get("/api/guide").json()
    assert first["complete"] and first["parts"] == [] and first["horizon"] == 10
    assert [t["label"] for t in first["types"]] == ["Large cap", "Flexi cap", "Mid cap", "Small cap", "Debt", "Gold"]
    assert client.put("/api/guide/view", json={"monthly": 12000, "years": 3, "types": ["gold", "small", "junk"]}).status_code == 200
    page = client.get("/api/guide").json()
    assert page["parts"] == ["small", "gold"] and [s["key"] for s in page["slots"]] == ["small", "gold"]
    assert page["monthly"] == 12000 == sum(s["monthly"] for s in page["slots"])
    assert any("under 5 years" in c for c in page["cautions"])
    client.put("/api/guide/view", json={"types": []})
    back = client.get("/api/guide").json()
    assert back["parts"] == [] and back["cautions"] == [] and back["monthly"] == guide.DEFAULT_MONTHLY


def test_a_fund_can_be_swapped_without_searching(market):
    client = _client()
    flexi = next(s for s in client.get("/api/guide").json()["slots"] if s["key"] == "flexi")
    assert [o["code"] for o in flexi["options"]] == ["10", "11", "12"] and not flexi["chosen"]
    assert client.put("/api/guide/choice", json={"part": "flexi", "code": "12"}).status_code == 200
    flexi = next(s for s in client.get("/api/guide").json()["slots"] if s["key"] == "flexi")
    assert flexi["chosen"] and flexi["pick"]["code"] == "12" and flexi["reason"] == "Your choice. Ranks 3 of 3 on your weights."
    assert client.get("/api/explore/fund/12/outlook").json()["chosen"] is True
    assert client.put("/api/guide/choice", json={"part": "flexi", "code": "20"}).status_code == 400  # a mid cap fund
    assert client.put("/api/guide/choice", json={"part": "nope", "code": None}).status_code == 400
    client.put("/api/guide/choice", json={"part": "flexi", "code": None})
    flexi = next(s for s in client.get("/api/guide").json()["slots"] if s["key"] == "flexi")
    assert not flexi["chosen"] and flexi["pick"]["code"] == "10"


def test_choosing_a_fund_adds_its_type_to_a_ticked_plan(market):
    with db.session() as conn:
        guide.save_view(conn, parts=["gold"])
        guide.choose(conn, "mid", "21")
        page = guide.build(conn)
    assert page["parts"] == ["mid", "gold"] and page["slots"][0]["pick"]["code"] == "21"


def test_find_funds_search_and_leaders_take_optional_types(market):
    client = _client()
    names = lambda q: sorted(f["name"] for f in client.get("/api/explore/search?" + q).json())
    assert len(names("q=Alpha")) == 6
    assert names("q=Alpha&types=small,gold") == ["Alpha Gold Fund", "Alpha Small Cap Fund"]
    everything = client.get("/api/guide/leaders").json()
    assert [p["key"] for p in everything["parts"]] == ["nifty", "flexi", "mid", "small", "debt", "gold"]
    some = client.get("/api/guide/leaders?types=mid").json()["parts"]
    assert [f["code"] for f in some[0]["top"]] == ["20", "21"] and len(some) == 1
    assert categories.in_family(categories.SLOTS[0], "Equity - Large Cap", "Any Large Cap Fund")
    assert not categories.in_family(categories.SLOTS[0], "Equity - Large & Mid Cap", "Any Large & Mid Cap Fund")


def test_a_young_fund_does_not_make_the_plan_range_rosy(market):
    with db.session() as conn:
        cut = (TODAY - timedelta(days=int(4.2 * 365.25))).isoformat()
        conn.execute("DELETE FROM scheme_nav WHERE code = '30' AND date < ?", (cut,))
        guide.choose(conn, "small", "30")
        page = guide.build(conn, 30000, 10, True)
        assert page["mix"]["stand_ins"] == [{"for": "Alpha Small Cap Fund", "used": "Beta Small Cap Fund"}] \
            or page["mix"]["range"] is None
        conn.execute("DELETE FROM scheme_nav WHERE code = '31' AND date < ?", (cut,))
        short = guide.build(conn, 30000, 10, True)["mix"]
    assert short["range"] is None and short["outcome"] is None and short["cautious"]["rate"] == 7
    assert short["cautious"]["put_in"] == 3600000 and short["cautious"]["value"] > 3600000


def test_remembered_figures_follow_a_changed_history(market):
    with db.session() as conn:
        flexi = lambda: next(s for s in guide.build(conn, 30000, 10, True)["slots"] if s["key"] == "flexi")
        before = flexi()["pick"]["window_return"]
        assert explore.history(conn, "10") is explore.history(conn, "10")  # kept, not read twice
        conn.execute("UPDATE scheme_nav SET nav = nav * 1.1 WHERE code = '10' AND date = (SELECT MAX(date) FROM scheme_nav WHERE code = '10')")
        assert flexi()["pick"]["window_return"] > before + 1
        conn.execute("DELETE FROM scheme_nav WHERE code = '10'")
        assert explore.history(conn, "10") == []
