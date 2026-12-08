"""Fetch Yahoo Finance market data and store daily prices locally."""

import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from tempfile import gettempdir

import numpy as np
import pandas as pd
import yfinance as yf


DATABASE = Path(__file__).with_name("market_history.sqlite3")
HISTORY_PERIODS = {"1 month": "1mo", "3 months": "3mo", "1 year": "1y"}
HISTORY_COLUMNS = ("trade_date", "close", "adjusted_close", "currency")

yf.set_tz_cache_location(str(Path(gettempdir()) / "options-risk-yfinance"))


class MarketDataError(RuntimeError):
    """The provider did not return the requested data."""


@dataclass(frozen=True)
class RecentPrice:
    price: float
    bar_start: pd.Timestamp
    currency: str | None


def normalize_symbol(symbol):
    symbol = symbol.strip().upper()
    if not re.fullmatch(r"[A-Z^][A-Z0-9.^=-]{0,19}", symbol):
        raise ValueError("Enter a Yahoo Finance symbol such as SPY or BRK-B.")
    return symbol


def _history(symbol, period, interval):
    try:
        ticker = yf.Ticker(normalize_symbol(symbol))
        frame = ticker.history(
            period=period, interval=interval, auto_adjust=False, actions=False, timeout=10
        )
        if frame.empty or "Close" not in frame:
            raise MarketDataError(f"Yahoo Finance returned no prices for {symbol}.")
        frame = frame.loc[np.isfinite(frame["Close"]) & (frame["Close"] > 0)].sort_index()
        if frame.empty:
            raise MarketDataError(f"Yahoo Finance returned no usable prices for {symbol}.")
        return frame, ticker.history_metadata.get("currency")
    except MarketDataError:
        raise
    except Exception as error:
        raise MarketDataError(f"Yahoo Finance could not load prices for {symbol}.") from error


def fetch_daily_history(symbol, period):
    frame, currency = _history(symbol, period, "1d")
    adjusted = frame.get("Adj Close", pd.Series(np.nan, index=frame.index))
    return pd.DataFrame(
        {
            "trade_date": frame.index.strftime("%Y-%m-%d"),
            "close": frame["Close"].to_numpy(),
            "adjusted_close": adjusted.where(np.isfinite(adjusted) & (adjusted > 0)).to_numpy(),
            "currency": currency,
        }
    )


def fetch_recent_price(symbol):
    frame, currency = _history(symbol, "5d", "5m")
    timestamp = pd.Timestamp(frame.index[-1])
    if timestamp.tzinfo is None:
        raise MarketDataError(f"Yahoo Finance returned a bar without a time zone for {symbol}.")
    return RecentPrice(float(frame["Close"].iloc[-1]), timestamp, currency)


def fetch_expirations(symbol):
    try:
        return tuple(yf.Ticker(normalize_symbol(symbol)).options)
    except Exception as error:
        raise MarketDataError(f"Yahoo Finance could not load option expirations for {symbol}.") from error


def fetch_option_chain(symbol, expiration):
    try:
        chain = yf.Ticker(normalize_symbol(symbol)).option_chain(expiration)
        return chain.calls, chain.puts
    except Exception as error:
        raise MarketDataError(f"Yahoo Finance could not load the {expiration} chain for {symbol}.") from error


def save_history(symbol, history, database=DATABASE):
    symbol = normalize_symbol(symbol)
    rows = [
        (symbol, day, float(close), None if pd.isna(adjusted) else float(adjusted), currency)
        for day, close, adjusted, currency in history.loc[:, list(HISTORY_COLUMNS)].itertuples(
            index=False, name=None
        )
    ]
    with closing(sqlite3.connect(database, timeout=5)) as connection, connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_prices (
                symbol TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                close REAL NOT NULL,
                adjusted_close REAL,
                currency TEXT,
                PRIMARY KEY (symbol, trade_date)
            )
            """
        )
        connection.executemany(
            """
            INSERT INTO daily_prices (symbol, trade_date, close, adjusted_close, currency)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (symbol, trade_date) DO UPDATE SET
                close = excluded.close,
                adjusted_close = COALESCE(excluded.adjusted_close, daily_prices.adjusted_close),
                currency = COALESCE(excluded.currency, daily_prices.currency)
            """,
            rows,
        )


def load_history(symbol, database=DATABASE):
    symbol = normalize_symbol(symbol)
    if not Path(database).is_file():
        return pd.DataFrame(columns=HISTORY_COLUMNS)

    with closing(sqlite3.connect(database, timeout=5)) as connection:
        has_table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'daily_prices'"
        ).fetchone()
        if not has_table:
            return pd.DataFrame(columns=HISTORY_COLUMNS)
        return pd.read_sql_query(
            """
            SELECT trade_date, close, adjusted_close, currency
            FROM daily_prices
            WHERE symbol = ?
            ORDER BY trade_date
            """,
            connection,
            params=(symbol,),
        )
