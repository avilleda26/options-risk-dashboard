import unittest
from math import exp, log

import numpy as np

from pricing import (
    black_scholes,
    black_scholes_greeks,
    black_scholes_vega_theta_rho,
)


class PricingTests(unittest.TestCase):
    def test_reference_prices(self):
        cases = (
            ((100, 100, 0.25, 0.04, 90 / 365), (5.4312814061, 4.4498280365)),
            ((100, 100, 0.20, 0.05, 1), (10.4505835722, 5.5735260223)),
        )
        for inputs, expected in cases:
            with self.subTest(inputs=inputs):
                call, put = black_scholes(*inputs)
                self.assertAlmostEqual(call, expected[0], places=9)
                self.assertAlmostEqual(put, expected[1], places=9)

    def test_put_call_parity(self):
        for spot, rate in ((80, 0.04), (100, 0.0), (120, -0.01)):
            with self.subTest(spot=spot, rate=rate):
                call, put = black_scholes(spot, 105, 0.25, rate, 0.5)
                discounted_strike = 105 * exp(-rate * 0.5)
                self.assertAlmostEqual(call - put, spot - discounted_strike, places=10)
                self.assertGreaterEqual(call, max(spot - discounted_strike, 0))
                self.assertGreaterEqual(put, max(discounted_strike - spot, 0))

    def test_expiration_values_equal_intrinsic_payoffs(self):
        for spot, expected in ((90, (0, 10)), (100, (0, 0)), (110, (10, 0))):
            with self.subTest(spot=spot):
                self.assertEqual(black_scholes(spot, 100, 0.25, 0.04, 0), expected)

    def test_zero_volatility_values_equal_discounted_payoffs(self):
        # At this rate the present value of the $100 strike is $80.
        for spot, expected in ((70, (0, 10)), (80, (0, 0)), (90, (10, 0))):
            with self.subTest(spot=spot):
                call, put = black_scholes(spot, 100, 0, log(1.25), 1)
                self.assertAlmostEqual(call, expected[0], places=12)
                self.assertAlmostEqual(put, expected[1], places=12)

    def test_broadcast_prices_include_regular_and_boundary_cases(self):
        spots = np.array([[90], [110]])
        years = np.array([0, 1])
        calls, puts = black_scholes(spots, 100, 0.25, 0.04, years)
        expected = [
            [black_scholes(spot, 100, 0.25, 0.04, year) for year in years]
            for spot in (90, 110)
        ]
        np.testing.assert_allclose(np.stack((calls, puts), axis=-1), expected)

    def test_invalid_inputs_raise(self):
        valid = (100, 100, 0.25, 0.04, 0.5)
        for pricer in (black_scholes, black_scholes_greeks, black_scholes_vega_theta_rho):
            for index, value in ((0, 0), (1, -1), (2, -0.25), (3, float("nan")), (4, -1)):
                with self.subTest(pricer=pricer.__name__, index=index, value=value):
                    inputs = list(valid)
                    inputs[index] = value
                    with self.assertRaises(ValueError):
                        pricer(*inputs)


class GreeksTests(unittest.TestCase):
    def test_greek_formulas_require_positive_time_and_volatility(self):
        for greeks in (black_scholes_greeks, black_scholes_vega_theta_rho):
            for volatility, years in ((0, 0.5), (0.25, 0)):
                with self.subTest(greeks=greeks.__name__, volatility=volatility, years=years):
                    with self.assertRaises(ValueError):
                        greeks(100, 100, volatility, 0.04, years)

    def test_greeks_match_price_differences(self):
        cases = ((90, 0.20, 0.04), (100, 0.25, 0.04), (110, 0.30, -0.01))
        for spot, volatility, rate in cases:
            inputs = (spot, 100, volatility, rate, 90 / 365)
            call_delta, put_delta, gamma = black_scholes_greeks(*inputs)
            vega, call_theta, put_theta, call_rho, put_rho = black_scholes_vega_theta_rho(*inputs)
            checks = (
                ("Delta", 0, 0.01, 1, (call_delta, put_delta)),
                ("Gamma", 0, 0.01, 1, (gamma, gamma)),
                ("Vega", 2, 0.0001, 0.01, (vega, vega)),
                ("Theta", 4, 0.01 / 365, -1 / 365, (call_theta, put_theta)),
                ("Rho", 3, 0.00001, 0.01, (call_rho, put_rho)),
            )
            for name, index, step, scale, expected in checks:
                low, high = list(inputs), list(inputs)
                low[index] -= step
                high[index] += step
                prices_down = black_scholes(*low)
                prices_at = black_scholes(*inputs)
                prices_up = black_scholes(*high)

                for option, (down, at, up, formula) in enumerate(
                    zip(prices_down, prices_at, prices_up, expected)
                ):
                    with self.subTest(spot=spot, greek=name, option=("call", "put")[option]):
                        if name == "Gamma":
                            estimate = (up - 2 * at + down) / step**2
                        else:
                            estimate = (up - down) / (2 * step) * scale
                        self.assertAlmostEqual(estimate, formula, delta=1e-6)
