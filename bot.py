"""
Main trading bot orchestrator.
Wires together exchange, indicators, Claude analyzer, and risk manager.
"""

from __future__ import annotations

import time
from typing import Dict

from analyzer import MarketAnalyzer
from config import AppConfig
from exchange import ExchangeClient
from indicators import compute_indicators
from logger import logger
from risk_manager import Position, RiskManager


class TradingBot:
    """
    Orchestrates the full trading loop:
    1. Fetch OHLCV data for each symbol
    2. Compute technical indicators
    3. Get Claude's trading signal
    4. Validate signal through risk manager
    5. Execute (paper or live) order
    6. Monitor open positions for SL/TP exits
    """

    def __init__(self, cfg: AppConfig):
        self._cfg = cfg
        self._exchange = ExchangeClient(cfg.exchange)
        self._analyzer = MarketAnalyzer(cfg.anthropic_api_key, cfg.risk)
        self._risk = RiskManager(cfg.risk)
        self._paper = cfg.trading.paper_trading

        # Paper-trading portfolio state
        self._paper_portfolio: Dict[str, float] = {"USDT": 10_000.0}

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def run_once(self) -> None:
        """Run a single analysis + trade cycle for all configured symbols."""
        logger.info("=" * 60)
        logger.info("Starting analysis cycle…")

        # 1. Fetch current prices for position monitoring
        prices: Dict[str, float] = {}
        for symbol in self._cfg.trading.symbols:
            try:
                ticker = self._exchange.fetch_ticker(symbol)
                prices[symbol] = float(ticker["last"])
            except Exception as e:
                logger.error(f"Failed to fetch ticker for {symbol}: {e}")

        # 2. Check SL/TP exits for open positions
        self._check_exits(prices)

        # 3. Analyse each symbol and potentially open new positions
        for symbol in self._cfg.trading.symbols:
            try:
                self._process_symbol(symbol, prices.get(symbol, 0))
            except Exception as e:
                logger.error(f"Error processing {symbol}: {e}", exc_info=True)

        # 4. Log portfolio summary
        logger.info(self._risk.portfolio_summary(prices))
        logger.info(f"Paper USDT balance: ${self._paper_portfolio.get('USDT', 0):,.2f}")

    def run_loop(self) -> None:
        """Run the bot in a continuous loop."""
        interval = self._cfg.trading.poll_interval
        mode = "PAPER TRADING" if self._paper else "LIVE TRADING"
        logger.info(f"Bot started — {mode} — interval: {interval}s")
        logger.info(f"Symbols: {', '.join(self._cfg.trading.symbols)}")

        while True:
            try:
                self.run_once()
            except KeyboardInterrupt:
                logger.info("Stopping bot…")
                break
            except Exception as e:
                logger.error(f"Unexpected error in main loop: {e}", exc_info=True)

            logger.info(f"Sleeping {interval}s until next cycle…\n")
            time.sleep(interval)

    # ------------------------------------------------------------------ #
    #  Internal helpers
    # ------------------------------------------------------------------ #

    def _process_symbol(self, symbol: str, current_price: float) -> None:
        """Full pipeline for one symbol."""
        logger.info(f"Analysing {symbol}…")

        # Skip if already in a position
        if self._risk.get_position(symbol):
            logger.info(f"{symbol}: already in position, skipping signal generation")
            return

        # Fetch OHLCV
        df = self._exchange.fetch_ohlcv(
            symbol,
            timeframe=self._cfg.trading.timeframe,
            limit=self._cfg.trading.candle_limit,
        )

        # Compute indicators
        summary = compute_indicators(symbol, self._cfg.trading.timeframe, df)
        logger.info(f"\n{summary.to_text()}\n")

        # Get Claude's signal
        signal = self._analyzer.analyse(summary)

        # Determine portfolio value
        portfolio_usdt = self._get_portfolio_usdt(current_price)

        # Validate signal
        approved, reason = self._risk.validate_signal(signal, portfolio_usdt)
        if not approved:
            logger.info(f"{symbol}: signal rejected — {reason}")
            return

        # Calculate position size
        amount = self._risk.calculate_position_size(signal, portfolio_usdt, current_price)
        if amount <= 0:
            logger.warning(f"{symbol}: calculated amount is zero, skipping")
            return

        # Execute order
        side = "buy" if signal.action == "BUY" else "sell"
        order = self._exchange.place_market_order(symbol, side, amount, paper=self._paper)

        # Register position
        pos = Position(
            symbol=symbol,
            side="long" if signal.action == "BUY" else "short",
            entry_price=order.price,
            amount=amount,
            stop_loss=signal.stop_loss,
            take_profit=signal.take_profit,
            order_id=order.id,
        )
        self._risk.register_position(pos)

        # Update paper portfolio
        if self._paper:
            cost = amount * order.price
            if side == "buy":
                self._paper_portfolio["USDT"] = max(
                    0, self._paper_portfolio.get("USDT", 0) - cost
                )
            # (for short positions no USDT is spent in this simple model)

    def _check_exits(self, prices: Dict[str, float]) -> None:
        """Check all open positions for SL/TP triggers."""
        for pos in list(self._risk.open_positions):
            price = prices.get(pos.symbol)
            if price is None:
                continue

            exit_reason = self._risk.check_exits(pos.symbol, price)
            if exit_reason:
                # Execute closing order
                close_side = "sell" if pos.side == "long" else "buy"
                order = self._exchange.place_market_order(
                    pos.symbol, close_side, pos.amount, paper=self._paper
                )

                # Update paper portfolio
                if self._paper and pos.side == "long":
                    proceeds = pos.amount * order.price
                    self._paper_portfolio["USDT"] = (
                        self._paper_portfolio.get("USDT", 0) + proceeds
                    )

                pnl_pct = pos.current_pnl_pct(order.price)
                logger.info(
                    f"{pos.symbol} position closed via {exit_reason} | "
                    f"PnL: {pnl_pct:+.2f}%"
                )
                self._risk.close_position(pos.symbol, reason=exit_reason)

    def _get_portfolio_usdt(self, current_price: float) -> float:
        """Return total portfolio value in USDT."""
        if self._paper:
            return self._paper_portfolio.get("USDT", 10_000.0)
        try:
            balance = self._exchange.fetch_balance()
            return float(balance.free.get("USDT", 0))
        except Exception as e:
            logger.error(f"Could not fetch balance: {e}")
            return 0.0
