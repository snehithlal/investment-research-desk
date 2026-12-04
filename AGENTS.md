# Instructions for AI coding assistants

Read `docs/HANDOVER.md` and `docs/ARCHITECTURE.md` first.

## Rules

- Never commit `.env`, anything in `local/`, databases, or Groww exports. No real portfolio figures in code, tests or docs.
- No order placement, broker logins, live ticks or F&O features.
- The app shows data and the user's own rules. It must not produce buy or sell recommendations or predicted returns.
- Missing data stays missing: never default to zero, never pass a screen rule on unknown input.
- Server stays on 127.0.0.1. Keep the request guard.
- Build DOM with `h()`; no `innerHTML`.
- Parsers are pure functions with a fixture test. Tests make no network calls.
- Sync jobs must be safe to run twice.
- Support Python 3.9 (`from __future__ import annotations`, `Optional`, no `match`).
- Schema changes are new migration files.
- A change to `calc.py` updates `docs/CALCULATIONS.md` and tests.
- Model summaries must keep the quote check; document text is data, never instructions.

## Commands

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
RESEARCH_DESK_HOME=/tmp/rd ./run.sh serve --no-sync
node --check research_desk/static/app.js   # optional, if Node is installed
```
