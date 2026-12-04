"""Explore every Direct Growth fund: search, compare, rank by your weights and test a SIP plan.

Nothing here is a recommendation. Rankings and checks are fixed arithmetic on past NAVs,
using weights and limits the user can change.
"""

from __future__ import annotations

import json
import threading
import time
from collections import OrderedDict
from datetime import date, timedelta
from statistics import median
from typing import Callable, Dict, List, Optional, Sequence

from .. import calc, categories as cats, config, db
from ..sources import amfi, http, mfapi
from .seed import upsert_instrument

DEFAULT_WEIGHTS = {"rolling_median": 30, "rolling_worst": 20, "window_return": 20, "worst_fall": 20, "volatility": 10}
WINDOWS = (5, 7, 10)
FRESH_DAYS = 7          # reuse a downloaded history for this long
MAX_BASKET = 15


class NoHistory(ValueError):
    """The history site answered, but has nothing for this fund."""


def save_catalogue(conn, schemes: List[dict]) -> int:
    """Store open-ended Direct Growth schemes from a parsed AMFI file. Histories are kept."""
    keep = []
    for s in schemes:
        status = amfi.plan_status(s)
        if status != "other" and s["open_ended"] and s["category"]:
            keep.append((s["scheme_code"], s["isins"][0] if s["isins"] else None, s["base_name"], s["fund_house"],
                         cats.canonical(s["category"], s["base_name"]), status, s["nav"], s["date"]))
    conn.executemany("""INSERT INTO scheme (code, isin, name, fund_house, category, plan_status, nav, nav_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(code) DO UPDATE SET isin = excluded.isin, name = excluded.name,
        fund_house = excluded.fund_house, category = excluded.category, plan_status = excluded.plan_status,
        nav = excluded.nav, nav_date = excluded.nav_date""", keep)
    # A fund the user already tracks was matched by ISIN, so its plan is known.
    conn.execute("""UPDATE scheme SET plan_status = 'direct_growth'
        WHERE isin IN (SELECT isin FROM instrument WHERE kind = 'mf' AND isin IS NOT NULL)""")
    return len(keep)


CATALOGUE_RULES = 2  # raise this when the way the AMFI list is read changes


def needs_new_list(conn) -> bool:
    """True once after an upgrade that changes which funds are listed."""
    if db.get_setting(conn, "catalogue_rules") == CATALOGUE_RULES:
        return False
    db.set_setting(conn, "catalogue_rules", CATALOGUE_RULES)
    return conn.execute("SELECT COUNT(*) FROM scheme").fetchone()[0] > 0


def normalize_stored(conn) -> int:
    """Rename categories saved before the two AMFI spellings were merged."""
    changed = [(cats.canonical(r["category"], r["name"]), r["code"])
               for r in db.rows(conn, "SELECT code, name, category FROM scheme")
               if cats.canonical(r["category"], r["name"]) != r["category"]]
    conn.executemany("UPDATE scheme SET category = ? WHERE code = ?", changed)
    return len(changed)


def refresh_catalogue(fetch: Callable[[str], str] = http.get_text) -> str:
    schemes = amfi.parse_navall(fetch(amfi.URL))
    with db.session() as conn:
        count = save_catalogue(conn, schemes)
    if not count:
        raise ValueError("The AMFI file had no Direct Growth funds; its format may have changed")
    return "listed %d funds" % count


def asset_class(category: str, name: str) -> str:
    c, n = category.lower(), name.lower()
    if "gold" in n or "silver" in n or "gold" in c or "silver" in c:
        return "metal_fund"
    if c.startswith("debt") or "arbitrage" in c or "conservative hybrid" in c or "debt index" in c or c.endswith("- debt"):
        return "debt_fund"
    if ("index" in c or "etf" in c or "fof" in c) and any(w in n for w in ("gilt", "sdl", "bond", "g-sec", "debt", "liquid")):
        return "debt_fund"
    if "hybrid" in c:
        return "hybrid"
    return "equity_fund"


