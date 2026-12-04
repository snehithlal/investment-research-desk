"""End-of-day sync. Safe to run repeatedly; each step is independent and logged."""

from __future__ import annotations

import fcntl
import json
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Callable, Dict, List, Optional

from .. import config, db
from ..sources import amfi, http, mfapi, nse
from . import explore

DEFAULT_DAYS = 800  # weekdays; about three years, enough for weekly RSI and a 36-month P/E median


current: Dict[str, Optional[str]] = {"step": None}  # what a sync in this process is doing


class AlreadyRunning(Exception):
    pass


@contextmanager
def _lock():
    handle = open(config.home() / "sync.lock", "w")
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise AlreadyRunning("A sync is already running")
        yield
    finally:
        handle.close()


def last_complete_day(now: Optional[datetime] = None) -> date:
    """Today only counts after 5 PM IST, when exchange files are expected."""
    now = now or config.now_ist()
    day = now.date() if now.hour >= 17 else now.date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def weekdays_back(end: date, count: int) -> List[date]:
    out: List[date] = []
    day = end
    while len(out) < count:
        if day.weekday() < 5:
            out.append(day)
        day -= timedelta(days=1)
    return sorted(out)


def _is_direct_growth(scheme: Dict, isin: Optional[str]) -> bool:
    status = amfi.plan_status(scheme)
    # AMFI leaves Plan and Option blank for some schemes. Trust those only on an exact ISIN match.
    return status == "direct_growth" or (status == "unstated" and scheme["isins"] == [isin])


def sync_nav_latest(fetch: Callable[[str], str] = http.get_text) -> str:
    schemes = amfi.parse_navall(fetch(amfi.URL))
    by_isin = {isin: s for s in schemes for isin in s["isins"]}
    by_code = {s["scheme_code"]: s for s in schemes}
    updated, problems = 0, []
    with db.session() as conn:
        explore.save_catalogue(conn, schemes)
        for fund in db.rows(conn, "SELECT * FROM instrument WHERE kind = 'mf'"):
            scheme = by_isin.get(fund["isin"]) or by_code.get(fund["scheme_code"])
            if not scheme:
                problems.append("%s not found in AMFI file" % fund["name"])
                continue
            if not _is_direct_growth(scheme, fund["isin"]):
                problems.append("%s maps to '%s'; check the ISIN" % (fund["name"], scheme["name"]))
                continue
            conn.execute("UPDATE instrument SET scheme_code = ? WHERE id = ?", (scheme["scheme_code"], fund["id"]))
            conn.execute("INSERT OR REPLACE INTO mf_nav VALUES (?, ?, ?)", (fund["id"], scheme["date"], scheme["nav"]))
            updated += 1
    if problems:
        raise ValueError("updated %d; %s" % (updated, "; ".join(problems)))
    return "updated %d funds" % updated


def _needs_history(conn, instrument_id: int) -> bool:
    """True for a new fund, or when days were missed (the AMFI file only has the latest NAV)."""
    total = conn.execute("SELECT COUNT(*) FROM mf_nav WHERE instrument_id = ?", (instrument_id,)).fetchone()[0]
    if total <= 200:
        return True
    last = [r["date"] for r in db.rows(conn, "SELECT date FROM mf_nav WHERE instrument_id = ? ORDER BY date DESC LIMIT 2", (instrument_id,))]
    return (date.fromisoformat(last[0]) - date.fromisoformat(last[1])).days > 5


def sync_nav_history(fetch: Callable[[str], str] = http.get_text, pause: float = 0.5) -> str:
    with db.session() as conn:
        funds = db.rows(conn, "SELECT id, name, scheme_code FROM instrument WHERE kind = 'mf' AND scheme_code IS NOT NULL")
        wanted = [f for f in funds if _needs_history(conn, f["id"])]
    loaded, failed = 0, []
    for fund in wanted:
        try:
            history = mfapi.parse_history(json.loads(fetch(mfapi.URL.format(code=fund["scheme_code"]))))
            with db.session() as conn:
                conn.executemany("INSERT OR REPLACE INTO mf_nav VALUES (%d, ?, ?)" % int(fund["id"]), history)
            loaded += 1
        except (http.FetchError, http.NotFound, ValueError) as error:
            failed.append("%s (%s)" % (fund["name"], error))
        time.sleep(pause)
    if failed:
        raise ValueError("loaded %d; failed: %s" % (loaded, "; ".join(failed)))
    return "loaded history for %d funds" % loaded


