# Architecture

```
NSE daily files ─┐
AMFI NAV file ───┼─> sources/ (fetch + parse) ─> services/sync ─> SQLite (~/.research-desk)
mfapi history ───┘                                                      │
Groww CSV/XLSX, fundamentals CSV ─> services/importer ──────────────────┤
                                                                        │
browser (static/, ECharts) <── JSON ── api.py (FastAPI, 127.0.0.1) <── services + calc.py
                                              │
                                              ├─ services/summarizer ─> Gemini or Claude (pasted text only)
                                              └─ services/backup ─────> Supabase (encrypted records only)
```

## Layout

| Path | Role |
|---|---|
| `research_desk/calc.py` | Pure calculations, no I/O |
| `research_desk/categories.py` | One name per AMFI category; the six types My plan uses |
| `research_desk/sources/` | One file per external source; parsers are pure |
| `research_desk/services/` | sync, explore, guide, autopilot, portfolio, screener, importer, backup, summarizer, seed |
| `research_desk/api.py` | HTTP API and request guard |
| `research_desk/static/` | Plain HTML, CSS and JavaScript; no build step |
| `research_desk/migrations/` | Numbered SQL files, applied in order |

## Decisions

| Decision | Why |
|---|---|
| Python + FastAPI | Straightforward data parsing; small footprint |
| SQLite | One local file, no server |
| Histories and per-fund figures kept in memory | The plan took most of a second to work out; kept figures are dropped when a fund's history changes, and worked out once in the background at start |
| No frontend build | Nothing to install or break; ECharts is vendored |
| Local only | Portfolio data stays on the laptop |
| Screens keep their last answer | Returning to My plan or Find funds shows at once, then refreshes quietly; motion is off for people who ask for reduced motion |
| Snapshot backup, not two-way sync | No merge conflicts; one user, one machine |
| Fundamentals by CSV | Automatic extraction from filings is not yet proven |

## Automatic updates

While the server runs, `services/autopilot.py` checks every 5 minutes and runs `sync.run_all` when no update has finished, 6 hours have passed (1 hour after a fund download failure), or a fund was just added. Completed runs are recorded as `auto_update` in `job_run`, so an interrupted one is redone. `auto.sh` keeps the server running through launchd. `start.sh` instead runs `serve --no-sync` and `worker` in two tmux windows: the worker writes `updater.json` every 2 seconds so the dashboard can show progress, and the dashboard asks for an update by creating `update.request`. Both files live in the data folder.

Local `.db` copies drop `price_eod`, `scheme_nav` and job history to stay small.

## Database

User records (backed up): `instrument, holding, sip, txn, corporate_action, fundamental, thesis, thesis_revision, trigger_rule, fund_reference, ai_summary, setting`.

Market data (re-downloadable): `price_eod, mf_nav, index_eod, market_breadth, missing_day, job_run, scheme, scheme_nav`.

To change the schema, add the next numbered file (`003_name.sql`). Never edit an applied migration. If you add a user table, add it to `USER_TABLES` in `services/backup.py` after its parents.

## Security

- The server binds `127.0.0.1` only. There is no login, so never expose it to a network or tunnel.
- Requests with any other Host header are refused (DNS rebinding).
- Every write needs the `X-Research-Desk` header, which other websites cannot send without being allowed.
- A content security policy limits the page to local files. The UI inserts all text as text, never as HTML.
- The database is not encrypted at rest; rely on FileVault.
- `.env` holds keys. The Supabase secret key grants full access to that project: use a project dedicated to this app.
- Cloud snapshots use PBKDF2-SHA256 (600,000 rounds) and Fernet.
