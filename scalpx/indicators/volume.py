"""Volume indicators: OBV, Volume Profile."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scalpx.indicators.base import BaseIndicator


class OBV(BaseIndicator):
    name = "obv"
    category = "volume"

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        direction = result["close"].diff().apply(lambda x: 1 if x > 0 else (-1 if x < 0 else 0))
        result["obv"] = (result["volume"] * direction).cumsum()
        return result


class VolumeProfile(BaseIndicator):
    name = "volume_profile"
    category = "volume"

    def __init__(self, bins: int = 50) -> None:
        self.bins = bins

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        price_bins = np.linspace(result["low"].min(), result["high"].max(), self.bins + 1)
        bin_centers = (price_bins[:-1] + price_bins[1:]) / 2
        volume_at_price = np.zeros(self.bins)

        for _, row in result.iterrows():
            for j in range(self.bins):
                if price_bins[j] <= row["close"] < price_bins[j + 1]:
                    volume_at_price[j] += row["volume"]
                    break

        poc_idx = np.argmax(volume_at_price)
        result.attrs["volume_profile"] = {
            "poc_price": float(bin_centers[poc_idx]),
            "poc_volume": float(volume_at_price[poc_idx]),
            "bins": bin_centers.tolist(),
            "volumes": volume_at_price.tolist(),
        }
        return result