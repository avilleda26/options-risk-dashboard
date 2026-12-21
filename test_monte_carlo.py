import unittest
from math import exp, log
from unittest.mock import patch

import numpy as np

from monte_carlo import _payoffs, price_monte_carlo, price_scenarios
from pricing import black_scholes


class MonteCarloTests(unittest.TestCase):
    def test_european_matches_black_scholes_within_sampling_error(self):
        inputs = (100, 105, 0.27, -0.01, 0.75)
        for side, benchmark in zip(("call", "put"), black_scholes(*inputs)):
            with self.subTest(side=side):
                result = price_monte_carlo(*inputs, option=side, paths=80_000, seed=84)
                self.assertGreater(result.standard_error, 0)
                self.assertLess(abs(result.price - benchmark), 4 * result.standard_error)

    def test_seed_and_confidence_interval_are_reproducible(self):
        settings = dict(payoff="asian", paths=12_000, steps=32, seed=17)
        inputs = (100, 100, 0.25, 0.04, 1)
        result = price_monte_carlo(*inputs, **settings)
        self.assertEqual(result, price_monte_carlo(*inputs, **settings))
        lower, upper = result.confidence_interval
        self.assertAlmostEqual(result.price - lower, 1.959963984540054 * result.standard_error)
        self.assertAlmostEqual(upper - result.price, result.price - lower)

    def test_arithmetic_asian_excludes_spot_and_includes_expiry(self):
        # Fixings are 200 and 400, giving an average of 300. Discount by 1/4.
        for side, strike in (("call", 250), ("put", 350)):
            with self.subTest(side=side):
                result = price_monte_carlo(
                    100, strike, 0, log(4), 1, payoff="asian", option=side, paths=2, steps=2
                )
                self.assertAlmostEqual(result.price, 12.5)
                self.assertEqual(result.standard_error, 0.0)

    def test_single_asian_fixing_equals_european_on_each_path(self):
        inputs = (100, 110, 0.25, 0.04, 1)
        settings = dict(paths=2_000, steps=1, seed=3, option="put")
        self.assertEqual(
            price_monte_carlo(*inputs, payoff="asian", **settings),
            price_monte_carlo(*inputs, payoff="european", **settings),
        )

    def test_fixed_strike_lookback_includes_inception_and_expiry(self):
        cases = (
            ("call", 80, -log(4), 80),  # Maximum is the starting spot, 100.
            ("put", 120, log(4), 5),    # Minimum is the starting spot, 100.
            ("call", 200, log(4), 50),  # Maximum is the final price, 400.
            ("put", 50, -log(4), 100),  # Minimum is the final price, 25.
        )
        for side, strike, rate, expected in cases:
            with self.subTest(side=side, rate=rate):
                result = price_monte_carlo(
                    100, strike, 0, rate, 1, payoff="lookback", option=side, paths=2, steps=2
                )
                self.assertAlmostEqual(result.price, expected)

    def test_barrier_in_out_parity_uses_the_same_terminal_paths(self):
        inputs = (100, 100, 0.25, 0.04, 1)
        for direction, level, side in (("up", 115, "call"), ("down", 85, "put")):
            settings = dict(paths=12_000, steps=1, seed=22, option=side)
            vanilla = price_monte_carlo(*inputs, **settings)
            with self.subTest(direction=direction):
                knocked_in = price_monte_carlo(
                    *inputs, payoff="barrier", barrier=level, barrier_type=f"{direction}-and-in",
                    **settings,
                )
                knocked_out = price_monte_carlo(
                    *inputs, payoff="barrier", barrier=level, barrier_type=f"{direction}-and-out",
                    **settings,
                )
                self.assertGreater(knocked_in.price, 0)
                self.assertGreater(knocked_out.price, 0)
                self.assertAlmostEqual(knocked_in.price + knocked_out.price, vanilla.price)
                self.assertEqual(knocked_in.paying_paths + knocked_out.paying_paths, vanilla.paying_paths)

    def test_barrier_parity_on_individual_paths(self):
        # Touch, cross, or miss the barrier, then finish inside it in all cases.
        for direction, level, side, paths in (
            ("up", 120, "call", [[120, 105], [125, 110], [115, 115]]),
            ("down", 80, "put", [[80, 95], [75, 90], [85, 85]]),
        ):
            with self.subTest(direction=direction):
                inputs = (np.array(paths, dtype=float), 100, 100)
                vanilla = _payoffs(*inputs, "european", side, None, None)
                knock_in = _payoffs(*inputs, "barrier", side, level, f"{direction}-and-in")
                knock_out = _payoffs(*inputs, "barrier", side, level, f"{direction}-and-out")
                np.testing.assert_array_equal(knock_in, [5, 10, 0])
                np.testing.assert_array_equal(knock_out, [0, 0, 15])
                np.testing.assert_array_equal(knock_in + knock_out, vanilla)

    def test_barrier_touch_at_inception_counts_for_both_directions(self):
        inputs = (100, 90, 0.25, 0.04, 0)
        for direction in ("up", "down"):
            for activation, expected in (("in", 10.0), ("out", 0.0)):
                with self.subTest(direction=direction, activation=activation):
                    result = price_monte_carlo(
                        *inputs, payoff="barrier", barrier=100,
                        barrier_type=f"{direction}-and-{activation}", paths=2,
                    )
                    self.assertEqual(result.price, expected)
                    self.assertEqual(result.confidence_interval, (expected, expected))

    @patch("monte_carlo.np.random.default_rng")
    def test_interior_observations_change_barrier_and_lookback_payoffs(self, rng):
        # With zero log drift and unit diffusion, the chosen shocks give 120, 90, 100.
        shocks = np.log([1.2, 0.75, 100 / 90])
        rng.return_value.standard_normal.side_effect = lambda shape: np.tile(shocks, (shape[0], 1))
        inputs = (100, 95, 1, 0.5, 3)
        settings = dict(paths=2, steps=3)
        discount = exp(-1.5)
        cases = (
            ({"payoff": "lookback"}, 25),
            ({"payoff": "lookback", "option": "put"}, 5),
            ({"payoff": "barrier", "barrier": 115, "barrier_type": "up-and-in"}, 5),
            ({"payoff": "barrier", "barrier": 95, "barrier_type": "down-and-out"}, 0),
        )
        for contract, expected in cases:
            with self.subTest(contract=contract):
                result = price_monte_carlo(*inputs, **settings, **contract)
                self.assertAlmostEqual(result.price, expected * discount)

    def test_expired_contracts_return_payoff_with_zero_standard_error(self):
        for payoff in ("european", "asian", "lookback"):
            with self.subTest(payoff=payoff):
                result = price_monte_carlo(100, 120, 0.3, 0.04, 0, payoff=payoff, option="put")
                self.assertEqual(result.price, 20.0)
                self.assertEqual(result.standard_error, 0.0)

    def test_invalid_simulation_and_contract_settings_are_rejected(self):
        bad_settings = (
            {"paths": 1}, {"paths": 100.5}, {"steps": True}, {"steps": 0}, {"seed": -1},
            {"payoff": "unknown"}, {"option": "unknown"}, {"payoff": "barrier"},
            {"barrier": 100, "barrier_type": "up-and-out"},
            {"payoff": "barrier", "barrier": 0, "barrier_type": "up-and-out"},
        )
        for settings in bad_settings:
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                price_monte_carlo(100, 100, 0.25, 0.04, 1, **settings)
        for inputs in ((0, 100, 0.25, 0.04, 1), (100, 100, 0.25, float("inf"), 1)):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                price_monte_carlo(*inputs)


