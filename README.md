# Options Risk Dashboard

A Streamlit dashboard for pricing European calls and puts with Black–Scholes, checking the five option Greeks, and exploring how stock price and volatility affect theoretical values.

## What you can do

- **Price an option.** Enter stock price, strike, annualized volatility, risk-free rate, and calendar days to expiry. Compare call and put prices, Delta, Gamma, Vega, Theta, and Rho.
- **Explore scenarios.** Use the price curves for a stock-price sweep or the heatmap for joint changes in stock price and volatility.
- **Inspect market data.** Fetch a recent five-minute price, save daily history to SQLite, estimate realized volatility from adjusted returns, and browse available calls and puts by expiry.

## Run locally

The project has been tested with Python 3.14.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Run these commands from the project directory, then open the URL Streamlit prints. The **Pricing** tab works with manual inputs. In **Market data**, enter a symbol such as `SPY` and choose **Download daily prices**, **Fetch recent price**, or **Find option expirations**. The two **Use … in calculator** buttons copy a USD stock price or the calculated volatility to the pricing inputs.

## Model and data assumptions

- Black–Scholes assumes European exercise, no dividends, and constant annualized volatility and continuously compounded risk-free rate. The calculator uses a 365-day year and reports values per share. Listed contracts may have different exercise or dividend assumptions.
- Vega and Rho are shown per one-percentage-point move, and Theta is shown per calendar day elapsed. At zero volatility or zero time to expiry, the calculator returns the corresponding payoff value and suppresses the regular Greek formulas.
- Yahoo Finance data is fetched on demand through [yfinance](https://github.com/ranaroussi/yfinance). The latest available price is a five-minute bar with its start time, and data can be delayed. Daily history is stored locally by ticker and trading date in `market_history.sqlite3`. Realized volatility uses the standard deviation of the latest 21 adjusted daily log returns, annualized using 252 trading sessions.

## Validation

```bash
.venv/bin/python -B -W error -m unittest discover -v
```

The 11 tests cover reference prices, put–call parity, invalid and boundary inputs, array pricing, all five Greeks against finite differences, and market-data normalization and SQLite updates. The tests run without a market-data connection. The default example uses a $100 stock price, a $100 strike, 25% volatility, a 4% annual rate, and 90 days to expiry. It returns **$5.43 for the call** and **$4.45 for the put**.

## Project structure

| File | Role |
| --- | --- |
| `pricing.py` | Black–Scholes pricing, input validation, and analytical Greeks |
| `app.py` | Streamlit calculator, risk table, and Plotly scenario charts |
| `market_data.py` | Yahoo Finance requests and SQLite history queries |
| `market_view.py` | Market Data tab and calculator input controls |
| `main.py` | Command-line pricing and finite-difference demonstration |
| `test_pricing.py`, `test_market_data.py` | Automated validation |
