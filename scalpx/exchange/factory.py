"""Exchange factory for creating exchange adapters."""

from __future__ import annotations

from typing import Any, Type

from scalpx.exchange.base import BaseExchange
from scalpx.exchange.bybit import BybitExchange


class ExchangeFactory:
    """Factory for creating exchange adapter instances."""

    _registry: dict[str, Type[BaseExchange]] = {
        "bybit": BybitExchange,
    }

    @classmethod
    def create(cls, config: dict[str, Any]) -> BaseExchange:
        exchange_id = config.get("id", "bybit").lower()
        if exchange_id not in cls._registry:
            raise ValueError(
                f"Exchange '{exchange_id}' not supported. "
                f"Available: {list(cls._registry.keys())}"
            )
        return cls._registry[exchange_id](config)

    @classmethod
    def register(cls, name: str, adapter_class: Type[BaseExchange]) -> None:
        cls._registry[name.lower()] = adapter_class