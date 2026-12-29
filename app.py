import streamlit as st
import pandas as pd
from datetime import datetime, timezone
from engine import (
    DEFAULT_ASSETS, load_market_data, build_signal, PaperBroker,
    load_state, save_state, run_cycle, performance_summary
)

st.set_page_config(page_title="AI Trading HQ", page_icon="📈", layout="wide")
st.title("AI Trading HQ")
st.caption("Autonomous multi-market paper-trading prototype • No live orders")

state = load_state()
if "broker_state" not in state:
    state["broker_state"] = PaperBroker.initial_state()
if "running" not in state:
    state["running"] = False

with st.sidebar:
    st.header("Controls")
    st.warning("SIMULATION ONLY — this app cannot place live trades.")
    starting_cash = st.number_input("Starting virtual balance (€)", 1000, 1000000, 10000, 500)
    risk_pct = st.slider("Risk budget per trade (%)", 0.1, 2.0, 0.5, 0.1)
    max_positions = st.slider("Maximum open positions", 1, 8, 4)
    max_daily_loss = st.slider("Daily loss limit (%)", 1.0, 10.0, 2.0, 0.5)
    symbols = st.multiselect("Markets to monitor", list(DEFAULT_ASSETS.keys()),
                             default=list(DEFAULT_ASSETS.keys()))
    interval = st.selectbox("Candle interval", ["5m", "15m", "30m", "60m"], index=1)
    st.caption("Yahoo Finance data can be delayed, incomplete or unavailable. This is a research prototype.")
    if st.button("Reset paper account", type="secondary"):
        state["broker_state"] = PaperBroker.initial_state(starting_cash)
        state["trades"] = []
        state["last_cycle"] = None
        save_state(state)
        st.rerun()

broker = PaperBroker(state["broker_state"])
broker.set_limits(risk_pct / 100, max_positions, max_daily_loss / 100)

col1, col2, col3, col4 = st.columns(4)
summary = performance_summary(broker, state.get("trades", []))
col1.metric("Virtual equity", f"€{summary['equity']:,.2f}")
col2.metric("Realised P/L", f"€{summary['realized']:,.2f}")
col3.metric("Open positions", str(len(broker.positions)))
col4.metric("Closed trades", str(summary["closed_trades"]))

st.subheader("Market signals")
if not symbols:
    st.info("Select at least one market in the sidebar.")
else:
    rows = []
    data_map = {}
    for symbol in symbols:
        df = load_market_data(symbol, interval)
        data_map[symbol] = df
        if df is None or df.empty:
            rows.append({"Asset": DEFAULT_ASSETS[symbol], "Symbol": symbol, "Last": None,
                         "Signal": "Data unavailable", "Reason": "No usable candle data"})
        else:
            sig = build_signal(df)
            rows.append({"Asset": DEFAULT_ASSETS[symbol], "Symbol": symbol,
                         "Last": float(df["Close"].iloc[-1]), "Signal": sig["action"],
                         "Reason": sig["reason"]})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

left, right = st.columns([1, 1])
with left:
    st.subheader("Autonomous paper execution")
    st.write("The engine evaluates the latest completed candle and can open/close simulated positions.")
    if st.button("Run one trading cycle", type="primary", disabled=not symbols):
        new_trades = run_cycle(broker, data_map, symbols)
        state["broker_state"] = broker.to_dict()
        state.setdefault("trades", []).extend(new_trades)
        state["last_cycle"] = datetime.now(timezone.utc).isoformat()
        save_state(state)
        st.success(f"Cycle complete. {len(new_trades)} simulated order event(s) recorded.")
        st.rerun()
    st.caption(f"Last cycle: {state.get('last_cycle') or 'Not run yet'}")

with right:
    st.subheader("Risk guardrails")
    st.markdown(
        f"- Risk budget per new position: **{risk_pct:.1f}%** of equity\n"
        f"- Maximum concurrent positions: **{max_positions}**\n"
        f"- Daily stop threshold: **{max_daily_loss:.1f}%**\n"
        "- No leverage or short selling\n"
        "- Position sizing uses an ATR-based stop distance\n"
        "- Orders are simulated at candle close with estimated costs"
    )

st.subheader("Open positions")
if broker.positions:
    pos = pd.DataFrame([{"Symbol": k, **v} for k, v in broker.positions.items()])
    st.dataframe(pos, use_container_width=True, hide_index=True)
else:
    st.info("No open positions.")

st.subheader("Trade history")
trades = state.get("trades", [])
if trades:
    st.dataframe(pd.DataFrame(trades).iloc[::-1], use_container_width=True, hide_index=True)
else:
    st.info("No simulated trades recorded yet.")

st.caption("Educational software, not investment advice. Validate data quality, costs and strategy performance before drawing conclusions.")