def categories(conn) -> dict:
    return {
        "categories": db.rows(conn, "SELECT category AS name, COUNT(*) AS count FROM scheme GROUP BY category ORDER BY category"),
        "total": conn.execute("SELECT COUNT(*) FROM scheme").fetchone()[0],
        "as_of": conn.execute("SELECT MAX(nav_date) FROM scheme").fetchone()[0],
        "windows": list(WINDOWS),
        "weights": db.get_setting(conn, "rank_weights") or DEFAULT_WEIGHTS,
    }


def _filter(category: str, query: str):
    clauses, params = [], []
    if category:
        clauses.append("category = ?")
        params.append(category)
    for word in query.lower().split():
        clauses.append("lower(name || ' ' || ifnull(fund_house, '') || ' ' || ifnull(isin, '')) LIKE ?")
        params.append("%" + word + "%")
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", tuple(params)


def search(conn, query: str, category: str = "", limit: int = 40, parts: Sequence[str] = ()) -> List[dict]:
    where, params = _filter(category, query)
    wanted = [s for s in cats.SLOTS if s["key"] in parts]
    if not wanted:
        return db.rows(conn, "SELECT * FROM scheme%s ORDER BY name LIMIT %d" % (where, limit), params)
    found = db.rows(conn, "SELECT * FROM scheme%s ORDER BY name" % where, params)
    return [r for r in found if any(cats.in_family(s, r["category"], r["name"]) for s in wanted)][:limit]


# ---- Remembered histories -------------------------------------------------
# Reading and measuring every fund of a category took most of a second, so both the
# histories and the figures worked out from them are kept until a fund's history changes.

SERIES_KEPT = 200  # funds
_remember = threading.Lock()
_series: "OrderedDict" = OrderedDict()
_figures: Dict[tuple, tuple] = {}


def history_mark(conn, code: str) -> Optional[tuple]:
    """Changes whenever the stored history of a fund does; None if there is none. Cheap to ask."""
    row = conn.execute("""SELECT (SELECT history_fetched FROM scheme WHERE code = :c),
        (SELECT date FROM scheme_nav WHERE code = :c ORDER BY date LIMIT 1), date, nav
        FROM scheme_nav WHERE code = :c ORDER BY date DESC LIMIT 1""", {"c": code}).fetchone()
    return tuple(row) if row else None


def history(conn, code: str, mark: Optional[tuple] = None) -> list:
    """(date, NAV) pairs, oldest first. The list is shared: do not change it."""
    mark = mark or history_mark(conn, code)
    if not mark:
        return []
    key = (str(config.db_path()), code)
    with _remember:
        kept = _series.get(key)
        if kept and kept[0] == mark:
            _series.move_to_end(key)
            return kept[1]
    series = [(r[0], r[1]) for r in conn.execute("SELECT date, nav FROM scheme_nav WHERE code = ? ORDER BY date", (code,))]
    with _remember:
        _series[key] = (mark, series)
        _series.move_to_end(key)
        while len(_series) > SERIES_KEPT:
            _series.popitem(last=False)
    return series


def figure(conn, code: str, name: tuple, work: Callable[[list], object], mark: Optional[tuple] = None):
    """`work(history)`, worked out once for each version of a fund's history."""
    mark = mark or history_mark(conn, code)
    key = (str(config.db_path()), code) + name
    kept = _figures.get(key)
    if kept and kept[0] == mark:
        return kept[1]
    value = work(history(conn, code, mark))
    _figures[key] = (mark, value)
    return value


def _is_fresh(row: dict) -> bool:
    if not row["history_fetched"]:
        return False
    limit = (config.now_ist().date() - timedelta(days=FRESH_DAYS)).isoformat()
    return row["history_fetched"] >= limit


def fetch_history(code: str, fetch: Callable[[str], str] = http.get_text) -> int:
    points = mfapi.parse_history(json.loads(fetch(mfapi.URL.format(code=code))))
    if not points:
        raise NoHistory("No NAV history for scheme %s" % code)
    with db.session() as conn:
        conn.execute("DELETE FROM scheme_nav WHERE code = ?", (code,))
        conn.executemany("INSERT OR REPLACE INTO scheme_nav VALUES (?, ?, ?)", [(code, d, v) for d, v in points])
        conn.execute("UPDATE scheme SET history_fetched = ? WHERE code = ?", (config.now_ist().date().isoformat(), code))
    return len(points)


