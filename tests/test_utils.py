from __future__ import annotations

import asyncio
import time
from unittest.mock import patch

import pytest

from scalpx.utils.helpers import (
    RateLimiter,
    chunk_list,
    precision_round,
    safe_float,
    ts_to_iso,
    iso_to_ts,
    rate_limit,
    retry,
)


class TestPrecisionRound:
    def test_basic(self):
        assert precision_round(1.23456, 2) == 1.23
        assert precision_round(1.23456, 4) == 1.2346

    def test_zero(self):
        assert precision_round(0, 3) == 0.0

    def test_negative(self):
        assert precision_round(-1.23456, 2) == -1.23

    def test_trailing_zeros(self):
        assert precision_round(1.0, 2) == 1.0


class TestTsToIso:
    def test_known_timestamp(self):
        result = ts_to_iso(0)
        assert result == "1970-01-01T00:00:00+00:00"

    def test_recent_timestamp(self):
        result = ts_to_iso(1700000000)
        assert "2023" in result
        assert "T" in result

    def test_returns_string(self):
        assert isinstance(ts_to_iso(1700000000), str)


class TestIsoToTs:
    def test_known_value(self):
        assert iso_to_ts("1970-01-01T00:00:00+00:00") == 0

    def test_roundtrip(self):
        ts = 1700000000
        assert iso_to_ts(ts_to_iso(ts)) == ts


class TestSafeFloat:
    def test_string_number(self):
        assert safe_float("1.5") == 1.5

    def test_int_string(self):
        assert safe_float("100") == 100.0

    def test_invalid_returns_default(self):
        assert safe_float("abc", 0.0) == 0.0

    def test_none_returns_default(self):
        assert safe_float(None, -1.0) == -1.0

    def test_float_passthrough(self):
        assert safe_float(3.14) == 3.14

    def test_int_passthrough(self):
        assert safe_float(42) == 42.0

    def test_empty_string_returns_default(self):
        assert safe_float("", 99.0) == 99.0


class TestChunkList:
    def test_even_split(self):
        assert chunk_list([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]

    def test_uneven_split(self):
        assert chunk_list([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]

    def test_single_chunk(self):
        assert chunk_list([1, 2, 3], 5) == [[1, 2, 3]]

    def test_empty(self):
        assert chunk_list([], 3) == []

    def test_size_one(self):
        assert chunk_list([1, 2, 3], 1) == [[1], [2], [3]]


class TestRateLimiter:
    def test_allows_immediate_first_call(self):
        limiter = RateLimiter(max_calls=10, period=1.0)
        limiter.wait()

    def test_context_manager(self):
        with RateLimiter(max_calls=10, period=1.0) as limiter:
            limiter.wait()


def test_rate_limit_decorator():
    call_count = 0

    @rate_limit(max_calls=100, period=1.0)
    def limited():
        nonlocal call_count
        call_count += 1
        return call_count

    limited()
    limited()
    assert call_count == 2


class TestRetryDecorator:
    def test_no_exception(self):
        call_count = 0

        @retry(max_retries=3, delay=0)
        def succeed():
            nonlocal call_count
            call_count += 1
            return "ok"

        assert succeed() == "ok"
        assert call_count == 1

    def test_transient_failure_then_success(self):
        call_count = 0

        @retry(max_retries=3, delay=0, exceptions=(ValueError,))
        def flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("not yet")
            return "done"

        assert flaky() == "done"
        assert call_count == 3

    def test_max_attempts_exceeded(self):
        @retry(max_retries=2, delay=0, exceptions=(ValueError,))
        def always_fail():
            raise ValueError("nope")

        with pytest.raises(ValueError):
            always_fail()

    def test_different_exception_propagates(self):
        @retry(max_retries=3, delay=0, exceptions=(ValueError,))
        def wrong_error():
            raise TypeError("wrong type")

        with pytest.raises(TypeError):
            wrong_error()

    def test_sync_only_retry(self):
        call_count = 0

        @retry(max_retries=3, delay=0, exceptions=(ValueError,))
        def sync_flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise ValueError("retry")
            return "ok"

        assert sync_flaky() == "ok"
        assert call_count == 2
