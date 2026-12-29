# AI Trading HQ — paper-trading prototype

This is a local, educational multi-market **paper-trading** prototype. It does not connect to a live broker and cannot place real-money orders.

## What it does
- Downloads recent market candles from Yahoo Finance via `yfinance`.
- Monitors BTC, ETH, gold futures proxy, major FX pairs, SPY and QQQ.
- Uses a transparent EMA/RSI signal rule.
- Simulates long-only positions with ATR-based stop distances, position sizing, estimated 0.1% transaction costs, a maximum-position limit and a daily loss guard.
- Stores the simulated account and trade log in `paper_state.json`.
- Provides a Streamlit dashboard.

## Important limitations
- The current app runs a cycle when you press **Run one trading cycle**. It is not yet a continuously running unattended service.
- Yahoo Finance data availability, timestamps, delays and intraday history vary by instrument and region.
- The gold symbol is a futures proxy; SPY/QQQ are ETF proxies. FX and crypto prices are not executable broker quotes.
- Paper fills are simplified and do not model order-book depth, queue position, financing, borrow, market impact or all spread/slippage conditions.
- The EMA/RSI rules are baseline research rules, not a validated profitable AI strategy.
- The system has no machine-learning model and must not be described as having learned to predict markets.
- Never add live broker credentials to this prototype. A separate, reviewed live-trading implementation would be required.

## Setup (Windows, macOS or Linux)

1. Install Python 3.10 or newer from https://www.python.org/downloads/
2. Extract this folder.
3. Open Terminal / PowerShell in the folder.
4. Create and activate a virtual environment:

   **Windows PowerShell**
   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

   **macOS / Linux**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

5. Install dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```
6. Start the dashboard:
   ```bash
   streamlit run app.py
   ```

The dashboard should open in your browser at the local address printed in the terminal.

## Suggested testing process
1. Leave the starting virtual balance at €10,000.
2. Run one cycle and inspect the signals and order log.
3. Repeat over different market sessions; do not treat a small number of trades as evidence of an edge.
4. Compare strategy performance against a simple benchmark and include fees and realistic slippage.
5. Before any future broker integration, add automated tests, robust data validation, duplicate-order protection, persistent event logging, monitoring and a hard live-trading kill switch.

## Project structure
- `app.py` — Streamlit dashboard and controls
- `engine.py` — data retrieval, indicators, strategy, risk checks and simulated broker
- `paper_state.json` — created automatically to persist the local paper account