def mark_unavailable(code: str) -> None:
    """Remember that there is nothing to download, so it is not asked for again until stale."""
    with db.session() as conn:
        conn.execute("UPDATE scheme SET history_fetched = ? WHERE code = ?", (config.now_ist().date().isoformat(), code))


# ---- Background download -------------------------------------------------

_job = {"running": False, "done": 0, "total": 0, "failed": 0, "error": None}
_guard = threading.Lock()


def status() -> dict:
    return dict(_job)


def download(codes: List[str], fetch: Callable[[str], str] = http.get_text, pause: float = 0.3) -> None:
    errors_in_a_row = 0
    for code in codes:
        try:
            fetch_history(code, fetch)
            errors_in_a_row = 0
        except (http.FetchError, http.NotFound, ValueError) as error:
            if isinstance(error, (http.NotFound, NoHistory)):
                mark_unavailable(code)
            _job["failed"] += 1
            _job["error"] = str(error)[:300]
            errors_in_a_row += 1
        _job["done"] += 1
        if errors_in_a_row >= 5:
            _job["error"] = "Stopped after 5 failures in a row: %s" % _job["error"]
            break
        time.sleep(pause)


def start_download(codes: List[str], background: bool = True, **options) -> dict:
    with db.session() as conn:
        known = [r for r in (conn.execute("SELECT code, history_fetched FROM scheme WHERE code = ?", (c,)).fetchone() for c in codes) if r]
        wanted = [r["code"] for r in known if not _is_fresh(dict(r))]
    with _guard:
        if _job["running"]:
            raise ValueError("A download is already running")
        _job.update(running=bool(wanted), done=0, total=len(wanted), failed=0, error=None)
    if not wanted:
        return status()

    def work():
        try:
            download(wanted, **options)
        except Exception as error:  # never leave the job marked as running
            _job["error"] = str(error)[:300]
        finally:
            _job["running"] = False

    if background:
        threading.Thread(target=work, daemon=True).start()
    else:
        work()
    return status()


# ---- Automatic refresh of every fund ------------------------------------

_auto = {"done": 0, "total": 0}
_FIRST = ("equity -", "gold -", "index - equity", "hybrid -", "fund of funds")  # the rest come after these


def auto_progress() -> dict:
    return dict(_auto)


def stale_codes(conn) -> List[str]:
    """Funds with no history yet, or one downloaded more than FRESH_DAYS ago."""
    rows = db.rows(conn, "SELECT * FROM scheme WHERE plan_status = 'direct_growth' ORDER BY name")

    tracked = {r["isin"] for r in db.rows(conn, "SELECT isin FROM instrument WHERE kind = 'mf' AND isin IS NOT NULL")}

    def order(row: dict) -> int:
        """Your funds first, then what My plan needs, then the rest."""
        if row["isin"] in tracked:
            return -2
        if cats.slot_of(row["category"], row["name"]):
            return -1
        category = row["category"].lower()
        return next((i for i, word in enumerate(_FIRST) if category.startswith(word)), len(_FIRST))

    return [r["code"] for r in sorted(rows, key=order) if not _is_fresh(r)]


def update_all(fetch: Callable[[str], str] = http.get_text, pause: float = 0.3) -> str:
    """Download or renew the return history of every listed fund, one request at a time."""
    with db.session() as conn:
        wanted = stale_codes(conn)
    _auto.update(done=0, total=len(wanted))
    loaded = unusable = network = broken = 0
    for code in wanted:
        with db.session() as conn:
            row = conn.execute("SELECT history_fetched FROM scheme WHERE code = ?", (code,)).fetchone()
        if row and not _is_fresh(dict(row)):  # it may have been fetched from a screen meanwhile
            try:
                fetch_history(code, fetch)
                loaded += 1
                network = broken = 0
            except (http.NotFound, NoHistory):
                mark_unavailable(code)
                unusable += 1
            except ValueError as error:
                unusable += 1
                broken += 1
                if broken >= 25:
                    raise ValueError("stopped: 25 unreadable histories in a row (%d funds updated): %s" % (loaded, error))
            except http.FetchError as error:
                network += 1
                if network >= 5:
                    raise ValueError("stopped after 5 failures in a row (%d funds updated): %s" % (loaded, error))
            time.sleep(pause)
        _auto["done"] += 1
    return "updated returns for %d funds, %d had none to download" % (loaded, unusable)


