"""
Test utilities for handling API rate limiting and retries.
"""

import asyncio
import random
import time
from typing import Callable, Any, Optional
from functools import wraps
import structlog
from hyperliquid.utils.error import ClientError

logger = structlog.get_logger()


class RateLimitHandler:
    """
    Smart rate limit handler for API tests.
    """

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        jitter: bool = True
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.jitter = jitter
        self.retry_counts = {}

    def calculate_delay(self, attempt: int) -> float:
        """Calculate delay with exponential backoff and optional jitter."""
        delay = min(self.base_delay * (2 ** attempt), self.max_delay)

        if self.jitter:
            # Add random jitter (±25%)
            jitter_range = delay * 0.25
            delay += random.uniform(-jitter_range, jitter_range)

        return max(0.1, delay)  # Minimum 100ms delay

    async def execute_with_retry(
        self,
        func: Callable,
        *args,
        test_name: str = "unknown",
        **kwargs
    ) -> Any:
        """
        Execute function with intelligent retry on 429 errors.
        """
        last_exception = None

        for attempt in range(self.max_retries + 1):
            try:
                logger.debug(
                    "API call attempt",
                    test_name=test_name,
                    attempt=attempt + 1,
                    max_attempts=self.max_retries + 1
                )

                result = await func(*args, **kwargs)

                # Success - reset retry count and return
                if test_name in self.retry_counts:
                    del self.retry_counts[test_name]

                logger.debug(
                    "API call succeeded",
                    test_name=test_name,
                    attempt=attempt + 1
                )
                return result

            except ClientError as e:
                last_exception = e

                # Check if it's a 429 rate limit error
                # ClientError has status_code as first argument
                if hasattr(e, 'status_code') and e.status_code == 429:

                        if attempt < self.max_retries:
                            delay = self.calculate_delay(attempt)

                            # Track retry statistics
                            self.retry_counts[test_name] = self.retry_counts.get(test_name, 0) + 1

                            logger.warning(
                                "Rate limit hit, retrying",
                                test_name=test_name,
                                attempt=attempt + 1,
                                delay_seconds=delay,
                                total_retries=self.retry_counts[test_name]
                            )

                            await asyncio.sleep(delay)
                            continue
                        else:
                            logger.error(
                                "Rate limit exceeded max retries",
                                test_name=test_name,
                                total_attempts=attempt + 1,
                                total_retries=self.retry_counts.get(test_name, 0)
                            )

                # Re-raise non-429 errors immediately
                raise e

            except Exception as e:
                # Re-raise non-ClientError exceptions immediately
                last_exception = e
                raise e

        # If we get here, we've exhausted all retries
        raise last_exception

    def get_retry_stats(self) -> dict:
        """Get statistics about retry attempts."""
        return {
            "total_tests_retried": len(self.retry_counts),
            "retry_counts_by_test": self.retry_counts.copy(),
            "total_retries": sum(self.retry_counts.values())
        }


def with_rate_limit_retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0
):
    """
    Decorator for test methods that automatically handles 429 rate limiting.

    Usage:
        @with_rate_limit_retry(max_retries=5, base_delay=2.0)
        async def test_api_call(self):
            result = await self.client.get_meta_info()
            assert result is not None
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            handler = RateLimitHandler(
                max_retries=max_retries,
                base_delay=base_delay,
                max_delay=max_delay
            )

            # Extract test name from function
            test_name = getattr(func, '__name__', 'unknown')
            if args and hasattr(args[0], '__class__'):
                test_name = f"{args[0].__class__.__name__}.{test_name}"

            return await handler.execute_with_retry(
                func, *args, test_name=test_name, **kwargs
            )
        return wrapper
    return decorator


def with_api_rate_limiting(func):
    """
    Simple decorator that adds standard rate limit handling to API test methods.
    """
    return with_rate_limit_retry(max_retries=3, base_delay=1.0, max_delay=30.0)(func)


class APITestSession:
    """
    Test session manager that handles rate limiting across multiple tests.
    """

    def __init__(self, global_delay: float = 0.5):
        self.global_delay = global_delay
        self.last_call_time = 0
        self.handler = RateLimitHandler()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        # Print final statistics
        stats = self.handler.get_retry_stats()
        if stats["total_retries"] > 0:
            logger.info(
                "API test session completed",
                **stats
            )

    async def call_api(self, func: Callable, *args, test_name: str = None, **kwargs):
        """
        Make API call with global rate limiting and retry logic.
        """
        # Add global delay between calls
        now = time.time()
        time_since_last = now - self.last_call_time
        if time_since_last < self.global_delay:
            await asyncio.sleep(self.global_delay - time_since_last)

        try:
            result = await self.handler.execute_with_retry(
                func, *args, test_name=test_name or "api_call", **kwargs
            )
            return result
        finally:
            self.last_call_time = time.time()


# Pytest fixture for easy use
import pytest

@pytest.fixture
async def api_session():
    """
    Pytest fixture that provides an API session with rate limiting.

    Usage:
        async def test_multiple_api_calls(api_session):
            result1 = await api_session.call_api(
                client.get_meta_info, test_name="get_meta_info"
            )
            result2 = await api_session.call_api(
                client.get_user_state, "0x123", test_name="get_user_state"
            )
    """
    async with APITestSession() as session:
        yield session