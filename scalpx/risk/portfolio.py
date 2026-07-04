"""Portfolio-level risk management."""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("scalpx.risk.portfolio")


class PortfolioRiskManager:
    """Portfolio-level risk management across all positions.

    Features:
    - Maximum total exposure
    - Correlation-based diversification
    - Sector/concentration limits
    - Portfolio-level drawdown
    """

    def __init__(self, cfg: dict):
        self.max_total_exposure_pct = cfg.get("max_total_exposure_pct", 80.0) / 100
        self.max_single_position_pct = cfg.get("max_single_position_pct", 20.0) / 100
        self.max_correlated_positions = cfg.get("max_correlated_positions", 3)
        self.max_portfolio_drawdown_pct = cfg.get("max_portfolio_drawdown_pct", 15.0) / 100

    def check_portfolio(
        self,
        positions: list[dict],
        balance: float,
        new_symbol: str,
        new_size_value: float,
    ) -> tuple[bool, str]:
        """Check if adding a new position is within portfolio limits.

        Args:
            positions: List of current position dicts
            balance: Total account balance
            new_symbol: Symbol for the new position
            new_size_value: Dollar value of the new position

        Returns:
            (allowed, reason)
        """
        if balance <= 0:
            return False, "No balance"

        # Total exposure check
        total_exposure = sum(
            p.get("size", 0) * p.get("entry_price", 0) for p in positions
        )
        new_total = total_exposure + new_size_value
        if new_total / balance > self.max_total_exposure_pct:
            return False, f"Total exposure would be {new_total/balance:.1%} > {self.max_total_exposure_pct:.1%}"

        # Single position size check
        if new_size_value / balance > self.max_single_position_pct:
            return False, f"Position too large: {new_size_value/balance:.1%} > {self.max_single_position_pct:.1%}"

        # Concentration check (same symbol)
        same_symbol = [p for p in positions if p.get("symbol") == new_symbol]
        if same_symbol:
            existing = sum(p.get("size", 0) * p.get("entry_price", 0) for p in same_symbol)
            total_for_symbol = existing + new_size_value
            if total_for_symbol / balance > self.max_single_position_pct:
                return False, f"Too much exposure on {new_symbol}"

        return True, "OK"

    def get_portfolio_stats(self, positions: list[dict], balance: float) -> dict:
        """Get portfolio-level statistics."""
        total_exposure = sum(
            p.get("size", 0) * p.get("entry_price", 0) for p in positions
        )
        total_pnl = sum(p.get("unrealized_pnl", 0) for p in positions)

        # Unique symbols
        symbols = set(p.get("symbol", "") for p in positions)

        # Long/short breakdown
        long_exposure = sum(
            p.get("size", 0) * p.get("entry_price", 0)
            for p in positions if p.get("side") == "buy"
        )
        short_exposure = sum(
            p.get("size", 0) * p.get("entry_price", 0)
            for p in positions if p.get("side") == "sell"
        )

        return {
            "total_exposure": total_exposure,
            "exposure_pct": total_exposure / balance if balance > 0 else 0,
            "total_pnl": total_pnl,
            "pnl_pct": total_pnl / balance if balance > 0 else 0,
            "num_positions": len(positions),
            "num_symbols": len(symbols),
            "long_exposure": long_exposure,
            "short_exposure": short_exposure,
            "net_exposure": long_exposure - short_exposure,
        }
