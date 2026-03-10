"""
Entry point for the crypto trading bot.

Usage:
    python main.py              # run continuous loop
    python main.py --once       # run a single analysis cycle then exit
    python main.py --symbols BTC/USDT ETH/USDT --timeframe 4h
"""

import argparse
import sys

from config import load_config
from logger import logger, setup_logger
from bot import TradingBot


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AI-powered cryptocurrency trading bot (Claude + ccxt)"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single analysis cycle and exit",
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        metavar="SYMBOL",
        help="Override trading symbols (e.g. BTC/USDT ETH/USDT)",
    )
    parser.add_argument(
        "--timeframe",
        help="Override candle timeframe (e.g. 1h, 4h, 1d)",
    )
    parser.add_argument(
        "--paper",
        action="store_true",
        default=None,
        help="Force paper-trading mode (default from config)",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Enable live trading (overrides --paper and config)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # Load config
    cfg = load_config()

    # Apply CLI overrides
    if args.symbols:
        cfg.trading.symbols = args.symbols
    if args.timeframe:
        cfg.trading.timeframe = args.timeframe
    if args.live:
        cfg.trading.paper_trading = False
        logger.warning("⚠  LIVE TRADING MODE ENABLED — real orders will be placed!")
    elif args.paper:
        cfg.trading.paper_trading = True

    # Set log level
    setup_logger(level=cfg.log_level)

    # Safety check
    if not cfg.anthropic_api_key:
        logger.error("ANTHROPIC_API_KEY is not set. Please add it to your .env file.")
        sys.exit(1)

    if not cfg.trading.paper_trading and (not cfg.exchange.api_key or not cfg.exchange.api_secret):
        logger.error(
            "Exchange API credentials are required for live trading. "
            "Set EXCHANGE_API_KEY and EXCHANGE_API_SECRET in .env."
        )
        sys.exit(1)

    # Print startup banner
    mode = "PAPER TRADING" if cfg.trading.paper_trading else "LIVE TRADING"
    logger.info("━" * 60)
    logger.info("  Crypto Trading Bot  —  Powered by Claude AI")
    logger.info("━" * 60)
    logger.info(f"  Mode      : {mode}")
    logger.info(f"  Exchange  : {cfg.exchange.name}")
    logger.info(f"  Symbols   : {', '.join(cfg.trading.symbols)}")
    logger.info(f"  Timeframe : {cfg.trading.timeframe}")
    logger.info(f"  Interval  : {cfg.trading.poll_interval}s")
    logger.info("━" * 60)

    # Create and run bot
    bot = TradingBot(cfg)

    if args.once:
        bot.run_once()
    else:
        bot.run_loop()


if __name__ == "__main__":
    main()
