"""Valuation, allocation, XIRR and alerts."""

from __future__ import annotations

from typing import Dict, List, Optional

from .. import calc, db
from . import screener

CLASS_LABELS = {"equity_fund": "Equity funds", "stock": "Direct stocks", "debt_fund": "Debt funds", "metal_fund": "Gold and silver"}


def latest_price(conn, instrument: dict) -> Optional[tuple]:
    if instrument["kind"] == "mf":
        row = conn.execute("SELECT date, nav AS v FROM mf_nav WHERE instrument_id = ? ORDER BY date DESC LIMIT 1",
                           (instrument["id"],)).fetchone()
    else:
        row = conn.execute("SELECT date, close AS v FROM price_eod WHERE symbol = ? ORDER BY date DESC LIMIT 1",
                           (instrument["symbol"],)).fetchone()
    return (row["date"], row["v"]) if row else None


def holdings(conn) -> List[dict]:
    out = []
    for item in db.rows(conn, """SELECT i.*, h.units, h.invested, h.noted_value, h.as_of, h.source
                                 FROM instrument i JOIN holding h ON h.instrument_id = i.id ORDER BY i.kind, i.name"""):
        price = latest_price(conn, item)
        value, basis = None, None
        if item["units"] is not None and price:
            value, basis = item["units"] * price[1], "units x price on %s" % price[0]
        elif item["noted_value"] is not None:
            value, basis = item["noted_value"], "noted on %s" % item["as_of"]
        out.append({**item, "value": value, "value_basis": basis, "price": price[1] if price else None})
    return out


def portfolio_xirr(conn, held: List[dict]) -> dict:
    """Only counts instruments whose transaction history adds up to the units held."""
    flows, value, covered = [], 0.0, 0
    latest = ""
    for item in held:
        txns = db.rows(conn, "SELECT * FROM txn WHERE instrument_id = ? ORDER BY date", (item["id"],))
        price = latest_price(conn, item)
        if not txns or item["units"] is None or not price:
            continue
        net_units = sum(t["units"] if t["kind"] == "buy" else -t["units"] for t in txns)
        if abs(net_units - item["units"]) > 0.01:
            continue
        flows += [(t["date"], -t["amount"] if t["kind"] == "buy" else t["amount"]) for t in txns]
        value += item["units"] * price[1]
        latest = max(latest, price[0])
        covered += 1
    if value:
        flows.append((latest, value))
    return {"value": calc.xirr(flows), "covered": covered, "total": len(held)}


NOTED = {"mf": ("mf_count", "mf_value"), "stock": ("stock_count", "stock_value")}


def coverage(held: List[dict], noted: dict) -> Dict[str, int]:
    """How many holdings per kind still have no current value.

    A noted total says how many holdings it covers, so entering one fund's units
    must not make that one fund look like the whole portfolio.
    """
    missing = {}
    for kind, (count_key, _) in NOTED.items():
        group = [h for h in held if h["kind"] == kind]
        valued = sum(1 for h in group if h["value"] is not None)
        missing[kind] = max(len(group), noted.get(count_key) or 0) - valued
    return missing


NOTED = {"mf": ("mf_count", "mf_value"), "stock": ("stock_count", "stock_value")}


def coverage(held: List[dict], noted: dict) -> Dict[str, int]:
    """How many holdings per kind still have no current value.

    A noted total says how many holdings it covers, so entering one fund's units
    must not make that one fund look like the whole portfolio.
    """
    missing = {}
    for kind, (count_key, _) in NOTED.items():
        group = [h for h in held if h["kind"] == kind]
        valued = sum(1 for h in group if h["value"] is not None)
        missing[kind] = max(len(group), noted.get(count_key) or 0) - valued
    return missing


