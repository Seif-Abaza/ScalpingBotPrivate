"""Structured multi-file logging setup."""

from __future__ import annotations

import logging
import logging.handlers
import os
from pathlib import Path
from typing import Any


class ComponentFilter(logging.Filter):
    """Route log records to specific files based on component name."""

    def __init__(self, component: str) -> None:
        super().__init__()
        self.component = component

    def filter(self, record: logging.LogRecord) -> bool:
        return self.component in record.name


def setup_logging(config: dict[str, Any]) -> None:
    """Set up structured logging with separate files per component."""
    log_dir = Path(config.get("dir", "logs"))
    log_dir.mkdir(parents=True, exist_ok=True)

    level = getattr(logging, config.get("level", "INFO").upper(), logging.INFO)
    max_bytes = config.get("max_size_mb", 50) * 1024 * 1024
    backup_count = config.get("backup_count", 5)

    # Root logger
    root = logging.getLogger()
    root.setLevel(level)

    # Console handler
    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(logging.Formatter(
        "%(asctime)s │ %(levelname)-8s │ %(name)-25s │ %(message)s",
        datefmt="%H:%M:%S",
    ))
    root.addHandler(console)

    # File handlers for each component
    file_configs = {
        "orders": "scalpx.orders",
        "errors": "",  # All errors
        "strategy": "scalpx.strategy",
        "exchange": "scalpx.exchange",
        "performance": "scalpx.backtest",
    }

    for filename, component in file_configs.items():
        filepath = log_dir / f"{filename}.log"
        handler = logging.handlers.RotatingFileHandler(
            filepath, maxBytes=max_bytes, backupCount=backup_count,
        )
        handler.setLevel(level if filename != "errors" else logging.ERROR)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        ))
        if component:
            handler.addFilter(ComponentFilter(component))
        else:
            handler.setLevel(logging.ERROR)
        root.addHandler(handler)

    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("ccxt").setLevel(logging.WARNING)
    logging.getLogger("pybit").setLevel(logging.WARNING)