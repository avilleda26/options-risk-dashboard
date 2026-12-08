from pricing import black_scholes, black_scholes_greeks, black_scholes_vega_theta_rho

S = 100       # Stock price
K = 100       # Strike price
sigma = 0.25  # Annualized volatility
r = 0.04      # Annual risk-free rate
T = 90 / 365  # Time to expiration in years

call, put = black_scholes(S, K, sigma, r, T)

print("Options Pricing & Risk Analytics")
print(f"Call option price: ${call:.2f}")
print(f"Put option price: ${put:.2f}")

print("\nStock Price Sensitivity Analysis")

for stock_price in range(80, 121, 10):
    call, put = black_scholes(stock_price, K, sigma, r, T)

    print(
        f"Stock: ${stock_price:>3} | "
        f"Call: ${call:>5.2f} | "
        f"Put: ${put:>5.2f}"
    )

print("\nDelta and Gamma")

call_delta, put_delta, gamma = black_scholes_greeks(S, K, sigma, r, T)

h = 0.10
prices_down = black_scholes(S - h, K, sigma, r, T)
prices_at = black_scholes(S, K, sigma, r, T)
prices_up = black_scholes(S + h, K, sigma, r, T)

for index, (label, delta) in enumerate((("Call", call_delta), ("Put", put_delta))):
    price_down = prices_down[index]
    price_at = prices_at[index]
    price_up = prices_up[index]

    estimated_delta = (price_up - price_down) / (2 * h)
    estimated_gamma = (price_up - 2 * price_at + price_down) / h**2

    print(f"{label} Delta: {delta:.4f} | Price-based estimate: {estimated_delta:.4f}")
    print(f"{label} Gamma: {gamma:.4f} | Price-based estimate: {estimated_gamma:.4f}")

print("\nVega and Rho per percentage point, Theta per calendar day")

vega, call_theta, put_theta, call_rho, put_rho = black_scholes_vega_theta_rho(
    S, K, sigma, r, T
)

volatility_step = 0.001
prices_at_lower_volatility = black_scholes(S, K, sigma - volatility_step, r, T)
prices_at_higher_volatility = black_scholes(S, K, sigma + volatility_step, r, T)

time_step = 0.1 / 365
prices_with_less_time = black_scholes(S, K, sigma, r, T - time_step)
prices_with_more_time = black_scholes(S, K, sigma, r, T + time_step)

rate_step = 0.0001
prices_at_lower_rate = black_scholes(S, K, sigma, r - rate_step, T)
prices_at_higher_rate = black_scholes(S, K, sigma, r + rate_step, T)

for index, (label, theta, rho) in enumerate(
    (("Call", call_theta, call_rho), ("Put", put_theta, put_rho))
):
    estimated_vega = (
        prices_at_higher_volatility[index] - prices_at_lower_volatility[index]
    ) / (2 * volatility_step * 100)
    estimated_theta = (
        prices_with_less_time[index] - prices_with_more_time[index]
    ) / (2 * time_step * 365)
    estimated_rho = (
        prices_at_higher_rate[index] - prices_at_lower_rate[index]
    ) / (2 * rate_step * 100)

    print(f"{label} Vega: {vega:.4f} | Price-based estimate: {estimated_vega:.4f}")
    print(f"{label} Theta: {theta:.4f} | Price-based estimate: {estimated_theta:.4f}")
    print(f"{label} Rho: {rho:.4f} | Price-based estimate: {estimated_rho:.4f}")

print("\nStock Price and Volatility Scenarios")

for stock_price in (0.9 * S, S, 1.1 * S):
    for volatility in (0.8 * sigma, sigma, 1.2 * sigma):
        call, put = black_scholes(stock_price, K, volatility, r, T)
        print(
            f"Stock: ${stock_price:>6.2f} | Volatility: {volatility:>4.0%} | "
            f"Call: ${call:>5.2f} | Put: ${put:>5.2f}"
        )
