"""Keeps data up to date by itself.

The updater runs either as a thread inside the dashboard (./auto.sh, ./run.sh) or as its own
process (`worker`, used by start.sh). Each sync step only downloads what is missing or old.
"""

from __future__ import annotations

import json
import os
import threading
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional

from .. import config, db
from . import backup, explore, sync

CHECK_EVERY = 300                # seconds between checks; also catches up soon after the Mac wakes
GAP = timedelta(hours=6)         # between successful updates
RETRY = timedelta(hours=1)       # after fund downloads fail, for example with no network
JOB = "auto_update"
_RETRY_ON = ("fund_nav_latest", "explorer_returns")
HEARTBEAT = 2                    # seconds; how often a separate update job reports what it is doing
STALE_AFTER = 20                 # seconds without a report means the update job is gone

Log = Callable[[str], None]
_state = {"enabled": False}
_wake = threading.Event()


def _quiet(_: str) -> None:
    pass


def _say(message: str) -> None:
    print("%s  %s" % (config.now_ist().strftime("%d %b %H:%M"), message), flush=True)


def _request_file() -> Path:
    return config.home() / "update.request"


def _report_file() -> Path:
    return config.home() / "updater.json"


def _last(conn) -> Optional[dict]:
    row = conn.execute("SELECT * FROM job_run WHERE job = ? ORDER BY id DESC LIMIT 1", (JOB,)).fetchone()
    return dict(row) if row else None


def is_due(now: Optional[datetime] = None) -> bool:
    """True if no update ever finished, or the last one is old enough."""
    with db.session() as conn:
        last = _last(conn)
    if not last:
        return True
    wait = GAP if last["status"] == "ok" else RETRY
    return (now or config.now_ist()) - datetime.fromisoformat(last["started_at"]) >= wait


def run_once(log: Log = _quiet) -> str:
    """One full update. Recorded only when it reaches the end, so an interrupted one is redone."""
    started = config.now_ist().isoformat(timespec="seconds")
    backup.daily_copy()
    results = sync.run_all(log=log)
    failed = [r["job"] for r in results if r["status"] != "ok"]
    status = "failed" if any(job in _RETRY_ON for job in failed) else "ok"
    message = "problems in: %s" % ", ".join(failed) if failed else "everything updated"
    with db.session() as conn:
        conn.execute("INSERT INTO job_run (job, started_at, finished_at, status, message) VALUES (?, ?, ?, ?, ?)",
                     (JOB, started, config.now_ist().isoformat(timespec="seconds"), status, message))
    log("Update finished: %s. Next one %s." % (message, "in about 6 hours" if status == "ok" else "within an hour"))
    return status


def tick(log: Log = _quiet) -> bool:
    """Run an update if one was asked for or is due. True if it ran."""
    request = _request_file()
    forced = request.exists()
    if forced:
        request.unlink()
    if not (forced or is_due()):
        return False
    try:
        run_once(log)
    except sync.AlreadyRunning:
        if forced:
            request.touch()  # try again at the next check
        return False
    return True


def poke() -> None:
    """Ask for an update soon, for example after a new fund is added. Works across processes."""
    _request_file().touch()
    _wake.set()


def _loop(log: Log, first_delay: float) -> None:
    _wake.wait(first_delay)
    while True:
        _wake.clear()
        try:
            tick(log)
        except Exception:  # keep updating tomorrow even if today broke
            traceback.print_exc()
        for _ in range(CHECK_EVERY // 5):
            if _wake.wait(5) or _request_file().exists():
                break


def start(first_delay: float = 3) -> None:
    """Run the updater as a thread of this process."""
    if _state["enabled"]:
        return
    _state["enabled"] = True
    threading.Thread(target=_loop, args=(_say, first_delay), daemon=True).start()


# ---- Separate update job -------------------------------------------------

def publish() -> None:
    """Tell the dashboard, which is another process, what this update job is doing."""
    report = {"at": config.now_ist().isoformat(), "step": sync.current["step"], "progress": explore.auto_progress()}
    temporary = _report_file().with_suffix(".tmp")
    temporary.write_text(json.dumps(report))
    os.replace(temporary, _report_file())


def published(now: Optional[datetime] = None) -> Optional[dict]:
    """The update job's latest report, or None if no job is alive."""
    try:
        report = json.loads(_report_file().read_text())
        age = (now or config.now_ist()) - datetime.fromisoformat(report["at"])
    except (OSError, ValueError, KeyError):
        return None
    return report if age <= timedelta(seconds=STALE_AFTER) else None


def work() -> None:
    """Run the updater in the foreground until stopped."""
    stop = threading.Event()

    def heartbeat():
        beats = 0
        while not stop.is_set():
            try:
                publish()
                beats += 1
                progress = explore.auto_progress()
                if beats % 15 == 0 and sync.current["step"] == "explorer_returns" and progress["total"]:
                    _say("  fund returns: %d of %d" % (progress["done"], progress["total"]))
            except OSError:
                traceback.print_exc()
            stop.wait(HEARTBEAT)

    reporter = threading.Thread(target=heartbeat, daemon=True)
    reporter.start()
    _say("Update job started. It checks for new data by itself. Ctrl+C stops it.")
    try:
        _loop(_say, 0)
    except KeyboardInterrupt:
        _say("Update job stopped.")
    finally:
        stop.set()
        reporter.join(timeout=5)
        if _report_file().exists():
            _report_file().unlink()


def status(conn) -> dict:
    last = _last(conn)
    funds, ready = conn.execute("""SELECT COUNT(*), COUNT(history_fetched) FROM scheme
                                   WHERE plan_status = 'direct_growth'""").fetchone()
    enabled, step, progress = _state["enabled"], sync.current["step"], explore.auto_progress()
    other = None if enabled else published()
    if other:
        enabled = True
        if not step:
            step, progress = other["step"], other["progress"]
    return {"enabled": enabled, "running": step is not None, "step": step, "progress": progress,
            "funds": funds, "ready": ready,
            "last_finished": last["finished_at"] if last else None,
            "last_status": last["status"] if last else None}
