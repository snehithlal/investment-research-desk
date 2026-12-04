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


# ---- Comparing funds ----------------------------------------------------

def last_years(series: Series, years: float) -> List[Tuple[str, float]]:
    """The tail of a series covering `years`, starting at the point on or just before that date."""
    if not series:
        return []
    start = date.fromisoformat(series[-1][0]) - timedelta(days=round(years * 365.25))
    index = bisect_right([d for d, _ in series], start.isoformat()) - 1
    return list(series[max(index, 0):])


def history_years(series: Series) -> float:
    if len(series) < 2:
        return 0.0
    return (date.fromisoformat(series[-1][0]) - date.fromisoformat(series[0][0])).days / 365.25


def volatility(values: Sequence[float]) -> Optional[float]:
    """Annualised standard deviation of daily changes, 252 days a year."""
    if len(values) < 60:
        return None
    changes = [b / a - 1 for a, b in zip(values, values[1:])]
    mean = sum(changes) / len(changes)
    return (sum((c - mean) ** 2 for c in changes) / (len(changes) - 1)) ** 0.5 * 252 ** 0.5 * 100


def has_jump(values: Sequence[float], limit: float = 0.25) -> bool:
    """A one-day move this large in a fund NAV usually means a data problem or a unit change."""
    return any(abs(b / a - 1) > limit for a, b in zip(values, values[1:]))


def fund_metrics(series: Series, window: int) -> dict:
    """Figures over the same `window` of years for every fund, so they can be compared."""
    long_enough = history_years(series) >= window - 0.03
    part = last_years(series, window)
    values = [v for _, v in part]
    rolling = rolling_returns(part, 3) if long_enough else None
    return {
        "history_years": round(history_years(series), 1),
        "y1": trailing_return(series, 1), "y3": trailing_return(series, 3), "y5": trailing_return(series, 5),
        "window_return": trailing_return(series, window) if long_enough else None,
        "rolling_median": rolling["median"] if rolling else None,
        "rolling_worst": rolling["min"] if rolling else None,
        "worst_fall": max_drawdown(values) if long_enough else None,
        "volatility": volatility(values) if long_enough else None,
        "jump": has_jump(values),
    }


# metric -> True when a higher value is better. Worst fall is negative, so higher is better.
RANK_METRICS = {"rolling_median": True, "rolling_worst": True, "window_return": True, "worst_fall": True, "volatility": False}


def rank_funds(rows: List[dict], weights: Dict[str, float]) -> List[dict]:
    """Score 0 to 100: weighted share of the other funds each fund beats, metric by metric."""
    used = {k: w for k, w in weights.items() if k in RANK_METRICS and w > 0}
    total = sum(used.values())
    if not total or len(rows) < 2:
        return []
    out = []
    for row in rows:
        parts = {}
        for metric, higher in RANK_METRICS.items():
            if metric not in used:
                continue
            mine = row[metric]
            others = [r[metric] for r in rows if r is not row]
            beaten = sum(1.0 if (mine > o if higher else mine < o) else 0.5 if mine == o else 0.0 for o in others)
            parts[metric] = beaten / len(others) * 100
        out.append({**row, "parts": parts, "score": sum(parts[k] * w for k, w in used.items()) / total})
    out.sort(key=lambda r: (-r["score"], r["name"]))
    for position, row in enumerate(out, 1):
        row["rank"] = position
    return out


