# Data sources

Status as of 4 Dec 2026: **no live sync has been run from this code.** The machine it was built on could not reach these sites. Parsers are tested against small hand-made fixtures. Your first `./run.sh sync` is the real test.

| Source | Used for | URL | Confidence in format |
|---|---|---|---|
| AMFI NAVAll | latest NAV, scheme codes | https://portal.amfiindia.com/spages/NAVAll.txt | Header checked while building; read by column name |
| mfapi.in | NAV history | https://api.mfapi.in/mf/{code} | Unofficial free service |
| NSE full bhavcopy | prices, volume, delivery % | https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_DDMMYYYY.csv | Described by third parties |
| NSE index close | index level, P/E, P/B, yield | https://nsearchives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv | Column names from a third-party catalogue; least certain |

## Behaviour

- A missing file (holiday) is recorded in `missing_day`; the last 7 days are retried.
- NSE can serve an older file for a holiday. The date inside the file is checked and mismatches are rejected.
- Three network failures in a row stop that step.
- Only EQ and BE series are stored. BSE is not covered.
- Today's data is requested only after 17:00 IST.

## Fund reference figures

Expense ratio, fund size and exit load come from `local/fund_facts.json`, copied by hand from public fund pages. Sites disagree on several. Treat them as notes, check the fund's factsheet before acting, and update the file then run `./run.sh seed`.

## Terms

These are public or unofficial sources used for personal research. Check each site's terms, keep request rates low, and do not redistribute the data.
