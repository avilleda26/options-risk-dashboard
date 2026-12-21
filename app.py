import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from market_view import render_market_data
from monte_carlo_view import render_monte_carlo
from pricing import (
    black_scholes,
    black_scholes_greeks,
    black_scholes_vega_theta_rho,
)


def price_curve(values, calls, puts, selected, title="Stock price", prefix="$", suffix=""):
    """Plot both prices while varying one input."""
    figure = go.Figure()
    for name, prices, color in (
        ("Call", calls, "#087f75"),
        ("Put", puts, "#bb5a19"),
    ):
        figure.add_scatter(
            x=values,
            y=prices,
            name=name,
            mode="lines",
            line={"color": color, "width": 3},
            hovertemplate="$%{y:,.2f}",
        )
    figure.add_vline(x=selected, line_dash="dot", line_color="#8292a5")
    figure.update_layout(
        height=335,
        margin={"l": 4, "r": 16, "t": 35, "b": 4},
        legend={"orientation": "h", "y": 1.03, "yanchor": "bottom", "x": 0},
        xaxis_title=title,
        yaxis_title="Option value",
        hovermode="x unified",
    )
    figure.update_xaxes(tickprefix=prefix, ticksuffix=suffix, hoverformat=",.2f")
    figure.update_yaxes(tickprefix="$", rangemode="tozero")
    return figure


def scenario_heatmap(spots, volatilities, values, spot, volatility, option):
    """Plot prices across stock and volatility scenarios for one option type."""
    figure = go.Figure(
        go.Heatmap(
            x=spots,
            y=volatilities * 100,
            z=values,
            colorscale="Viridis",
            colorbar={"title": "Value", "tickprefix": "$"},
            hovertemplate=(
                "Stock $%{x:,.2f}<br>Volatility %{y:.1f}%<br>"
                + option
                + " $%{z:,.2f}<extra></extra>"
            ),
        )
    )
    figure.add_scatter(
        x=[spot],
        y=[volatility * 100],
        mode="markers",
        marker={"symbol": "diamond", "size": 12, "color": "#fff", "line": {"color": "#101828", "width": 1.5}},
        hoverinfo="skip",
        showlegend=False,
    )
    figure.update_layout(
        height=390,
        margin={"l": 4, "r": 8, "t": 10, "b": 4},
        xaxis_title="Stock price",
        yaxis_title="Annual volatility",
    )
    figure.update_xaxes(tickprefix="$")
    figure.update_yaxes(ticksuffix="%")
    return figure


def greek_table(spot, strike, volatility, rate, years):
    """Format the existing Greeks with their display units."""
    call_delta, put_delta, gamma = black_scholes_greeks(spot, strike, volatility, rate, years)
    vega, call_theta, put_theta, call_rho, put_rho = black_scholes_vega_theta_rho(
        spot, strike, volatility, rate, years
    )
    table = pd.DataFrame(
        {
            "Greek": ["Delta", "Gamma", "Vega · 1 pp", "Theta · 1 day", "Rho · 1 pp"],
            "Call": [call_delta, gamma, vega, call_theta, call_rho],
            "Put": [put_delta, gamma, vega, put_theta, put_rho],
        }
    ).set_index("Greek")
    return table.style.format({"Call": "{:.4f}", "Put": "{:.4f}"})


def render_time_and_rate(spot, strike, volatility, rate, years):
    st.subheader("Time to expiry and interest rates")
    st.caption("Each chart varies one input. Dotted lines mark the selected days and rate.")
    time_column, rate_column = st.columns(2)
    days = round(years * 365)
    horizon = max(30, days)
    dates = np.unique(np.append(np.linspace(0, horizon, min(horizon, 120) + 1).round(), days))
    prices = black_scholes(spot, strike, volatility, rate, dates / 365)
    time_column.plotly_chart(
        price_curve(dates, *prices, days, "Days to expiry", prefix=""), key="expiry_curve"
    )
    rates = rate + np.linspace(-0.02, 0.02, 81)
    prices = black_scholes(spot, strike, volatility, rates, years)
    rate_column.plotly_chart(
        price_curve(rates * 100, *prices, rate * 100, "Risk-free rate", prefix="", suffix="%"),
        key="rate_curve",
    )


