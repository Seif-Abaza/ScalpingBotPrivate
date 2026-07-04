"""Base indicator class."""

from __future__ import annotations

import abc
from typing import Optional

import numpy as np
import pandas as pd


class BaseIndicator(abc.ABC):
    """Abstract base for all indicators."""

    name: str = "base"
    category: str = "unknown"

    @abc.abstractmethod
    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        """Calculate indicator values. Input df must have OHLCV columns."""
        ...

    def __call__(self, df: pd.DataFrame) -> pd.DataFrame:
        return self.calculate(df)

    def get_latest(self, df: pd.DataFrame) -> dict:
        """Get latest indicator values as dict."""
        result = self.calculate(df)
        return {col: result[col].iloc[-1] for col in result.columns if col not in df.columns}