class ScenarioTests(unittest.TestCase):
    def test_shocks_replay_base_draws_and_preserve_contract(self):
        inputs = (80, 85, 0.25, 0.04, 0.5)
        settings = dict(payoff="asian", option="put", steps=12, paths=1000, seed=17)
        base = price_monte_carlo(*inputs, **settings)
        for _, _, _, result in price_scenarios(inputs, settings, 0, 0):
            self.assertEqual(result, base)

        expected = [(84, 0.25), (80, 0.30), (84, 0.30)]
        scenarios = list(price_scenarios(inputs, settings, 5, 5))
        self.assertEqual([(s, v) for _, s, v, _ in scenarios], expected)
        for _, spot, vol, result in scenarios:
            self.assertEqual(result, price_monte_carlo(spot, 85, vol, 0.04, 0.5, **settings))
        with self.assertRaises(ValueError):
            list(price_scenarios(inputs, dict(settings, seed=None), 5, 5))

    def test_spot_shock_touches_fixed_knockout_barrier(self):
        inputs = (100, 90, 0.2, 0, 1)
        settings = dict(payoff="barrier", barrier_type="up-and-out", barrier=120,
                        steps=8, paths=1000, seed=17)
        spot, vol, both = price_scenarios(inputs, settings, 20, 5)
        self.assertGreater(vol[3].price, 0)
        for _, _, _, result in (spot, both):
            self.assertTrue(result.deterministic)
            self.assertEqual(result.price, 0)

    def test_volatility_floor_and_expiration(self):
        settings = dict(payoff="lookback", option="put", steps=8, paths=1000, seed=17)
        inputs = (100, 110, 0.2, 0, 1)
        _, vol, both = price_scenarios(inputs, settings, -5, -30)
        for (_, _, volatility, result), expected in ((vol, 10), (both, 15)):
            self.assertEqual(volatility, 0)
            self.assertEqual(result.price, expected)
            self.assertEqual(result.standard_error, 0)

        expired = price_scenarios((100, 110, 0.2, 0, 0), settings, -5, 5)
        self.assertEqual([result.price for _, _, _, result in expired], [15, 10, 15])
