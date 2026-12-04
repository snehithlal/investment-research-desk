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

## Planner

- Monthly money goes in at the start of each month. Monthly rate = (1 + yearly)^(1/12) − 1.
- Today's money = value / (1 + inflation)^years.
- Fall test = value × 0.70.
- No tax, exit load, brokerage or SIP step-up.

## Gap split

Target value per class = target % × (current total + new amount). New money is shared in proportion to the shortfalls. Nothing is sold. If any holding lacks a value, the amount is simply split by target %.
