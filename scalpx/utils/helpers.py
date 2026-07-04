"""Utility functions."""

from __future__ import annotations

import os
import re
import signal
import sys
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()


def load_config(config_path: str = "config/default.yaml") -> dict[str, Any]:
    """Load YAML configuration with environment variable resolution."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(path) as f:
        raw = f.read()

    resolved = resolve_env_vars(raw)
    config = yaml.safe_load(resolved)
    return config or {}


def resolve_env_vars(text: str) -> str:
    """Replace ${VAR_NAME} patterns with environment variable values."""
    def replacer(match: re.Match) -> str:
        var_name = match.group(1)
        return os.environ.get(var_name, "")

    return re.sub(r"\$\{(\w+)\}", replacer, text)


def setup_signal_handlers(engine: Any) -> None:
    """Set up graceful shutdown signal handlers."""
    def _shutdown(signum, frame):
        signal_name = signal.Signals(signum).name
        print(f"\nReceived {signal_name}, shutting down gracefully...")
        if hasattr(engine, "running"):
            engine.running = False

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)