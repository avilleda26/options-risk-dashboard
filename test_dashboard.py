"""Offline Streamlit checks against the real app, isolated from local history."""

import atexit
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import app_test

from market_data import MarketDataError, RecentPrice


# Streamlit allocates a shared temp directory on import, even for from_file.
# Close it explicitly so Python's implicit cleanup doesn't warn under -W error.
if hasattr(app_test, "TMP_DIR"):
    atexit.register(app_test.TMP_DIR.cleanup)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("market_view.load_history", return_value=pd.DataFrame()))
        self.app = app_test.AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=15)
        self.app.run()
        self.check_page()

    def check_page(self):
        self.assertFalse(self.app.exception, self.app.exception)
        self.assertFalse(self.app.error, self.app.error)
        self.assertEqual([tab.label for tab in self.app.tabs], ["Pricing", "Monte Carlo", "Market data"])
        return {m.label: m.value for m in self.app.tabs[1].metric}

    def test_pricing_and_simulation(self):
        app = self.app
        pricing = app.tabs[0]
        self.assertEqual([m.value for m in pricing.metric], ["$5.43", "$4.45"])
        self.assertEqual(len(pricing.table[0].value), 5)
        self.assertEqual(len(pricing.get("plotly_chart")), 4)
        app.button(key="mc_run").click().run()
        metrics = self.check_page()
        self.assertEqual(metrics["Black–Scholes benchmark"], "$5.4313")
        self.assertEqual(metrics["Price per share"], "$5.4352")
        self.assertIn("Standard error", metrics)
        self.assertIn("Approx. 95% interval", metrics)

        app.number_input(key="spot").set_value(105.0).run()
        self.assertFalse(self.check_page())
        self.assertNotEqual(app.tabs[0].metric[0].value, "$5.43")
        self.assertTrue(any("Inputs changed" in c.value for c in app.tabs[1].caption))

    def test_barrier_scenarios(self):
        app = self.app
        app.selectbox(key="mc_payoff").select("barrier").run()
        app.button(key="mc_run").click().run()
        metrics = self.check_page()
        self.assertNotIn("Black–Scholes benchmark", metrics)
        app.button(key="mc_compare").click().run()
        self.check_page()
        table = app.tabs[1].table[0].value
        self.assertEqual(list(table.index), ["Spot only", "Volatility only", "Both"])
        row = table.loc["Volatility only"]
        self.assertEqual("$" + row["Base ($/share)"], metrics["Price per share"])
        self.assertLess(float(row["Change ($/share)"]), 0)
        app.number_input(key="mc_vol_pp").set_value(0.0).run()
        self.assertFalse(app.tabs[1].table)
        app.button(key="mc_compare").click().run()
        self.check_page()
        self.assertEqual(float(app.tabs[1].table[0].value.loc["Volatility only", "Change ($/share)"]), 0)

    @patch("market_view.fetch_recent_price")
    def test_failed_quote_refresh_blocks_copy_until_recovery(self, fetch):
        now = pd.Timestamp.now(tz="UTC")
        fetch.side_effect = [
            RecentPrice(101, now - pd.Timedelta(minutes=85), "USD"),
            MarketDataError("Provider unavailable."),
            RecentPrice(102, now, "USD"),
        ]
        app = self.app

        def button(label):
            return next(b for b in app.button if b.label == label)

        button("Fetch recent price").click().run()
        self.assertFalse(button("Use price in calculator").disabled)
        button("Fetch recent price").click().run()
        self.assertTrue(button("Use price in calculator").disabled)
        app.text_input[0].set_value("QQQ").run()
        self.assertFalse(app.tabs[2].metric)
        self.assertFalse(app.warning)
        app.text_input[0].set_value("SPY").run()
        self.assertIn("Refresh failed", app.warning[0].value)
        self.assertIn("stale", app.tabs[2].metric[0].label)
        self.assertTrue(any("Bar age at page update: 1h" in c.value for c in app.caption))
        self.assertTrue(button("Use price in calculator").disabled)

        button("Fetch recent price").click().run()
        self.assertFalse(app.warning)
        self.assertFalse(button("Use price in calculator").disabled)
        button("Use price in calculator").click().run()
        self.assertEqual(app.session_state["spot"], 102)
        self.assertIn("SPY", app.session_state["spot_source"])
        self.assertFalse(app.exception)
