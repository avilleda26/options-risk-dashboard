import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from market_data import (
    fetch_daily_history,
    fetch_recent_price,
    load_history,
    normalize_symbol,
    save_history,
)


class MarketDataTests(unittest.TestCase):
    def test_symbol_normalization(self):
        self.assertEqual(normalize_symbol(" brk-b "), "BRK-B")
        with self.assertRaises(ValueError):
            normalize_symbol("SPY;DROP TABLE")

    def test_sqlite_upserts_by_symbol_and_date(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "history.sqlite3"
            self.assertTrue(load_history("SPY", database).empty)

            rows = pd.DataFrame(
                {
                    "trade_date": ["2026-12-02", "2026-12-01"],
                    "close": [102, 101],
                    "adjusted_close": [100, 99],
                    "currency": ["USD", "USD"],
                }
            )
            save_history("SPY", rows, database)
            save_history("QQQ", rows.iloc[:1], database)
            update = rows.iloc[:1].assign(close=104, adjusted_close=None, currency=None)
            save_history("SPY", update, database)

            history = load_history("spy", database)
            self.assertEqual(history["trade_date"].tolist(), ["2026-12-01", "2026-12-02"])
            self.assertEqual(history["close"].tolist(), [101, 104])
            self.assertEqual(history["adjusted_close"].tolist(), [99, 100])
            self.assertEqual(history["currency"].tolist(), ["USD", "USD"])
            self.assertEqual(load_history("QQQ", database)["close"].tolist(), [102])

    @patch("market_data.yf.Ticker")
    def test_provider_keeps_raw_price_adjusted_price_and_bar_timestamp(self, ticker):
        index = pd.date_range("2026-12-01 14:30", periods=2, freq="5min", tz="UTC")
        ticker.return_value.history.return_value = pd.DataFrame(
            {"Close": [100.0, 102.0], "Adj Close": [99.0, 101.0]}, index=index
        )
        ticker.return_value.history_metadata = {"currency": "USD"}

        history = fetch_daily_history("SPY", "1mo")
        self.assertEqual(history["close"].tolist(), [100, 102])
        self.assertEqual(history["adjusted_close"].tolist(), [99, 101])
        self.assertFalse(ticker.return_value.history.call_args.kwargs["auto_adjust"])

        recent = fetch_recent_price("SPY")
        self.assertEqual(recent.price, 102)
        self.assertEqual(recent.bar_start, index[-1])
        self.assertEqual(recent.currency, "USD")
