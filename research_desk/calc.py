"""Pure calculations. Every function returns None when data is insufficient.

Definitions are documented in docs/CALCULATIONS.md. Change both together.
"""

from __future__ import annotations

from bisect import bisect_right
from datetime import date, timedelta
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

Series = Sequence[Tuple[str, float]]  # (ISO date, value), oldest first


def sma(values: Sequence[float], window: int = 200) -> Optional[float]:
    if len(values) < window:
        return None
    return sum(values[-window:]) / window


def weekly_closes(series: Series) -> List[float]:
    weeks: Dict[Tuple[int, int], float] = {}
    for day, value in series:
        iso = date.fromisoformat(day).isocalendar()
        weeks[(iso[0], iso[1])] = value
    return [weeks[k] for k in sorted(weeks)]


def rsi(values: Sequence[float], period: int = 14, min_points: int = 100) -> Optional[float]:
    """Wilder's RSI. min_points keeps the smoothing seed from dominating."""
    if len(values) < max(min_points, period + 1):
        return None
    changes = [b - a for a, b in zip(values, values[1:])]
    gain = sum(max(c, 0) for c in changes[:period]) / period
    loss = sum(max(-c, 0) for c in changes[:period]) / period
    for c in changes[period:]:
        gain = (gain * (period - 1) + max(c, 0)) / period
        loss = (loss * (period - 1) + max(-c, 0)) / period
    if loss == 0:
        return 100.0 if gain > 0 else 50.0
    return 100 - 100 / (1 + gain / loss)


def adjust_prices(series: Series, actions: Sequence[Tuple[str, float]]) -> List[Tuple[str, float]]:
    """Back-adjust for splits and bonuses. factor = new shares per old share."""
    out = []
    for day, price in series:
        divisor = 1.0
        for ex_date, factor in actions:
            if day < ex_date:
                divisor *= factor
        out.append((day, price / divisor))
    return out


def cagr(start: Optional[float], end: Optional[float], years: float) -> Optional[float]:
    if start is None or end is None or start <= 0 or end <= 0 or years <= 0:
        return None
    return ((end / start) ** (1 / years) - 1) * 100


def _years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def _value_on_or_before(days: List[str], values: List[float], target: date) -> Optional[float]:
    index = bisect_right(days, target.isoformat()) - 1
    if index < 0 or (target - date.fromisoformat(days[index])).days > 10:
        return None
    return values[index]


def trailing_return(series: Series, years: int) -> Optional[float]:
    """Annualised return over the last `years` years."""
    if not series:
        return None
    days = [d for d, _ in series]
    values = [v for _, v in series]
    start = _value_on_or_before(days, values, _years_before(date.fromisoformat(days[-1]), years))
    return cagr(start, values[-1], years)


def rolling_returns(series: Series, years: int) -> Optional[dict]:
    days = [d for d, _ in series]
    values = [v for _, v in series]
    results = []
    for day, value in series:
        start = _value_on_or_before(days, values, _years_before(date.fromisoformat(day), years))
        result = cagr(start, value, years)
        if result is not None:
            results.append(result)
    if not results:
        return None
    return {"min": min(results), "median": median(results), "max": max(results), "count": len(results)}


