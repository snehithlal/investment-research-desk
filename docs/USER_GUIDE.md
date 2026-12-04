# User guide

## My plan

The first screen. Nothing needs to be chosen, added or uploaded: it takes your running SIP total (or ₹10,000), assumes 10 years, and fills in by itself once the returns are downloaded.

**Optional controls**, remembered for next time:

| Control | What it does |
|---|---|
| Monthly ₹ and years | Press Update after changing them |
| Types | Tick any of Large cap, Flexi cap, Mid cap, Small cap, Debt, Gold. Only those get money. Nothing ticked: the plan decides. **Clear** removes the ticks |
| Change fund | Under each fund: pick another of the leading funds, or go back to **Choose for me** |

| Block | What it tells you |
|---|---|
| Your plan | One fund and a monthly amount per type, why it was picked, and your own fund's rank beside it |
| What it could become | Value after your years at a cautious 7%, and at poor, middle and good past rates |
| Compared with your running SIPs | Now against the plan. A difference alone is no reason to switch: tax and exit load apply |
| Charts and more detail | The split, each fund against its type, a past SIP of the plan, and how your running funds rank |
| How this plan is made | The rules. Change the equity division and whether to keep your own funds here; the target mix under More, Data and backup |

A ticked type is respected even where the rules would leave it out (for example small cap for 3 years); a warning says so.

## Find funds

Type a name and press **Search**, or look at the leading funds in each type below. Ticking types narrows both. Open a fund for its range, graphs and **Use in my plan**.

The picks come from your rules applied to past NAVs. They are not advice, the app is not a licensed adviser, and no return is expected with any certainty.

## Optional: other categories and your own mix

Only needed for funds outside the six types, or to study a mix of your own. Both are under **More**.

1. **All categories**: pick a category, the period and your weights, then Rank. Missing returns are fetched first. Index fund categories mix different indices, so use "Name contains" (for example `nifty 50`).
2. **Add to mix** for the funds you want to study.
3. **Try your own mix**: set monthly amounts and years, then Check this mix.
4. **Save to my funds** adds them to My funds with those amounts as planned SIPs. Nothing happens on Groww.

Before choosing, check on Groww what the app cannot: expense ratio, exit load, fund manager changes, holdings and tax treatment. A high rank describes the past on your weights; it is not a recommendation. "Plan not stated" means AMFI left Plan and Option blank: match the ISIN on Groww first.

## Weekly routine (about 20 minutes)

1. Open the dashboard. Check "Needs your attention" and the buy zone.
2. Compare each index P/E with its average and look at market breadth.
3. Open any stock with an alert and reread your thesis before doing anything.
4. If investing new money, use My plan or the SIP table, then place the order yourself in Groww.

## Holdings

The dashboard starts with totals noted from your portfolio file. It switches to live values only when **every** holding has one, so a half-entered portfolio never looks like the whole.

- **Import**: holdings export, then order history. Preview first, then confirm.
- **By hand**: open a fund or stock, enter units (value follows each update) or just the current value.

XIRR is calculated only for holdings whose order history adds up to the units held.

## Adding funds and stocks

- Fund: My funds → Track another fund → name and ISIN of the **Direct Growth** plan.
- Stock: More → Stocks and screener → name and NSE symbol. Mark banks and lenders, which are screened separately.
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