def category_codes(conn, category: str, query: str = "", unstated: bool = False) -> List[str]:
    where, params = _filter(category, query)
    if not unstated:
        where += " AND plan_status = 'direct_growth'"
    return [r["code"] for r in db.rows(conn, "SELECT code FROM scheme%s ORDER BY name" % where, params)]


# ---- Ranking -------------------------------------------------------------

def _days_between(earlier: str, later: str) -> int:
    return (date.fromisoformat(later) - date.fromisoformat(earlier)).days


def _reasons(row: dict, typical: Dict[str, float], count: int, window: int) -> List[str]:
    def against(label: str, key: str) -> str:
        return "%s %.1f%% (category middle %.1f%%)" % (label, row[key], typical[key])

    return ["Ranks %d of %d on your weights" % (row["rank"], count),
            against("Typical 3-year return a year", "rolling_median"),
            against("Weakest 3-year stretch", "rolling_worst"),
            against("Worst fall in %d years" % window, "worst_fall")]


def rank(conn, category: str, window: int, weights: Dict[str, float], query: str = "", unstated: bool = False,
         match: Optional[Callable[[dict], bool]] = None) -> dict:
    if window not in WINDOWS:
        raise ValueError("Compare over %s years" % ", ".join(map(str, WINDOWS)))
    if not category:
        raise ValueError("Choose a category")
    codes = category_codes(conn, category, query, unstated)
    latest = conn.execute("SELECT MAX(nav_date) FROM scheme").fetchone()[0]
    eligible, others, pending, waiting = [], [], 0, []
    if match:
        codes = [c for c in codes if match(dict(conn.execute("SELECT * FROM scheme WHERE code = ?", (c,)).fetchone()))]
    for code in codes:
        row = dict(conn.execute("SELECT * FROM scheme WHERE code = ?", (code,)).fetchone())
        mark = history_mark(conn, code)
        closed = _days_between(row["nav_date"], latest) > 30
        behind = bool(mark) and _days_between(mark[2], row["nav_date"]) > 10
        if not mark and _is_fresh(row):
            others.append({**row, **calc.fund_metrics([], window), "why": "No return history is available"})
            continue
        if not mark or (behind and not _is_fresh(row)):
            pending += 1  # never downloaded, or old enough to download again
            waiting.append(code)
            continue
        item = {**row, **figure(conn, code, ("metrics", window), lambda s: calc.fund_metrics(s, window), mark)}
        if closed:
            others.append({**item, "why": "AMFI has no recent NAV for it"})
        elif behind:
            others.append({**item, "why": "Downloaded history stops before the latest NAV; try again later"})
        elif item["jump"]:
            others.append({**item, "why": "History has a one-day jump over 25%; check before comparing"})
        elif any(item[k] is None for k in calc.RANK_METRICS):
            others.append({**item, "why": "Less than %d years of history" % window})
        else:
            eligible.append(item)
    ranked = calc.rank_funds(eligible, weights)
    typical = {k: median(r[k] for r in ranked) for k in calc.RANK_METRICS} if ranked else {}
    for row in ranked[:3]:
        row["reasons"] = _reasons(row, typical, len(ranked), window)
    if not ranked:
        others += [{**e, "why": "Needs at least two comparable funds and one weight above zero"} for e in eligible]
    return {"ranked": ranked, "others": others, "pending": pending, "waiting": waiting, "total": len(codes),
            "typical": typical, "window": window}


def scheme_or_error(conn, code: str) -> dict:
    row = conn.execute("SELECT * FROM scheme WHERE code = ?", (code,)).fetchone()
    if not row:
        raise ValueError("Fund %s is not in the list; refresh the fund list" % code)
    return dict(row)


