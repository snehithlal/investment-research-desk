# Handover

Version 0.1.0, built 4 Dec 2026.

## Goal

A personal, zero-hosting research companion for 3 to 10+ year ideas in Indian stocks and mutual funds, executed manually on Groww. Not in scope: live ticks, F&O, order execution.

## State

Working and covered by automated tests (35, on Python 3.9 and 3.13): calculations, source parsers against fixtures, sync logic with a fake network, import, backup and restore, encryption, API and request guard. Screens were checked in a headless browser with made-up data, at desktop and phone widths.

## Not verified yet — check these first

| Item | How to check |
|---|---|
| Live sync from AMFI, mfapi and NSE | `./run.sh sync` and read each line |
| NSE index file columns | Index cards appear on the dashboard |
| Fund ISINs resolve to Direct Growth | No `not found` or `maps to` message |
| Groww export columns | Preview a real holdings file and order history; add aliases in `services/importer.py` |
| Gemini and Claude calls | Summarise a short public document |
| Supabase backup | Back up, then restore, on a real project |
| macOS setup and launchd schedule | Run setup and the schedule script; read `~/.research-desk/sync.log` the next weekday |

## Known gaps against the requirements

| Requirement | Status |
|---|---|
| Groww Tax P&L import | Not built. Needs a sample file |
| Market-cap allocation | Not built. Needs a market-cap classification source |
| Automatic fundamentals | Manual CSV only |
| BSE-only stocks | Not covered |
| Fund overlap, benchmark comparison | Not built |

## Known limits

- Splits and bonuses are entered by hand; breadth uses unadjusted prices.
- No way to delete a tracked instrument from the UI (set a thesis to Archived).
- Imported stocks without a symbol need one added on the stock page.
- Weekend or special-session trading days are skipped.
- Noted starting totals stay until holdings are imported or entered for every one.

## Personal data

Not in the repo. `local/my_portfolio.json` and `local/fund_facts.json` are git-ignored; the database is in `~/.research-desk/`. Keep it that way, and never commit Groww exports.

## Continuing the work

1. Read `AGENTS.md`, then `ARCHITECTURE.md`.
2. `.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest`
3. Pick the next item in `ROADMAP.md`. One task per change, with tests.
4. Use a throwaway database while developing: `RESEARCH_DESK_HOME=/tmp/rd ./run.sh`
