"""Streamlit controls for the Monte Carlo pricer."""

import pandas as pd
import streamlit as st

from monte_carlo import price_monte_carlo, price_scenarios
from pricing import black_scholes


_PAYOFF_LABELS = {
    "european": "European",
    "asian": "Asian (arithmetic average)",
    "barrier": "Barrier",
    "lookback": "Lookback (fixed strike)",
}
_OBSERVATION_NOTES = {
    "asian": "Averages the future fixing prices through expiration. Today's spot is excluded.",
    "barrier": "Checks for a touch at today's spot and each observation through expiration. No rebate is paid.",
    "lookback": "Uses the highest observed price for calls and the lowest for puts, including today's spot.",
}


def render_scenarios(model_inputs, simulation_inputs, base):
    st.subheader("Spot and volatility shocks")
    st.caption(
        "Spot moves by a relative percentage. Volatility moves by percentage points, "
        "with a floor of 0%. Each simulation reuses the same random draws and contract terms."
    )
    left, right = st.columns(2)
    spot_pct = left.number_input("Spot change (%)", -99.0, 100.0, 5.0, step=1.0, key="mc_spot_pct")
    vol_pp = right.number_input("Volatility change (pp)", value=5.0, step=1.0, key="mc_vol_pp")
    shocks = (spot_pct, vol_pp)
    if st.button("Compare scenarios", key="mc_compare"):
        try:
            scenarios = list(price_scenarios(model_inputs, simulation_inputs, *shocks))
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state["mc_scenarios"] = (shocks, scenarios)

    saved = st.session_state.get("mc_scenarios")
    if saved is None:
        return
    if saved[0] != shocks:
        st.caption("Shocks changed. Compare scenarios again to update the table.")
        return

    rows = []
    for label, spot, vol, result in saved[1]:
        change = result.price - base.price
        rows.append({
            "Scenario": label,
            "Spot": f"${spot:,.2f}",
            "Volatility": f"{vol:.2%}",
            "Base ($/share)": f"{base.price:,.4f}",
            "Shocked ($/share)": f"{result.price:,.4f}",
            "Change ($/share)": f"{change:+,.4f}",
        })
        if not result.deterministic and result.paying_paths == 0:
            st.warning(f"{label} — no sampled paths paid out. Rare payoffs may be missed.")
    st.table(pd.DataFrame(rows).set_index("Scenario"))


def render_monte_carlo(spot, strike, volatility, rate, years):
    st.subheader("Simulated option value")
    st.caption("Uses the spot, strike, volatility, rate, and expiry from Model inputs.")
    contract_column, simulation_column = st.columns(2)
    with contract_column:
        payoff = st.selectbox(
            "Payoff", tuple(_PAYOFF_LABELS), format_func=_PAYOFF_LABELS.get, key="mc_payoff"
        )
        option = st.radio(
            "Option side", ("call", "put"), format_func=str.title, horizontal=True, key="mc_option"
        )
        barrier_type = None
        barrier = None
        if payoff == "barrier":
            barrier_type = st.selectbox(
                "Barrier type",
                ("up-and-out", "up-and-in", "down-and-out", "down-and-in"),
                format_func=lambda value: value.replace("-", " ").capitalize(),
                key="mc_barrier_type",
            )
            default_barrier = spot * (1.2 if barrier_type.startswith("up-") else 0.8)
            barrier = st.number_input(
                "Barrier level ($)", min_value=0.01, value=max(0.01, round(default_barrier, 2)),
                step=0.01, key=f"mc_{barrier_type.split('-')[0]}_barrier",
            )

    with simulation_column:
        paths = st.number_input(
            "Simulated paths", min_value=1_000, max_value=250_000,
            value=50_000, step=1_000, key="mc_paths",
        )
        steps = 1
        if payoff != "european":
            steps = st.number_input(
                "Observations through expiration", min_value=1, max_value=365,
                value=64, step=1, key="mc_steps",
            )
        seed = st.number_input(
            "Random seed", min_value=0, max_value=2**32 - 1, value=42, step=1, key="mc_seed"
        )

    if payoff in _OBSERVATION_NOTES:
        st.caption(_OBSERVATION_NOTES[payoff])

    model_inputs = (spot, strike, volatility, rate, years)
    simulation_inputs = {
        "payoff": payoff,
        "option": option,
        "paths": paths,
        "steps": steps,
        "seed": seed,
        "barrier": barrier,
        "barrier_type": barrier_type,
    }
    if st.button("Run simulation", type="primary", key="mc_run"):
        st.session_state.pop("mc_result", None)
        st.session_state.pop("mc_scenarios", None)
        try:
            result = price_monte_carlo(*model_inputs, **simulation_inputs)
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state["mc_result"] = (model_inputs, simulation_inputs, result)

    saved = st.session_state.get("mc_result")
    if saved is None:
        return
    if saved[:2] != (model_inputs, simulation_inputs):
        st.caption("Inputs changed. Run the simulation to refresh the estimate.")
        return

    result = saved[2]
    lower, upper = result.confidence_interval
    price_column, error_column, interval_column = st.columns(3)
    price_column.metric("Price per share", f"${result.price:,.4f}")
    error_column.metric("Standard error", f"${result.standard_error:,.4f}")
    interval_column.metric("Approx. 95% interval", f"${lower:,.4f} to ${upper:,.4f}")
    if result.deterministic:
        st.caption("The payoff is determined by the current inputs.")
    elif result.paying_paths == 0:
        st.warning("No sampled paths paid out. The zero-width interval can miss rare positive payoffs.")
    elif payoff in ("barrier", "lookback"):
        st.caption("The interval measures sampling error for the selected observation schedule.")

    if payoff == "european":
        call, put = black_scholes(*model_inputs)
        benchmark = call if option == "call" else put
        difference = result.price - benchmark
        st.metric(
            "Black–Scholes benchmark",
            f"${benchmark:,.4f}",
            delta=f"{difference:+.4f} estimate minus benchmark",
            delta_color="off",
        )
    else:
        render_scenarios(model_inputs, simulation_inputs, result)
