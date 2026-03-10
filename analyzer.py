"""
Claude AI-powered market analyzer.
Sends technical indicator data to Claude and gets structured trading signals.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional

import anthropic

from config import RiskConfig
from indicators import IndicatorSummary
from logger import logger


@dataclass
class TradingSignal:
    symbol: str
    action: str          # "BUY" | "SELL" | "HOLD"
    confidence: int      # 0-100
    reasoning: str
    entry_price: float
    stop_loss: float
    take_profit: float
    position_size_pct: float  # % of portfolio to allocate
    timeframe: str
    risk_reward_ratio: float


_SYSTEM_PROMPT = """You are an expert cryptocurrency trader and quantitative analyst.
Your role is to analyse technical indicator data for a given trading pair and provide
a precise, actionable trading signal.

You think step-by-step:
1. Assess the overall trend direction and strength.
2. Identify momentum signals (RSI, MACD).
3. Check volatility context (Bollinger Bands, ATR).
4. Consider volume confirmation.
5. Identify key support and resistance levels.
6. Determine the most likely near-term price direction.
7. Calculate appropriate entry, stop-loss, and take-profit levels.
8. Assign a confidence score (0-100) reflecting signal quality.

Discipline rules you always follow:
- Never recommend overleveraged positions.
- Risk no more than the allowed % per trade.
- Only issue BUY/SELL signals when confidence >= 65; otherwise HOLD.
- Keep reasoning concise but data-driven.

Respond ONLY with a valid JSON object — no markdown, no code fences, no extra text.
"""

_USER_TEMPLATE = """Analyse the following market data and provide a trading signal.

{indicator_text}

Risk parameters:
- Max position size: {max_position_pct}% of portfolio
- Stop-loss limit: {stop_loss_pct}% from entry
- Take-profit target: {take_profit_pct}% from entry
- Minimum confidence to trade: {min_confidence}

Return a JSON object with exactly these fields:
{{
  "action": "BUY" | "SELL" | "HOLD",
  "confidence": <integer 0-100>,
  "reasoning": "<concise explanation>",
  "entry_price": <float>,
  "stop_loss": <float>,
  "take_profit": <float>,
  "position_size_pct": <float 0-100>,
  "risk_reward_ratio": <float>
}}
"""


class MarketAnalyzer:
    """Uses Claude to generate trading signals from indicator summaries."""

    def __init__(self, api_key: str, risk_cfg: RiskConfig):
        self._client = anthropic.Anthropic(api_key=api_key)
        self._risk = risk_cfg

    def analyse(self, summary: IndicatorSummary) -> TradingSignal:
        """Call Claude and parse the trading signal."""
        user_message = _USER_TEMPLATE.format(
            indicator_text=summary.to_text(),
            max_position_pct=int(self._risk.max_position_pct * 100),
            stop_loss_pct=int(self._risk.stop_loss_pct * 100),
            take_profit_pct=int(self._risk.take_profit_pct * 100),
            min_confidence=self._risk.min_confidence,
        )

        logger.debug(f"Sending {summary.symbol} data to Claude for analysis…")

        with self._client.messages.stream(
            model="claude-opus-4-6",
            max_tokens=1024,
            thinking={"type": "adaptive"},
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        ) as stream:
            response = stream.get_final_message()

        raw_json = self._extract_json(response)
        signal = self._parse_signal(summary.symbol, summary.timeframe, summary.current_price, raw_json)

        logger.info(
            f"[{summary.symbol}] Signal: {signal.action}  "
            f"Confidence: {signal.confidence}%  "
            f"Entry: ${signal.entry_price:,.4f}  "
            f"SL: ${signal.stop_loss:,.4f}  "
            f"TP: ${signal.take_profit:,.4f}"
        )
        return signal

    # ------------------------------------------------------------------ #

    @staticmethod
    def _extract_json(response: anthropic.types.Message) -> dict:
        """Extract the JSON payload from Claude's response."""
        text = ""
        for block in response.content:
            if block.type == "text":
                text = block.text.strip()
                break

        # Strip accidental markdown code fences if present
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(
                line for line in lines if not line.startswith("```")
            ).strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Claude response as JSON: {e}\nRaw: {text}")
            # Return a safe default
            return {
                "action": "HOLD",
                "confidence": 0,
                "reasoning": "Unable to parse AI response.",
                "entry_price": 0,
                "stop_loss": 0,
                "take_profit": 0,
                "position_size_pct": 0,
                "risk_reward_ratio": 0,
            }

    @staticmethod
    def _parse_signal(
        symbol: str,
        timeframe: str,
        current_price: float,
        data: dict,
    ) -> TradingSignal:
        action = str(data.get("action", "HOLD")).upper()
        confidence = int(data.get("confidence", 0))
        entry = float(data.get("entry_price") or current_price)
        sl = float(data.get("stop_loss") or 0)
        tp = float(data.get("take_profit") or 0)

        # Derive missing SL/TP from current price as fallback
        if sl == 0:
            sl = entry * 0.97 if action == "BUY" else entry * 1.03
        if tp == 0:
            tp = entry * 1.06 if action == "BUY" else entry * 0.94

        rr = float(data.get("risk_reward_ratio") or 0)
        if rr == 0 and sl != entry:
            risk = abs(entry - sl)
            reward = abs(tp - entry)
            rr = reward / risk if risk > 0 else 0

        return TradingSignal(
            symbol=symbol,
            action=action,
            confidence=confidence,
            reasoning=str(data.get("reasoning", "")),
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            position_size_pct=float(data.get("position_size_pct", 0)),
            timeframe=timeframe,
            risk_reward_ratio=rr,
        )