def overview(conn) -> dict:
    held = holdings(conn)
    noted = db.get_setting(conn, "noted_totals") or {}
    missing = coverage(held, noted)

    def total(kind: str, key: str, noted_key: str) -> dict:
        group = [h for h in held if h["kind"] == kind]
        if group and not missing[kind] and all(h[key] is not None for h in group):
            return {"amount": sum(h[key] for h in group), "basis": "from your holdings"}
        if noted.get(noted_key) is not None:
            return {"amount": noted[noted_key], "basis": "noted on %s; import or enter holdings to update" % noted.get("as_of")}
        if group and not missing[kind]:
            return {"amount": None, "basis": "enter the invested amount"}
        return {"amount": None, "basis": "not available yet"}

    fund_value = total("mf", "value", "mf_value")
    stock_value = total("stock", "value", "stock_value")
    fund_invested = total("mf", "invested", "mf_invested")
    parts = [v["amount"] for v in (fund_value, stock_value) if v["amount"] is not None]
    comparable = fund_value["basis"].split()[0] == fund_invested["basis"].split()[0]

    mix: Dict[str, float] = {}
    for h in held:
        if h["value"] is not None:
            mix[h["asset_class"]] = mix.get(h["asset_class"], 0) + h["value"]
    unknown = sum(missing.values())
    unsplit = 0.0
    if missing["mf"] and noted.get("mf_value"):
        unsplit = noted["mf_value"] - sum(h["value"] or 0 for h in held if h["kind"] == "mf")

    sectors: Dict[str, float] = {}
    stocks = [h for h in held if h["kind"] == "stock"]
    equity_total = sum(h["value"] for h in stocks if h["value"] is not None) if not missing["stock"] else 0
    for h in stocks:
        if h["value"] is not None:
            key = h["sector"] or "Unclassified"
            sectors[key] = sectors.get(key, 0) + h["value"]

    limits = db.get_setting(conn, "limits")
    alerts = []
    whole = sum(parts) if len(parts) == 2 else 0
    if whole and not missing["stock"]:
        for h in stocks:
            share = (h["value"] or 0) / whole * 100
            if share > limits["stock_pct"]:
                alerts.append({"type": "Concentration", "text": "%s is %.0f%% of holdings" % (h["name"], share)})
    if equity_total:
        for name, value in sectors.items():
            share = value / equity_total * 100
            if share > limits["sector_pct"] and name != "Unclassified":
                alerts.append({"type": "Sector", "text": "%s is %.0f%% of direct stocks" % (name, share)})
    alerts += screener.trigger_alerts(conn)

    sips = db.rows(conn, "SELECT i.name, s.monthly_amount FROM sip s JOIN instrument i ON i.id = s.instrument_id WHERE s.monthly_amount > 0 ORDER BY s.monthly_amount DESC")
    breadth = db.rows(conn, "SELECT * FROM market_breadth ORDER BY date")
    return {
        "value": {"amount": sum(parts) if parts else None, "funds": fund_value, "stocks": stock_value},
        "fund_invested": fund_invested,
        "fund_gain": (fund_value["amount"] - fund_invested["amount"]) if comparable and fund_value["amount"] is not None and fund_invested["amount"] else None,
        "xirr": portfolio_xirr(conn, held), "noted_xirr": noted.get("mf_xirr"),
        "mix": [{"key": k, "label": CLASS_LABELS.get(k, k), "value": v} for k, v in mix.items()]
               + ([{"key": "mf_unsplit", "label": "Mutual funds, not split yet", "value": unsplit}] if unsplit > 0 else []),
        "mix_missing": unknown,
        "sectors": [{"name": k, "pct": v / equity_total * 100} for k, v in sorted(sectors.items(), key=lambda x: -x[1])] if equity_total else [],
        "sips": sips, "sip_total": sum(s["monthly_amount"] for s in sips),
        "alerts": alerts, "buy_zone": screener.buy_zone(conn), "limits": limits,
        "indices": indices(conn), "breadth": breadth[-120:],
    }


def indices(conn, names=("Nifty 50", "Nifty Midcap 150", "Nifty Smallcap 250", "Nifty 500")) -> List[dict]:
    out = []
    for name in names:
        series = db.rows(conn, "SELECT * FROM index_eod WHERE name = ? COLLATE NOCASE ORDER BY date", (name,))
        if not series:
            continue
        pes = [r["pe"] for r in series if r["pe"]]
        out.append({"name": name, "latest": series[-1], "history": [[r["date"], r["close"]] for r in series[-260:]],
                    "pe_average": sum(pes) / len(pes) if len(pes) > 100 else None, "pe_days": len(pes)})
    return out


def allocate(conn, amount: float) -> dict:
    """Gap filling needs every holding's value. Without that, split by target only and say so."""
    held = holdings(conn)
    noted = db.get_setting(conn, "noted_totals") or {}
    incomplete = any(coverage(held, noted).values())
    current: Dict[str, float] = {}
    if not incomplete:
        for h in held:
            if h["value"] is not None:
                current[h["asset_class"]] = current.get(h["asset_class"], 0) + h["value"]
    targets = db.get_setting(conn, "target_mix")
    split = calc.gap_split(current, targets, amount)
    return {"amount": amount, "incomplete": incomplete,
            "rows": [{"key": k, "label": CLASS_LABELS.get(k, k), "current": None if incomplete else current.get(k, 0),
                      "target": targets[k], "add": split[k]} for k in targets]}