def _month_starts(first: date, last: date) -> List[date]:
    day = first if first.day == 1 else date(first.year + first.month // 12, first.month % 12 + 1, 1)
    out = []
    while day < last:
        out.append(day)
        day = date(day.year + day.month // 12, day.month % 12 + 1, 1)
    return out


def sip_backtest(histories: Dict[str, Series], monthly: Dict[str, float], years: int) -> Optional[dict]:
    """What a monthly SIP in these funds would have done over the years all of them share."""
    wanted = {k: v for k, v in monthly.items() if v > 0}
    if not wanted or any(len(histories.get(k) or []) < 2 for k in wanted):
        return None
    end = min(date.fromisoformat(histories[k][-1][0]) for k in wanted)
    begin = max([date.fromisoformat(histories[k][0][0]) for k in wanted] + [_years_before(end, years)])
    months = _month_starts(begin, end)
    if len(months) < 12:
        return None
    days = {k: [d for d, _ in histories[k]] for k in wanted}
    units = {k: 0.0 for k in wanted}
    invested, flows, path = 0.0, [], []

    def worth(on: date) -> float:
        return sum(units[k] * histories[k][bisect_right(days[k], on.isoformat()) - 1][1] for k in wanted)

    for month in months:
        for k, amount in wanted.items():
            index = bisect_right(days[k], (month - timedelta(days=1)).isoformat())  # first NAV on or after
            units[k] += amount / histories[k][index][1]
        put = sum(wanted.values())
        invested += put
        flows.append((month.isoformat(), -put))
        path.append((month.isoformat(), invested, worth(month)))
    value = worth(end)
    path.append((end.isoformat(), invested, value))
    flows.append((end.isoformat(), value))
    return {"from": months[0].isoformat(), "to": end.isoformat(), "months": len(months),
            "invested": invested, "value": value, "xirr": xirr(flows), "path": path}


def blended_index(histories: Dict[str, Series], weights: Dict[str, float]) -> List[Tuple[str, float]]:
    """Value of 100 held in these proportions (rebalanced daily) over their shared dates."""
    wanted = {k: w for k, w in weights.items() if w > 0}
    if not wanted:
        return []
    tables = {k: dict(histories.get(k) or []) for k in wanted}
    shared = sorted(set.intersection(*(set(t) for t in tables.values())))
    total = sum(wanted.values())
    level, out = 100.0, []
    for previous, day in zip([None] + shared, shared):
        if previous:
            level *= 1 + sum(w / total * (tables[k][day] / tables[k][previous] - 1) for k, w in wanted.items())
        out.append((day, level))
    return out


# ---- What the past suggests ---------------------------------------------

def month_ends(series: Series) -> List[Tuple[str, float]]:
    """The last value of each calendar month."""
    out: Dict[str, Tuple[str, float]] = {}
    for day, value in series:
        out[day[:7]] = (day, value)
    return [out[k] for k in sorted(out)]


def rolling_series(series: Series, years: int) -> List[Tuple[str, float]]:
    """Annualised return of the `years` ending at each month end."""
    days = [d for d, _ in series]
    values = [v for _, v in series]
    out = []
    for day, value in month_ends(series):
        start = _value_on_or_before(days, values, _years_before(date.fromisoformat(day), years))
        result = cagr(start, value, years)
        if result is not None:
            out.append((day, result))
    return out


def calendar_returns(series: Series) -> List[dict]:
    """Return of each calendar year; the latest year is only up to the last value."""
    last_of: Dict[str, float] = {}
    for day, value in series:
        last_of[day[:4]] = value
    years = sorted(last_of)
    out = [{"year": int(y), "return": (last_of[y] / last_of[p] - 1) * 100, "partial": False}
           for p, y in zip(years, years[1:]) if int(y) - int(p) == 1]
    if out and not series[-1][0].endswith("12-31"):
        out[-1]["partial"] = True
    return out


def biggest_day_move(series: Series) -> float:
    """Largest change in % between two values at most a week apart."""
    moves = [abs(b / a - 1) * 100 for (d1, a), (d2, b) in zip(series, series[1:])
             if a and (date.fromisoformat(d2) - date.fromisoformat(d1)).days <= 7]
    return max(moves, default=0.0)


def percentile(values: Sequence[float], share: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * share
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


MIN_WINDOWS = 24  # month-end starting points needed before a range is shown


def past_range(series: Series, horizon: int) -> Optional[dict]:
    """How stretches of about `horizon` years turned out in the past.

    Uses the horizon itself (at most 7 years) if enough history exists, else 5 or 3 years.
    A young fund gets no range: short stretches projected forward would mislead.
    """
    wanted = max(1, min(horizon, 7))
    choices = [wanted] + [y for y in (5, 3) if y < wanted]
    for years in choices:
        found = rolling_series(series, years)
        if len(found) >= MIN_WINDOWS:
            values = [v for _, v in found]
            return {"basis_years": years, "horizon": horizon, "windows": len(values),
                    "from": series[0][0], "to": series[-1][0],
                    "separate": round(history_years(series) / years, 1),
                    "worst": min(values), "poor": percentile(values, 0.1), "typical": median(values),
                    "good": percentile(values, 0.9), "best": max(values),
                    "loss_share": sum(v < 0 for v in values) / len(values) * 100}
    return None


def outcome(found: dict, lump: float, monthly: float, years: int, reference: float = 7) -> dict:
    """Money after each year if the investment earned the poor, typical or good past rate."""
    steps = range(years + 1)
    cases = [{"key": key, "label": label, "rate": rate,
              "path": [future_value(lump, monthly, rate, y) for y in steps]}
             for key, label, rate in (("poor", "Poor past stretch", found["poor"]),
                                      ("typical", "Middle past stretch", found["typical"]),
                                      ("good", "Good past stretch", found["good"]),
                                      ("reference", "If it earns only %g%%" % reference, reference))]
    for case in cases:
        case["value"] = case["path"][-1]
    return {"years": years, "put_in": lump + monthly * 12 * years,
            "put_in_path": [lump + monthly * 12 * y for y in steps], "cases": cases}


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
