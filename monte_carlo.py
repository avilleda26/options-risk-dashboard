"""Monte Carlo pricing under the no-dividend Black–Scholes model."""

from dataclasses import dataclass
from numbers import Integral, Real

import numpy as np


_PAYOFFS = ("european", "asian", "barrier", "lookback")
_BARRIER_TYPES = ("up-and-in", "up-and-out", "down-and-in", "down-and-out")
_NORMAL_95_QUANTILE = 1.959963984540054
_BATCH_ELEMENTS = 262_144


@dataclass(frozen=True)
class MonteCarloResult:
    price: float
    standard_error: float
    paths: int
    paying_paths: int
    deterministic: bool = False

    @property
    def confidence_interval(self) -> tuple[float, float]:
        """Approximate 95% sampling interval, bounded below by zero."""
        margin = _NORMAL_95_QUANTILE * self.standard_error
        return max(0.0, self.price - margin), self.price + margin


def _is_integer_at_least(value, minimum):
    return isinstance(value, Integral) and not isinstance(value, bool) and value >= minimum


def _extreme(prices, spot, upper):
    if upper:
        return np.maximum(spot, prices.max(axis=1))
    return np.minimum(spot, prices.min(axis=1))


def _payoffs(prices, spot, strike, payoff, option, barrier, barrier_type):
    if payoff == "asian":
        reference = prices.mean(axis=1)
    elif payoff == "lookback":
        reference = _extreme(prices, spot, upper=option == "call")
    else:
        reference = prices[:, -1]

    intrinsic = reference - strike if option == "call" else strike - reference
    payoffs = np.maximum(intrinsic, 0.0)
    if payoff == "barrier":
        upper = barrier_type.startswith("up-")
        extreme = _extreme(prices, spot, upper)
        hit = extreme >= barrier if upper else extreme <= barrier
        active = hit if barrier_type.endswith("-in") else ~hit
        payoffs = np.where(active, payoffs, 0.0)
    return payoffs


def price_monte_carlo(
    spot, strike, volatility, rate, years, *,
    payoff="european", option="call", paths=50_000, steps=64, seed=42,
    barrier=None, barrier_type=None,
) -> MonteCarloResult:
    """Estimate a discounted payoff from independent risk-neutral GBM paths.

    Rate and volatility are annual decimal inputs. The European payoff uses
    only the terminal price. Asian options use the arithmetic average of
    equally spaced future fixings through expiry. Fixed-strike lookbacks use
    the maximum for calls and minimum for puts, including the starting spot.
    Barriers also include the starting spot, count touches, and pay no rebate.
    The estimate assumes the contract starts now, before any future fixings.
    """
    inputs = (spot, strike, volatility, rate, years)
    if not all(isinstance(value, Real) and np.isfinite(float(value)) for value in inputs):
        raise ValueError("Model inputs must be finite real numbers.")
    spot, strike, volatility, rate, years = map(float, inputs)
    if spot <= 0 or strike <= 0 or volatility < 0 or years < 0:
        raise ValueError("Spot and strike must be positive. Volatility and years must be nonnegative.")
    if payoff not in _PAYOFFS or option not in ("call", "put"):
        raise ValueError("Select a supported payoff and either call or put.")
    if not _is_integer_at_least(paths, 2) or not _is_integer_at_least(steps, 1):
        raise ValueError("Use at least two paths and one observation step, in whole numbers.")
    if seed is not None and not _is_integer_at_least(seed, 0):
        raise ValueError("The seed must be a nonnegative integer or None.")
    paths, steps = int(paths), int(steps)
    if payoff == "barrier":
        if barrier_type not in _BARRIER_TYPES:
            raise ValueError("Choose an up or down barrier and whether it knocks in or out.")
        if not isinstance(barrier, Real) or not np.isfinite(float(barrier)) or barrier <= 0:
            raise ValueError("The barrier level must be a positive finite number.")
        barrier = float(barrier)
        hit_at_start = spot >= barrier if barrier_type.startswith("up-") else spot <= barrier
        if hit_at_start and barrier_type.endswith("-out"):
            return MonteCarloResult(0.0, 0.0, paths, 0, deterministic=True)
    elif barrier is not None or barrier_type is not None:
        raise ValueError("A barrier level and type apply only to barrier options.")

    observation_count = 1 if payoff == "european" or years == 0 else steps
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            discount = np.exp(-np.float64(rate) * years)
            if volatility == 0 or years == 0:
                times = np.linspace(0.0, years, observation_count + 1)[1:]
                prices = (spot * np.exp(rate * times))[None, :]
                cash_flow = _payoffs(prices, spot, strike, payoff, option, barrier, barrier_type)
                price = float(discount * cash_flow[0])
                return MonteCarloResult(price, 0.0, paths, paths if price > 0 else 0, deterministic=True)

            dt = years / observation_count
            variance = (np.float64(volatility) * np.sqrt(dt)) ** 2
            drift = rate * np.float64(dt) - 0.5 * variance
            diffusion = np.sqrt(variance)
            rng = np.random.default_rng(seed)
            discounted_payoffs = np.empty(paths)
            # Limit path-matrix memory while keeping one payoff per path.
            batch_size = max(1, _BATCH_ELEMENTS // observation_count)
            for start in range(0, paths, batch_size):
                stop = min(start + batch_size, paths)
                prices = rng.standard_normal((stop - start, observation_count))
                prices *= diffusion
                prices += drift
                np.cumsum(prices, axis=1, out=prices)
                np.exp(prices, out=prices)
                prices *= spot
                discounted_payoffs[start:stop] = discount * _payoffs(
                    prices, spot, strike, payoff, option, barrier, barrier_type
                )

            price = float(discounted_payoffs.mean())
            standard_error = float(discounted_payoffs.std(ddof=1) / np.sqrt(paths))
    except FloatingPointError as error:
        raise ValueError("The model inputs exceed the numerical range of the simulation.") from error

    return MonteCarloResult(
        price, standard_error, paths, int(np.count_nonzero(discounted_payoffs))
    )


def price_scenarios(model_inputs, simulation_inputs, spot_pct, vol_pp):
    """Replay the base simulation's seeded draws with the same observation schedule."""
    if simulation_inputs.get("seed") is None:
        raise ValueError("Use a fixed seed to compare scenarios.")
    spot, strike, volatility, rate, years = model_inputs
    new_spot = spot + spot * spot_pct / 100
    new_vol = max(0.0, volatility + vol_pp / 100)
    for label, price, vol in (
        ("Spot only", new_spot, volatility),
        ("Volatility only", spot, new_vol),
        ("Both", new_spot, new_vol),
    ):
        result = price_monte_carlo(price, strike, vol, rate, years, **simulation_inputs)
        yield label, price, vol, result
