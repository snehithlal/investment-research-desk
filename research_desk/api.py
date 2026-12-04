"""HTTP API and static files. Local only: see the guard middleware."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import calc, categories, config, db
from .sources import http
from .services import autopilot, backup, explore, guide, importer, portfolio, screener, summarizer, sync
from .services.seed import upsert_instrument

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 10 * 1024 * 1024
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}

app = FastAPI(title="Investment Research Desk", docs_url=None, redoc_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Block other websites from reaching the local app (DNS rebinding and cross-site posts)."""
    if request.url.hostname not in ALLOWED_HOSTS:
        return JSONResponse({"detail": "Unknown host"}, status_code=403)
    if request.method not in ("GET", "HEAD") and request.headers.get("x-research-desk") != "1":
        return JSONResponse({"detail": "Missing app header"}, status_code=403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
    response.headers["Cache-Control"] = "no-store"
    return response


for error_type in (ValueError, backup.BackupError, summarizer.SummaryError, sync.AlreadyRunning):
    @app.exception_handler(error_type)
    async def readable(request: Request, error: Exception):
        return JSONResponse({"detail": str(error)}, status_code=400)


def instrument_or_404(conn, ident: int) -> dict:
    found = db.rows(conn, "SELECT * FROM instrument WHERE id = ?", (ident,))
    if not found:
        raise HTTPException(404, "Not found")
    return found[0]


@app.get("/api/overview")
def get_overview():
    with db.session() as conn:
        return portfolio.overview(conn)


def fund_summary(conn, fund: dict) -> dict:
    series = [(r["date"], r["nav"]) for r in db.rows(conn, "SELECT date, nav FROM mf_nav WHERE instrument_id = ? ORDER BY date", (fund["id"],))]
    reference = conn.execute("SELECT data FROM fund_reference WHERE instrument_id = ?", (fund["id"],)).fetchone()
    sip = conn.execute("SELECT monthly_amount, planned_amount FROM sip WHERE instrument_id = ?", (fund["id"],)).fetchone()
    holding = conn.execute("SELECT units, invested, noted_value, as_of FROM holding WHERE instrument_id = ?", (fund["id"],)).fetchone()
    return {
        **fund,
        "holding": dict(holding) if holding else None,
        "reference": json.loads(reference["data"]) if reference else None,
        "sip": sip["monthly_amount"] if sip else 0,
        "planned": sip["planned_amount"] if sip else None,
        "nav": series[-1] if series else None,
        "returns": {str(y): calc.trailing_return(series, y) for y in (1, 3, 5)},
        "max_drawdown": calc.max_drawdown([v for _, v in series]) if len(series) > 200 else None,
        "rolling": {str(y): calc.rolling_returns(series, y) for y in (3, 5)} if len(series) > 200 else {},
        "series": series,
    }


@app.get("/api/funds")
def get_funds():
    with db.session() as conn:
        out = []
        for fund in db.rows(conn, "SELECT * FROM instrument WHERE kind = 'mf' ORDER BY name"):
            summary = fund_summary(conn, fund)
            summary.pop("series")
            out.append(summary)
        return sorted(out, key=lambda f: -f["sip"])


@app.get("/api/funds/{ident}")
def get_fund(ident: int):
    with db.session() as conn:
        out = fund_summary(conn, instrument_or_404(conn, ident))
        if not out.get("scheme_code") and out.get("isin"):
            found = conn.execute("SELECT code FROM scheme WHERE isin = ?", (out["isin"],)).fetchone()
            out["scheme_code"] = found["code"] if found else None
        return out


class NewInstrument(BaseModel):
    kind: str = Field(pattern="^(stock|mf)$")
    name: str = Field(min_length=2, max_length=120)
    symbol: Optional[str] = Field(None, max_length=30, pattern=r"^[A-Za-z0-9&\-]+$")
    isin: Optional[str] = Field(None, pattern=r"^IN[A-Z0-9]{10}$")
    sector: Optional[str] = Field(None, max_length=60)
    asset_class: Optional[str] = Field(None, pattern="^(equity_fund|stock|debt_fund|metal_fund)$")
    is_financial: bool = False
    groww_url: Optional[str] = Field(None, pattern=r"^https://groww\.in/[A-Za-z0-9\-/+]+$")


@app.post("/api/instruments")
def add_instrument(item: NewInstrument):
    data = item.model_dump()
    data["is_financial"] = int(data["is_financial"])
    if item.kind == "stock":
        if not item.symbol:
            raise ValueError("A stock needs its NSE symbol")
        data["symbol"], data["asset_class"] = item.symbol.upper(), "stock"
    elif not item.isin:
        raise ValueError("A fund needs the ISIN of its Direct Growth plan")
    data["asset_class"] = data["asset_class"] or "equity_fund"
    with db.session() as conn:
        ident = upsert_instrument(conn, data)
    autopilot.poke()
    return {"id": ident}


class GrowwLink(BaseModel):
    url: str = Field(pattern=r"^https://groww\.in/[A-Za-z0-9\-/+]+$", max_length=300)


@app.put("/api/instruments/{ident}/groww")
def save_link(ident: int, link: GrowwLink):
    with db.session() as conn:
        instrument_or_404(conn, ident)
        conn.execute("UPDATE instrument SET groww_url = ? WHERE id = ?", (link.url, ident))
    return {"ok": True}


class Symbol(BaseModel):
    symbol: str = Field(max_length=30, pattern=r"^[A-Za-z0-9&\-]+$")


@app.put("/api/instruments/{ident}/symbol")
def save_symbol(ident: int, body: Symbol):
    with db.session() as conn:
        if instrument_or_404(conn, ident)["kind"] != "stock":
            raise ValueError("Only stocks have an NSE symbol")
        if conn.execute("SELECT 1 FROM instrument WHERE symbol = ? AND id != ?", (body.symbol.upper(), ident)).fetchone():
            raise ValueError("Another stock already uses that symbol")
        conn.execute("UPDATE instrument SET symbol = ? WHERE id = ?", (body.symbol.upper(), ident))
    autopilot.poke()
    return {"ok": True}


@app.delete("/api/holdings/{ident}")
def delete_holding(ident: int):
    with db.session() as conn:
        conn.execute("DELETE FROM holding WHERE instrument_id = ?", (ident,))
    return {"ok": True}


class Holding(BaseModel):
    units: Optional[float] = Field(None, gt=0, le=1e10)
    value: Optional[float] = Field(None, gt=0, le=1e12)
    invested: Optional[float] = Field(None, ge=0, le=1e12)


@app.put("/api/holdings/{ident}")
def save_holding(ident: int, holding: Holding):
    if holding.units is None and holding.value is None:
        raise ValueError("Enter units, or the current value shown in Groww")
    with db.session() as conn:
        instrument_or_404(conn, ident)
        conn.execute("""INSERT INTO holding (instrument_id, units, invested, noted_value, as_of, source)
            VALUES (?, ?, ?, ?, ?, 'manual') ON CONFLICT(instrument_id) DO UPDATE SET units = excluded.units,
            invested = excluded.invested, noted_value = excluded.noted_value, as_of = excluded.as_of, source = 'manual'""",
                     (ident, holding.units, holding.invested, holding.value, config.now_ist().date().isoformat()))
    return {"ok": True}


@app.get("/api/stocks")
def get_stocks():
    with db.session() as conn:
        return screener.screen(conn)


@app.get("/api/stocks/{ident}")
def get_stock(ident: int):
    with db.session() as conn:
        stock = instrument_or_404(conn, ident)
        series = screener.price_series(conn, stock)
        closes = [v for _, v in series]
        weekly: Dict[str, float] = {}
        rsi_points = []
        for index, (day, value) in enumerate(series):
            if index % 5 == 4 or index == len(series) - 1:
                reading = calc.rsi(calc.weekly_closes(series[: index + 1]))
                if reading is not None:
                    rsi_points.append((day, reading))
        years = screener.annual(conn, ident)
        values = screener.metrics(conn, stock)
        thesis = db.rows(conn, "SELECT * FROM thesis WHERE instrument_id = ?", (ident,))
        return {
            **stock, "metrics": values,
            "result": screener.evaluate(values, db.get_setting(conn, "screen_rules"), bool(stock["is_financial"])),
            "prices": series[-500:],
            "dma": [(series[i][0], sum(closes[i - 199:i + 1]) / 200) for i in range(max(199, len(series) - 500), len(series))],
            "rsi": rsi_points[-104:],
            "delivery": db.rows(conn, "SELECT date, delivery_pct FROM price_eod WHERE symbol = ? ORDER BY date DESC LIMIT 20", (stock["symbol"],))[::-1],
            "annual": [{**y, **{k: v for k, v in calc.fundamentals_metrics(years[: i + 1]).items() if k in ("roce", "roe")}} for i, y in enumerate(years)],
            "pe_points": calc.pe_history(series, years)["points"],
            "holding": next(iter(db.rows(conn, "SELECT * FROM holding WHERE instrument_id = ?", (ident,))), None),
            "thesis": thesis[0] if thesis else None,
            "revisions": db.rows(conn, "SELECT saved_at, snapshot FROM thesis_revision WHERE instrument_id = ? ORDER BY id DESC LIMIT 10", (ident,)),
            "triggers": db.rows(conn, "SELECT * FROM trigger_rule WHERE instrument_id = ?", (ident,)),
            "actions": db.rows(conn, "SELECT * FROM corporate_action WHERE instrument_id = ? ORDER BY ex_date", (ident,)),
            "summaries": [{**s, "result": json.loads(s["result"])} for s in db.rows(conn, "SELECT * FROM ai_summary WHERE instrument_id = ? ORDER BY id DESC LIMIT 5", (ident,))],
        }


class Thesis(BaseModel):
    status: str = Field(pattern="^(Watchlist|Core Holding|Exit Watch|Archived)$")
    conviction: Optional[int] = Field(None, ge=1, le=5)
    horizon_years: Optional[int] = Field(None, ge=1, le=40)
    bull_case: str = Field("", max_length=5000)
    bear_case: str = Field("", max_length=5000)
    buy_up_to: Optional[float] = Field(None, gt=0)


@app.put("/api/thesis/{ident}")
def save_thesis(ident: int, thesis: Thesis):
    data = thesis.model_dump()
    now = config.now_ist().isoformat(timespec="seconds")
    with db.session() as conn:
        instrument_or_404(conn, ident)
        conn.execute("""INSERT OR REPLACE INTO thesis (instrument_id, status, conviction, horizon_years, bull_case, bear_case, buy_up_to, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (ident, data["status"], data["conviction"], data["horizon_years"], data["bull_case"], data["bear_case"], data["buy_up_to"], now))
        conn.execute("INSERT INTO thesis_revision (instrument_id, saved_at, snapshot) VALUES (?, ?, ?)", (ident, now, json.dumps(data)))
    return {"saved_at": now}


class Trigger(BaseModel):
    metric: str = Field(pattern="^(roce|roe|debt_equity|profit_cagr_3y|sales_cagr_3y|pledge_pct|promoter_pct|close|rsi_weekly|vs_dma_pct)$")
    op: str = Field(pattern="^[<>]$")
    threshold: float
    note: str = Field("", max_length=300)


@app.post("/api/triggers/{ident}")
def add_trigger(ident: int, rule: Trigger):
    with db.session() as conn:
        instrument_or_404(conn, ident)
        conn.execute("INSERT INTO trigger_rule (instrument_id, metric, op, threshold, note) VALUES (?, ?, ?, ?, ?)",
                     (ident, rule.metric, rule.op, rule.threshold, rule.note))
    return {"ok": True}


@app.delete("/api/triggers/{rule_id}")
def delete_trigger(rule_id: int):
    with db.session() as conn:
        conn.execute("DELETE FROM trigger_rule WHERE id = ?", (rule_id,))
    return {"ok": True}


class Action(BaseModel):
    ex_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    factor: float = Field(gt=0, le=100)
    note: str = Field("", max_length=200)


@app.post("/api/actions/{ident}")
def add_action(ident: int, action: Action):
    with db.session() as conn:
        instrument_or_404(conn, ident)
        conn.execute("INSERT OR REPLACE INTO corporate_action (instrument_id, ex_date, factor, note) VALUES (?, ?, ?, ?)",
                     (ident, action.ex_date, action.factor, action.note))
    return {"ok": True}


class SipPlan(BaseModel):
    planned: Dict[int, float]


@app.put("/api/sips")
def save_sips(plan: SipPlan):
    with db.session() as conn:
        for ident, amount in plan.planned.items():
            if amount < 0:
                raise ValueError("Amounts cannot be negative")
            instrument_or_404(conn, ident)
            conn.execute("""INSERT INTO sip (instrument_id, monthly_amount, planned_amount) VALUES (?, 0, ?)
                ON CONFLICT(instrument_id) DO UPDATE SET planned_amount = excluded.planned_amount""", (ident, amount))
    return {"ok": True}


@app.get("/api/planner")
def planner(start: float = 0, monthly: float = 0, years: int = 10, low: float = 7, mid: float = 10, high: float = 13):
    if not (0 <= start <= 1e11 and 0 <= monthly <= 1e9 and 1 <= years <= 40 and all(-50 <= r <= 40 for r in (low, mid, high))):
        raise ValueError("Values are out of range")
    with db.session() as conn:
        return calc.projection(start, monthly, years, rates=(low, mid, high), inflation=db.get_setting(conn, "inflation_pct"))


@app.get("/api/allocate")
def get_allocation(amount: float = 50000):
    if not 0 <= amount <= 1e10:
        raise ValueError("Amount is out of range")
    with db.session() as conn:
        return portfolio.allocate(conn, amount)


@app.get("/api/settings")
def get_settings():
    with db.session() as conn:
        return {key: db.get_setting(conn, key) for key in db.DEFAULT_SETTINGS}


class Settings(BaseModel):
    target_mix: Dict[str, float]
    limits: Dict[str, float]
    screen_rules: Dict[str, float]
    near_dma_pct: float = Field(ge=0, le=50)
    inflation_pct: float = Field(ge=0, le=30)


@app.put("/api/settings")
def save_settings(settings: Settings):
    data = settings.model_dump()
    for key in ("target_mix", "limits", "screen_rules"):
        if set(data[key]) != set(db.DEFAULT_SETTINGS[key]):
            raise ValueError("Unexpected fields in %s" % key)
    if abs(sum(data["target_mix"].values()) - 100) > 0.01 or min(data["target_mix"].values()) < 0:
        raise ValueError("Target mix must add up to 100")
    with db.session() as conn:
        for key, value in data.items():
            db.set_setting(conn, key, value)
    return {"ok": True}


async def read_upload(file: UploadFile) -> bytes:
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise ValueError("File is larger than 10 MB")
    return content


@app.post("/api/import")
async def import_report(file: UploadFile = File(...), kind: str = Form(...), instrument_kind: str = Form(...), commit: bool = Form(False)):
    if instrument_kind not in ("stock", "mf"):
        raise ValueError("instrument_kind must be stock or mf")
    try:
        parsed = importer.parse(file.filename or "report.csv", await read_upload(file), kind)
    except ValueError:
        raise
    except Exception:
        raise ValueError("Could not read this file. Export it again as CSV or XLSX")
    if not commit:
        return {"preview": True, "columns": parsed["columns"], "rows": parsed["rows"][:50], "total": len(parsed["rows"]), "skipped": parsed["skipped"]}
    backup.local_copy("before-import")
    with db.session() as conn:
        return {"preview": False, **importer.commit(conn, parsed, kind, instrument_kind)}


@app.post("/api/fundamentals")
async def import_fundamentals(file: UploadFile = File(...)):
    content = await read_upload(file)
    with db.session() as conn:
        return importer.import_fundamentals(conn, content)


@app.get("/api/health")
def health():
    with db.session() as conn:
        counts = {t: conn.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in ("price_eod", "mf_nav", "index_eod")}
        return {
            "runs": db.rows(conn, "SELECT * FROM job_run ORDER BY id DESC LIMIT 25"),
            "counts": counts,
            "latest_price": conn.execute("SELECT MAX(date) FROM price_eod").fetchone()[0],
            "latest_nav": conn.execute("SELECT MAX(date) FROM mf_nav").fetchone()[0],
            "missing": db.rows(conn, "SELECT * FROM missing_day ORDER BY date DESC LIMIT 15"),
            "last_cloud_backup": db.get_setting(conn, "last_cloud_backup"),
            "database": str(config.db_path()), "due": sync.is_due(),
        }


def sync_in_background() -> None:
    def work():
        try:
            sync.run_all()
        except sync.AlreadyRunning:
            pass

    threading.Thread(target=work, daemon=True).start()


@app.post("/api/sync")
def start_sync():
    sync_in_background()
    return {"started": True}


@app.get("/api/backup/export")
def export_backup():
    name = "research-desk-%s.json" % config.now_ist().strftime("%Y%m%d")
    return JSONResponse(backup.snapshot(), headers={"Content-Disposition": 'attachment; filename="%s"' % name})


@app.post("/api/backup/restore")
async def restore_backup(file: UploadFile = File(...)):
    try:
        data = json.loads(await read_upload(file))
    except ValueError:
        raise ValueError("Not a valid backup file")
    message = backup.restore(data)
    autopilot.poke()
    return {"message": message}


class Passphrase(BaseModel):
    passphrase: str = Field(min_length=8, max_length=200)


@app.post("/api/backup/cloud")
def push_backup(body: Passphrase):
    return {"message": backup.cloud_push(body.passphrase)}


@app.post("/api/backup/cloud/restore")
def pull_backup(body: Passphrase):
    return {"message": backup.cloud_restore(body.passphrase)}


class Document(BaseModel):
    text: str = Field(max_length=summarizer.MAX_CHARS)


@app.post("/api/summaries/{ident}")
def summarise(ident: int, document: Document):
    with db.session() as conn:
        instrument_or_404(conn, ident)
    done = summarizer.summarise(document.text)
    with db.session() as conn:
        conn.execute("INSERT INTO ai_summary (instrument_id, created_at, provider, model, result) VALUES (?, ?, ?, ?, ?)",
                     (ident, config.now_ist().isoformat(timespec="seconds"), done["provider"], done["model"], json.dumps(done["result"])))
    return done


class PlanItem(BaseModel):
    code: str = Field(pattern=r"^\d{1,10}$")
    monthly: float = Field(0, ge=0, le=1e9)


class Basket(BaseModel):
    items: List[PlanItem] = Field(max_length=explore.MAX_BASKET)


class Plan(Basket):
    horizon: int = Field(10, ge=1, le=40)
    start: float = Field(0, ge=0, le=1e11)
    low: float = Field(7, ge=-50, le=40)
    mid: float = Field(10, ge=-50, le=40)
    high: float = Field(13, ge=-50, le=40)


class Load(BaseModel):
    category: str = Field("", max_length=120)
    query: str = Field("", max_length=80)
    unstated: bool = False
    codes: List[str] = Field(default_factory=list, max_length=explore.MAX_BASKET)


@app.get("/api/explore/categories")
def explore_categories():
    with db.session() as conn:
        return explore.categories(conn)


@app.post("/api/explore/refresh")
def explore_refresh():
    try:
        return {"message": explore.refresh_catalogue()}
    except (http.FetchError, http.NotFound) as error:
        raise ValueError("Could not download the AMFI fund list: %s" % error)


@app.get("/api/explore/search")
def explore_search(q: str = "", category: str = "", types: str = ""):
    with db.session() as conn:
        return explore.search(conn, q[:80], category[:120], parts=types.split(","))


@app.post("/api/explore/load")
def explore_load(body: Load):
    codes = body.codes
    if not codes:
        if not body.category:
            raise ValueError("Choose a category")
        with db.session() as conn:
            codes = explore.category_codes(conn, body.category, body.query, body.unstated)
    return explore.start_download(codes)


@app.get("/api/explore/status")
def explore_status():
    return explore.status()


class Ranking(BaseModel):
    category: str = Field(min_length=1, max_length=120)
    window: int = 5
    query: str = Field("", max_length=80)
    unstated: bool = False
    weights: Dict[str, float]


@app.post("/api/explore/rank")
def explore_rank(body: Ranking):
    if set(body.weights) != set(explore.DEFAULT_WEIGHTS):
        raise ValueError("Unexpected weight names")
    if not all(0 <= w <= 100 for w in body.weights.values()) or not any(body.weights.values()):
        raise ValueError("Weights must be between 0 and 100, with at least one above zero")
    with db.session() as conn:
        result = explore.rank(conn, body.category, body.window, body.weights, body.query, body.unstated)
        db.set_setting(conn, "rank_weights", body.weights)
    return result


@app.get("/api/explore/fund/{code}")
def explore_fund(code: str):
    with db.session() as conn:
        return explore.detail(conn, code)


@app.get("/api/explore/basket")
def explore_basket():
    with db.session() as conn:
        return explore.basket(conn)


@app.put("/api/explore/basket")
def explore_save_basket(body: Basket):
    with db.session() as conn:
        explore.save_basket(conn, [i.model_dump() for i in body.items])
    return {"ok": True}


@app.post("/api/explore/plan")
def explore_plan(plan: Plan):
    with db.session() as conn:
        return explore.evaluate_plan(conn, [i.model_dump() for i in plan.items], plan.horizon, plan.start,
                                     (plan.low, plan.mid, plan.high))


@app.post("/api/explore/track")
def explore_track(body: Basket):
    backup.local_copy("before-plan")
    with db.session() as conn:
        return explore.track(conn, [i.model_dump() for i in body.items])


class View(BaseModel):
    monthly: Optional[float] = Field(None, ge=0, le=1e9)
    years: int = Field(10, ge=1, le=40)
    keep: bool = True
    types: List[str] = Field(default_factory=list, max_length=12)


class Choice(BaseModel):
    part: str = Field(max_length=20)
    code: Optional[str] = Field(None, max_length=20)


@app.get("/api/guide")
def get_guide(monthly: Optional[float] = None, years: Optional[int] = None, keep: Optional[bool] = None,
              types: Optional[str] = None):
    """The plan. Without parameters it uses what was last saved, so the page needs no input."""
    if not ((years is None or 1 <= years <= 40) and (monthly is None or 0 <= monthly <= 1e9)):
        raise ValueError("Values are out of range")
    with db.session() as conn:
        return guide.build(conn, monthly, years, keep, None if types is None else types.split(","))


@app.put("/api/guide/view")
def save_guide_view(body: View):
    with db.session() as conn:
        guide.save_view(conn, monthly=body.monthly, years=body.years, keep=body.keep,
                        parts=categories.known_parts(body.types))
    return {"ok": True}


@app.put("/api/guide/choice")
def save_choice(body: Choice):
    with db.session() as conn:
        return {"ok": True, "in_plan": guide.choose(conn, body.part, body.code)}


@app.get("/api/guide/leaders")
def get_leaders(types: str = ""):
    with db.session() as conn:
        return {"types": [{"key": s["key"], "label": s["label"], "about": s["about"]} for s in categories.SLOTS],
                "parts": guide.leaders(conn, types.split(","))}


@app.post("/api/guide/load")
def load_guide():
    """Fetch whatever the page is still waiting for."""
    with db.session() as conn:
        codes = guide.waiting_codes(conn)
    return explore.start_download(codes)


class Split(BaseModel):
    nifty: float = Field(ge=0, le=100)
    flexi: float = Field(ge=0, le=100)
    mid: float = Field(ge=0, le=100)
    small: float = Field(ge=0, le=100)


@app.put("/api/guide/split")
def save_split(split: Split):
    data = split.model_dump()
    if abs(sum(data.values()) - 100) > 0.01:
        raise ValueError("The equity split must add up to 100")
    with db.session() as conn:
        db.set_setting(conn, "guide_split", data)
    return {"ok": True}


@app.get("/api/explore/fund/{code}/outlook")
def get_outlook(code: str, lump: float = 0, monthly: float = 5000, years: int = 5):
    if not (0 <= lump <= 1e11 and 0 <= monthly <= 1e9 and 1 <= years <= 40):
        raise ValueError("Values are out of range")
    with db.session() as conn:
        return guide.fund_outlook(conn, code, lump, monthly, years)


@app.get("/api/auto/status")
def auto_status():
    with db.session() as conn:
        return autopilot.status(conn)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