def detail(conn, code: str) -> dict:
    row = scheme_or_error(conn, code)
    series = history(conn, code)
    tracked = conn.execute("SELECT id FROM instrument WHERE isin = ?", (row["isin"],)).fetchone() if row["isin"] else None
    return {**row, "asset_class": asset_class(row["category"], row["name"]), "series": series,
            "outdated": bool(series) and not _is_fresh(row),
            "metrics": {str(w): calc.fund_metrics(series, w) for w in WINDOWS} if series else {},
            "tracked_id": tracked["id"] if tracked else None}


# ---- Plan basket ---------------------------------------------------------

def basket(conn) -> List[dict]:
    out = []
    for item in db.get_setting(conn, "plan_basket") or []:
        row = conn.execute("SELECT * FROM scheme WHERE code = ?", (item["code"],)).fetchone()
        if row:
            out.append({**dict(row), "monthly": item["monthly"], "asset_class": asset_class(row["category"], row["name"]),
                        "has_history": conn.execute("SELECT 1 FROM scheme_nav WHERE code = ? LIMIT 1", (item["code"],)).fetchone() is not None})
    return out


def save_basket(conn, items: List[dict]) -> None:
    if len(items) > MAX_BASKET:
        raise ValueError("A plan can hold up to %d funds" % MAX_BASKET)
    if len({i["code"] for i in items}) != len(items):
        raise ValueError("A fund appears twice")
    for item in items:
        scheme_or_error(conn, item["code"])
    db.set_setting(conn, "plan_basket", [{"code": i["code"], "monthly": i["monthly"]} for i in items])


def checks(funds: List[dict], horizon: int, targets: Dict[str, float]) -> List[dict]:
    """Plain rules about the shape of a plan. Each says what it saw."""
    total = sum(f["monthly"] for f in funds)
    if not total:
        return []
    share = lambda test: sum(f["monthly"] for f in funds if test(f)) / total * 100
    out: List[dict] = []
    warn = lambda text: out.append({"level": "warn", "text": text})
    info = lambda text: out.append({"level": "info", "text": text})
    equity = share(lambda f: f["asset_class"] in ("equity_fund", "hybrid"))
    small_mid = share(lambda f: any(w in f["category"].lower() for w in ("small cap", "mid cap")) and "large" not in f["category"].lower())
    narrow = share(lambda f: "sectoral" in f["category"].lower() or "thematic" in f["category"].lower())
    if horizon < 3 and equity > 0:
        warn("You need this money in under 3 years, but %.0f%% goes to equity or hybrid funds, which can fall sharply in that time." % equity)
    elif horizon < 5 and small_mid > 0:
        warn("%.0f%% goes to mid or small cap funds with a horizon under 5 years." % small_mid)
    if small_mid > 40:
        warn("Mid and small cap funds take %.0f%% of the monthly money. They usually swing more than large cap funds." % small_mid)
    if narrow > 15:
        warn("Sector or theme funds take %.0f%%, so one industry can drive your result." % narrow)
    by_category: Dict[str, List[str]] = {}
    for f in funds:
        by_category.setdefault(f["category"], []).append(f["name"])
    for category, names in by_category.items():
        if len(names) > 1:
            warn("%d funds are in %s: %s. They may hold many of the same shares." % (len(names), category, ", ".join(names)))
    if len(funds) > 6:
        info("%d funds is a lot to follow; adding funds often repeats the same holdings." % len(funds))
    if len(funds) > 1:
        top = max(funds, key=lambda f: f["monthly"])
        if top["monthly"] / total > 0.5:
            info("%s takes %.0f%% of the monthly money." % (top["name"], top["monthly"] / total * 100))
    classes = (("equity_fund", "Equity funds"), ("debt_fund", "Debt funds"), ("metal_fund", "Gold and silver"))
    base = sum(targets.get(k, 0) for k, _ in classes)
    if base:
        gaps = []
        for key, label in classes:
            have = share(lambda f: f["asset_class"] == key or (key == "equity_fund" and f["asset_class"] == "hybrid"))
            want = targets.get(key, 0) / base * 100
            if abs(have - want) >= 10:
                gaps.append("%s %.0f%% against your %.0f%%" % (label, have, want))
        if gaps:
            info("Compared with your target mix (funds only): %s." % "; ".join(gaps))
    for f in funds:
        if f["plan_status"] == "unstated":
            warn("AMFI does not state the plan for %s. Confirm it is Direct Growth using the ISIN %s." % (f["name"], f["isin"]))
    return out


