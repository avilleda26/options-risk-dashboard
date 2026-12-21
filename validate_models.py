"""Run the dashboard's reproducible pricing comparisons offline."""

from monte_carlo import price_monte_carlo
from pricing import black_scholes


def model_inputs(strike=100, days=90):
    return 100, strike, 0.25, 0.04, days / 365


def compare_europeans():
    print("European prices per share, 50,000 paths, seed 42")
    print("Days  Strike  Side   Black-Scholes       MC       SE   Error/SE")
    worst = 0
    for days in (30, 90, 365):
        for strike in (90, 100, 110):
            inputs = model_inputs(strike, days)
            for side, benchmark in zip(("call", "put"), black_scholes(*inputs)):
                result = price_monte_carlo(*inputs, option=side, paths=50_000, seed=42)
                error = (result.price - benchmark) / result.standard_error
                worst = max(worst, abs(error))
                print(f"{days:4}  {strike:6}  {side:4}  {benchmark:13.4f}  "
                      f"{result.price:7.4f}  {result.standard_error:7.4f}  {error:+9.3f}")
    print(f"Largest absolute error: {worst:.3f} SE")
    if worst >= 4:
        raise AssertionError("European estimate outside the four-standard-error test tolerance")


def show_convergence():
    inputs = model_inputs()
    print(f"\n90-day European call, seed 42, Black-Scholes {black_scholes(*inputs)[0]:.4f}")
    print("  Paths    Price       SE   Approx. 95% interval")
    for paths in (5_000, 50_000, 200_000):
        result = price_monte_carlo(*inputs, paths=paths, seed=42)
        lower, upper = result.confidence_interval
        print(f"{paths:7,}  {result.price:7.4f}  {result.standard_error:7.4f}   "
              f"[{lower:.4f}, {upper:.4f}]")


def compare_monitoring():
    print("\n90-day fixed-strike lookback call, 50,000 paths, spot included")
    print("Future observations    Price       SE")
    # Separate streams because different step counts consume different draws.
    for steps, seed in ((3, 43), (18, 44), (90, 45)):
        result = price_monte_carlo(
            *model_inputs(), payoff="lookback", steps=steps, paths=50_000, seed=seed
        )
        print(f"{steps:19}  {result.price:7.4f}  {result.standard_error:7.4f}")


if __name__ == "__main__":
    compare_europeans()
    show_convergence()
    compare_monitoring()
