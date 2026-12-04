# Data sources

Status as of 4 Dec 2026: **no live sync has been run from this code.** The machine it was built on could not reach these sites. Parsers are tested against small hand-made fixtures. Your first `./run.sh sync` is the real test.

| Source | Used for | URL | Confidence in format |
|---|---|---|---|
| AMFI NAVAll | latest NAV, scheme codes | https://portal.amfiindia.com/spages/NAVAll.txt | Header checked while building; read by column name |
| mfapi.in | NAV history | https://api.mfapi.in/mf/{code} | Unofficial free service |
| NSE full bhavcopy | prices, volume, delivery % | https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_DDMMYYYY.csv | Described by third parties |
| NSE index close | index level, P/E, P/B, yield | https://nsearchives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv | Column names from a third-party catalogue; least certain |

## All Direct Growth funds

ICICI Prudential calls its growth option `Cumulative`, which counts as growth. A Direct plan with a blank option and no reinvestment ISIN (for example Tata Nifty 50 Index Fund) is listed as plan not stated, so My plan does not pick it.

AMFI currently uses two sets of headings for the same categories (for example `Equity Scheme - …` and `Equity Schemes - …`). `categories.py` merges them when the list is saved and at every start. A new spelling shows up as its own category under All categories; add it there.

The AMFI file also fills the explorer's list: open-ended schemes whose Plan and Option say Direct and Growth, plus those where AMFI leaves both blank and there is a single ISIN (marked "plan not stated"). NAV history comes from mfapi.in for every listed fund with a stated plan, one request at a time with a pause, and is renewed after 7 days. That is well over a thousand requests a week to a free service; keep the pause. Funds whose plan is not stated are fetched only when you open or rank them.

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
