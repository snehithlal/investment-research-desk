# Calculations

Code: `research_desk/calc.py`. Change both together. Missing input gives no result, never zero.

| Figure | Definition |
|---|---|
| Adjusted price | Close divided by the factor of every later split or bonus you entered. Dividends are not adjusted |
| 200-DMA | Simple average of the last 200 adjusted closes |
| Weekly RSI | Wilder, 14 periods, on the last close of each week; needs 100 weeks |
| ROCE | EBIT / average of (total assets − current liabilities) for this and last year |
| ROE | Profit / average equity |
| Debt to equity | Borrowings / equity, latest year |
| 3Y, 5Y CAGR | From the year 3 or 5 back; none if either end is zero or negative |
| Free cash flow consistency | CFO − capex positive in at least 4 of the last 5 years |
| P/E history | Month-end price / latest annual EPS already filed on that date, last 5 years. Median needs 36 months |
| Fund trailing return | Annualised, from the NAV on or up to 10 days before the date N years ago |
| Rolling return | The same for every start date: lowest, median, highest |
| Worst fall | Largest drop from a previous peak |
| XIRR | Money-weighted annual return, 365-day years; only holdings whose orders add up to units held (within 0.01) |
| Market breadth | Share of NSE EQ/BE symbols above their own 200-day average. Unadjusted prices |
| Index average P/E | Mean of stored daily values; shown once there are more than 100 |
| Concentration alert | One direct stock above your limit as a share of funds + stocks. Overlap inside funds is not counted |
| Sector alert | One sector above your limit as a share of direct stocks |

## Screen

Pass needs ROCE above, debt to equity below, 3Y profit CAGR above and pledge below your values. Any failed rule: fail. Otherwise any unknown: missing data. Banks and lenders: screened separately. Badges: current P/E below its 5-year median; close within your band of the 200-DMA. Thesis triggers apply to stocks.

## Where to invest

1. Target mix without stocks, rescaled to 100 (for 50/20/10 that is equity 62.5, debt 25, gold 12.5).
2. Years under 3: all short duration debt. 3 to 4: equity at most 40, no mid or small cap.
3. Equity money divided by the split setting (default, only an example: Nifty 50 index 35, flexi cap 35, mid cap 20, small cap 10).
4. Amounts rounded to ₹100 so that they add up exactly.
5. Each part's funds are ranked over 5 years with your weights. Nothing is picked until all of that group's returns are downloaded.
6. Your running fund is kept if it ranks in the top third (can be switched off); otherwise the highest ranked.
7. Short duration debt: a fund with a one-day move over 1% in the 5 years is not picked.

## Expected range

Annualised return of every stretch of N years ending at each month end. N is your years capped at 7, falling back to 5 or 3 until there are at least 24 stretches; otherwise no range is shown. Poor, middle and good are the 10th percentile, median and 90th percentile. Those rates are then applied to your one-time and monthly amounts for your years. Stretches overlap heavily, so they are far fewer independent observations than the count suggests. For a split, the funds are combined in proportion (rebalanced daily) over the dates they share. A middle rate above 15% is flagged.

## All funds

Every compared figure uses the same period (5, 7 or 10 years) ending at the fund's latest NAV.

| Figure | Definition |
|---|---|
| Return a year | Trailing annualised return over the period |
| Typical / weakest 3Y | Median / lowest of all 3-year annualised returns that start and end inside the period |
| Worst fall | Largest drop from a peak inside the period |
| Swings | Standard deviation of daily changes × √252 |
| Score | For each measure, the share of other ranked funds this one beats (ties count half), averaged by your weights; 0 to 100 |

Not ranked: younger than the period, AMFI NAV older than 30 days, downloaded history behind the latest NAV, or any one-day move over 25%. A history older than 7 days that is behind is downloaded again. Only funds that still exist are listed, so category figures flatter the past (closed and merged funds are missing).

## Plan backtest

A fixed amount per fund on the first NAV on or after the 1st of each month, over the longest period all funds share, capped at your horizon or 10 years (at least 12 months). Result is the value at the last shared date, with XIRR. "Worst fall of the mix" holds the funds in your proportions, rebalanced daily, over their shared dates (up to 10 years). No taxes or exit loads.

## Plan checks

| Check | Triggers when |
|---|---|
| Short horizon | Under 3 years with any equity or hybrid money |
| Mid and small cap | Any with a horizon under 5 years, or more than 40% of the monthly money |
| Sector or theme funds | More than 15% |
| Same category | Two or more funds in one AMFI category |
| Number of funds | More than 6 |
| One fund | More than 50% of the monthly money |
| Target mix | A class differs by 10 points or more from your targets (funds only) |
| Plan not stated | AMFI gives no plan or option |

These thresholds are simple examples in `services/explore.py`, not a suitability assessment.

## Planner

- Monthly money goes in at the start of each month. Monthly rate = (1 + yearly)^(1/12) − 1.
- Today's money = value / (1 + inflation)^years.
- Fall test = value × 0.70.
- No tax, exit load, brokerage or SIP step-up.

## Gap split

Target value per class = target % × (current total + new amount). New money is shared in proportion to the shortfalls. Nothing is sold. If any holding lacks a value, the amount is simply split by target %.
