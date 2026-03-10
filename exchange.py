"""
Exchange interface using ccxt.
Handles market data fetching and order placement.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

import ccxt
import pandas as pd

from config import ExchangeConfig
from logger import logger


@dataclass
class Balance:
    total: dict = field(default_factory=dict)
    free: dict = field(default_factory=dict)
    used: dict = field(default_factory=dict)


@dataclass
class Order:
    id: str
    symbol: str
    side: str      # "buy" | "sell"
    order_type: str  # "market" | "limit"
    amount: float
    price: float
    status: str
    timestamp: int
    paper: bool = False


class ExchangeClient:
    """Thin wrapper around a ccxt exchange instance."""

    def __init__(self, cfg: ExchangeConfig):
        exchange_class = getattr(ccxt, cfg.name)
        params: dict = {
            "apiKey": cfg.api_key,
            "secret": cfg.api_secret,
            "enableRateLimit": True,
        }
        if cfg.sandbox:
            params["options"] = {"defaultType": "future"}

        self._exchange: ccxt.Exchange = exchange_class(params)
        if cfg.sandbox and hasattr(self._exchange, "set_sandbox_mode"):
            self._exchange.set_sandbox_mode(True)

        self._sandbox = cfg.sandbox
        self._name = cfg.name
        logger.info(f"Exchange client initialised: {cfg.name} (sandbox={cfg.sandbox})")

    # ------------------------------------------------------------------ #
    #  Market data
    # ------------------------------------------------------------------ #

    def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str = "1h",
        limit: int = 200,
        retries: int = 3,
    ) -> pd.DataFrame:
        """Fetch OHLCV data and return as a DataFrame."""
        for attempt in range(retries):
            try:
                raw = self._exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
                df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
                df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
                df.set_index("timestamp", inplace=True)
                df = df.astype(float)
                return df
            except ccxt.NetworkError as e:
                if attempt == retries - 1:
                    raise
                wait = 2 ** attempt
                logger.warning(f"Network error fetching {symbol}, retry in {wait}s: {e}")
                time.sleep(wait)
            except ccxt.ExchangeError as e:
                logger.error(f"Exchange error fetching {symbol}: {e}")
                raise

    def fetch_ticker(self, symbol: str) -> dict:
        """Return the latest ticker for a symbol."""
        return self._exchange.fetch_ticker(symbol)

    # ------------------------------------------------------------------ #
    #  Account
    # ------------------------------------------------------------------ #

    def fetch_balance(self) -> Balance:
        """Return account balance."""
        raw = self._exchange.fetch_balance()
        return Balance(
            total=raw.get("total", {}),
            free=raw.get("free", {}),
            used=raw.get("used", {}),
        )

    # ------------------------------------------------------------------ #
    #  Orders
    # ------------------------------------------------------------------ #

    def place_market_order(
        self,
        symbol: str,
        side: str,
        amount: float,
        paper: bool = True,
    ) -> Order:
        """
        Place a market order.
        If paper=True the order is simulated and never sent to the exchange.
        """
        ticker = self.fetch_ticker(symbol)
        price = ticker["last"]

        if paper:
            logger.info(
                f"[PAPER] {side.upper()} {amount:.6f} {symbol} @ ~${price:,.4f}"
            )
            return Order(
                id=f"paper-{int(time.time() * 1000)}",
                symbol=symbol,
                side=side,
                order_type="market",
                amount=amount,
                price=price,
                status="filled",
                timestamp=int(time.time() * 1000),
                paper=True,
            )

        raw = self._exchange.create_market_order(symbol, side, amount)
        return Order(
            id=raw["id"],
            symbol=symbol,
            side=side,
            order_type="market",
            amount=raw.get("amount", amount),
            price=raw.get("average") or raw.get("price") or price,
            status=raw.get("status", "open"),
            timestamp=raw.get("timestamp", int(time.time() * 1000)),
            paper=False,
        )

    def place_limit_order(
        self,
        symbol: str,
        side: str,
        amount: float,
        price: float,
        paper: bool = True,
    ) -> Order:
        """Place a limit order (paper-safe)."""
        if paper:
            logger.info(
                f"[PAPER] LIMIT {side.upper()} {amount:.6f} {symbol} @ ${price:,.4f}"
            )
            return Order(
                id=f"paper-limit-{int(time.time() * 1000)}",
                symbol=symbol,
                side=side,
                order_type="limit",
                amount=amount,
                price=price,
                status="open",
                timestamp=int(time.time() * 1000),
                paper=True,
            )

        raw = self._exchange.create_limit_order(symbol, side, amount, price)
        return Order(
            id=raw["id"],
            symbol=symbol,
            side=side,
            order_type="limit",
            amount=raw.get("amount", amount),
            price=price,
            status=raw.get("status", "open"),
            timestamp=raw.get("timestamp", int(time.time() * 1000)),
            paper=False,
        )