def evaluate_plan(conn, items: List[dict], horizon: int, start: float, rates) -> dict:
    funds = []
    for item in items:
        row = scheme_or_error(conn, item["code"])
        funds.append({**row, "monthly": item["monthly"], "asset_class": asset_class(row["category"], row["name"])})
    active = [f for f in funds if f["monthly"] > 0]
    total = sum(f["monthly"] for f in active)
    histories = {f["code"]: history(conn, f["code"]) for f in active}
    missing = [f["name"] for f in active if not histories[f["code"]]]
    amounts = {f["code"]: f["monthly"] for f in active}
    past = None if missing or not active else calc.sip_backtest(histories, amounts, min(max(horizon, 1), 10))
    mix = None if missing or not active else calc.blended_index(histories, amounts)
    if mix:
        mix = calc.last_years(mix, 10)
    growth = []
    if active and not missing:
        begin = max(h[0][0] for h in histories.values())
        for f in active:
            part = [p for p in calc.last_years(histories[f["code"]], 5) if p[0] >= begin]
            if part:
                growth.append({"name": f["name"], "data": [(d, v / part[0][1] * 100) for d, v in part]})
    classes: Dict[str, float] = {}
    for f in active:
        classes[f["asset_class"]] = classes.get(f["asset_class"], 0) + f["monthly"]
    return {
        "monthly": total, "missing": missing, "past": past,
        "mix_fall": calc.max_drawdown([v for _, v in mix]) if mix and len(mix) > 200 else None,
        "mix_years": round(calc.history_years(mix), 1) if mix else None,
        "growth": growth, "classes": classes,
        "future": calc.projection(start, total, horizon, rates=rates, inflation=db.get_setting(conn, "inflation_pct")),
        "checks": checks(active, horizon, db.get_setting(conn, "target_mix")),
    }


def track(conn, items: List[dict]) -> dict:
    """Add funds from your own mix to 'My funds' and save their monthly amounts as the planned SIP."""
    added = 0
    for item in items:
        row = scheme_or_error(conn, item["code"])
        if not row["isin"]:
            raise ValueError("%s has no ISIN in the AMFI file" % row["name"])
        found = conn.execute("SELECT id FROM instrument WHERE isin = ?", (row["isin"],)).fetchone()
        if found:
            ident = found["id"]  # keep the user's own name, class and link
        else:
            klass, name = asset_class(row["category"], row["name"]), row["name"]
            if conn.execute("SELECT 1 FROM instrument WHERE kind = 'mf' AND name = ?", (name,)).fetchone():
                name = "%s (%s)" % (name, row["isin"])  # a different fund already uses this name
            ident = upsert_instrument(conn, {"kind": "mf", "name": name, "isin": row["isin"],
                                             "category": row["category"].split(" - ")[-1],
                                             "asset_class": "equity_fund" if klass == "hybrid" else klass})
            added += 1
        conn.execute("UPDATE instrument SET scheme_code = ? WHERE id = ?", (row["code"], ident))
        conn.executemany("INSERT OR REPLACE INTO mf_nav VALUES (?, ?, ?)",
                         [(ident, d, v) for d, v in history(conn, row["code"])] + [(ident, row["nav_date"], row["nav"])])
        conn.execute("""INSERT INTO sip (instrument_id, monthly_amount, planned_amount) VALUES (?, 0, ?)
            ON CONFLICT(instrument_id) DO UPDATE SET planned_amount = excluded.planned_amount""", (ident, item["monthly"]))
    return {"added": added, "updated": len(items) - added}
