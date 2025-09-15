"""
Advanced rate limiting with exponential backoff and circuit breaker patterns.
"""

import asyncio
import time
import random
from typing import Dict, Any, Optional, Callable
from datetime import datetime
from enum import Enum
import structlog
from dataclasses import dataclass

# Import rate limit error for specific handling
try:
    from ..api import RateLimitError
except ImportError:
    # Define a placeholder if import fails
    class RateLimitError(Exception):
        def __init__(self, message: str, retry_after: int = None):
            super().__init__(message)
            self.retry_after = retry_after

logger = structlog.get_logger()


class CircuitState(Enum):
    """Circuit breaker states"""

    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Circuit is open, failing fast
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class BackoffStrategy:
    """Configuration for exponential backoff"""

    initial_delay: float = 1.0
    max_delay: float = 60.0
    multiplier: float = 2.0
    jitter: bool = True
    max_retries: int = 5


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker"""

    failure_threshold: int = 5
    success_threshold: int = 3
    timeout: float = 60.0  # seconds to wait before trying half-open


@dataclass
class RateLimitConfig:
    """Configuration for rate limiting"""

    requests_per_second: float = 10.0
    burst_size: int = 20
    window_size: float = 60.0  # sliding window in seconds


class ExponentialBackoff:
    """Implements exponential backoff with jitter"""

    def __init__(self, strategy: BackoffStrategy):
        self.strategy = strategy
        self.attempt = 0

    def reset(self):
        """Reset the backoff state"""
        self.attempt = 0

    async def wait(self) -> bool:
        """
        Wait for the next retry attempt.
        Returns True if should retry, False if max retries exceeded.
        """
        if self.attempt >= self.strategy.max_retries:
            return False

        if self.attempt > 0:  # Don't wait on first attempt
            delay = min(
                self.strategy.initial_delay
                * (self.strategy.multiplier ** (self.attempt - 1)),
                self.strategy.max_delay,
            )

            if self.strategy.jitter:
                # Add jitter to prevent thundering herd
                delay *= 0.5 + random.random() * 0.5

            logger.info(
                "Exponential backoff delay",
                attempt=self.attempt,
                delay=delay,
                max_retries=self.strategy.max_retries,
            )

            await asyncio.sleep(delay)

        self.attempt += 1
        return True

    def should_retry(self, exception: Exception) -> bool:
        """Determine if the exception is retryable"""
        # Rate limit errors are always retryable
        if isinstance(exception, RateLimitError):
            return True

        # Add logic here to determine which exceptions should trigger retry
        # For now, consider most exceptions as retryable except for auth errors
        exception_str = str(exception).lower()
        non_retryable = [
            "unauthorized",
            "forbidden",
            "invalid api key",
            "authentication",
        ]

        for non_retry in non_retryable:
            if non_retry in exception_str:
                return False

        return True


class CircuitBreaker:
    """Implements circuit breaker pattern"""

    def __init__(self, config: CircuitBreakerConfig):
        self.config = config
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.lock = asyncio.Lock()

    async def call(self, func: Callable, *args, **kwargs):
        """
        Execute function with circuit breaker protection.
        """
        async with self.lock:
            if self.state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    self.state = CircuitState.HALF_OPEN
                    self.success_count = 0
                    logger.info("Circuit breaker moving to HALF_OPEN state")
                else:
                    raise Exception("Circuit breaker is OPEN - failing fast")

        try:
            result = (
                await func(*args, **kwargs)
                if asyncio.iscoroutinefunction(func)
                else func(*args, **kwargs)
            )
            await self._on_success()
            return result

        except Exception as e:
            await self._on_failure()
            raise e

    async def _on_success(self):
        """Handle successful call"""
        async with self.lock:
            if self.state == CircuitState.HALF_OPEN:
                self.success_count += 1
                if self.success_count >= self.config.success_threshold:
                    self.state = CircuitState.CLOSED
                    self.failure_count = 0
                    logger.info("Circuit breaker reset to CLOSED state")
            elif self.state == CircuitState.CLOSED:
                self.failure_count = 0

    async def _on_failure(self):
        """Handle failed call"""
        async with self.lock:
            self.failure_count += 1
            self.last_failure_time = datetime.utcnow()

            if self.state == CircuitState.HALF_OPEN:
                self.state = CircuitState.OPEN
                logger.warning("Circuit breaker opened from HALF_OPEN state")
            elif (
                self.state == CircuitState.CLOSED
                and self.failure_count >= self.config.failure_threshold
            ):
                self.state = CircuitState.OPEN
                logger.warning(
                    "Circuit breaker opened due to failure threshold",
                    failures=self.failure_count,
                    threshold=self.config.failure_threshold,
                )

    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to try reset"""
        if not self.last_failure_time:
            return True

        time_since_failure = datetime.utcnow() - self.last_failure_time
        return time_since_failure.total_seconds() >= self.config.timeout

    def get_state(self) -> Dict[str, Any]:
        """Get current circuit breaker state"""
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "last_failure_time": (
                self.last_failure_time.isoformat() if self.last_failure_time else None
            ),
        }