def render_pricing(spot, strike, volatility, rate, years):
    call, put = black_scholes(spot, strike, volatility, rate, years)

    call_column, put_column = st.columns(2)
    call_column.metric("Call price", f"${call:,.2f}", border=True)
    put_column.metric("Put price", f"${put:,.2f}", border=True)

    curve_column, risk_column = st.columns([3, 2], gap="large")
    with curve_column:
        st.subheader("Price sensitivity")
        st.caption("The dotted line marks the current stock price.")
        curve_spots = np.linspace(0.7 * spot, 1.3 * spot, 121)
        calls, puts = black_scholes(curve_spots, strike, volatility, rate, years)
        st.plotly_chart(price_curve(curve_spots, calls, puts, spot), key="price_curve")

    with risk_column:
        st.subheader("Black–Scholes Greeks")
        if volatility > 0 and years > 0:
            st.caption("Vega and Rho use a one-percentage-point (pp) move.")
            st.table(greek_table(spot, strike, volatility, rate, years))
        else:
            st.info("Greeks are available when volatility and time to expiry are both positive.")

    render_time_and_rate(spot, strike, volatility, rate, years)
    st.subheader("Stock price and volatility scenarios")
    st.caption("The diamond marks your selected inputs. Hover over a cell to see its model price.")
    option = st.radio("Option type", ("Call", "Put"), horizontal=True, key="scenario_option")
    scenario_spots = np.linspace(0.7 * spot, 1.3 * spot, 25)
    scenario_volatilities = np.linspace(max(0.0, volatility - 0.15), volatility + 0.15, 25)
    call_grid, put_grid = black_scholes(
        scenario_spots, strike, scenario_volatilities[:, None], rate, years
    )
    scenario_values = call_grid if option == "Call" else put_grid
    st.plotly_chart(
        scenario_heatmap(scenario_spots, scenario_volatilities, scenario_values, spot, volatility, option),
        key="scenario_heatmap",
    )


def main():
    st.set_page_config(page_title="Options Risk Dashboard", layout="wide")

    with st.sidebar:
        st.header("Model inputs")
        spot = st.number_input(
            "Stock price ($)", min_value=0.01, value=100.0, step=1.0, key="spot",
            on_change=st.session_state.pop, args=("spot_source", None),
        )
        if st.session_state.get("spot_source"):
            st.caption(f"Copied snapshot · {st.session_state['spot_source']}")
        strike = st.number_input("Strike price ($)", min_value=0.01, value=100.0, step=1.0, key="strike")
        volatility_pct = st.number_input(
            "Annual volatility (%)", min_value=0.0, value=25.0, step=1.0, key="volatility",
            on_change=st.session_state.pop, args=("volatility_source", None),
        )
        if st.session_state.get("volatility_source"):
            st.caption(f"Copied snapshot · {st.session_state['volatility_source']}")
        rate_pct = st.number_input(
            "Risk-free rate (%)", min_value=-100.0, max_value=100.0, value=4.0, step=0.25, key="rate"
        )
        days = st.number_input(
            "Days to expiry", min_value=0, max_value=3650, value=90, step=1, key="days"
        )

    st.title("Options Risk Dashboard")
    st.caption("Theoretical option values per share for a stock with no dividends.")
    model_inputs = (spot, strike, volatility_pct / 100, rate_pct / 100, days / 365)
    pricing_tab, simulation_tab, market_tab = st.tabs(("Pricing", "Monte Carlo", "Market data"))
    with pricing_tab:
        render_pricing(*model_inputs)
    with simulation_tab:
        render_monte_carlo(*model_inputs)
    with market_tab:
        render_market_data()


if __name__ == "__main__":
    main()
