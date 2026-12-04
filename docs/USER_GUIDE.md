# User guide

## Weekly routine (about 20 minutes)

1. Open the dashboard. Check "Needs your attention" and the buy zone.
2. Compare each index P/E with its average and look at market breadth.
3. Open any stock with an alert and reread your thesis before doing anything.
4. If investing new money, use Where to invest, then place the order yourself in Groww.

## Holdings

The dashboard starts with totals noted from your portfolio file. It switches to live values only when **every** holding has one, so a half-entered portfolio never looks like the whole.

- **Import**: holdings export, then order history. Preview first, then confirm.
- **By hand**: open a fund or stock, enter units (value follows each sync) or just the current value.

XIRR is calculated only for holdings whose order history adds up to the units held.

## Adding funds and stocks

- Fund: Your funds → Track another fund → name and ISIN of the **Direct Growth** plan.
- Stock: Stocks and screener → name and NSE symbol. Mark banks and lenders, which are screened separately.
- Save the Groww page address on each detail screen to make "Open in Groww" go straight there.

## Fundamentals

Automatic filing download is not built yet. Fill `data/templates/fundamentals.csv` from annual reports or exchange filings, one row per stock per financial year, using consolidated figures in the same unit (for example ₹ crore).

| Column | Meaning |
|---|---|
| fiscal_year | 2026 for FY ending March 2026 |
| filed_on | date the results became public, YYYY-MM-DD (needed for P/E history) |
| ebit, total_assets, current_liabilities | for ROCE |
| equity, borrowings | for ROE and debt to equity |
| cfo, capex | for free cash flow |
| eps | **restated for any later splits or bonuses** |
| promoter_pct, pledge_pct | from the shareholding pattern |

Five or six years gives the 3 and 5 year growth figures.

## Splits and bonuses

Add them on the stock page so charts, 200-day average and P/E are not distorted. Factor is new shares per old share.

## Thesis

Write the bull case, bear case, buy-up-to price, horizon and conviction before buying. Add exit triggers such as ROCE below 12. Every save keeps a version in the database.

## Reading the planner

The three rates are your assumptions. "Today's money" removes inflation. The red box shows a 30% fall just before you need the money. The fund-by-fund table divides new monthly money by your SIP plan; it uses the same rate for every fund and does not predict which will do better. Taxes, exit loads and brokerage are not deducted.

## Backups

Local database copies are made daily and before imports and restores. Export to file for a copy you can move to another machine. After a restore, run a sync.