def max_drawdown(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    peak, worst = values[0], 0.0
    for value in values:
        peak = max(peak, value)
        worst = min(worst, value / peak - 1)
    return worst * 100


def xirr(flows: Sequence[Tuple[str, float]]) -> Optional[float]:
    """Money-weighted annual return. Investments negative, redemptions and current value positive."""
    if not flows or not (any(a < 0 for _, a in flows) and any(a > 0 for _, a in flows)):
        return None
    start = min(date.fromisoformat(d) for d, _ in flows)
    points = [((date.fromisoformat(d) - start).days / 365.0, a) for d, a in flows]

    def npv(rate: float) -> float:
        return sum(a / (1 + rate) ** t for t, a in points)

    low, high = -0.99, 10.0
    if npv(low) * npv(high) > 0:
        return None
    for _ in range(200):
        mid = (low + high) / 2
        if npv(low) * npv(mid) <= 0:
            high = mid
        else:
            low = mid
    return (low + high) / 2 * 100


def future_value(start: float, monthly: float, annual_pct: float, years: float) -> float:
    """Monthly money goes in at the start of each month and compounds monthly."""
    months = int(round(years * 12))
    m = (1 + annual_pct / 100) ** (1 / 12) - 1
    grown = start * (1 + annual_pct / 100) ** (months / 12)
    if m == 0:
        return grown + monthly * months
    return grown + monthly * ((1 + m) ** months - 1) / m * (1 + m)


def projection(start: float, monthly: float, years: int, rates=(7, 10, 13), inflation=6, shock=30) -> dict:
    put_in = start + monthly * 12 * years
    cases = []
    for rate in rates:
        value = future_value(start, monthly, rate, years)
        cases.append({
            "rate": rate, "value": value, "gain": value - put_in,
            "real_value": value / (1 + inflation / 100) ** years,
            "after_shock": value * (1 - shock / 100),
            "path": [future_value(start, monthly, rate, y) for y in range(years + 1)],
            "per_monthly_rupee": future_value(0, 1, rate, years),
        })
    return {"put_in": put_in, "put_in_path": [start + monthly * 12 * y for y in range(years + 1)],
            "years": years, "cases": cases, "shock_pct": shock, "inflation_pct": inflation}


def gap_split(current: Dict[str, float], targets: Dict[str, float], amount: float) -> Dict[str, float]:
    """Spread new money across classes that sit below target. Never suggests selling."""
    if amount <= 0 or not targets:
        return {k: 0.0 for k in targets}
    total_weight = sum(targets.values())
    total = sum(current.values()) + amount
    gaps = {k: max(0.0, targets[k] / total_weight * total - current.get(k, 0.0)) for k in targets}
    gap_sum = sum(gaps.values())
    basis = gaps if gap_sum else targets
    basis_sum = gap_sum or total_weight
    split = {k: round(basis[k] / basis_sum * amount, 2) for k in targets}
    largest = max(split, key=split.get)
    split[largest] = round(split[largest] + amount - sum(split.values()), 2)
    return split


# ---- Fundamentals -------------------------------------------------------

def _ratio(top: Optional[float], bottom: Optional[float], scale: float = 100) -> Optional[float]:
    if top is None or bottom is None or bottom <= 0:
        return None
    return top / bottom * scale


def _average(now: Optional[float], before: Optional[float]) -> Optional[float]:
    if now is None:
        return None
    return now if before is None else (now + before) / 2


def fundamentals_metrics(years: List[dict]) -> dict:
    """years: annual rows ordered oldest first (see fundamental table)."""
    empty = dict(roce=None, roe=None, debt_equity=None, sales_cagr_3y=None, profit_cagr_3y=None,
                 sales_cagr_5y=None, profit_cagr_5y=None, fcf_positive_years=None,
                 fcf_consistent=None, pledge_pct=None, promoter_pct=None, fiscal_year=None)
    if not years:
        return empty
    by_year = {y["fiscal_year"]: y for y in years}
    last = years[-1]
    fy = last["fiscal_year"]
    prev = by_year.get(fy - 1, {})

    def capital(row: dict) -> Optional[float]:
        if row.get("total_assets") is None or row.get("current_liabilities") is None:
            return None
        return row["total_assets"] - row["current_liabilities"]

    def growth(field: str, span: int) -> Optional[float]:
        old = by_year.get(fy - span)
        return cagr(old.get(field), last.get(field), span) if old else None

    recent = [by_year.get(fy - i) for i in range(5)]
    fcf = [r["cfo"] - abs(r["capex"]) for r in recent if r and r.get("cfo") is not None and r.get("capex") is not None]
    positive = sum(1 for v in fcf if v > 0) if len(fcf) == 5 else None
    return dict(
        roce=_ratio(last.get("ebit"), _average(capital(last), capital(prev) if prev else None)),
        roe=_ratio(last.get("profit"), _average(last.get("equity"), prev.get("equity"))),
        debt_equity=_ratio(last.get("borrowings"), last.get("equity"), 1),
        sales_cagr_3y=growth("sales", 3), profit_cagr_3y=growth("profit", 3),
        sales_cagr_5y=growth("sales", 5), profit_cagr_5y=growth("profit", 5),
        fcf_positive_years=positive, fcf_consistent=None if positive is None else positive >= 4,
        pledge_pct=last.get("pledge_pct"), promoter_pct=last.get("promoter_pct"), fiscal_year=fy,
    )


def pe_history(series: Series, years: List[dict]) -> dict:
    """Month-end price over the latest annual EPS already filed on that date, last 5 years."""
    filed = sorted((y["filed_on"], y["eps"]) for y in years if y.get("filed_on") and y.get("eps") is not None)
    month_end: Dict[str, Tuple[str, float]] = {}
    for day, price in series:
        month_end[day[:7]] = (day, price)
    points = []
    cutoff = _years_before(date.fromisoformat(series[-1][0]), 5).isoformat() if series else ""
    for _, (day, price) in sorted(month_end.items()):
        known = [eps for on, eps in filed if on <= day]
        if day >= cutoff and known and known[-1] > 0:
            points.append((day, price / known[-1]))
    current = None
    if series and filed and filed[-1][1] > 0:
        current = series[-1][1] / filed[-1][1]
    mid = median([p for _, p in points]) if len(points) >= 36 else None
    discount = (1 - current / mid) * 100 if current and mid else None
    return {"points": points, "current": current, "median_5y": mid, "discount_pct": discount}