class SlidingWindowRateLimiter:
    """Advanced sliding window rate limiter"""

    def __init__(self, config: RateLimitConfig):
        self.config = config
        self.requests = []  # List of (timestamp, weight) tuples
        self.lock = asyncio.Lock()

    async def acquire(self, weight: int = 1) -> bool:
        """Try to acquire rate limit tokens"""
        async with self.lock:
            now = time.time()

            # Clean old requests outside the window
            cutoff = now - self.config.window_size
            self.requests = [req for req in self.requests if req[0] > cutoff]

            # Check current load
            current_weight = sum(req[1] for req in self.requests)
            max_requests = self.config.requests_per_second * self.config.window_size

            if current_weight + weight <= max_requests:
                self.requests.append((now, weight))
                logger.debug(
                    "Rate limit acquired",
                    weight=weight,
                    current_load=current_weight + weight,
                    max_capacity=max_requests,
                )
                return True
            else:
                logger.warning(
                    "Rate limit exceeded",
                    weight=weight,
                    current_load=current_weight,
                    would_be=current_weight + weight,
                    max_capacity=max_requests,
                )
                return False

    async def wait_for_capacity(self, weight: int = 1) -> None:
        """Wait until capacity is available"""
        while not await self.acquire(weight):
            # Calculate wait time based on oldest request in window
            if self.requests:
                oldest_request_time = min(req[0] for req in self.requests)
                wait_time = max(
                    0.1, oldest_request_time + self.config.window_size - time.time()
                )
                wait_time = min(wait_time, 1.0)  # Cap at 1 second
            else:
                wait_time = 0.1

            logger.debug("Waiting for rate limit capacity", wait_time=wait_time)
            await asyncio.sleep(wait_time)

    def get_status(self) -> Dict[str, Any]:
        """Get current rate limiter status"""
        now = time.time()
        cutoff = now - self.config.window_size
        active_requests = [req for req in self.requests if req[0] > cutoff]
        current_load = sum(req[1] for req in active_requests)
        max_capacity = self.config.requests_per_second * self.config.window_size

        return {
            "current_load": current_load,
            "max_capacity": max_capacity,
            "utilization": current_load / max_capacity if max_capacity > 0 else 0,
            "active_requests": len(active_requests),
            "requests_per_second": self.config.requests_per_second,
            "window_size": self.config.window_size,
        }


