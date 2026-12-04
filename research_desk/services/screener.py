"""Screen tracked stocks against the user's rules. Missing data never passes."""

from __future__ import annotations

from typing import List, Optional

from .. import calc, db

RULES = [
    ("min_roce", "roce", ">", "ROCE above {}%"),
    ("max_debt_equity", "debt_equity", "<", "Debt to equity below {}"),
    ("min_profit_cagr_3y", "profit_cagr_3y", ">", "3-year profit CAGR above {}%"),
    ("max_pledge_pct", "pledge_pct", "<", "Promoter pledge below {}%"),
]


def price_series(conn, stock: dict) -> list:
    raw = [(r["date"], r["close"]) for r in db.rows(conn, "SELECT date, close FROM price_eod WHERE symbol = ? ORDER BY date", (stock["symbol"],))]
    actions = [(r["ex_date"], r["factor"]) for r in db.rows(conn, "SELECT * FROM corporate_action WHERE instrument_id = ?", (stock["id"],))]
    return calc.adjust_prices(raw, actions)


def annual(conn, instrument_id: int) -> List[dict]:
    return db.rows(conn, "SELECT * FROM fundamental WHERE instrument_id = ? ORDER BY fiscal_year", (instrument_id,))


def metrics(conn, stock: dict) -> dict:
    series = price_series(conn, stock)
    closes = [v for _, v in series]
    years = annual(conn, stock["id"])
    result = calc.fundamentals_metrics(years)
    pe = calc.pe_history(series, years)
    dma = calc.sma(closes, 200)
    result.update(
        close=closes[-1] if closes else None, date=series[-1][0] if series else None, dma200=dma,
        vs_dma_pct=(closes[-1] / dma - 1) * 100 if dma else None,
        rsi_weekly=calc.rsi(calc.weekly_closes(series)),
        pe=pe["current"], pe_median_5y=pe["median_5y"], pe_discount_pct=pe["discount_pct"],
    )
    return result


def evaluate(values: dict, rules: dict, is_financial: bool) -> dict:
    if is_financial:
        return {"status": "separate", "checks": [], "note": "Banks and lenders need different measures; not screened with these rules"}
    checks = []
    for key, field, op, label in RULES:
        value = values.get(field)
        passed: Optional[bool] = None
        if value is not None:
            passed = value > rules[key] if op == ">" else value < rules[key]
        checks.append({"label": label.format(rules[key]), "value": value, "passed": passed})
    if any(c["passed"] is False for c in checks):
        status = "fail"
    elif any(c["passed"] is None for c in checks):
        status = "missing data"
    else:
        status = "pass"
    return {"status": status, "checks": checks, "note": ""}


def screen(conn) -> List[dict]:
    rules = db.get_setting(conn, "screen_rules")
    near = db.get_setting(conn, "near_dma_pct")
    out = []
    for stock in db.rows(conn, "SELECT * FROM instrument WHERE kind = 'stock' ORDER BY name"):
        values = metrics(conn, stock)
        badges = []
        if values["pe_discount_pct"] is not None and values["pe_discount_pct"] > 0:
            badges.append("Below 5-year median P/E")
        if values["vs_dma_pct"] is not None and abs(values["vs_dma_pct"]) <= near:
            badges.append("Near 200-DMA")
        out.append({**stock, "metrics": values, "result": evaluate(values, rules, bool(stock["is_financial"])), "badges": badges})
    return out


def buy_zone(conn) -> List[dict]:
    out = []
    for row in db.rows(conn, """SELECT i.*, t.buy_up_to, t.conviction, t.status FROM thesis t
                                JOIN instrument i ON i.id = t.instrument_id
                                WHERE i.kind = 'stock' AND t.buy_up_to IS NOT NULL AND t.status != 'Archived'"""):
        series = price_series(conn, row)
        if series and series[-1][1] <= row["buy_up_to"]:
            out.append({"symbol": row["symbol"], "name": row["name"], "price": series[-1][1], "buy_up_to": row["buy_up_to"],
                        "conviction": row["conviction"], "status": row["status"]})
    return out


def trigger_alerts(conn) -> List[dict]:
    out = []
    for rule in db.rows(conn, "SELECT r.*, i.name, i.symbol, i.kind FROM trigger_rule r JOIN instrument i ON i.id = r.instrument_id"):
        if rule["kind"] != "stock":
            continue
        values = metrics(conn, {"id": rule["instrument_id"], "symbol": rule["symbol"]})
        value = values.get(rule["metric"])
        if value is None:
            continue
        fired = value < rule["threshold"] if rule["op"] == "<" else value > rule["threshold"]
        if fired:
            out.append({"type": "Thesis trigger", "text": "%s: %s is %.2f (%s %g). %s" % (
                rule["name"], rule["metric"], value, rule["op"], rule["threshold"], rule["note"] or "")})
    return out
