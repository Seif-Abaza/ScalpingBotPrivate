"""Exchange factory — creates exchange adapters by ID."""

from __future__ import annotations

import logging
from typing import Any, Type

from scalpx.exchange.base import BaseExchange
from scalpx.core.registry import PluginRegistry

log = logging.getLogger("scalpx.exchange.factory")

# Built-in exchange registry
_exchange_registry = PluginRegistry("exchanges")


def register_built_in_exchanges() -> None:
    """Register all built-in exchange adapters."""
    from scalpx.exchange.bybit import ByBitExchange

    _exchange_registry.register("bybit", ByBitExchange)


# Auto-register on import
register_built_in_exchanges()


class ExchangeFactory:
    """Factory for creating exchange adapter instances."""

    @staticmethod
    def create(
        exchange_id: str,
        api_key: str,
        api_secret: str,
        sandbox: bool = True,
        trading_mode: str = "futures",
        **kwargs: Any,
    ) -> BaseExchange:
        """Create an exchange adapter instance.

        Args:
            exchange_id: Exchange identifier ('bybit', etc.)
            api_key: API key
            api_secret: API secret
            sandbox: Use testnet
            trading_mode: 'spot' or 'futures'
            **kwargs: Additional exchange-specific options

        Returns:
            BaseExchange instance

        Raises:
            ValueError: If exchange_id is not registered
        """
        if not _exchange_registry.has(exchange_id):
            available = _exchange_registry.keys()
            raise ValueError(
                f"Unknown exchange '{exchange_id}'. Available: {available}"
            )

        cls = _exchange_registry.get(exchange_id)
        if cls is None:
            raise ValueError(f"Exchange '{exchange_id}' returned None")

        return cls(
            api_key=api_key,
            api_secret=api_secret,
            sandbox=sandbox,
            trading_mode=trading_mode,
            **kwargs,
        )

    @staticmethod
    def register(exchange_id: str, cls: Type[BaseExchange]) -> None:
        """Register a custom exchange adapter."""
        _exchange_registry.register(exchange_id, cls)
        log.info("Registered custom exchange: %s", exchange_id)

    @staticmethod
    def available() -> list[str]:
        """List all available exchange IDs."""
        return _exchange_registry.keys()
