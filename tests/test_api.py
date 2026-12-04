import pytest
from fastapi.testclient import TestClient

from research_desk.api import app
from research_desk.services import seed

HEADERS = {"X-Research-Desk": "1"}


@pytest.fixture
def client():
    seed.load(seed.EXAMPLE)
    return TestClient(app, base_url="http://127.0.0.1")


def test_pages_and_reads(client):
    assert "Investment Research Desk" in client.get("/").text
    for path in ("/api/overview", "/api/funds", "/api/funds/1", "/api/stocks", "/api/stocks/2", "/api/health",
                 "/api/settings", "/api/allocate?amount=1000", "/api/planner?start=1000&monthly=100&years=5", "/api/backup/export"):
        assert client.get(path).status_code == 200, path
    assert client.get("/api/stocks/999").status_code == 404


def test_other_sites_are_blocked(client):
    assert client.post("/api/sync").status_code == 403
    assert client.get("/api/overview", headers={"host": "evil.example"}).status_code == 403


def test_thesis_trigger_holding_and_sips(client):
    body = {"status": "Watchlist", "conviction": 4, "horizon_years": 7, "bull_case": "a", "bear_case": "b", "buy_up_to": 800}
    assert client.put("/api/thesis/2", json=body, headers=HEADERS).status_code == 200
    assert client.put("/api/thesis/2", json={**body, "conviction": 9}, headers=HEADERS).status_code == 422
    assert client.post("/api/triggers/2", json={"metric": "close", "op": "<", "threshold": 1}, headers=HEADERS).status_code == 200
    assert client.put("/api/holdings/1", json={"value": 1000}, headers=HEADERS).status_code == 200
    assert client.put("/api/holdings/1", json={}, headers=HEADERS).status_code == 400
    assert client.put("/api/sips", json={"planned": {"1": 7000}}, headers=HEADERS).status_code == 200
    assert client.get("/api/funds").json()[0]["planned"] == 7000
    detail = client.get("/api/stocks/2").json()
    assert detail["thesis"]["conviction"] == 4 and len(detail["revisions"]) == 1


def test_bad_input_is_readable(client):
    settings = client.get("/api/settings").json()
    settings.pop("noted_totals")
    settings["target_mix"]["stock"] = 90
    reply = client.put("/api/settings", json=settings, headers=HEADERS)
    assert reply.status_code == 400 and "100" in reply.json()["detail"]
    reply = client.post("/api/backup/cloud", json={"passphrase": "longenough"}, headers=HEADERS)
    assert reply.status_code == 400 and "SUPABASE" in reply.json()["detail"]
    reply = client.post("/api/import", data={"kind": "holdings", "instrument_kind": "stock"}, files={"file": ("x.xlsx", b"not a workbook")}, headers=HEADERS)
    assert reply.status_code == 400


def test_import_preview_writes_nothing(client):
    files = {"file": ("h.csv", b"Symbol,Quantity\nHDFCBANK,3\n")}
    data = {"kind": "holdings", "instrument_kind": "stock"}
    assert client.post("/api/import", data=data, files=files, headers=HEADERS).json()["preview"]
    assert client.get("/api/stocks/2").json()["holding"] is None
    done = client.post("/api/import", data={**data, "commit": "true"}, files=files, headers=HEADERS).json()
    assert done["added"] == 1
