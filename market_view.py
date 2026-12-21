"""Streamlit controls for Yahoo Finance data and locally saved history."""

import sqlite3

import numpy as np
import pandas as pd
import streamlit as st

from market_data import (
    HISTORY_PERIODS,
    MarketDataError,
    fetch_daily_history,
    fetch_expirations,
    fetch_option_chain,
    fetch_recent_price,
    load_history,
    normalize_symbol,
    save_history,
)


CHAIN_COLUMNS = {
    "contractSymbol": "Contract",
    "strike": "Strike",
    "bid": "Bid",
    "ask": "Ask",
    "lastPrice": "Last",
    "impliedVolatility": "IV (%)",
    "volume": "Volume",
    "openInterest": "Open interest",
    "lastTradeDate": "Last trade (UTC)",
}


def _set_pricing_input(key, value, source):
    st.session_state[key] = float(value)
    st.session_state[f"{key}_source"] = source


def _utc_timestamp():
    return pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M:%S UTC")


def _bar_age(start):
    elapsed = pd.Timestamp.now(tz="UTC") - start
    if elapsed.total_seconds() < 0:
        return "Bar time is in the future"
    hours, minutes = divmod(int(elapsed.total_seconds() // 60), 60)
    return f"Bar age at page update: {hours}h {minutes}m"


def _render_prices(symbol, period):
    history_controls, quote_controls = st.columns(2)
    with history_controls:
        if st.button("Download daily prices"):
            try:
                history = fetch_daily_history(symbol, HISTORY_PERIODS[period])
                save_history(symbol, history)
                st.success(f"Saved {len(history)} daily bars for {symbol}.")
            except (MarketDataError, sqlite3.Error) as error:
                st.warning(str(error))

    with quote_controls:
        if st.button("Fetch recent price"):
            try:
                quote = fetch_recent_price(symbol)
                st.session_state["market_quote_snapshot"] = (symbol, quote, _utc_timestamp())
                st.session_state.pop("market_quote_failure", None)
            except MarketDataError as error:
                previous = st.session_state.get("market_quote_snapshot")
                if previous and previous[0] == symbol:
                    st.session_state["market_quote_failure"] = f"{_utc_timestamp()} · {error}"
                else:
                    st.warning(str(error))

    try:
        history = load_history(symbol)
    except sqlite3.Error:
        st.warning("Could not read the local SQLite history.")
        history = pd.DataFrame()

    recent = st.session_state.get("market_quote_snapshot")
    quote = recent[1] if recent and recent[0] == symbol else None
    failure = st.session_state.get("market_quote_failure") if quote else None
    if quote is not None:
        timestamp = quote.bar_start.strftime("%b %d, %Y %H:%M %Z")
        currency = quote.currency or "currency unavailable"
        if failure:
            st.warning(f"Refresh failed at {failure} The previous quote is stale. "
                       "Fetch successfully before copying it again.")
        label = "Previous 5-minute price (stale)" if failure else "Latest available 5-minute price"
        st.metric(label, f"{quote.price:,.2f} {currency}")
        source = f"{symbol} · Yahoo Finance · Bar began {timestamp}"
        st.caption(f"{source} · {_bar_age(quote.bar_start)} · Fetched {recent[2]} · May be delayed")
        price, price_currency = quote.price, quote.currency
    elif not history.empty:
        last = history.iloc[-1]
        currency = last["currency"] or "currency unavailable"
        st.metric("Latest saved daily price", f"{last['close']:,.2f} {currency}")
        source = f"{symbol} · Yahoo Finance via SQLite · Daily close {last['trade_date']}"
        st.caption(source)
        price, price_currency = last["close"], last["currency"]
    else:
        price, price_currency = None, None

    if price_currency == "USD" and st.button(
        "Use price in calculator", disabled=bool(failure),
        on_click=_set_pricing_input, args=("spot", price, source)
    ):
        st.success("Stock price updated. Open the Pricing tab to see the new values.")

    st.subheader("Saved price history")
    if history.empty:
        st.caption(f"No daily prices saved for {symbol}. Use Download daily prices to add them.")
        return

    st.caption(
        f"{len(history)} SQLite rows · {history['trade_date'].iloc[0]} to "
        f"{history['trade_date'].iloc[-1]} · Yahoo Finance"
    )
    chart = history.assign(Date=pd.to_datetime(history["trade_date"])).rename(columns={"close": "Close"})
    st.line_chart(chart, x="Date", y="Close", x_label="Trading date", y_label="Daily price")

    adjusted_prices = pd.to_numeric(history["adjusted_close"]).tail(22)
    if len(adjusted_prices) == 22 and adjusted_prices.notna().all():
        daily_returns = np.log(adjusted_prices).diff().dropna()
        volatility = float(daily_returns.std() * np.sqrt(252) * 100)
        st.metric("Annualized realized volatility", f"{volatility:.2f}%")
        st.caption("Historical realized volatility uses 21 adjusted daily log returns, "
                   "annualized over 252 sessions. The option chain shows contract-specific implied volatility.")
        if st.button(
            "Use volatility in calculator",
            on_click=_set_pricing_input,
            args=("volatility", volatility,
                  f"{symbol} · Yahoo Finance · 21-return realized volatility through {history['trade_date'].iloc[-1]}"),
        ):
            st.success("Volatility updated. Open the Pricing tab to see the new values.")


def _render_contracts(contracts):
    if contracts is None or contracts.empty:
        st.caption("Yahoo Finance returned no contracts for this side.")
        return
    table = contracts.reindex(columns=CHAIN_COLUMNS).sort_values("strike").copy()
    table["impliedVolatility"] *= 100
    table["lastTradeDate"] = pd.to_datetime(table["lastTradeDate"], utc=True).dt.strftime("%Y-%m-%d %H:%M")
    st.dataframe(
        table.rename(columns=CHAIN_COLUMNS),
        hide_index=True,
        column_config={"IV (%)": st.column_config.NumberColumn(format="%.2f")},
    )


def _render_option_chain(symbol):
    st.subheader("Options chain")
    st.caption("Yahoo Finance quotes may be delayed. IV is the implied volatility of each listed contract. "
               "Last trade times are shown in UTC.")
    if st.button("Find option expirations"):
        try:
            expirations = fetch_expirations(symbol)
            st.session_state["market_expirations"] = (symbol, expirations)
        except MarketDataError as error:
            st.warning(str(error))

    selected = st.session_state.get("market_expirations")
    if not selected or selected[0] != symbol:
        return
    if not selected[1]:
        st.caption(f"Yahoo Finance returned no listed expirations for {symbol}.")
        return

    expiration = st.selectbox("Expiration date", selected[1], key=f"market_expiration_{symbol}")
    if st.button("Load option chain"):
        st.session_state.pop("market_chain_snapshot", None)
        try:
            calls, puts = fetch_option_chain(symbol, expiration)
            st.session_state["market_chain_snapshot"] = (symbol, expiration, calls, puts, _utc_timestamp())
        except MarketDataError as error:
            st.warning(str(error))

    chain = st.session_state.get("market_chain_snapshot")
    if chain and chain[:2] == (symbol, expiration):
        st.caption(f"{symbol} · Yahoo Finance · Chain fetched {chain[4]}")
        side = st.radio("Contracts", ("Calls", "Puts"), horizontal=True)
        _render_contracts(chain[2] if side == "Calls" else chain[3])


def render_market_data():
    st.caption("Yahoo Finance via yfinance · On demand, potentially delayed. Prices do not update automatically.")
    symbol_column, period_column = st.columns(2)
    with symbol_column:
        raw_symbol = st.text_input("Ticker symbol", "SPY")
    with period_column:
        period = st.selectbox("Daily history to download", tuple(HISTORY_PERIODS), index=1)
    try:
        symbol = normalize_symbol(raw_symbol)
    except ValueError as error:
        st.caption(str(error))
        return

    _render_prices(symbol, period)
    _render_option_chain(symbol)
