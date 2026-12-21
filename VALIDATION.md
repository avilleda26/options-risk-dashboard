# How I checked the option prices

Run both commands from the project root. Neither requires market data.

```sh
.venv/bin/python -B -W error -m unittest discover -v
.venv/bin/python -B -W error validate_models.py
```

## Does more simulation improve precision?

I priced a 90-day European call with spot and strike both $100, 25% annual volatility,
a 4% continuously compounded rate, no dividends and a 365-day year. Black–Scholes
gives **$5.4313 per share**. Each run starts at seed 42, so larger samples include
the earlier paths.

| Paths | Estimate | Standard error | Approximate 95% interval |
| ---: | ---: | ---: | ---: |
| 5,000 | $5.2662 | $0.1136 | $5.0435 to $5.4888 |
| 50,000 | $5.4352 | $0.0365 | $5.3637 to $5.5068 |
| 200,000 | $5.4385 | $0.0183 | $5.4027 to $5.4743 |

The last estimate moved slightly farther from the benchmark. Yet quadrupling the
path count roughly halved the standard error, as expected from dividing the sample
standard deviation of discounted payoffs by the square root of the path count.
The interval uses the estimate plus or minus 1.96 standard errors. It describes
sampling uncertainty under the chosen model and inputs.

I also compared calls and puts at strikes $90, $100 and $110 with 30, 90 and 365
days to expiry. At 50,000 paths the largest absolute difference across 18 cases
was 0.987 standard errors (30-day $110 call). The script uses the existing test's
four-standard-error tolerance. The cases share random draws, so their errors are correlated.

## What changes when I observe the stock more often?

For a fixed-strike lookback call with the same inputs and 50,000 paths, the
estimated price rose from **$7.0535** with observations every 30 days to **$9.0565**
every five days and **$9.9069** daily. All schedules include today's spot and expiry.
The runs use separate seeds 43, 44 and 45. Each standard error was under $0.04.

The observation dates define which highs count toward the payoff. On the same
stock path, adding dates while keeping every earlier date can only maintain or
raise the observed maximum. Adding paths improves precision for a given schedule.

## Checks I can explain by hand

- **Asian.** Starting at $100, future fixings of $200 and $400 average $300.
  A $250 call pays $50, worth $12.50 at a discount factor of ¼. A single fixing
  at expiry gives the European payoff on each path.
- **Barrier.** With spot and strike $100, a path touching $120 then ending at
  $105 pays $5 on the $120 up-and-in call and zero on the up-and-out. With
  zero rebate the two sum to the vanilla payoff. Tests cover both directions,
  including exact touches, crossings and misses.
- **Lookback.** On $100 → $120 → $90 → $100 with strike $95, the call pays
  $25 and the put pays $5 before discounting. Both extremes occur before expiry.
- **Black–Scholes.** The suite checks reference values and put–call parity.
  It compares Delta, Gamma, Vega, Theta and Rho with finite differences for
  both sides, using daily Theta and per-percentage-point Vega and Rho.

## From SPY history to pricing inputs

1. In **Market data**, select SPY and three months. Download daily prices twice.
   SQLite updates each ticker and trading date in place. Restart the app and
   check the saved dates and row count before fetching anything else.
2. Choose **Use volatility in calculator**. This copies historical realized
   volatility from 21 adjusted daily log returns, annualized using 252 sessions.
3. Fetch the recent price and check the bar start, age and fetch time before
   copying the USD price. The sidebar identifies both copied snapshots.
   Adjust the strike manually if you want an at-the-money example.
4. Find expirations and load a chain. Switch between calls and puts. IV is
   implied by each listed contract's price. It can differ from the realized
   volatility copied from history.

Yahoo Finance data comes through yfinance on demand and may be delayed.
The five-minute price is the latest returned bar's close. Its age is measured
from the bar start at each page update. A successful request can return an
older bar, especially outside market hours. The chain fetch time and individual
last trade times are shown in UTC. Daily rows carry trading dates.

A failed refresh marks the previous bar stale and disables copying until a
successful fetch. Previously copied inputs stay fixed until edited or replaced.
Only daily history persists in SQLite across app restarts.

On December 21, 2026, two downloads produced 64 distinct SPY dates from
September 22 through December 21. A fresh app process loaded all 64 rows.
The 15:55 EST bar and 29.29% realized volatility transferred into Pricing.
The December 21 chain returned 158 calls and 152 puts. Counts will vary.

On-demand snapshots suffice for this demo. Before adding a streaming feed,
decide on stock and option coverage, quote versus trade fields, latency and
freshness limits, data rights and cost, and how to reconnect and detect gaps.
