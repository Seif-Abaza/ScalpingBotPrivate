"""Common utility functions."""

from __future__ import annotations

import time
import functools
import logging
from typing import Callable, TypeVar

log = logging.getLogger("scalpx.utils")

T = TypeVar("T")


def retry(
    max_retries: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: tuple = (Exception,),
) -> Callable:
    """Decorator that retries a function on failure with exponential backoff.

    Args:
        max_retries: Maximum number of retry attempts.
        delay: Initial delay in seconds.
        backoff: Multiplier applied to delay after each retry.
        exceptions: Tuple of exception types to catch.
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exc = None
            current_delay = delay
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exc = e
                    if attempt < max_retries:
                        log.warning(
                            "Retry %d/%d for %s: %s",
                            attempt + 1, max_retries, func.__name__, e,
                        )
                        time.sleep(current_delay)
                        current_delay *= backoff
                    else:
                        log.error(
                            "All %d retries exhausted for %s: %s",
                            max_retries, func.__name__, e,
                        )
            raise last_exc  # type: ignore
        return wrapper
    return decorator


def precision_round(value: float, precision: int = 8) -> float:
    """Round a value to the given decimal precision."""
    return round(value, precision)


def ts_to_iso(timestamp: float) -> str:
    """Convert a Unix timestamp (seconds) to ISO-8601 string."""
    from datetime import datetime, timezone
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def iso_to_ts(iso_string: str) -> float:
    """Convert an ISO-8601 string to Unix timestamp (seconds)."""
    from datetime import datetime
    dt = datetime.fromisoformat(iso_string.replace("Z", "+00:00"))
    return dt.timestamp()


class RateLimiter:
    """Simple token-bucket rate limiter.

    Args:
        max_calls: Maximum number of calls per period.
        period: Time period in seconds.
    """

    def __init__(self, max_calls: int, period: float):
        self.max_calls = max_calls
        self.period = period
        self._calls: list[float] = []

    def wait(self) -> None:
        """Block until a call is allowed."""
        now = time.time()
        # Remove expired tokens
        self._calls = [t for t in self._calls if now - t < self.period]
        if len(self._calls) >= self.max_calls:
            sleep_time = self.period - (now - self._calls[0])
            if sleep_time > 0:
                time.sleep(sleep_time)
        self._calls.append(time.time())

    def __enter__(self):
        self.wait()
        return self

    def __exit__(self, *args):
        pass


def rate_limit(max_calls: int, period: float) -> Callable:
    """Decorator that rate-limits function calls.

    Args:
        max_calls: Maximum calls per period.
        period: Time window in seconds.
    """
    limiter = RateLimiter(max_calls, period)

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            limiter.wait()
            return func(*args, **kwargs)
        return wrapper
    return decorator


def safe_float(value, default: float = 0.0) -> float:
    """Safely convert a value to float."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def chunk_list(lst: list, chunk_size: int) -> list[list]:
    """Split a list into chunks of the given size."""
    return [lst[i:i + chunk_size] for i in range(0, len(lst), chunk_size)]