class AdvancedRateLimiter:
    """
    Comprehensive rate limiter with exponential backoff and circuit breaker.
    """

    def __init__(
        self,
        rate_config: Optional[RateLimitConfig] = None,
        backoff_strategy: Optional[BackoffStrategy] = None,
        circuit_config: Optional[CircuitBreakerConfig] = None,
    ):
        self.rate_config = rate_config or RateLimitConfig()
        self.backoff_strategy = backoff_strategy or BackoffStrategy()
        self.circuit_config = circuit_config or CircuitBreakerConfig()

        self.rate_limiter = SlidingWindowRateLimiter(self.rate_config)
        self.circuit_breaker = CircuitBreaker(self.circuit_config)
        self._stats = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "rate_limited_requests": 0,
            "circuit_breaker_rejections": 0,
        }

    async def execute(
        self,
        func: Callable,
        *args,
        weight: int = 1,
        enable_retries: bool = True,
        **kwargs,
    ):
        """
        Execute function with comprehensive rate limiting and retry logic.
        """
        self._stats["total_requests"] += 1
        backoff = ExponentialBackoff(self.backoff_strategy)

        while True:
            try:
                # Check circuit breaker
                if self.circuit_breaker.state == CircuitState.OPEN:
                    self._stats["circuit_breaker_rejections"] += 1
                    raise Exception("Circuit breaker is OPEN")

                # Wait for rate limit capacity
                await self.rate_limiter.wait_for_capacity(weight)

                # Execute with circuit breaker protection
                result = await self.circuit_breaker.call(func, *args, **kwargs)

                self._stats["successful_requests"] += 1
                backoff.reset()
                return result

            except RateLimitError as e:
                self._stats["failed_requests"] += 1
                self._stats["rate_limited_requests"] += 1

                if not enable_retries:
                    logger.error("Rate limit error without retry enabled", error=str(e))
                    raise e

                # Handle rate limit with server-specified retry_after
                if e.retry_after:
                    retry_delay = min(e.retry_after, 60)  # Cap at 60 seconds
                    logger.warning(
                        "Rate limited, using server retry_after",
                        attempt=backoff.attempt,
                        retry_after=retry_delay,
                        error=str(e),
                    )
                    await asyncio.sleep(retry_delay)
                else:
                    # Use exponential backoff if no retry_after
                    if not await backoff.wait():
                        logger.error(
                            "Rate limit retries exhausted",
                            max_retries=self.backoff_strategy.max_retries,
                            error=str(e),
                        )
                        raise e

                    logger.warning(
                        "Rate limited, using exponential backoff",
                        attempt=backoff.attempt,
                        error=str(e),
                    )

            except Exception as e:
                self._stats["failed_requests"] += 1

                if not enable_retries or not backoff.should_retry(e):
                    logger.error(
                        "Request failed without retry",
                        error=str(e),
                        enable_retries=enable_retries,
                        should_retry=backoff.should_retry(e),
                    )
                    raise e

                if not await backoff.wait():
                    logger.error(
                        "Request failed after maximum retries",
                        max_retries=self.backoff_strategy.max_retries,
                        error=str(e),
                    )
                    raise e

                logger.warning(
                    "Request failed, retrying", attempt=backoff.attempt, error=str(e)
                )

    async def execute_batch(
        self, requests: list, max_concurrent: int = 5, preserve_order: bool = True
    ) -> list:
        """
        Execute multiple requests with rate limiting and concurrency control.
        """
        if preserve_order:
            results = []
            for request in requests:
                func, args, kwargs = (
                    request if len(request) == 3 else (request[0], request[1], {})
                )
                result = await self.execute(func, *args, **kwargs)
                results.append(result)
            return results
        else:
            # Execute with limited concurrency
            semaphore = asyncio.Semaphore(max_concurrent)

            async def execute_one(request):
                async with semaphore:
                    func, args, kwargs = (
                        request if len(request) == 3 else (request[0], request[1], {})
                    )
                    return await self.execute(func, *args, **kwargs)

            tasks = [execute_one(request) for request in requests]
            return await asyncio.gather(*tasks)

    def get_comprehensive_status(self) -> Dict[str, Any]:
        """Get comprehensive status of all components"""
        return {
            "rate_limiter": self.rate_limiter.get_status(),
            "circuit_breaker": self.circuit_breaker.get_state(),
            "statistics": self._stats.copy(),
            "configuration": {
                "rate_config": {
                    "requests_per_second": self.rate_config.requests_per_second,
                    "burst_size": self.rate_config.burst_size,
                    "window_size": self.rate_config.window_size,
                },
                "backoff_strategy": {
                    "initial_delay": self.backoff_strategy.initial_delay,
                    "max_delay": self.backoff_strategy.max_delay,
                    "multiplier": self.backoff_strategy.multiplier,
                    "max_retries": self.backoff_strategy.max_retries,
                },
                "circuit_config": {
                    "failure_threshold": self.circuit_config.failure_threshold,
                    "success_threshold": self.circuit_config.success_threshold,
                    "timeout": self.circuit_config.timeout,
                },
            },
        }

    def reset_stats(self):
        """Reset statistics"""
        self._stats = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "rate_limited_requests": 0,
            "circuit_breaker_rejections": 0,
        }

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check of the rate limiter"""
        status = self.get_comprehensive_status()

        # Calculate health metrics
        total_requests = status["statistics"]["total_requests"]
        success_rate = (
            status["statistics"]["successful_requests"] / total_requests
            if total_requests > 0
            else 1.0
        )

        circuit_health = status["circuit_breaker"]["state"] != "open"
        rate_limit_utilization = status["rate_limiter"]["utilization"]

        overall_health = (
            success_rate > 0.95 and circuit_health and rate_limit_utilization < 0.9
        )

        return {
            "healthy": overall_health,
            "success_rate": success_rate,
            "circuit_breaker_healthy": circuit_health,
            "rate_limit_utilization": rate_limit_utilization,
            "details": status,
        }
