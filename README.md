# Crypto Trading Bot — Powered by Claude AI

An AI-driven cryptocurrency trading bot that uses **Claude Opus 4.6** (with adaptive thinking) to analyse technical indicators and generate buy/sell signals, executed via **ccxt** on 100+ supported exchanges.

---

## Architecture

```
main.py          ← CLI entry point & config wiring
│
├── bot.py           ← Main orchestration loop
│   ├── exchange.py      ← OHLCV data + order execution (ccxt)
│   ├── indicators.py    ← Technical analysis (EMA, RSI, MACD, BB, ATR …)
│   ├── analyzer.py      ← Claude AI signal generation
│   └── risk_manager.py  ← Position sizing, SL/TP, exposure limits
│
├── config.py        ← Environment-based configuration
└── logger.py        ← Rich-formatted logging
```

---

## Features

| Feature | Detail |
|---------|--------|
| **AI analysis** | Claude Opus 4.6 with adaptive thinking analyses 10+ indicators |
| **Technical indicators** | EMA 20/50/200, RSI, MACD, Bollinger Bands, ATR, Volume |
| **Risk management** | Per-trade max %, stop-loss, take-profit, max positions |
| **Paper trading** | Fully simulated mode (default) — no real orders ever placed |
| **Multi-symbol** | Monitor and trade multiple pairs simultaneously |
| **100+ exchanges** | Any ccxt-supported exchange (Binance, Bybit, OKX, Coinbase …) |
| **Configurable** | All parameters via `.env` file |

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and set at minimum:
#   ANTHROPIC_API_KEY=your_key_here
```

### 3. Run in paper-trading mode (default — safe)

```bash
# Single analysis cycle
python main.py --once

# Continuous loop (every 60 seconds)
python main.py
```

### 4. Override settings from CLI

```bash
python main.py --symbols BTC/USDT ETH/USDT SOL/USDT --timeframe 4h --once
```

---

## Configuration Reference

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | — | **Required.** Your Anthropic API key |
| `EXCHANGE_NAME` | `binance` | ccxt exchange ID |
| `EXCHANGE_API_KEY` | — | Exchange API key (only needed for live trading) |
| `EXCHANGE_API_SECRET` | — | Exchange secret (only needed for live trading) |
| `EXCHANGE_SANDBOX` | `true` | Use testnet |
| `TRADING_SYMBOLS` | `BTC/USDT,ETH/USDT` | Comma-separated pairs |
| `TRADING_TIMEFRAME` | `1h` | Candle interval |
| `CANDLE_LIMIT` | `100` | Candles fetched per cycle |
| `PAPER_TRADING` | `true` | Simulate orders (no real trades) |
| `POLL_INTERVAL` | `60` | Seconds between cycles |
| `MAX_POSITION_PCT` | `0.10` | Max % of portfolio per trade |
| `STOP_LOSS_PCT` | `0.03` | Stop-loss from entry |
| `TAKE_PROFIT_PCT` | `0.06` | Take-profit from entry |
| `MAX_OPEN_POSITIONS` | `3` | Max simultaneous positions |
| `MIN_CONFIDENCE` | `70` | Min Claude confidence to trade |

---

## How It Works

1. **Fetch OHLCV** — Bot retrieves candle data from the exchange via ccxt.
2. **Compute indicators** — EMA, RSI, MACD, Bollinger Bands, ATR, volume ratio, and support/resistance levels are calculated.
3. **Claude analysis** — The indicator summary is sent to Claude Opus 4.6. Claude reasons through the data (using adaptive thinking) and returns a JSON trading signal:
   ```json
   {
     "action": "BUY",
     "confidence": 82,
     "reasoning": "Strong uptrend confirmed by EMA alignment ...",
     "entry_price": 67500.00,
     "stop_loss": 65475.00,
     "take_profit": 71550.00,
     "position_size_pct": 8.0,
     "risk_reward_ratio": 2.0
   }
   ```
4. **Risk validation** — Confidence threshold, max positions, R:R ratio, and position-size limits are enforced.
5. **Order execution** — In paper mode, orders are simulated. In live mode, a market order is placed via ccxt.
6. **Position monitoring** — Every cycle checks open positions for stop-loss or take-profit triggers and closes them automatically.

---

## Live Trading

> **Warning:** Live trading involves real money. Always test thoroughly in paper mode first.

```bash
# Enable live trading
python main.py --live
```

Requires `EXCHANGE_API_KEY` and `EXCHANGE_API_SECRET` to be set in `.env`.

---

## Disclaimer

This software is for **educational purposes only**. Cryptocurrency trading carries significant financial risk. Past performance is not indicative of future results. The authors are not responsible for any financial losses incurred through use of this software.
