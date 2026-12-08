import numpy as np
from scipy.stats import norm


def _d1(S, K, sigma, r, T):
    return (np.log(S / K) + (r + sigma**2 / 2) * T) / (sigma * np.sqrt(T))


def _validate_inputs(S, K, sigma, r, T, *, allow_boundary):
    if not all(np.all(np.isfinite(value)) for value in (S, K, sigma, r, T)):
        raise ValueError("Black–Scholes inputs must be finite.")
    if np.any(np.less_equal(S, 0)) or np.any(np.less_equal(K, 0)):
        raise ValueError("Stock and strike prices must be positive.")
    if np.any(np.less(sigma, 0)) or np.any(np.less(T, 0)):
        raise ValueError("Volatility and time to expiry must be nonnegative.")
    if not allow_boundary and (np.any(np.equal(sigma, 0)) or np.any(np.equal(T, 0))):
        raise ValueError("Greek formulas require positive volatility and time to expiry.")


def black_scholes(S, K, sigma, r, T):
    """Return European call and put prices for a non-dividend-paying stock."""
    _validate_inputs(S, K, sigma, r, T, allow_boundary=True)

    discounted_strike = K * np.exp(-r * T)
    at_boundary = np.logical_or(np.equal(sigma, 0), np.equal(T, 0))
    has_boundary = np.any(at_boundary)
    if has_boundary:
        intrinsic_call = np.maximum(S - discounted_strike, 0.0)
        intrinsic_put = np.maximum(discounted_strike - S, 0.0)
        # Positive placeholders keep the formula defined for mixed arrays.
        sigma = np.where(at_boundary, 1.0, sigma)
        T = np.where(at_boundary, 1.0, T)

    d1 = _d1(S, K, sigma, r, T)
    d2 = d1 - sigma * np.sqrt(T)
    call = S * norm.cdf(d1) - discounted_strike * norm.cdf(d2)
    put = discounted_strike * norm.cdf(-d2) - S * norm.cdf(-d1)

    if has_boundary:
        call = np.where(at_boundary, intrinsic_call, call)[()]
        put = np.where(at_boundary, intrinsic_put, put)[()]
    return call, put


def black_scholes_greeks(S, K, sigma, r, T):
    """Return call Delta, put Delta, and their shared Gamma."""
    _validate_inputs(S, K, sigma, r, T, allow_boundary=False)
    d1 = _d1(S, K, sigma, r, T)

    call_delta = norm.cdf(d1)
    put_delta = call_delta - 1
    gamma = norm.pdf(d1) / (S * sigma * np.sqrt(T))

    return call_delta, put_delta, gamma


def black_scholes_vega_theta_rho(S, K, sigma, r, T):
    """Return shared Vega, call and put Theta, and call and put Rho."""
    _validate_inputs(S, K, sigma, r, T, allow_boundary=False)
    sqrt_T = np.sqrt(T)
    d1 = _d1(S, K, sigma, r, T)
    d2 = d1 - sigma * sqrt_T
    discounted_strike = K * np.exp(-r * T)

    density = norm.pdf(d1)
    vega = S * density * sqrt_T / 100

    time_decay = -S * density * sigma / (2 * sqrt_T)
    call_theta = (time_decay - r * discounted_strike * norm.cdf(d2)) / 365
    put_theta = (time_decay + r * discounted_strike * norm.cdf(-d2)) / 365

    call_rho = T * discounted_strike * norm.cdf(d2) / 100
    put_rho = -T * discounted_strike * norm.cdf(-d2) / 100

    return vega, call_theta, put_theta, call_rho, put_rho
