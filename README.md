# Investment Research Desk

A private, local dashboard for long-term research on Indian stocks (NSE) and mutual funds (AMFI), built around executing on Groww yourself.

- Runs only on your laptop (`http://127.0.0.1:8765`). No hosting, no account, no cost.
- End-of-day data only. No live ticks, no F&O, no order placement.
- Cloud backup to Supabase is optional and encrypted before it leaves the machine.
- It is a research tool, not investment advice. It shows your rules and your assumptions applied to data.

## Quick start (macOS)

```bash
cd ~/Workspace/Works/research-desk
./setup.sh          # virtual environment, packages, database, your portfolio
./run.sh sync       # first download: roughly half an hour, safe to stop and rerun
./run.sh            # opens the dashboard
```

Needs Python 3.9 or newer. Details and troubleshooting: [docs/INSTALL.md](docs/INSTALL.md).

## What is in the dashboard

| Screen | What you get |
|---|---|
| Dashboard | Nifty 50, Midcap 150, Smallcap 250 and Nifty 500 with P/E, portfolio value, XIRR, asset mix, sectors, market breadth, alerts, buy zone |
| Your funds | NAV, 1/3/5-year returns, rolling returns, worst fall, expense ratio, size, exit load, Groww link |
| Stocks and screener | Your quality rules, badges, price with 200-day average, weekly RSI, delivery %, fundamentals, thesis, exit triggers, AI summaries |
| Where to invest | Splits a new amount toward your target mix, SIP plan table (current, new, change, action), stocks passing your rules |
| Returns planner | Weak, middle and strong scenarios, inflation, a 30% fall, and a fund-by-fund breakdown |
| Import | Groww holdings and order history (CSV or XLSX) with preview |
| Data and backup | Sync status, file export and restore, Supabase backup, your rules |

## Commands

| Command | Does |
|---|---|
| `./run.sh` | Start the dashboard (catches up on data if behind) |
| `./run.sh sync` | Download end-of-day data. `--days 1300` loads about five years |
| `./run.sh seed` | Load `local/my_portfolio.json` |
| `./run.sh backup` | Copy the database to `~/.research-desk/backups/` |
| `./run.sh export FILE` / `restore FILE` | Your records as JSON |
| `./run.sh cloud-backup` / `cloud-restore` | Encrypted Supabase snapshot |
| `./scripts/install_schedule.sh` | Sync automatically at 18:00 on weekdays |

## Where things live

| Path | Contents | In git? |
|---|---|---|
| this folder | code and docs | yes |
| `local/` | your portfolio file and fund notes | no |
| `.env` | API keys | no |
| `~/.research-desk/` | database and local backups | outside the repo |

## Documents

- [Installation](docs/INSTALL.md)
- [User guide](docs/USER_GUIDE.md)
- [Handover](docs/HANDOVER.md): current state, what is unverified, how to continue
- [Architecture](docs/ARCHITECTURE.md)
- [Data sources](docs/DATA_SOURCES.md)
- [Calculations](docs/CALCULATIONS.md)
- [Roadmap](docs/ROADMAP.md)
- [AGENTS.md](AGENTS.md): rules for AI coding assistants
