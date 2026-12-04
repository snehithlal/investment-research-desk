"""The "Where to invest" page: scan the funds and split a monthly amount by fixed rules.

This is arithmetic on past NAVs using the user's own target mix, ranking weights and equity
split. It is not advice.
"""

from __future__ import annotations

from math import ceil
from statistics import median
from typing import Dict, List, Optional

from .. import calc, categories as cats, db
from . import explore

WINDOW = 5
DEFAULT_SPLIT = {"nifty": 35, "flexi": 35, "mid": 20, "small": 10}  # % of the equity money; an example
DEFAULT_MONTHLY = 10000


def split_setting(conn) -> Dict[str, float]:
    return db.get_setting(conn, "guide_split") or DEFAULT_SPLIT


def shares(targets: Dict[str, float], split: Dict[str, float], horizon: int):
    """Percent of the monthly money for each slot, with a line for every rule applied."""
    equity, debt, gold = (float(targets.get(k, 0)) for k in ("equity_fund", "debt_fund", "metal_fund"))
    base = equity + debt + gold
    if not base:
        equity, debt, gold, base = 60.0, 30.0, 10.0, 100.0
    equity, debt, gold = equity / base * 100, debt / base * 100, gold / base * 100
    notes = ["Your target mix (funds only): equity %.0f%%, debt %.0f%%, gold %.0f%%." % (equity, debt, gold)]
    inside = dict(split)
    if horizon < 3:
        equity, gold, debt = 0.0, 0.0, 100.0
        notes.append("Under 3 years: everything goes to short duration debt, because shares and gold can fall sharply.")
    elif horizon < 5:
        if equity > 40:
            debt, equity = debt + equity - 40, 40.0
            notes.append("3 to 4 years: equity is limited to 40%.")
        inside = {k: v for k, v in inside.items() if k not in ("mid", "small")}
        notes.append("Under 5 years: no mid or small cap funds.")
    total = sum(inside.values())
    if equity and not total:
        inside, total = {"nifty": 1}, 1
    out = {k: equity * v / total for k, v in inside.items() if v > 0 and total} if equity else {}
    if debt:
        out["debt"] = debt
    if gold:
        out["gold"] = gold
    return out, notes


