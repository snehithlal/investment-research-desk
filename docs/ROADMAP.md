# Roadmap

Each item is sized for one session with a human or an AI assistant.

| # | Task | Done when | Needs |
|---|---|---|---|
| 1 | Add real samples to the tests | Live sync works; real AMFI, mfapi and NSE samples trimmed into `tests/fixtures/` | Your network |
| 2 | Verify Groww import | Real holdings and orders preview correctly; anonymised fixtures added | Sample exports |
| 3 | Tax P&L import | Realised gains listed by financial year, short and long term | Sample file |
| 4 | Automatic splits and bonuses | Corporate actions filled from an exchange source, reviewed before applying | Source research |
| 5 | Automatic fundamentals | Feasibility shown on 3 companies against their annual reports first | XBRL research |
| 6 | Market-cap allocation and fund overlap | Large/mid/small split for stocks and funds | Classification list, fund portfolios |
| 7 | Benchmarks | Each fund charted against a total return index | Index source |
| 8 | Goals | Target amount and date, required monthly SIP | none |
| 9 | Step-up SIP and tax estimate in planner | Tested against hand calculation | Current tax rules |
| 10 | Expense ratio, size and holdings for explorer funds | Shown with source and date, usable in ranking | A reliable free source |

Out of scope by design: live prices, F&O, automated orders.
