"""Base indicator interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import pandas as pd


class BaseIndicator(ABC):
    """Abstract base for all indicators."""

    name: str = "Base"
    category: str = "unknown"

    @abstractmethod
    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute indicator and add columns to DataFrame."""

    def required_columns(self) -> list[str]:
        """Columns required before computation."""
        return ["open", "high", "low", "close", "volume"]
