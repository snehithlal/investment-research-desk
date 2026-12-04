from datetime import timedelta

from research_desk import config, db
from research_desk.services import autopilot, backup, explore, sync
from research_desk.sources import http

from .test_explore import amfi_file, fake  # shared made-up funds


def listed():
    explore.refresh_catalogue(fetch=lambda url: amfi_file())


def test_update_all_fetches_every_direct_growth_fund_once():
    listed()
    seen = []

    def fetch(url):
        seen.append(url.rsplit("/", 1)[1])
        return fake(url)

    assert explore.update_all(fetch, pause=0).startswith("updated returns for 3 funds")
    assert seen == ["101", "102", "201"]  # equity before debt; the unstated plan 106 only on demand
    explore.update_all(fetch, pause=0)
    assert len(seen) == 3


def test_old_history_is_renewed():
    listed()
    explore.update_all(fake, pause=0)
    with db.session() as conn:
        conn.execute("UPDATE scheme SET history_fetched = '2026-01-01' WHERE code = '102'")
        assert explore.stale_codes(conn) == ["102"]


def test_missing_history_does_not_stop_the_rest_but_no_network_does():
    listed()

    def gap(url):
        if url.endswith("101"):
            raise http.NotFound(url)
        return fake(url)

    assert explore.update_all(gap, pause=0) == "updated returns for 2 funds, 1 had none to download"
    with db.session() as conn:
        conn.executemany("INSERT INTO scheme (code, name, category, plan_status, nav, nav_date) VALUES (?, ?, 'Equity Scheme - X', 'direct_growth', 1, '2026-12-03')",
                         [(str(900 + i), "Extra %d" % i) for i in range(8)])
    calls = []

    def offline(url):
        calls.append(url)
        raise http.FetchError("offline")

    try:
        explore.update_all(offline, pause=0)
        raise AssertionError("expected a failure")
    except ValueError as error:
        assert "5 failures in a row" in str(error)
    assert len(calls) == 5


def results(*failed):
    names = ("fund_nav_latest", "explorer_returns", "stock_prices")
    return lambda **_: [{"job": n, "status": "failed" if n in failed else "ok", "message": ""} for n in names]


def test_update_is_due_at_first_then_after_a_gap(monkeypatch):
    monkeypatch.setattr(sync, "run_all", results())
    assert autopilot.is_due()
    assert autopilot.tick()
    assert not autopilot.tick()
    assert autopilot.is_due(config.now_ist() + timedelta(hours=7))
    autopilot.poke()
    assert autopilot.tick()


def test_failed_fund_download_is_retried_sooner_but_a_price_problem_is_not(monkeypatch):
    soon = config.now_ist() + timedelta(hours=2)
    monkeypatch.setattr(sync, "run_all", results("stock_prices"))
    autopilot.run_once()
    assert not autopilot.is_due(soon)
    monkeypatch.setattr(sync, "run_all", results("explorer_returns"))
    autopilot.run_once()
    assert autopilot.is_due(soon)


def test_sync_already_running_is_left_for_later(monkeypatch):
    def busy(**_):
        raise sync.AlreadyRunning("busy")

    monkeypatch.setattr(sync, "run_all", busy)
    assert not autopilot.tick()
    assert autopilot.is_due()


def test_local_copy_leaves_out_downloads_and_keeps_records():
    listed()
    explore.update_all(fake, pause=0)
    with db.session() as conn:
        conn.execute("INSERT INTO instrument (kind, name, isin, asset_class) VALUES ('mf', 'Mine', 'INF000000999', 'equity_fund')")
    copy = db.connect(backup.local_copy("test"))
    assert copy.execute("SELECT COUNT(*) FROM instrument").fetchone()[0] == 1
    assert copy.execute("SELECT COUNT(*) FROM scheme_nav").fetchone()[0] == 0
    assert copy.execute("SELECT COUNT(history_fetched) FROM scheme").fetchone()[0] == 0
    copy.close()
    with db.session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM scheme_nav").fetchone()[0] > 1000


def test_dashboard_sees_a_separate_update_job_only_while_it_reports(monkeypatch):
    with db.session() as conn:
        assert autopilot.status(conn)["enabled"] is False
    monkeypatch.setitem(sync.current, "step", "stock_prices")
    autopilot.publish()
    monkeypatch.setitem(sync.current, "step", None)  # the dashboard process is not syncing itself
    with db.session() as conn:
        seen = autopilot.status(conn)
    assert seen["enabled"] and seen["running"] and seen["step"] == "stock_prices"
    assert autopilot.published(config.now_ist() + timedelta(seconds=60)) is None


def test_request_from_the_dashboard_reaches_the_update_job(monkeypatch):
    monkeypatch.setattr(sync, "run_all", results())
    autopilot.run_once()
    assert not autopilot.tick()
    (config.home() / "update.request").touch()  # as written by another process
    assert autopilot.tick()
    assert not (config.home() / "update.request").exists()