def _sync_daily(source: str, url: str, parse, store, days: int, fetch, pause: float, today: date) -> str:
    table = {"nse_prices": "price_eod", "nse_indices": "index_eod"}[source]
    with db.session() as conn:
        have = {r["date"] for r in db.rows(conn, "SELECT DISTINCT date FROM %s" % table)}
        skip = {r["date"] for r in db.rows(conn, "SELECT date FROM missing_day WHERE source = ?", (source,))}
    recent = (today - timedelta(days=7)).isoformat()
    wanted = [d for d in weekdays_back(today, days)
              if d.isoformat() not in have and (d.isoformat() not in skip or d.isoformat() >= recent)]
    loaded = absent = errors_in_a_row = 0
    for day in reversed(wanted):  # newest first, so the dashboard is useful early
        try:
            records = parse(fetch(url.format(d=day)), day)
            with db.session() as conn:
                store(conn, records)
                conn.execute("DELETE FROM missing_day WHERE source = ? AND date = ?", (source, day.isoformat()))
            loaded += 1
            errors_in_a_row = 0
        except (http.NotFound, nse.StaleFile) as error:
            reason = "no file" if isinstance(error, http.NotFound) else str(error)
            with db.session() as conn:
                conn.execute("INSERT OR REPLACE INTO missing_day VALUES (?, ?, ?)", (source, day.isoformat(), reason))
            absent += 1
        except (http.FetchError, ValueError) as error:
            errors_in_a_row += 1
            if errors_in_a_row >= 3:
                raise ValueError("stopped after 3 failures in a row (%d days loaded): %s" % (loaded, error))
        time.sleep(pause)
    return "loaded %d days, %d with no file" % (loaded, absent)


def _store_prices(conn, records) -> None:
    conn.executemany("""INSERT OR REPLACE INTO price_eod
        VALUES (:symbol, :date, :open, :high, :low, :close, :volume, :delivery_pct)""", records)


def _store_indices(conn, records) -> None:
    conn.executemany("""INSERT OR REPLACE INTO index_eod
        VALUES (:name, :date, :close, :change_pct, :pe, :pb, :div_yield)""", records)


def sync_prices(days: int = DEFAULT_DAYS, fetch=http.get_text, pause: float = 0.6, today: Optional[date] = None) -> str:
    return _sync_daily("nse_prices", nse.BHAV_URL, nse.parse_bhav, _store_prices, days, fetch, pause,
                       today or last_complete_day())


def sync_indices(days: int = DEFAULT_DAYS, fetch=http.get_text, pause: float = 0.6, today: Optional[date] = None) -> str:
    return _sync_daily("nse_indices", nse.INDEX_URL, nse.parse_index_close, _store_indices, days, fetch, pause,
                       today or last_complete_day())


def compute_breadth(points: int = 120) -> str:
    """Share of NSE equity symbols above their own 200-day average, for recent days.

    Uses raw closes: splits in the window distort a few symbols.
    """
    with db.session() as conn:
        dates = [r["date"] for r in db.rows(conn, "SELECT DISTINCT date FROM price_eod ORDER BY date")]
        if len(dates) < 200:
            return "needs 200 days of prices, have %d" % len(dates)
        wanted = set(dates[199:][-points:])
        tally: Dict[str, List[int]] = {d: [0, 0] for d in wanted}
        window: List[float] = []
        total, current = 0.0, None
        for row in conn.execute("SELECT symbol, date, close FROM price_eod ORDER BY symbol, date"):
            if row["symbol"] != current:
                current, window, total = row["symbol"], [], 0.0
            window.append(row["close"])
            total += row["close"]
            if len(window) > 200:
                total -= window.pop(0)
            if len(window) == 200 and row["date"] in wanted:
                tally[row["date"]][1] += 1
                tally[row["date"]][0] += row["close"] > total / 200
        conn.executemany("INSERT OR REPLACE INTO market_breadth VALUES (?, ?, ?)",
                         [(d, up / n * 100, n) for d, (up, n) in tally.items() if n])
    return "computed %d days" % len(wanted)


def _run_step(name: str, step: Callable[[], str]) -> Dict:
    started = config.now_ist().isoformat(timespec="seconds")
    try:
        status, message = "ok", step()
    except Exception as error:  # a broken source must not stop the others
        status, message = "failed", str(error)[:500]
    with db.session() as conn:
        conn.execute("INSERT INTO job_run (job, started_at, finished_at, status, message) VALUES (?, ?, ?, ?, ?)",
                     (name, started, config.now_ist().isoformat(timespec="seconds"), status, message))
    return {"job": name, "status": status, "message": message}


def run_all(days: int = DEFAULT_DAYS, log: Callable[[str], None] = lambda _: None) -> List[Dict]:
    with _lock():
        steps = [("fund_nav_latest", sync_nav_latest), ("fund_nav_history", sync_nav_history),
                 ("explorer_returns", explore.update_all), ("index_closes", lambda: sync_indices(days)), ("stock_prices", lambda: sync_prices(days)),
                 ("market_breadth", compute_breadth)]
        results = []
        try:
            for name, step in steps:
                current["step"] = name
                log("running %s ..." % name)
                result = _run_step(name, step)
                log("  %s: %s" % (result["status"], result["message"]))
                results.append(result)
        finally:
            current["step"] = None
        return results


def is_due() -> bool:
    target = last_complete_day().isoformat()
    with db.session() as conn:
        row = conn.execute("""SELECT MAX(finished_at) AS at FROM job_run
                              WHERE job = 'stock_prices' AND status = 'ok'""").fetchone()
    return not row["at"] or row["at"] < target + "T17:00:00"
