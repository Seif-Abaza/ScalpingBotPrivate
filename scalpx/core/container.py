"""Simple dependency injection container."""

from __future__ import annotations

import logging
from typing import Any, Optional, Type

logger = logging.getLogger("scalpx.container")


class Container:
    """Lightweight DI container for wiring components together."""

    def __init__(self) -> None:
        self._instances: dict[str, Any] = {}
        self._factories: dict[str, callable] = {}

    def register(self, name: str, instance: Any) -> None:
        self._instances[name] = instance
        logger.debug("Registered: %s", name)

    def register_factory(self, name: str, factory: callable) -> None:
        self._factories[name] = factory

    def resolve(self, name: str) -> Any:
        if name in self._instances:
            return self._instances[name]
        if name in self._factories:
            instance = self._factories[name]()
            self._instances[name] = instance
            return instance
        raise KeyError(f"Dependency '{name}' not registered")

    def has(self, name: str) -> bool:
        return name in self._instances or name in self._factories

    def reset(self) -> None:
        self._instances.clear()
        self._factories.clear()