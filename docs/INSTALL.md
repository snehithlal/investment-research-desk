# Installation

## 1. Requirements

- macOS (Linux works; the scheduling script is macOS only)
- Python 3.9 or newer: `python3 --version`
- Internet access for setup and sync
- No Node.js, database server or Docker. The chart library is included in the repo.

If `python3` is too old: `brew install python@3.12`, or use your asdf/pyenv version and run `PYTHON=/path/to/python3 ./setup.sh`.

## 2. Setup

```bash
cd ~/Workspace/Works/research-desk
./setup.sh
```

This creates `.venv/`, installs `requirements.txt`, creates `.env` (readable only by you) and loads `local/my_portfolio.json`. Without that file it loads the small example in `data/templates/portfolio.example.json`.

If you see "permission denied": `chmod +x setup.sh run.sh scripts/*.sh`.

## 3. First data download

```bash
./run.sh sync
```

Downloads the latest fund NAVs, NAV history for your funds, and about three years of NSE daily stock and index files. Expect roughly half an hour (an estimate: it pauses between requests on purpose). Newest days load first. Stopping is safe; run it again to continue.

Each step prints `ok` or `failed` with a reason. See Troubleshooting below.

## 4. Start the dashboard

```bash
./run.sh
```

Your browser opens `http://127.0.0.1:8765`. Press Ctrl+C in the terminal to stop.

## 5. Daily sync (optional)

```bash
./scripts/install_schedule.sh     # weekdays 18:00, Mac's local time
./scripts/uninstall_schedule.sh   # remove
```

A sleeping Mac runs the job after waking. A powered-off Mac misses it, and the app catches up the next time you start it. If you move the project folder, run the install script again.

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
```

## Uninstall

Run the uninstall schedule script, delete the project folder, and delete `~/.research-desk/` if you also want your data gone.

## Troubleshooting

| Symptom | What to do |
|---|---|
| `Run ./setup.sh first` | Setup has not completed |
| Port already in use | Add `RESEARCH_DESK_PORT=8800` to `.env` |
| `stock_prices: failed ... HTTP 403` | NSE is refusing the request. Try later or from another network. See DATA_SOURCES.md |
| `Unexpected bhavcopy format` or no `Scheme Code` header | The source changed its format. Fix the parser in `research_desk/sources/` |
| `fund_nav_latest: ... not found` or `maps to` | Check that fund's ISIN is the Direct Growth one |
| `A sync is already running` | Wait for it (including the scheduled one) |
| `CERTIFICATE_VERIFY_FAILED` | Rerun `./setup.sh`; on an office network a proxy may be intercepting traffic |
| Empty charts | Run a sync, then reload |
