# SpiderRock interview demo · Two minutes

**Question to open with** — What happens to a call when volatility rises and a barrier can cancel the payoff?

Start a fresh [local session](README.md#run-locally). Keep spot and strike at $100, volatility at 25%, the risk-free rate at 4% and expiry at 90 days. No market connection is needed.

### 0:00–0:30 · Establish a benchmark

Open **Pricing**. Point to the **$5.43** European call and positive Vega. On the call heatmap, hold spot at $100 and move up the volatility axis.

> For this European call, higher volatility increases value. I use the closed-form price to check the simulation before I introduce a path-dependent payoff.

### 0:30–1:00 · Check the simulation

Open **Monte Carlo**. Keep **European**, **Call**, 50,000 paths and seed 42. Select **Run simulation**.

> The estimate is $5.4352 against $5.4313 from Black–Scholes. The gap is about a tenth of one standard error. The interval of $5.3637 to $5.5068 describes sampling uncertainty under my assumptions.

### 1:00–1:30 · Change the payoff

Switch to **Barrier**, choose **Up and out**, and confirm the $120 barrier and 64 observations. Keep the other inputs fixed. Select **Run simulation**.

> The call falls to $2.7319. If an observed price touches $120, the contract pays zero even if the stock finishes above the strike. A move between observation dates can be missed.

### 1:30–2:00 · Explain the risk

Keep spot change at +5% and volatility change at +5 percentage points. Select **Compare scenarios**.

| Scenario | Price per share | Change from base |
| --- | ---: | ---: |
| Spot rises to $105 | $3.1302 | +$0.3983 |
| Volatility rises to 30% | $2.2486 | −$0.4833 |
| Both changes | $2.3199 | −$0.4120 |

> Higher volatility now reduces the estimate. More upside paths can hit the barrier and lose their payoff. I keep the barrier fixed and replay the same random draws to make each comparison easier to interpret. The combined shock also shows why I reprice the contract instead of adding two separate changes.

**If asked about reliability**, show the [convergence table](README.md#convergence-example). More paths reduce sampling error. More observations change the monitoring rules. For a live market demonstration, check the [data timestamps and limitations](README.md#data-sources-and-limits) first.
