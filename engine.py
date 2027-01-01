import json, os
from pathlib import Path
from datetime import datetime, timezone, date
import numpy as np
import pandas as pd
import yfinance as yf

STATE_FILE = Path("paper_state.json")
DEFAULT_ASSETS = {
    "BTC-USD": "Bitcoin",
    "ETH-USD": "Ethereum",
    "GC=F": "Gold futures proxy",
    "EURUSD=X": "EUR/USD",
    "GBPUSD=X": "GBP/USD",
    "USDJPY=X": "USD/JPY",
    "SPY": "S&P 500 ETF proxy",
    "QQQ": "Nasdaq-100 ETF proxy",
}

def load_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception:
            pass
    return {"broker_state": PaperBroker.initial_state(), "trades": [], "last_cycle": None}

def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2, default=str))

def load_market_data(symbol, interval="15m"):
    try:
        period = "5d" if interval in ("5m", "15m", "30m") else "1mo"
        df = yf.download(symbol, period=period, interval=interval, progress=False, auto_adjust=True)
        if df is None or df.empty:
            return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.rename(columns=str.title)
        required = ["Open", "High", "Low", "Close"]
        if not all(c in df.columns for c in required):
            return pd.DataFrame()
        return df.dropna(subset=required)
    except Exception:
        return pd.DataFrame()

