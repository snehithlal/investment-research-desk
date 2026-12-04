"""Command line: python -m research_desk <command>"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import urllib.request
import webbrowser
from pathlib import Path
from threading import Thread, Timer

from . import config, db
from .services import autopilot, backup, explore, guide, seed, sync


def _already_running(url: str) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=3) as response:
            return b"Investment Research Desk" in response.read()
    except OSError:
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="research_desk", description="Local investment research companion")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="start the dashboard")
    serve.add_argument("--no-browser", action="store_true")
    serve.add_argument("--no-sync", action="store_true", help="no automatic updates")
    commands.add_parser("worker", help="update data by itself in this window until stopped")
    run = commands.add_parser("sync", help="download end-of-day data")
    run.add_argument("--days", type=int, default=sync.DEFAULT_DAYS, help="weekdays of price history to ensure")
    load = commands.add_parser("seed", help="load your portfolio file")
    load.add_argument("--file", type=Path)
    commands.add_parser("backup", help="write a local database copy")
    export = commands.add_parser("export", help="export your records to JSON")
    export.add_argument("file", type=Path)
    restore = commands.add_parser("restore", help="restore records from a JSON export")
    restore.add_argument("file", type=Path)
    commands.add_parser("cloud-backup", help="encrypted snapshot to Supabase")
    commands.add_parser("cloud-restore", help="restore the latest Supabase snapshot")
    args = parser.parse_args(argv)

    config.load_env()
    url = "http://%s:%d" % (config.HOST, config.port())
    if args.command == "serve" and _already_running(url):
        print("Investment Research Desk is already running at %s" % url)
        if not args.no_browser:
            webbrowser.open(url)
        return 0
    db.migrate()
    with db.session() as conn:
        explore.normalize_stored(conn)
        outdated = explore.needs_new_list(conn)
    if outdated:
        autopilot.poke()  # read the AMFI list again now, not at the next scheduled update

    if args.command == "serve":
        import uvicorn

        from .api import app

        backup.daily_copy()
        if not args.no_sync:
            autopilot.start()
        Thread(target=guide.warm_up, daemon=True).start()
        print("Investment Research Desk at %s  (data: %s)" % (url, config.home()))
        if not args.no_browser:
            Timer(1.0, webbrowser.open, [url]).start()
        uvicorn.run(app, host=config.HOST, port=config.port(), log_level="warning")
    elif args.command == "worker":
        autopilot.work()
    elif args.command == "sync":
        backup.daily_copy()
        try:
            results = sync.run_all(args.days, log=lambda m: print(m, flush=True))
        except sync.AlreadyRunning as error:
            print(error)
            return 1
        return 0 if all(r["status"] == "ok" for r in results) else 1
    elif args.command == "seed":
        print(seed.load(args.file))
    elif args.command == "backup":
        print(backup.local_copy("manual"))
    elif args.command == "export":
        args.file.write_text(json.dumps(backup.snapshot(), indent=1))
        print("exported to %s" % args.file)
    elif args.command == "restore":
        print(backup.restore(json.loads(args.file.read_text())))
    elif args.command in ("cloud-backup", "cloud-restore"):
        phrase = getpass.getpass("Backup passphrase: ")
        action = backup.cloud_push if args.command == "cloud-backup" else backup.cloud_restore
        try:
            print(action(phrase))
        except backup.BackupError as error:
            print(error)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
