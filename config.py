"""
Configuration management for the crypto trading bot.
Reads settings from environment variables or .env file.
"""

import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class ExchangeConfig:
    name: str = "binance"
    api_key: str = ""
    api_secret: str = ""
    sandbox: bool = True  # Use sandbox/testnet by default


@dataclass
class TradingConfig:
    # Trading pairs to monitor
    symbols: list = field(default_factory=lambda: ["BTC/USDT", "ETH/USDT"])
    # Timeframe for candle data
    timeframe: str = "1h"
    # Number of candles to fetch for analysis
    candle_limit: int = 100
    # Paper trading mode (no real orders)
    paper_trading: bool = True
    # Polling interval in seconds
    poll_interval: int = 60


@dataclass
class RiskConfig:
    # Maximum percentage of portfolio per trade
    max_position_pct: float = 0.10   # 10%
    # Stop-loss percentage
    stop_loss_pct: float = 0.03      # 3%
    # Take-profit percentage
    take_profit_pct: float = 0.06    # 6%
    # Maximum number of open positions
    max_open_positions: int = 3
    # Minimum confidence score (0-100) to execute a trade
    min_confidence: int = 70


@dataclass
class AppConfig:
    exchange: ExchangeConfig = field(default_factory=ExchangeConfig)
    trading: TradingConfig = field(default_factory=TradingConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    anthropic_api_key: str = ""
    log_level: str = "INFO"


def load_config() -> AppConfig:
    """Load configuration from environment variables."""
    cfg = AppConfig()

    # Anthropic
    cfg.anthropic_api_key = os.getenv("ANTHROPIC_API_KEY", "")

    # Exchange
    cfg.exchange.name = os.getenv("EXCHANGE_NAME", "binance")
    cfg.exchange.api_key = os.getenv("EXCHANGE_API_KEY", "")
    cfg.exchange.api_secret = os.getenv("EXCHANGE_API_SECRET", "")
    cfg.exchange.sandbox = os.getenv("EXCHANGE_SANDBOX", "true").lower() == "true"

    # Trading
    symbols_env = os.getenv("TRADING_SYMBOLS", "BTC/USDT,ETH/USDT")
    cfg.trading.symbols = [s.strip() for s in symbols_env.split(",")]
    cfg.trading.timeframe = os.getenv("TRADING_TIMEFRAME", "1h")
    cfg.trading.candle_limit = int(os.getenv("CANDLE_LIMIT", "100"))
    cfg.trading.paper_trading = os.getenv("PAPER_TRADING", "true").lower() == "true"
    cfg.trading.poll_interval = int(os.getenv("POLL_INTERVAL", "60"))

    # Risk
    cfg.risk.max_position_pct = float(os.getenv("MAX_POSITION_PCT", "0.10"))
    cfg.risk.stop_loss_pct = float(os.getenv("STOP_LOSS_PCT", "0.03"))
    cfg.risk.take_profit_pct = float(os.getenv("TAKE_PROFIT_PCT", "0.06"))
    cfg.risk.max_open_positions = int(os.getenv("MAX_OPEN_POSITIONS", "3"))
    cfg.risk.min_confidence = int(os.getenv("MIN_CONFIDENCE", "70"))

    cfg.log_level = os.getenv("LOG_LEVEL", "INFO")

    return cfg
