"""
Risk management module.
Validates signals, calculates position sizes, and tracks open positions.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from analyzer import TradingSignal
from config import RiskConfig
from logger import logger


@dataclass
class Position:
    symbol: str
    side: str          # "long" | "short"
    entry_price: float
    amount: float      # base currency amount
    stop_loss: float
    take_profit: float
    order_id: str
    opened_at: float = field(default_factory=time.time)

    @property
    def unrealised_pnl_pct(self) -> float:
        """Requires current_price to be set externally."""
        return 0.0

    def current_pnl_pct(self, current_price: float) -> float:
        if self.side == "long":
            return (current_price - self.entry_price) / self.entry_price * 100
        else:
            return (self.entry_price - current_price) / self.entry_price * 100

    def should_stop_loss(self, current_price: float) -> bool:
        if self.side == "long":
            return current_price <= self.stop_loss
        return current_price >= self.stop_loss

    def should_take_profit(self, current_price: float) -> bool:
        if self.side == "long":
            return current_price >= self.take_profit
        return current_price <= self.take_profit


class RiskManager:
    """
    Validates trading signals and manages open positions.
    Enforces per-trade risk limits, maximum concurrent positions,
    and stop-loss / take-profit monitoring.
    """

    def __init__(self, cfg: RiskConfig):
        self._cfg = cfg
        self._positions: Dict[str, Position] = {}  # symbol → Position

    # ------------------------------------------------------------------ #
    #  Signal validation
    # ------------------------------------------------------------------ #

    def validate_signal(
        self,
        signal: TradingSignal,
        portfolio_value_usdt: float,
    ) -> tuple[bool, str]:
        """
        Returns (approved, reason).
        approved=True means the signal passes all risk checks.
        """
        # Confidence threshold
        if signal.confidence < self._cfg.min_confidence:
            return False, (
                f"Confidence {signal.confidence}% below minimum {self._cfg.min_confidence}%"
            )

        # HOLD signals don't need further validation
        if signal.action == "HOLD":
            return False, "Signal is HOLD — no trade"

        # Already in a position for this symbol
        if signal.symbol in self._positions:
            existing = self._positions[signal.symbol]
            if existing.side == ("long" if signal.action == "BUY" else "short"):
                return False, f"Already in a {existing.side} position for {signal.symbol}"

        # Maximum concurrent positions
        if len(self._positions) >= self._cfg.max_open_positions:
            return False, (
                f"Max open positions reached ({self._cfg.max_open_positions})"
            )

        # Risk/reward sanity (>= 1.5 required)
        if signal.risk_reward_ratio < 1.5 and signal.risk_reward_ratio > 0:
            return False, (
                f"Risk/reward ratio {signal.risk_reward_ratio:.2f} too low (min 1.5)"
            )

        # Position size sanity
        if signal.position_size_pct > self._cfg.max_position_pct * 100:
            return False, (
                f"Position size {signal.position_size_pct:.1f}% exceeds max "
                f"{self._cfg.max_position_pct * 100:.0f}%"
            )

        return True, "Signal approved"

    # ------------------------------------------------------------------ #
    #  Position sizing
    # ------------------------------------------------------------------ #

    def calculate_position_size(
        self,
        signal: TradingSignal,
        portfolio_value_usdt: float,
        current_price: float,
    ) -> float:
        """Return the amount (base currency) to buy/sell."""
        # Use the smaller of signal suggestion and configured maximum
        alloc_pct = min(
            signal.position_size_pct / 100,
            self._cfg.max_position_pct,
        )
        alloc_usdt = portfolio_value_usdt * alloc_pct
        amount = alloc_usdt / current_price
        logger.info(
            f"Position size: {alloc_pct * 100:.1f}% of portfolio "
            f"= ${alloc_usdt:,.2f} USDT = {amount:.6f} {signal.symbol.split('/')[0]}"
        )
        return amount

    # ------------------------------------------------------------------ #
    #  Position lifecycle
    # ------------------------------------------------------------------ #

    def register_position(self, position: Position) -> None:
        self._positions[position.symbol] = position
        logger.info(
            f"Position opened: {position.side.upper()} {position.amount:.6f} "
            f"{position.symbol} @ ${position.entry_price:,.4f} | "
            f"SL ${position.stop_loss:,.4f} | TP ${position.take_profit:,.4f}"
        )

    def close_position(self, symbol: str, reason: str = "") -> Optional[Position]:
        pos = self._positions.pop(symbol, None)
        if pos:
            logger.info(f"Position closed: {symbol}  Reason: {reason}")
        return pos

    def get_position(self, symbol: str) -> Optional[Position]:
        return self._positions.get(symbol)

    @property
    def open_positions(self) -> List[Position]:
        return list(self._positions.values())

    # ------------------------------------------------------------------ #
    #  SL / TP monitoring
    # ------------------------------------------------------------------ #

    def check_exits(self, symbol: str, current_price: float) -> Optional[str]:
        """
        Returns exit reason string if the position should be closed,
        otherwise None.
        """
        pos = self._positions.get(symbol)
        if pos is None:
            return None
        if pos.should_stop_loss(current_price):
            return "stop_loss"
        if pos.should_take_profit(current_price):
            return "take_profit"
        return None

    # ------------------------------------------------------------------ #
    #  Portfolio stats
    # ------------------------------------------------------------------ #

    def portfolio_summary(self, prices: Dict[str, float]) -> str:
        if not self._positions:
            return "No open positions."
        lines = ["Open positions:"]
        for sym, pos in self._positions.items():
            price = prices.get(sym, pos.entry_price)
            pnl = pos.current_pnl_pct(price)
            lines.append(
                f"  {sym} | {pos.side.upper()} {pos.amount:.6f} @ "
                f"${pos.entry_price:,.4f} | Current: ${price:,.4f} | "
                f"PnL: {pnl:+.2f}%"
            )
        return "\n".join(lines)
