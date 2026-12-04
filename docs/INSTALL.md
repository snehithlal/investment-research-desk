# Installation

## 1. Requirements

- macOS (Linux works; the scheduling script is macOS only)
- Python 3.9 or newer: `python3 --version`
- Internet access for setup and sync
- No Node.js, database server or Docker. The chart library is included in the repo.

If `python3` is too old: `brew install python@3.12`, or use your asdf/pyenv version and run `PYTHON=/path/to/python3 ./setup.sh`.

## 2. Start and stop with tmux (recommended if you want to stop it yourself)

```bash
brew install tmux      # once
bash start.sh
bash stop.sh
```

`start.sh` runs setup on first use, switches off the `auto.sh` login item if it is on, and creates the tmux session `research-desk` with the windows `dashboard` and `updates`. `Ctrl+C` in the `updates` window stops only the update job; to get it back, run `bash stop.sh` and `bash start.sh`. Stopping during a download is safe; it carries on next time.

Keys in this session (set in the `keys` function of `start.sh`): backtick is the prefix, and the mouse is on. To select text for copying, hold `Fn` while dragging in Terminal, or `Option` in iTerm2. Running `bash start.sh` again applies the keys to a session that is already running.

## 2b. Or: start at login, no tmux

```bash
cd ~/Workspace/Works/research-desk
./auto.sh
```

On first use it runs `setup.sh` (creates `.venv/`, installs packages, creates `.env`, loads `local/my_portfolio.json` or the example portfolio). Then it registers one macOS login item (`local.research-desk.app`) that keeps the dashboard running, removes the older 18:00 sync job if present, and opens `http://127.0.0.1:8765`.

If you see "permission denied": `chmod +x auto.sh setup.sh run.sh scripts/*.sh`.

## 3. What happens by itself

| When | What |
|---|---|
| A few seconds after start | Fund list and today's NAVs |
| Then | History for your funds, returns for every Direct Growth fund, about three years of NSE index and stock files |
| Every 6 hours while running | Anything new or missing; fund histories are renewed weekly |
| After a network failure on fund data | Retried after an hour |

The first run can take an hour or more and the database grows to a few hundred MB (estimates). A sleeping Mac catches up within minutes of waking. You can use the app meanwhile; opening a category fetches its funds first.

## 4. Turning it off or running by hand

```bash
./auto.sh off     # stop and remove the login item
./run.sh          # run in this window only; Ctrl+C stops it
./run.sh sync     # one update now
```

## 5. After changing or replacing the code

Run `./auto.sh` again. It restarts the app. If you moved the project folder, this also fixes the path.

## 6. Make the numbers yours

1. Import Groww holdings (Import screen), or open each fund and enter units or current value.
2. Import order history to get a calculated XIRR.
3. Set your target mix, limits and screen rules (Data and backup).
4. Add stocks to your watchlist and import fundamentals (see the user guide).

## 7. AI summaries (optional)

Edit `.env`:

```
LLM_PROVIDER=claude            # or gemini
ANTHROPIC_API_KEY=...          # for claude
GEMINI_API_KEY=...             # for gemini
GEMINI_MODEL=...               # exact model id from Google AI Studio
```

Restart the app. API use may cost money. On Gemini's unpaid tier, Google may use submitted content to improve its products, so paste only public documents.

## 8. Supabase backup (optional)

1. Create a project at supabase.com.
2. Open the SQL editor and run `supabase/backup_snapshot.sql`.
3. Copy the project URL and the **secret** (service) key into `.env` as `SUPABASE_URL` and `SUPABASE_SECRET_KEY`.
4. Restart, open Data and backup, choose a passphrase of 8 or more characters (longer is better), and press Back up to cloud.

The passphrase is never stored. **If you forget it, the cloud copies cannot be read.** Only your records are uploaded; market data is re-downloadable. The last 10 snapshots are kept. Free Supabase projects pause after a period of inactivity; resume the project before backing up.

## Updating

Replace the code, then:

```bash
./setup.sh     # installs new packages; database changes apply automatically
./auto.sh      # restart
```

## Uninstall

Run `./auto.sh off`, delete the project folder, and delete `~/.research-desk/` if you also want your data gone.

## Troubleshooting

| Symptom | What to do |
|---|---|
| `Run ./setup.sh first` | Setup has not completed |
| Port already in use | Add `RESEARCH_DESK_PORT=8800` to `.env`, then run `./auto.sh` |
| Page does not open | With tmux: look at the `dashboard` window. With auto.sh: read `~/.research-desk/app.log` |
| `stock_prices: failed ... HTTP 403` | NSE is refusing the request. Try later or from another network. See DATA_SOURCES.md |
| `Unexpected bhavcopy format` or no `Scheme Code` header | The source changed its format. Fix the parser in `research_desk/sources/` |
| `fund_nav_latest: ... not found` or `maps to` | Check that fund's ISIN is the Direct Growth one |
| `A sync is already running` | The automatic update is working; wait for it |
| `CERTIFICATE_VERIFY_FAILED` | Rerun `./setup.sh`; on an office network a proxy may be intercepting traffic |
| Empty charts | Wait for the status line to finish, then reload |
