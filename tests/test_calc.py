from datetime import date, timedelta

import pytest

from research_desk import calc


def daily(start, count, value):
    first = date.fromisoformat(start)
    return [((first + timedelta(days=i)).isoformat(), value(i)) for i in range(count)]


def test_sma_needs_full_window():
    assert calc.sma([1.0] * 199) is None
    assert calc.sma([1.0] * 100 + [3.0] * 100) == 2.0


def test_rsi_extremes_and_minimum():
    assert calc.rsi(list(range(1, 50))) is None
    assert calc.rsi(list(range(1, 150))) == 100.0
    assert calc.rsi([5.0] * 150) == 50.0


def test_split_adjustment_only_changes_earlier_prices():
    out = calc.adjust_prices([("2026-01-01", 100.0), ("2026-02-01", 21.0)], [("2026-02-01", 5)])
    assert out == [("2026-01-01", 20.0), ("2026-02-01", 21.0)]


def test_cagr_and_trailing_return():
    assert calc.cagr(100, 121, 2) == pytest.approx(10.0)
    assert calc.cagr(-1, 5, 1) is None
    series = [("2025-12-03", 100.0), ("2026-12-03", 112.0)]
    assert calc.trailing_return(series, 1) == pytest.approx(12.0)
    assert calc.trailing_return(series, 3) is None


def test_rolling_and_drawdown():
    series = daily("2024-01-01", 800, lambda i: 100.0)
    assert calc.rolling_returns(series, 1)["median"] == pytest.approx(0.0)
    assert calc.max_drawdown([100, 120, 60, 130]) == pytest.approx(-50.0)


def test_xirr():
    assert calc.xirr([("2025-01-01", -1000.0), ("2026-01-01", 1100.0)]) == pytest.approx(10.0, abs=0.01)
    assert calc.xirr([("2025-01-01", -1000.0)]) is None


def test_projection():
    plan = calc.projection(1000000, 60000, 10)
    values = [round(c["value"] / 1e5, 1) for c in plan["cases"]]
    assert values == [122.9, 146.8, 175.7]
    assert plan["put_in"] == 1000000 + 7_200_000
    assert plan["put_in_path"][0] == 1000000 and len(plan["put_in_path"]) == 11
    assert calc.future_value(0, 100, 0, 1) == 1200
    middle = plan["cases"][1]
    assert middle["per_monthly_rupee"] * 60000 + calc.future_value(1000000, 0, 10, 10) == pytest.approx(middle["value"])


def test_gap_split_never_sells_and_adds_up():
    split = calc.gap_split({"a": 900.0, "b": 100.0}, {"a": 50, "b": 50}, 200)
    assert split == {"a": 0.0, "b": 200.0}
    plain = calc.gap_split({}, {"a": 60, "b": 40}, 100)
    assert plain == {"a": 60.0, "b": 40.0}
    assert sum(calc.gap_split({}, {"a": 1, "b": 1, "c": 1}, 100).values()) == pytest.approx(100)


def year(fy, **extra):
    row = dict(fiscal_year=fy, sales=100, profit=10, ebit=20, total_assets=200, current_liabilities=100,
               equity=50, borrowings=10, cfo=15, capex=-5, eps=5, promoter_pct=50, pledge_pct=0, filed_on="%d-05-01" % fy)
    row.update(extra)
    return row


def test_fundamentals():
    years = [year(2022, profit=10), year(2023), year(2024), year(2025, profit=13.31), year(2026, ebit=30)]
    out = calc.fundamentals_metrics(years)
    assert out["roce"] == pytest.approx(30.0)
    assert out["debt_equity"] == pytest.approx(0.2)
    assert out["fcf_consistent"] is True
    assert calc.fundamentals_metrics([year(2026, ebit=None)])["roce"] is None
    assert calc.fundamentals_metrics([])["roe"] is None


def test_pe_median_needs_three_years():
    prices = daily("2025-01-01", 400, lambda i: 100.0)
    out = calc.pe_history(prices, [year(2024)])
    assert out["current"] == 20.0 and out["median_5y"] is None
