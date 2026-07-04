"""Position sizing strategies."""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("scalpx.risk.sizer")


class PositionSizer:
    """Position sizing with multiple methods."""

    def __init__(self, cfg: dict):
        self.method = cfg.get("method", "fixed_risk")  # fixed_risk | fixed_amount | kelly
        self.fixed_amount = cfg.get("fixed_amount", 100.0)
        self.risk_pct = cfg.get("risk_pct", 1.0) / 100
        self.kelly_fraction = cfg.get("kelly_fraction", 0.5)  # Half-Kelly

    def calculate(
        self,
        balance: float,
        entry: float,
        stop_loss: float,
        win_rate: float | None = None,
        avg_win: float | None = None,
        avg_loss: float | None = None,
    ) -> float:
        """Calculate position size.

        Args:
            balance: Available balance
            entry: Entry price
            stop_loss: Stop loss price
            win_rate: Historical win rate (for Kelly)
            avg_win: Average winning trade (for Kelly)
            avg_loss: Average losing trade (for Kelly)

        Returns:
            Position size in base currency units
        """
        if entry <= 0 or stop_loss <= 0:
            return 0

        if self.method == "fixed_risk":
            return self._fixed_risk(balance, entry, stop_loss)
        elif self.method == "fixed_amount":
            return self._fixed_amount(entry)
        elif self.method == "kelly":
            return self._kelly(balance, entry, stop_loss, win_rate, avg_win, avg_loss)
        return self._fixed_risk(balance, entry, stop_loss)

    def _fixed_risk(self, balance: float, entry: float, stop_loss: float) -> float:
        """Risk a fixed percentage of balance per trade."""
        risk_amount = balance * self.risk_pct
        dist = abs(entry - stop_loss)
        return risk_amount / dist if dist > 0 else 0

    def _fixed_amount(self, entry: float) -> float:
        """Use a fixed dollar amount per trade."""
        return self.fixed_amount / entry if entry > 0 else 0

    def _kelly(
        self, balance: float, entry: float, stop_loss: float,
        win_rate: float | None, avg_win: float | None, avg_loss: float | None,
    ) -> float:
        """Kelly Criterion sizing."""
        if win_rate is None or avg_win is None or avg_loss is None or avg_loss == 0:
            return self._fixed_risk(balance, entry, stop_loss)

        # Kelly formula: f* = (bp - q) / b
        # b = avg_win/avg_loss, p = win_rate, q = 1 - win_rate
        b = avg_win / abs(avg_loss)
        p = win_rate
        q = 1 - p
        kelly = (b * p - q) / b

        if kelly <= 0:
            return 0

        # Apply fraction (half-Kelly is common)
        kelly *= self.kelly_fraction
        risk_amount = balance * kelly
        dist = abs(entry - stop_loss)
        return risk_amount / dist if dist > 0 else 0
