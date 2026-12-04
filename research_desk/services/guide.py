"""The My plan screen: scan the funds and split a monthly amount by fixed rules.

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
CAUTIOUS = 7  # % a year; a deliberately low figure to compare the past against


def split_setting(conn) -> Dict[str, float]:
    return db.get_setting(conn, "guide_split") or DEFAULT_SPLIT


def saved_view(conn) -> dict:
    """What the person last chose on the screen. Everything has a default, so nothing needs choosing."""
    saved = db.get_setting(conn, "guide_view") or {}
    return {"monthly": saved.get("monthly"), "years": saved.get("years", 10), "keep": saved.get("keep", True),
            "parts": cats.known_parts(saved.get("parts")), "choice": saved.get("choice", {})}


def save_view(conn, **changes) -> dict:
    view = {**saved_view(conn), **changes}
    db.set_setting(conn, "guide_view", view)
    return view


def _slot(key: str) -> dict:
    slot = next((s for s in cats.SLOTS if s["key"] == key), None)
    if not slot:
        raise ValueError("Unknown part of the plan")
    return slot


def choose(conn, part: str, code: Optional[str]) -> bool:
    """Use a particular fund in one part of the plan, or go back to the automatic one.

    Returns whether the plan, as set up now, puts money into that part.
    """
    slot = _slot(part)
    view = saved_view(conn)
    choice, parts = dict(view["choice"]), view["parts"]
    if code:
        row = explore.scheme_or_error(conn, code)
        if not cats.in_slot(slot, row["category"], row["name"]):
            raise ValueError("That fund does not belong to this part of the plan")
        choice[part] = code
        if parts:  # the person has narrowed the plan: make sure the part they just filled is in it
            parts = cats.known_parts(parts + [part])
    else:
        choice.pop(part, None)
    save_view(conn, choice=choice, parts=parts)
    return part in shares(db.get_setting(conn, "target_mix"), split_setting(conn), view["years"], parts)[0]


def _in_words(items: List[str]) -> str:
    return " and ".join([", ".join(items[:-1]), items[-1]] if len(items) > 1 else items)


def shares(targets: Dict[str, float], split: Dict[str, float], horizon: int, parts=()):
    """Percent of the monthly money for each part, with a line for every rule applied.

    With nothing ticked the rules decide the parts. Ticked parts are respected, even where
    the rules would have done otherwise, and share the money in the rules' proportions.
    """
    equity, debt, gold = (float(targets.get(k, 0)) for k in ("equity_fund", "debt_fund", "metal_fund"))
    base = equity + debt + gold
    if not base:
        equity, debt, gold, base = 60.0, 30.0, 10.0, 100.0
    equity, debt, gold = equity / base * 100, debt / base * 100, gold / base * 100
    notes = ["Your target mix (funds only): equity %.0f%%, debt %.0f%%, gold %.0f%%." % (equity, debt, gold)]
    parts = cats.known_parts(parts)
    if parts:
        inside = sum(split.values()) or 1
        usual = {k: equity * v / inside for k, v in split.items()}
        usual.update(debt=debt, gold=gold)
        weight = {k: usual.get(k, 0) for k in parts}
        names = _in_words([_slot(k)["label"] for k in parts])
        if all(weight.values()):
            notes.append("You ticked %s. The money is divided between them in the same proportions as your rules." % names)
        else:
            weight = {k: 1 for k in parts}  # something ticked has no share in the rules
            notes.append("You ticked %s. Your rules give one of these nothing, so the money is divided equally." % names)
        total = sum(weight.values())
        return {k: v / total * 100 for k, v in weight.items()}, notes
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


def cautions(parts, horizon: int) -> List[str]:
    """Plain warnings about what the person ticked."""
    parts = cats.known_parts(parts)
    out = []
    if horizon < 5 and any(_slot(k)["class"] == "equity_fund" for k in parts):
        out.append("You ticked share funds for under 5 years. They can fall sharply and may not recover in time.")
    if horizon < 3 and "gold" in parts:
        out.append("You ticked gold for under 3 years. Its price can fall and stay low for years.")
    if len(parts) == 1 and parts[0] in ("mid", "small", "gold"):
        out.append("All of the money goes into %s. It has had long falling or flat periods." % _slot(parts[0])["label"].lower())
    return out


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


def _usable(conn, slot: dict, result: dict) -> List[dict]:
    """The ranked funds that may be picked automatically."""
    if "max_day_move" not in slot or result["pending"]:
        return result["ranked"]
    move = lambda series: calc.biggest_day_move(calc.last_years(series, WINDOW))
    return [r for r in result["ranked"] if explore.figure(conn, r["code"], ("day_move",), move) <= slot["max_day_move"]]


def build(conn, monthly: Optional[float] = None, horizon: Optional[int] = None, keep: Optional[bool] = None,
          parts: Optional[List[str]] = None) -> dict:
    """The plan. Anything not given comes from what was last chosen on the screen."""
    view = saved_view(conn)
    horizon = view["years"] if horizon is None else horizon
    keep = view["keep"] if keep is None else keep
    parts = view["parts"] if parts is None else cats.known_parts(parts)
    choice = view["choice"]
    mine = active_funds(conn)
    running = sum(f["sip"] for f in mine)
    if monthly is None:
        monthly = view["monthly"] if view["monthly"] is not None else (running or DEFAULT_MONTHLY)
    percent, notes = shares(db.get_setting(conn, "target_mix"), split_setting(conn), horizon, parts)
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
        usable = _usable(conn, slot, result)
        skipped = len(ranked) - len(usable)
        held = [r for r in usable if any(f["code"] == r["code"] for f in mine)]
        item = {"key": slot["key"], "label": slot["label"], "about": slot["about"], "monthly": money[slot["key"]],
                "percent": percent[slot["key"]], "pending": result["pending"], "total": result["total"],
                "compared": len(ranked), "typical": result["typical"], "pick": None, "reason": None, "options": [], "yours": None,
                "chosen": False, "skipped": skipped}
        pick = None
        wanted = choice.get(slot["key"])
        if wanted:
            pick = next((r for r in ranked + result["others"] if r["code"] == wanted), None)
        if pick:
            item["chosen"] = True
            item["reason"] = "Your choice. " + (
                "Ranks %d of %d on your weights." % (pick["rank"], len(ranked)) if pick.get("rank") and not result["pending"]
                else "Not ranked: %s." % pick["why"].lower() if pick.get("why") else "Its rank appears once the data is complete.")
        elif usable and not result["pending"] and not wanted_is_pending(wanted, result):
            if keep and held and held[0]["rank"] <= ceil(len(ranked) / 3):
                pick = held[0]
                item["reason"] = "You already pay into it, and it ranks %d of %d (top third)." % (pick["rank"], len(ranked))
            else:
                pick = usable[0]
                item["reason"] = "Ranks %d of %d on your weights." % (pick["rank"], len(ranked))
            if skipped:
                item["reason"] += " %d fund%s with a one-day move over %g%% left out." % (
                    skipped, "" if skipped == 1 else "s", slot["max_day_move"])
        if pick:
            item["pick"] = _brief(pick)
            if held and held[0]["code"] != pick["code"]:
                item["yours"] = _brief(held[0])
        if not result["pending"]:
            shown = {r["code"]: r for r in usable[:5] + held + ([pick] if pick else [])}
            item["options"] = [{**_brief(r), "yours": any(f["code"] == r["code"] for f in mine)}
                               for r in sorted(shown.values(), key=lambda r: r.get("rank") or 10 ** 6)]
        slots.append(item)

    complete = bool(slots) and all(s["pick"] for s in slots)
    return {
        "monthly": monthly, "running": running, "horizon": horizon, "keep": keep, "window": WINDOW, "parts": parts,
        "types": [{"key": s["key"], "label": s["label"], "about": s["about"]} for s in cats.SLOTS],
        "slots": slots, "active": mine, "notes": notes, "cautions": cautions(parts, horizon),
        "split": split_setting(conn),
        "changes": changes(mine, slots) if complete else [],
        "mix": mix_outlook(conn, [(s["pick"], s["monthly"], _usable(conn, _slot(s["key"]), _ranking(conn, cache, _slot(s["key"]), _slot(s["key"])["category"]))) for s in slots], horizon) if complete else None,
        "waiting": sorted(set(waiting)), "complete": complete,
        "listed": conn.execute("SELECT COUNT(*) FROM scheme").fetchone()[0],
    }


def wanted_is_pending(code: Optional[str], result: dict) -> bool:
    """A chosen fund still being downloaded: wait for it rather than show another."""
    return bool(code) and code in result["waiting"]


def leaders(conn, parts) -> List[dict]:
    """The leading funds of each part (all parts if none is ticked), for looking around."""
    parts = cats.known_parts(parts)
    cache: dict = {}
    out = []
    for slot in cats.SLOTS:
        if parts and slot["key"] not in parts:
            continue
        result = _ranking(conn, cache, slot, slot["category"])
        usable = [] if result["pending"] else _usable(conn, slot, result)
        out.append({"key": slot["key"], "label": slot["label"], "about": slot["about"], "pending": result["pending"],
                    "total": result["total"], "compared": len(result["ranked"]), "top": [_brief(r) for r in usable[:3]]})
    return out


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
        row["label"] = ("Same" if not gap else "New" if not row["now"] else "Not in this plan" if not row["rules"]
                        else "More" if gap > 0 else "Less")
    return sorted(rows.values(), key=lambda r: (-r["rules"], -r["now"]))


def mix_outlook(conn, picks: List[tuple], horizon: int) -> Optional[dict]:
    """Past range of the whole plan, and what the monthly money would become at those rates.

    picks: (chosen fund, money a month, ranked funds of that part). A young fund would leave
    only a short, flattering stretch of shared history, so for the range alone an older fund
    of the same part stands in for it. If that is still too short, no range is shown.
    """
    needed = min(max(horizon, 1), 7) + 3
    histories: Dict[str, list] = {}
    chosen: Dict[str, float] = {}
    longer: Dict[str, float] = {}
    stand_ins = []
    for pick, money, ranked in picks:
        code = use = pick["code"]
        histories[code] = explore.history(conn, code)
        chosen[code] = chosen.get(code, 0) + money
        if calc.history_years(histories[code]) < needed:
            for other in ranked:
                series = explore.history(conn, other["code"])
                if calc.history_years(series) >= needed:
                    use, histories[other["code"]] = other["code"], series
                    stand_ins.append({"for": pick["name"], "used": other["name"]})
                    break
        longer[use] = longer.get(use, 0) + money
    series = calc.blended_index(histories, longer)
    if not series:
        return None
    monthly = sum(chosen.values())
    found = calc.past_range(series, horizon)
    if found and found["basis_years"] < min(max(horizon, 1), 5):
        found = None
    return {"range": found, "years_shared": round(calc.history_years(series), 1), "stand_ins": stand_ins if found else [],
            "outcome": calc.outcome(found, 0, monthly, horizon) if found else None,
            "cautious": {"rate": CAUTIOUS, "put_in": monthly * 12 * horizon,
                         "value": calc.future_value(0, monthly, CAUTIOUS, horizon)},
            "worst_fall": calc.max_drawdown([v for _, v in calc.last_years(series, 10)]),
            "backtest": calc.sip_backtest(histories, chosen, min(max(horizon, 1), 10))}


def warm_up() -> None:
    """Work everything out once, so the first screen opens without a pause."""
    with db.session() as conn:
        build(conn)
        leaders(conn, [])


def waiting_codes(conn) -> List[str]:
    """Everything any version of the plan could need."""
    return build(conn, monthly=DEFAULT_MONTHLY, horizon=10, parts=[s["key"] for s in cats.SLOTS])["waiting"]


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
        values = explore.figure(conn, peer["code"], ("months",), lambda s: {d[:7]: v for d, v in calc.month_ends(s)})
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
        "available": True, "range": found, "part": {"key": slot["key"], "label": slot["label"]} if slot else None,
        "chosen": bool(slot) and saved_view(conn)["choice"].get(slot["key"]) == code,
        "outcome": calc.outcome(found, lump, monthly, horizon) if found else None,
        "calendar": calc.calendar_returns(series)[-12:],
        "rolling": {str(y): calc.rolling_series(series, y) for y in (1, 3, 5)},
        "compare": category_line(conn, row),
        "standing": {"group": slot["label"] if slot else row["category"], "rank": mine["rank"] if mine and not result["pending"] else None,
                     "of": len(result["ranked"]), "pending": result["pending"], "typical": result["typical"]},
        "backtest": calc.sip_backtest({code: series}, {code: monthly}, min(max(horizon, 1), 10)) if monthly > 0 else None,
    }
