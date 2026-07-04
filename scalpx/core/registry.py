"""Plugin registry for dynamic loading of components."""

from __future__ import annotations

import logging
from typing import Any, Callable, Type

logger = logging.getLogger("scalpx.registry")


class PluginRegistry:
    """Central registry for plugins: strategies, indicators, exchanges, risk modules."""

    def __init__(self) -> None:
        self._strategies: dict[str, Type] = {}
        self._indicators: dict[str, Type] = {}
        self._exchanges: dict[str, Type] = {}
        self._risk_modules: dict[str, Type] = {}
        self._execution_modules: dict[str, Type] = {}

    # ── Strategy registration ─────────────────────────────
    def register_strategy(self, name: str, cls: Type) -> None:
        self._strategies[name.lower()] = cls
        logger.info("Registered strategy: %s", name)

    def get_strategy(self, name: str) -> Type:
        key = name.lower()
        if key not in self._strategies:
            raise KeyError(f"Strategy '{name}' not registered. Available: {list(self._strategies)}")
        return self._strategies[key]

    def list_strategies(self) -> list[str]:
        return list(self._strategies.keys())

    # ── Indicator registration ────────────────────────────
    def register_indicator(self, name: str, cls: Type) -> None:
        self._indicators[name.lower()] = cls
        logger.info("Registered indicator: %s", name)

    def get_indicator(self, name: str) -> Type:
        key = name.lower()
        if key not in self._indicators:
            raise KeyError(f"Indicator '{name}' not registered.")
        return self._indicators[key]

    def list_indicators(self) -> list[str]:
        return list(self._indicators.keys())

    # ── Exchange registration ─────────────────────────────
    def register_exchange(self, name: str, cls: Type) -> None:
        self._exchanges[name.lower()] = cls

    def get_exchange(self, name: str) -> Type:
        return self._exchanges[name.lower()]

    def list_exchanges(self) -> list[str]:
        return list(self._exchanges.keys())

    # ── Risk module registration ──────────────────────────
    def register_risk_module(self, name: str, cls: Type) -> None:
        self._risk_modules[name.lower()] = cls

    def get_risk_module(self, name: str) -> Type:
        return self._risk_modules[name.lower()]

    # ── Execution module registration ─────────────────────
    def register_execution(self, name: str, cls: Type) -> None:
        self._execution_modules[name.lower()] = cls

    def get_execution(self, name: str) -> Type:
        return self._execution_modules[name.lower()]

    # ── Auto-register from decorators ─────────────────────
    def strategy(self, name: str) -> Callable:
        def decorator(cls: Type) -> Type:
            self.register_strategy(name, cls)
            return cls
        return decorator

    def indicator(self, name: str) -> Callable:
        def decorator(cls: Type) -> Type:
            self.register_indicator(name, cls)
            return cls
        return decorator


# Global registry instance
registry = PluginRegistry()