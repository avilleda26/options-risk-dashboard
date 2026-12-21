# Options Pricing & Risk Analytics Dashboard

**[Open the live dashboard](https://avilleda26-options-risk.streamlit.app/)** · No sign-in required.

Price a European option two ways, then explore how the payoff changes when a barrier, an average or a running extreme matters. This Streamlit app combines Black–Scholes prices and Greeks, Monte Carlo simulation, scenario charts and optional Yahoo Finance data.

**Start with the [two-minute interview demo](DEMO.md)** or see [model validation and market data checks](VALIDATION.md).

## Run locally

Use Python 3.14. From the repository root on macOS or Linux, run

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. Pricing and simulation work offline after installation.

## Explore the dashboard

- **Pricing** shows European call and put values per share, Black–Scholes Greeks, separate stock price, expiry and interest rate sweeps, and a stock price vs. volatility heatmap. At the default inputs the call is **$5.43** and the put is **$4.45**.
- **Monte Carlo** uses the same sidebar inputs. Choose a payoff and side, then select **Run simulation**. European estimates include a Black–Scholes benchmark. For an exotic option, select **Compare scenarios** to see the base value, shocked value and dollar change per share.
- **Market data** lets you download daily prices, fetch the latest available five-minute bar or browse calls and puts by expiration. Copy a USD price or historical realized volatility into the calculator. The sidebar records the source of each snapshot. The strike stays fixed until you change it.

### Payoffs and scenarios

All four payoffs support calls and puts. Each contract starts today without prior observations.

| Payoff | What determines the payoff at expiration |
| --- | --- |
| European | Terminal stock price relative to strike |
| Asian, fixed strike | Arithmetic average of equally spaced future prices, including expiry and excluding today's spot |
| Barrier | European payoff conditional on an up or down barrier. A touch activates a knock-in and cancels a knock-out. No rebate. |
| Lookback, fixed strike | Highest observed price for a call or lowest for a put, relative to strike |

Barrier and lookback monitoring includes today's spot and expiry. Observations are discrete. A crossing between observations can go undetected. Changing the schedule changes which prices count.

Spot shocks are relative percentages. A +5% shock moves $100 to $105. Volatility shocks are percentage points with a floor of zero. A +5 pp shock moves 25% to 30%. The three comparisons hold contract terms fixed and replay the same seeded draws to reduce sampling noise in differences.

### Model assumptions

Both models assume no dividends, constant annual volatility, a constant continuously compounded risk-free rate and a 365-day year. Monte Carlo simulates risk-neutral geometric Brownian motion and discounts each payoff to today. Listed contracts may have different dividend and exercise features.

Vega and Rho use a one-percentage-point change. Theta uses one calendar day elapsed. At zero volatility or expiry, the dashboard uses deterministic values and hides the regular Greek formulas.

## Convergence example

Use a European call, $100 spot and strike, 25% volatility, 4% rate, 90 days and seed 42. The Black–Scholes benchmark is **$5.4313** per share.

| Paths | Monte Carlo | Standard error | Approx. 95% interval |
| ---: | ---: | ---: | ---: |
| 5,000 | $5.2662 | $0.1136 | $5.0435 to $5.4888 |
| 50,000 | $5.4352 | $0.0365 | $5.3637 to $5.5068 |
| 200,000 | $5.4385 | $0.0183 | $5.4027 to $5.4743 |

Quadrupling paths from 50,000 to 200,000 roughly halves the standard error even as the estimate moves slightly farther from the benchmark. The interval measures sampling uncertainty under the chosen model. It excludes model and input uncertainty. Rare payoffs can be missed entirely.

## Data sources and limits

[Yahoo Finance via yfinance](https://github.com/ranaroussi/yfinance) provides on-demand data that may be delayed. A five-minute bar carries its start time. The dashboard shows its age at page update and the fetch time. A failed refresh flags the previous bar as stale and disables copying until a successful fetch. Already copied inputs remain fixed. Check timestamps even after a successful fetch, especially outside trading hours.

Daily downloads update local SQLite rows by ticker and trading date in `market_history.sqlite3`. Historical realized volatility uses the sample standard deviation of the last 21 adjusted daily log returns, annualized over 252 sessions. The chain's IV is specific to each listed contract. Its last trade time can precede the chain fetch time. Both timestamps are in UTC.

## Reproduce the checks

```bash
.venv/bin/python -B -W error -m unittest discover -v
.venv/bin/python -B -W error -m unittest test_dashboard -v
.venv/bin/python -B -W error validate_models.py
```

The first command includes the Streamlit tests. The second runs those tests alone without a browser. The third compares 18 European prices with Black–Scholes and reproduces the convergence and lookback monitoring examples. All three run without market requests. The [GitHub Actions workflow](.github/workflows/tests.yml) runs the full suite and model comparisons on pushes and pull requests.

## Code map

| Files | Purpose |
| --- | --- |
| `app.py`, `pricing.py` | Streamlit layout, charts, Black–Scholes prices and Greeks |
| `monte_carlo.py`, `monte_carlo_view.py` | Simulation, payoff rules, shock calculations and controls |
| `market_data.py`, `market_view.py` | Yahoo Finance requests, SQLite history and input transfer |
| `main.py`, `validate_models.py` | Command-line pricing, finite differences and model comparisons |
| `test_pricing.py`, `test_monte_carlo.py`, `test_market_data.py`, `test_dashboard.py` | Offline model, data and dashboard tests |
