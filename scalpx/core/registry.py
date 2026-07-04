"""Plugin registry for dynamic component loading."""

from __future__ import annotations

import logging
from typing import Any, Callable, Type

log = logging.getLogger("scalpx.registry")


class PluginRegistry:
    """Generic plugin registry for strategies, indicators, exchanges, etc.

    Usage:
        registry = PluginRegistry("strategies")
        registry.register("ema_cross", EMACrossover)
        cls = registry.get("ema_cross")
    """

    def __init__(self, name: str):
        self.name = name
        self._plugins: dict[str, Type] = {}
        self._factories: dict[str, Callable] = {}

    def register(self, key: str, cls: Type) -> None:
        """Register a class by key."""
        self._plugins[key] = cls
        log.debug("Registered %s.%s", self.name, key)

    def register_factory(self, key: str, factory: Callable) -> None:
        """Register a factory function by key."""
        self._factories[key] = factory
        log.debug("Registered factory %s.%s", self.name, key)

    def get(self, key: str) -> Type | None:
        """Get a registered class by key."""
        return self._plugins.get(key)

    def create(self, key: str, *args: Any, **kwargs: Any) -> Any:
        """Create an instance from a registered class or factory."""
        if key in self._factories:
            return self._factories[key](*args, **kwargs)
        cls = self._plugins.get(key)
        if cls is None:
            raise KeyError(f"Plugin '{key}' not found in '{self.name}' registry")
        return cls(*args, **kwargs)

    def has(self, key: str) -> bool:
        """Check if a key is registered."""
        return key in self._plugins or key in self._factories

    def keys(self) -> list[str]:
        """List all registered keys."""
        return list(set(self._plugins.keys()) | set(self._factories.keys()))

    def list_plugins(self) -> list[dict[str, str]]:
        """List all registered plugins with metadata."""
        result = []
        for key, cls in self._plugins.items():
            result.append({
                "key": key,
                "name": getattr(cls, "name", cls.__name__),
                "description": (cls.__doc__ or "").split("\n")[0].strip(),
            })
        return result