def amounts(percent: Dict[str, float], monthly: float) -> Dict[str, float]:
    """Whole hundreds that add up to the monthly amount (largest remainder rounding)."""
    exact = {k: monthly * v / 100 for k, v in percent.items()}
    out = {k: float(int(v // 100) * 100) for k, v in exact.items()}
    spare = monthly - sum(out.values())
    for key in sorted(exact, key=lambda k: -(exact[k] - out[k])):
        if spare >= 100:
            out[key] += 100
            spare -= 100
    if out and spare > 0:
        out[max(out, key=out.get)] += spare
    return {k: v for k, v in out.items() if v > 0}


def active_funds(conn) -> List[dict]:
    """Funds with a SIP running now, matched to the AMFI list by ISIN."""
    out = []
    for fund in db.rows(conn, """SELECT i.id, i.name, i.isin, s.monthly_amount AS sip FROM instrument i
                                 JOIN sip s ON s.instrument_id = i.id
                                 WHERE i.kind = 'mf' AND s.monthly_amount > 0 ORDER BY s.monthly_amount DESC, i.name"""):
        scheme = conn.execute("SELECT code, name, category FROM scheme WHERE isin = ?", (fund["isin"],)).fetchone() if fund["isin"] else None
        out.append({**fund, "code": scheme["code"] if scheme else None,
                    "scheme_name": scheme["name"] if scheme else None,
                    "category": scheme["category"] if scheme else None})
    return out


def _brief(row: dict) -> dict:
    keys = ("code", "name", "category", "rank", "score", "y1", "window_return", "rolling_median", "rolling_worst",
            "worst_fall", "volatility")
    return {k: row.get(k) for k in keys}


def _ranking(conn, cache: dict, slot: Optional[dict], category: str) -> dict:
    key = slot["key"] if slot else category
    if key not in cache:
        weights = db.get_setting(conn, "rank_weights") or explore.DEFAULT_WEIGHTS
        match = (lambda r: cats.in_slot(slot, r["category"], r["name"])) if slot else None
        cache[key] = explore.rank(conn, category, WINDOW, weights, match=match)
    return cache[key]


def build(conn, monthly: Optional[float], horizon: int, keep: bool) -> dict:
    mine = active_funds(conn)
    running = sum(f["sip"] for f in mine)
    monthly = monthly if monthly is not None else (running or DEFAULT_MONTHLY)
    percent, notes = shares(db.get_setting(conn, "target_mix"), split_setting(conn), horizon)
    money = amounts(percent, monthly)
    cache: dict = {}
    waiting: List[str] = []

    for fund in mine:
        fund["standing"] = None
        if not fund["code"]:
            continue
        slot = cats.slot_of(fund["category"], fund["scheme_name"])
        result = _ranking(conn, cache, slot, fund["category"])
        waiting += result["waiting"]
        found = next((r for r in result["ranked"] if r["code"] == fund["code"]), None)
        other = next((r for r in result["others"] if r["code"] == fund["code"]), None)
        fund["standing"] = {
            "group": slot["label"] if slot else fund["category"], "of": len(result["ranked"]), "pending": result["pending"],
            "rank": found["rank"] if found and not result["pending"] else None,
            "why": other["why"] if other else None,
            "figures": _brief(found or other) if (found or other) else None,
            "typical": result["typical"],
        }

    slots = []
    for slot in cats.SLOTS:
        if slot["key"] not in money:
            continue
        result = _ranking(conn, cache, slot, slot["category"])
        waiting += result["waiting"]
        ranked = result["ranked"]
        usable = ranked
        if "max_day_move" in slot and not result["pending"]:
            usable = [r for r in ranked if calc.biggest_day_move(calc.last_years(explore.history(conn, r["code"]), WINDOW))
                      <= slot["max_day_move"]]
        skipped = len(ranked) - len(usable)
        held = [r for r in usable if any(f["code"] == r["code"] for f in mine)]
        item = {"key": slot["key"], "label": slot["label"], "monthly": money[slot["key"]], "percent": percent[slot["key"]],
                "pending": result["pending"], "total": result["total"], "compared": len(ranked),
                "typical": result["typical"], "pick": None, "reason": None, "top": [], "yours": None, "skipped": skipped}
        if usable and not result["pending"]:
            best_held = held[0] if held else None
            if keep and best_held and best_held["rank"] <= ceil(len(ranked) / 3):
                pick = best_held
                item["reason"] = "You already pay into it, and it ranks %d of %d (top third)." % (pick["rank"], len(ranked))
            else:
                pick = usable[0]
                item["reason"] = "Ranks %d of %d on your weights." % (pick["rank"], len(ranked))
            if skipped:
                item["reason"] += " %d fund%s with a one-day move over %g%% left out." % (
                    skipped, "" if skipped == 1 else "s", slot["max_day_move"])
            item["pick"] = _brief(pick)
            item["top"] = [_brief(r) for r in usable[:5]]
            if best_held and best_held["code"] != pick["code"]:
                item["yours"] = _brief(best_held)
        slots.append(item)

    chosen = {s["pick"]["code"]: s["monthly"] for s in slots if s["pick"]}
    complete = bool(slots) and len(chosen) == len(slots)
    return {
        "monthly": monthly, "running": running, "horizon": horizon, "keep": keep, "window": WINDOW,
        "slots": slots, "active": mine, "notes": notes, "split": split_setting(conn),
        "changes": changes(mine, slots) if complete else [],
        "mix": mix_outlook(conn, chosen, horizon) if complete else None,
        "waiting": sorted(set(waiting)), "complete": complete,
        "listed": conn.execute("SELECT COUNT(*) FROM scheme").fetchone()[0],
    }


def changes(mine: List[dict], slots: List[dict]) -> List[dict]:
    """Current SIPs side by side with what the rules produce."""
    rows: Dict[str, dict] = {}
    for f in mine:
        rows[f["code"] or "own-%d" % f["id"]] = {"code": f["code"], "name": f["name"], "now": f["sip"], "rules": 0.0}
    for s in slots:
        pick = s["pick"]
        row = rows.setdefault(pick["code"], {"code": pick["code"], "name": pick["name"], "now": 0.0, "rules": 0.0})
        row["rules"] += s["monthly"]
    for row in rows.values():
        gap = row["rules"] - row["now"]
        row["change"] = gap
        row["label"] = ("Same" if not gap else "New" if not row["now"] else "Not in this split" if not row["rules"]
                        else "More" if gap > 0 else "Less")
    return sorted(rows.values(), key=lambda r: (-r["rules"], -r["now"]))


def mix_outlook(conn, chosen: Dict[str, float], horizon: int) -> Optional[dict]:
    """Past range of the whole split, and what the monthly money would become at those rates."""
    histories = {code: explore.history(conn, code) for code in chosen}
    series = calc.blended_index(histories, chosen)
    if not series:
        return None
    found = calc.past_range(series, horizon)
    if not found:
        return {"range": None, "years_shared": round(calc.history_years(series), 1)}
    monthly = sum(chosen.values())
    return {"range": found, "years_shared": round(calc.history_years(series), 1),
            "outcome": calc.outcome(found, 0, monthly, horizon),
            "worst_fall": calc.max_drawdown([v for _, v in calc.last_years(series, 10)]),
            "backtest": calc.sip_backtest(histories, chosen, min(max(horizon, 1), 10))}


def waiting_codes(conn, horizon: int = 10) -> List[str]:
    return build(conn, None, horizon, True)["waiting"]


def category_line(conn, row: dict, years: int = WINDOW) -> Optional[dict]:
    """Growth of 100 in this fund beside the middle fund of its category, month by month."""
    series = explore.history(conn, row["code"])
    part = calc.month_ends(calc.last_years(series, years))
    if len(part) < 13:
        return None
    start = part[0][0][:7]
    months = [d[:7] for d, _ in part]
    slot = cats.slot_of(row["category"], row["name"])
    peers = []
    for peer in db.rows(conn, "SELECT code, name, category FROM scheme WHERE category = ? AND plan_status = 'direct_growth'", (row["category"],)):
        if slot and not cats.in_slot(slot, peer["category"], peer["name"]):
            continue
        values = {d[:7]: v for d, v in calc.month_ends(explore.history(conn, peer["code"]))}
        if all(m in values for m in months):
            peers.append([values[m] / values[start] * 100 for m in months])
    return {"group": slot["label"] if slot else row["category"], "count": len(peers),
            "fund": [(d, v / part[0][1] * 100) for d, v in part],
            "middle": [(d, median(p[i] for p in peers)) for i, (d, _) in enumerate(part)] if len(peers) >= 3 else None}


def fund_outlook(conn, code: str, lump: float, monthly: float, horizon: int) -> dict:
    """Everything the detailed view of one fund shows."""
    row = explore.scheme_or_error(conn, code)
    series = explore.history(conn, code)
    if not series:
        return {"available": False}
    found = calc.past_range(series, horizon)
    slot = cats.slot_of(row["category"], row["name"])
    result = _ranking(conn, {}, slot, row["category"])
    mine = next((r for r in result["ranked"] if r["code"] == code), None)
    return {
        "available": True, "range": found,
        "outcome": calc.outcome(found, lump, monthly, horizon) if found else None,
        "calendar": calc.calendar_returns(series)[-12:],
        "rolling": {str(y): calc.rolling_series(series, y) for y in (1, 3, 5)},
        "compare": category_line(conn, row),
        "standing": {"group": slot["label"] if slot else row["category"], "rank": mine["rank"] if mine and not result["pending"] else None,
                     "of": len(result["ranked"]), "pending": result["pending"], "typical": result["typical"]},
        "backtest": calc.sip_backtest({code: series}, {code: monthly}, min(max(horizon, 1), 10)) if monthly > 0 else None,
    }
