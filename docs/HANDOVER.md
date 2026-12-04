# Handover

4 Dec 2026: added automatic updates (`start.sh` / `stop.sh` with tmux, or `./auto.sh`), All funds, My plan, then the automatic Where to invest screen, a detailed page per fund, and merging of AMFI's duplicate category headings. Later the same day the app was simplified: three menu screens (My plan, My funds, Find funds) with the rest under More; My plan fills itself in; the six types are optional and multi-select. Then made smooth: fund histories and figures are kept in memory, ticks respond at once, screens keep their last answer and fade in.

## Goal

A personal, zero-hosting research companion for 3 to 10+ year ideas in Indian stocks and mutual funds, executed manually on Groww. Not in scope: live ticks, F&O, order execution.

## State

Working and covered by automated tests (105): calculations, source parsers against fixtures, sync logic with a fake network, import, backup and restore, encryption, API and request guard. Screens were checked in a headless browser with made-up data, at desktop and phone widths. Expected-range figures were recomputed separately with pandas on made-up data.

Seen working on the owner's Mac on 4 Dec 2026 (version before the automatic plan): AMFI, mfapi and NSE sync, prices and breadth, and the fund history download.

## Not verified yet — check these first

| Item | How to check |
|---|---|
| NSE index file columns | Index cards appear on the dashboard |
| Simplified My plan and Find funds on real data | Restart, then check the funds listed for each type and the range card |
| Fund ISINs resolve to Direct Growth | No `not found` or `maps to` message |
| Groww export columns | Preview a real holdings file and order history; add aliases in `services/importer.py` |
| Gemini and Claude calls | Summarise a short public document |
| Supabase backup | Back up, then restore, on a real project |
| `./auto.sh` on macOS (launchd) | Run it, log out and in, open the bookmark; read `~/.research-desk/app.log` |
| First full download of all fund histories | Status line reaches all funds; note the time taken and database size |

## Known gaps against the requirements

| Requirement | Status |
|---|---|
| Groww Tax P&L import | Not built. Needs a sample file |
| Market-cap allocation | Not built. Needs a market-cap classification source |
| Automatic fundamentals | Manual CSV only |
| BSE-only stocks | Not covered |
| Fund overlap, benchmark comparison | Not built |
| Expense ratio and size for explorer funds | Not available from AMFI's NAV file; check on Groww |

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