def indicators(df):
    x = df.copy()
    close = x["Close"].astype(float)
    x["ema_fast"] = close.ewm(span=9, adjust=False).mean()
    x["ema_slow"] = close.ewm(span=21, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    x["rsi"] = 100 - (100 / (1 + rs))
    tr = pd.concat([
        x["High"] - x["Low"],
        (x["High"] - close.shift()).abs(),
        (x["Low"] - close.shift()).abs()
    ], axis=1).max(axis=1)
    x["atr"] = tr.rolling(14).mean()
    return x.dropna()

def build_signal(df):
    x = indicators(df)
    if len(x) < 3:
        return {"action": "WAIT", "reason": "Not enough data"}
    last, prev = x.iloc[-1], x.iloc[-2]
    cross_up = prev["ema_fast"] <= prev["ema_slow"] and last["ema_fast"] > last["ema_slow"]
    cross_down = prev["ema_fast"] >= prev["ema_slow"] and last["ema_fast"] < last["ema_slow"]
    if cross_up and 45 <= last["rsi"] <= 68:
        return {"action": "BUY", "reason": "9/21 EMA bullish cross; RSI confirms momentum",
                "price": float(last["Close"]), "atr": float(last["atr"])}
    if cross_down:
        return {"action": "EXIT", "reason": "9/21 EMA bearish cross",
                "price": float(last["Close"]), "atr": float(last["atr"])}
    if last["rsi"] < 28 and last["Close"] > last["ema_slow"]:
        return {"action": "BUY", "reason": "Oversold RSI while above slow EMA",
                "price": float(last["Close"]), "atr": float(last["atr"])}
    return {"action": "WAIT", "reason": f"No entry: RSI {last['rsi']:.1f}",
            "price": float(last["Close"]), "atr": float(last["atr"])}

class PaperBroker:
    def __init__(self, state):
        self.cash = float(state.get("cash", 10000))
        self.starting_cash = float(state.get("starting_cash", self.cash))
        self.positions = state.get("positions", {})
        self.realized = float(state.get("realized", 0))
        self.risk_pct = 0.005
        self.max_positions = 4
        self.max_daily_loss = 0.02
        self.day_start_equity = float(state.get("day_start_equity", self.cash))
        self.day = state.get("day", str(date.today()))

    @staticmethod
    def initial_state(cash=10000):
        return {"cash": float(cash), "starting_cash": float(cash), "positions": {},
                "realized": 0.0, "day_start_equity": float(cash), "day": str(date.today())}

    def set_limits(self, risk_pct, max_positions, max_daily_loss):
        self.risk_pct, self.max_positions, self.max_daily_loss = risk_pct, max_positions, max_daily_loss

    def equity(self, prices=None):
        prices = prices or {}
        value = self.cash
        for sym, p in self.positions.items():
            value += p["qty"] * prices.get(sym, p["entry"])
        return value

    def daily_stop_hit(self, prices=None):
        if self.day != str(date.today()):
            self.day, self.day_start_equity = str(date.today()), self.equity(prices)
        return self.equity(prices) <= self.day_start_equity * (1 - self.max_daily_loss)

    def close(self, symbol, price, reason):
    p = self.positions.pop(symbol)

    gross = (price - p["entry"]) * p["qty"]

    entry_fee = p.get("entry_fee", p["entry"] * p["qty"] * 0.001)
    exit_fee = abs(price * p["qty"]) * 0.001

    total_fees = entry_fee + exit_fee
    net = gross - total_fees

    self.cash += p["qty"] * price - exit_fee
    self.realized += net

    return {
        "time": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol,
        "side": "SELL/CLOSE",
        "qty": p["qty"],
        "price": price,
        "pnl": net,
        "fees": total_fees,
        "reason": reason
    }

    def open(self, symbol, price, atr, reason):
    if symbol in self.positions or len(self.positions) >= self.max_positions:
        return None

    equity = self.equity()
    risk_amount = equity * self.risk_pct
    stop_distance = max(atr * 2, price * 0.002)

    qty = min(risk_amount / stop_distance, self.cash / (price * 1.001))

    if not np.isfinite(qty) or qty <= 0:
        return None

    fee = qty * price * 0.001
    self.cash -= qty * price + fee

    self.positions[symbol] = {
        "qty": float(qty),
        "entry": float(price),
        "stop": float(price - stop_distance),
        "entry_fee": float(fee),
        "opened": datetime.now(timezone.utc).isoformat()
    }

    return {
        "time": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol,
        "side": "BUY",
        "qty": float(qty),
        "price": float(price),
        "pnl": -fee,
        "reason": reason
    }

    def to_dict(self):
        return {"cash": self.cash, "starting_cash": self.starting_cash,
                "positions": self.positions, "realized": self.realized,
                "day_start_equity": self.day_start_equity, "day": self.day}

def run_cycle(broker, data_map, symbols):
    events, prices = [], {}
    signals = {}

    for symbol in symbols:
        df = data_map.get(symbol)
        if df is None or df.empty:
            continue

        sig = build_signal(df)
        signals[symbol] = sig
        prices[symbol] = float(df["Close"].iloc[-1])

    # Check daily loss limit
    daily_limit_hit = broker.daily_stop_hit(prices)

    # Always manage existing positions
    for symbol in list(broker.positions.keys()):
        if symbol not in prices:
            continue

        pos = broker.positions[symbol]
        price = prices[symbol]
        sig = signals.get(symbol, {})

        if price <= pos["stop"] or sig.get("action") == "EXIT":
            reason = (
                "Stop loss"
                if price <= pos["stop"]
                else sig.get("reason", "Exit signal")
            )
            events.append(broker.close(symbol, price, reason))

    # Do not open new positions after daily loss limit
    if daily_limit_hit:
        return events

    # Evaluate new entries
    for symbol, sig in signals.items():
        if (
            sig["action"] == "BUY"
            and symbol not in broker.positions
        ):
            event = broker.open(
                symbol,
                sig["price"],
                sig.get("atr", sig["price"] * 0.01),
                sig["reason"]
            )

            if event:
                events.append(event)

    return events

def performance_summary(broker, trades):
    closed = [
        t for t in trades
        if t.get("side") == "SELL/CLOSE"
    ]

    profits = [t["pnl"] for t in closed if t["pnl"] > 0]
    losses = [t["pnl"] for t in closed if t["pnl"] < 0]

    total_wins = len(profits)
    total_losses = len(losses)
    total_closed = len(closed)

    gross_profit = sum(profits)
    gross_loss = abs(sum(losses))

    win_rate = (
        total_wins / total_closed * 100
        if total_closed else 0
    )

    profit_factor = (
        gross_profit / gross_loss
        if gross_loss > 0 else None
    )

    average_win = (
        gross_profit / total_wins
        if total_wins else 0
    )

    average_loss = (
        gross_loss / total_losses
        if total_losses else 0
    )

    total_fees = sum(t.get("fees", 0) for t in closed)

    return {
        "equity": broker.equity(),
        "realized": broker.realized,
        "closed_trades": total_closed,
        "winning_trades": total_wins,
        "losing_trades": total_losses,
        "win_rate": round(win_rate, 2),
        "average_win": round(average_win, 2),
        "average_loss": round(average_loss, 2),
        "profit_factor": round(profit_factor, 2) if profit_factor is not None else None,
        "total_fees": round(total_fees, 2)
    }
