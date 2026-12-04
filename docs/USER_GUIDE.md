# User guide

## Where to invest

The first screen. Nothing needs to be chosen: it takes your running SIP total (or ₹10,000), assumes 10 years, and fills in by itself once the returns are downloaded.

| Block | What it tells you |
|---|---|
| Where your rules put the money | One fund and a monthly amount per part, why it was picked, the next best, and your own fund's rank beside it |
| What this split could become | Value after your years if the split earned a poor, middle or good past rate, and a cautious 7% |
| Your active SIPs now | Each running fund's rank in its group, returns and worst fall |
| Side by side | Your SIPs now against the rules. A difference alone is no reason to switch: tax and exit load apply |
| The rules used | How the split is made; change the equity division here, the target mix under Data and backup |

**Check a fund**: type a name, then **Expected range and graphs**. The fund page takes a monthly and one-time amount and shows the range, a past SIP, calendar-year returns, rolling returns, the fund against the middle of its group, NAV and falls.

The picks come from your rules applied to past NAVs. They are not advice, the app is not a licensed adviser, and no return is expected with any certainty.

## Choosing funds yourself

1. Open **All funds**. The fund list and returns download by themselves; the status line shows progress.
2. **Find a fund** by name, fund house or ISIN and open it to see its returns.
3. **Rank a category**: pick a category, the period and your weights, then Rank. Missing returns are fetched first. Index fund categories mix different indices, so use "Name contains" (for example `nifty 50`).
4. **Add to plan** for the funds you want to study.
5. **My plan**: set monthly amounts and the years until you need the money, then Check this plan.
6. **Save to my funds** adds them to Your funds with those amounts as planned SIPs. Nothing happens on Groww.

Before choosing, check on Groww what the app cannot: expense ratio, exit load, fund manager changes, holdings and tax treatment. A high rank describes the past on your weights; it is not a recommendation. "Plan not stated" means AMFI left Plan and Option blank: match the ISIN on Groww first.

## Weekly routine (about 20 minutes)

1. Open the dashboard. Check "Needs your attention" and the buy zone.
2. Compare each index P/E with its average and look at market breadth.
3. Open any stock with an alert and reread your thesis before doing anything.
4. If investing new money, use Where to invest or SIP table, then place the order yourself in Groww.

## Holdings

The dashboard starts with totals noted from your portfolio file. It switches to live values only when **every** holding has one, so a half-entered portfolio never looks like the whole.

- **Import**: holdings export, then order history. Preview first, then confirm.
- **By hand**: open a fund or stock, enter units (value follows each update) or just the current value.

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

Local database copies are made daily and before imports and restores. They hold your records and fund NAVs for your funds; large downloads (stock prices, explorer histories) are left out and fetched again. Export to file for a copy you can move to another machine. After a restore, data reloads by itself.
