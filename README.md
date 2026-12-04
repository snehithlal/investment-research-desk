# Investment Research Desk

A private, local dashboard for long-term research on Indian stocks (NSE) and mutual funds (AMFI), built around executing on Groww yourself.

- Runs only on your laptop (`http://127.0.0.1:8765`). No hosting, no account, no cost.
- End-of-day data only. No live ticks, no F&O, no order placement.
- Cloud backup to Supabase is optional and encrypted before it leaves the machine.
- It is a research tool, not investment advice. It shows your rules and your assumptions applied to data.

## Quick start (macOS)

```bash
cd ~/Workspace/Works/research-desk
bash start.sh      # start
bash stop.sh       # stop, whenever you like
```

`start.sh` opens a tmux session called `research-desk` and your browser at `http://127.0.0.1:8765`.

| tmux window | Runs |
|---|---|
| 0 `dashboard` | the web app |
| 1 `updates` | the job that downloads the fund list, returns, NAVs, index and stock files by itself, with a log |

Inside this session the tmux prefix is the backtick key instead of `Ctrl+b`, and the mouse works: click a window name at the bottom to switch, scroll to read older lines. The backtick then `0` or `1` also switches; the backtick then `d` leaves both running; press it twice to type one. Run `bash start.sh` again to come back, and after a restart of the Mac. Your other tmux sessions keep their own prefix.

Needs tmux (`brew install tmux`) and Python 3.9 or newer. The first download can take an hour or more. Your own Groww holdings are not fetched automatically; use the Import screen.

Prefer it to start by itself at login, without tmux? Use `./auto.sh` instead (`./auto.sh off` to remove). Use one or the other. Details: [docs/INSTALL.md](docs/INSTALL.md).

## What is in the app

The menu has three screens. Everything else is folded under **More**.

| Screen | What you get |
|---|---|
| My plan (first screen) | Fills itself in: one fund and a monthly amount per type, from your running SIPs and your rules, an expected range with graphs, and what differs from your SIPs now. Nothing has to be chosen or uploaded |
| My funds | NAV, 1/3/5-year returns, rolling returns, worst fall, expense ratio, size, exit load, Groww link |
| Find funds | Search any fund, or see the leaders in each type. Each fund has a detailed page (expected range, past SIP, yearly and rolling returns, against its group) |

**Types are optional.** Large cap, Flexi cap, Mid cap, Small cap, Debt and Gold can be ticked in any number; with nothing ticked the plan decides. Large cap in the plan means Nifty 50 index funds.

| Under More | What you get |
|---|---|
| Market dashboard | Nifty 50, Midcap 150, Smallcap 250 and Nifty 500 with P/E, portfolio value, XIRR, asset mix, sectors, market breadth, alerts, buy zone |
| All categories | Rank any AMFI category by weights you set |
| Try your own mix | Put funds and amounts together yourself: past SIP result, assumed-rate scenarios, checks |
| Stocks and screener | Your quality rules, badges, price with 200-day average, weekly RSI, delivery %, fundamentals, thesis, exit triggers, AI summaries |
| SIP table | Splits a new amount toward your target mix, SIP plan table (current, new, change, action), stocks passing your rules |
| Returns planner | Weak, middle and strong scenarios, inflation, a 30% fall, and a fund-by-fund breakdown |
| Import | Groww holdings and order history (CSV or XLSX) with preview |
| Data and backup | Sync status, file export and restore, Supabase backup, your rules |

## Commands

| Command | Does |
|---|---|
| `bash start.sh` / `bash stop.sh` | Start or stop the tmux session (dashboard and update job) |
| `./auto.sh` | Instead of tmux: start at login and stay running |
| `./auto.sh off` | Turn that off |
| `./run.sh` | Run the dashboard in this window only; opens it if already running |
| `./run.sh sync` | Download end-of-day data. `--days 1300` loads about five years |
| `./run.sh seed` | Load `local/my_portfolio.json` |
| `./run.sh backup` | Copy the database to `~/.research-desk/backups/` |
| `./run.sh export FILE` / `restore FILE` | Your records as JSON |
| `./run.sh cloud-backup` / `cloud-restore` | Encrypted Supabase snapshot |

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
