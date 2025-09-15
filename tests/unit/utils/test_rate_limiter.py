"""
Tests for the Advanced Rate Limiter with exponential backoff and circuit breaker.
"""

import pytest
import asyncio
import time

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from trading.advanced_rate_limiter import (
    AdvancedRateLimiter,
    SlidingWindowRateLimiter,
    CircuitBreaker,
    ExponentialBackoff,
    BackoffStrategy,
    CircuitBreakerConfig,
    RateLimitConfig,
    CircuitState,
)


class TestExponentialBackoff:
    """Test exponential backoff functionality"""

    @pytest.fixture
    def backoff_strategy(self):
        return BackoffStrategy(
            initial_delay=0.1,
            max_delay=1.0,
            multiplier=2.0,
            jitter=False,  # Disable jitter for predictable tests
            max_retries=3,
        )

    @pytest.fixture
    def backoff(self, backoff_strategy):
        return ExponentialBackoff(backoff_strategy)

    @pytest.mark.asyncio
    async def test_exponential_backoff_timing(self, backoff):
        """Test that backoff delays increase exponentially"""
        start_time = time.time()

        # First attempt should not wait
        assert await backoff.wait() is True
        first_duration = time.time() - start_time
        assert first_duration < 0.05  # Should be immediate

        # Second attempt should wait initial_delay
        start_time = time.time()
        assert await backoff.wait() is True
        second_duration = time.time() - start_time
        assert 0.08 <= second_duration <= 0.15  # ~0.1 seconds

        # Third attempt should wait initial_delay * multiplier
        start_time = time.time()
        assert await backoff.wait() is True
        third_duration = time.time() - start_time
        assert 0.18 <= third_duration <= 0.25  # ~0.2 seconds

    @pytest.mark.asyncio
    async def test_max_retries_exceeded(self, backoff):
        """Test that backoff stops after max retries"""
        for _ in range(3):
            assert await backoff.wait() is True

        # Fourth attempt should return False
        assert await backoff.wait() is False

    def test_should_retry_logic(self, backoff):
        """Test retry logic for different exception types"""
        # Retryable exceptions
        assert backoff.should_retry(Exception("Connection error")) is True
        assert backoff.should_retry(Exception("Timeout")) is True

        # Non-retryable exceptions
        assert backoff.should_retry(Exception("Unauthorized")) is False
        assert backoff.should_retry(Exception("Invalid API key")) is False
        assert backoff.should_retry(Exception("Authentication failed")) is False

    def test_reset_backoff(self, backoff):
        """Test backoff reset functionality"""
        backoff.attempt = 5
        backoff.reset()
        assert backoff.attempt == 0


class TestCircuitBreaker:
    """Test circuit breaker functionality"""

    @pytest.fixture
    def circuit_config(self):
        return CircuitBreakerConfig(
            failure_threshold=3,
            success_threshold=2,
            timeout=0.1,  # Short timeout for testing
        )

    @pytest.fixture
    def circuit_breaker(self, circuit_config):
        return CircuitBreaker(circuit_config)

    @pytest.mark.asyncio
    async def test_circuit_breaker_closed_state(self, circuit_breaker):
        """Test circuit breaker in closed state allows calls"""

        async def successful_func():
            return "success"

        result = await circuit_breaker.call(successful_func)
        assert result == "success"
        assert circuit_breaker.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_on_failures(self, circuit_breaker):
        """Test circuit breaker opens after failure threshold"""

        async def failing_func():
            raise Exception("Test failure")

        # Trigger failures to open circuit
        for i in range(3):
            with pytest.raises(Exception):
                await circuit_breaker.call(failing_func)

        assert circuit_breaker.state == CircuitState.OPEN
        assert circuit_breaker.failure_count == 3

    @pytest.mark.asyncio
    async def test_circuit_breaker_fails_fast_when_open(self, circuit_breaker):
        """Test circuit breaker fails fast when open"""
        # Force circuit to open state
        circuit_breaker.failure_count = 5
        circuit_breaker.state = CircuitState.OPEN
        # Set recent failure time to prevent immediate reset
        from datetime import datetime
        circuit_breaker.last_failure_time = datetime.utcnow()

        async def any_func():
            return "should not execute"

        with pytest.raises(Exception, match="Circuit breaker is OPEN"):
            await circuit_breaker.call(any_func)

    @pytest.mark.asyncio
    async def test_circuit_breaker_half_open_transition(self, circuit_breaker):
        """Test circuit breaker transition to half-open state"""
        # Open the circuit
        circuit_breaker.failure_count = 5
        circuit_breaker.state = CircuitState.OPEN
        from datetime import datetime

        circuit_breaker.last_failure_time = datetime.utcnow()

        # Wait for timeout
        await asyncio.sleep(0.2)

        async def successful_func():
            return "success"

        # Should transition to half-open and succeed
        result = await circuit_breaker.call(successful_func)
        assert result == "success"
        assert circuit_breaker.state == CircuitState.HALF_OPEN

    @pytest.mark.asyncio
    async def test_circuit_breaker_recovery(self, circuit_breaker):
        """Test circuit breaker recovery from half-open to closed"""
        # Set to half-open state
        circuit_breaker.state = CircuitState.HALF_OPEN
        circuit_breaker.success_count = 0

        async def successful_func():
            return "success"

        # Execute successful calls to reach success threshold
        for _ in range(2):  # success_threshold = 2
            await circuit_breaker.call(successful_func)

        assert circuit_breaker.state == CircuitState.CLOSED
        assert circuit_breaker.failure_count == 0

    def test_circuit_breaker_get_state(self, circuit_breaker):
        """Test circuit breaker state reporting"""
        state = circuit_breaker.get_state()
        assert "state" in state
        assert "failure_count" in state
        assert "success_count" in state
        assert "last_failure_time" in state


class TestSlidingWindowRateLimiter:
    """Test sliding window rate limiter"""

    @pytest.fixture
    def rate_config(self):
        return RateLimitConfig(
            requests_per_second=10.0,
            window_size=1.0,  # 1 second window for testing
        )

    @pytest.fixture
    def rate_limiter(self, rate_config):
        return SlidingWindowRateLimiter(rate_config)

    @pytest.mark.asyncio
    async def test_rate_limiter_allows_within_limit(self, rate_limiter):
        """Test rate limiter allows requests within limit"""
        # Should allow up to 10 requests in 1 second window
        for i in range(10):
            assert await rate_limiter.acquire() is True

    @pytest.mark.asyncio
    async def test_rate_limiter_blocks_over_limit(self, rate_limiter):
        """Test rate limiter blocks requests over limit"""
        # Fill up the rate limit
        for i in range(10):
            await rate_limiter.acquire()

        # Next request should be blocked
        assert await rate_limiter.acquire() is False

    @pytest.mark.asyncio
    async def test_rate_limiter_window_sliding(self, rate_limiter):
        """Test rate limiter sliding window behavior"""
        # Fill up rate limit
        for i in range(10):
            await rate_limiter.acquire()

        # Wait for window to slide
        await asyncio.sleep(1.1)

        # Should be able to make requests again
        assert await rate_limiter.acquire() is True

    @pytest.mark.asyncio
    async def test_rate_limiter_wait_for_capacity(self, rate_limiter):
        """Test rate limiter wait for capacity functionality"""
        # Fill up rate limit
        for i in range(10):
            await rate_limiter.acquire()

        start_time = time.time()
        await rate_limiter.wait_for_capacity()
        wait_duration = time.time() - start_time

        # Should have waited for capacity to become available
        assert wait_duration > 0.1

    @pytest.mark.asyncio
    async def test_rate_limiter_weighted_requests(self, rate_limiter):
        """Test rate limiter with weighted requests"""
        # Acquire with weight 5
        assert await rate_limiter.acquire(weight=5) is True

        # Should be able to acquire 5 more (total 10)
        assert await rate_limiter.acquire(weight=5) is True

        # Should not be able to acquire any more
        assert await rate_limiter.acquire(weight=1) is False

    def test_rate_limiter_get_status(self, rate_limiter):
        """Test rate limiter status reporting"""
        status = rate_limiter.get_status()
        assert "current_load" in status
        assert "max_capacity" in status
        assert "utilization" in status
        assert "active_requests" in status


class TestAdvancedRateLimiter:
    """Test the comprehensive advanced rate limiter"""

    @pytest.fixture
    def rate_config(self):
        return RateLimitConfig(requests_per_second=5.0, window_size=1.0)

    @pytest.fixture
    def backoff_strategy(self):
        return BackoffStrategy(initial_delay=0.1, max_delay=1.0, max_retries=3)

    @pytest.fixture
    def circuit_config(self):
        return CircuitBreakerConfig(failure_threshold=10, timeout=0.1)  # Increased to avoid interference with retry tests

    @pytest.fixture
    def advanced_limiter(self, rate_config, backoff_strategy, circuit_config):
        return AdvancedRateLimiter(rate_config, backoff_strategy, circuit_config)

    @pytest.mark.asyncio
    async def test_successful_execution(self, advanced_limiter):
        """Test successful function execution"""

        async def successful_func(value):
            return f"success: {value}"

        result = await advanced_limiter.execute(successful_func, "test")
        assert result == "success: test"

        status = advanced_limiter.get_comprehensive_status()
        assert status["statistics"]["successful_requests"] == 1
        assert status["statistics"]["failed_requests"] == 0

    @pytest.mark.asyncio
    async def test_retry_on_failure(self, advanced_limiter):
        """Test retry mechanism on failures"""
        call_count = 0

        async def failing_then_success():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise Exception("Temporary failure")
            return "success after retries"

        result = await advanced_limiter.execute(failing_then_success)
        assert result == "success after retries"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_max_retries_exceeded(self, advanced_limiter):
        """Test behavior when max retries are exceeded"""

        async def always_failing():
            raise Exception("Persistent failure")

        with pytest.raises(Exception, match="Persistent failure"):
            await advanced_limiter.execute(always_failing)

        status = advanced_limiter.get_comprehensive_status()
        assert status["statistics"]["failed_requests"] > 0

    @pytest.mark.asyncio
    async def test_non_retryable_error(self, advanced_limiter):
        """Test that non-retryable errors are not retried"""
        call_count = 0

        async def auth_failure():
            nonlocal call_count
            call_count += 1
            raise Exception("Unauthorized")

        with pytest.raises(Exception, match="Unauthorized"):
            await advanced_limiter.execute(auth_failure)

        assert call_count == 1  # Should not retry

    @pytest.mark.asyncio
    async def test_circuit_breaker_integration(self):
        """Test circuit breaker integration"""
        # Create limiter with low failure threshold for this test
        limiter = AdvancedRateLimiter(
            rate_config=RateLimitConfig(requests_per_second=10.0),
            backoff_strategy=BackoffStrategy(initial_delay=0.05, max_retries=2),
            circuit_config=CircuitBreakerConfig(failure_threshold=3, success_threshold=1, timeout=0.2),
        )

        async def failing_func():
            raise Exception("Service unavailable")

        # Trigger enough failures to open circuit
        for _ in range(3):
            with pytest.raises(Exception):
                await limiter.execute(failing_func, enable_retries=False)

        # Circuit should be open now
        status = limiter.get_comprehensive_status()
        assert status["circuit_breaker"]["state"] == "open"

        # Next call should fail fast
        with pytest.raises(Exception, match="Circuit breaker is OPEN"):
            await limiter.execute(failing_func, enable_retries=False)

    @pytest.mark.asyncio
    async def test_rate_limiting_integration(self, advanced_limiter):
        """Test rate limiting integration"""

        async def quick_func():
            return "quick"

        # Execute requests up to rate limit
        results = []
        start_time = time.time()

        for i in range(10):  # More than rate limit of 5/second
            result = await advanced_limiter.execute(quick_func)
            results.append(result)

        duration = time.time() - start_time

        # Should have taken longer due to rate limiting
        assert duration > 1.0  # Should take at least 1 second for 10 requests at 5/sec
        assert len(results) == 10
        assert all(r == "quick" for r in results)

    @pytest.mark.asyncio
    async def test_batch_execution_ordered(self, advanced_limiter):
        """Test batch execution with preserved order"""

        async def numbered_func(num):
            await asyncio.sleep(0.01)  # Small delay
            return f"result_{num}"

        requests = [(numbered_func, (i,)) for i in range(5)]

        results = await advanced_limiter.execute_batch(requests, preserve_order=True)

        assert len(results) == 5
        for i, result in enumerate(results):
            assert result == f"result_{i}"

    @pytest.mark.asyncio
    async def test_batch_execution_concurrent(self, advanced_limiter):
        """Test batch execution with concurrency"""

        async def slow_func(num):
            await asyncio.sleep(0.1)
            return f"result_{num}"

        requests = [(slow_func, (i,)) for i in range(3)]

        start_time = time.time()
        results = await advanced_limiter.execute_batch(
            requests, preserve_order=False, max_concurrent=3
        )
        duration = time.time() - start_time

        assert len(results) == 3
        # Should be close to individual execution time due to concurrency
        # (3 requests under rate limit, so no artificial delays)
        assert 0.1 <= duration < 0.5

    @pytest.mark.asyncio
    async def test_health_check(self, advanced_limiter):
        """Test health check functionality"""

        # Execute some successful requests
        async def healthy_func():
            return "healthy"

        for _ in range(5):
            await advanced_limiter.execute(healthy_func)

        health = await advanced_limiter.health_check()

        assert health["healthy"] is True
        assert health["success_rate"] == 1.0
        assert health["circuit_breaker_healthy"] is True
        assert "rate_limit_utilization" in health

    @pytest.mark.asyncio
    async def test_health_check_unhealthy(self, advanced_limiter):
        """Test health check with unhealthy conditions"""
        # Force circuit breaker open
        advanced_limiter.circuit_breaker.state = CircuitState.OPEN

        health = await advanced_limiter.health_check()

        assert health["healthy"] is False
        assert health["circuit_breaker_healthy"] is False

    def test_comprehensive_status(self, advanced_limiter):
        """Test comprehensive status reporting"""
        status = advanced_limiter.get_comprehensive_status()

        assert "rate_limiter" in status
        assert "circuit_breaker" in status
        assert "statistics" in status
        assert "configuration" in status

        # Verify all expected statistics are present
        stats = status["statistics"]
        expected_stats = [
            "total_requests",
            "successful_requests",
            "failed_requests",
            "rate_limited_requests",
            "circuit_breaker_rejections",
        ]
        for stat in expected_stats:
            assert stat in stats

    def test_reset_stats(self, advanced_limiter):
        """Test statistics reset functionality"""
        # Set some stats
        advanced_limiter._stats["total_requests"] = 10
        advanced_limiter._stats["successful_requests"] = 8

        advanced_limiter.reset_stats()

        status = advanced_limiter.get_comprehensive_status()
        stats = status["statistics"]

        assert stats["total_requests"] == 0
        assert stats["successful_requests"] == 0

    @pytest.mark.asyncio
    async def test_execute_with_custom_weight(self, advanced_limiter):
        """Test execution with custom weight"""

        async def weighted_func():
            return "weighted"

        result = await advanced_limiter.execute(weighted_func, weight=3)
        assert result == "weighted"

        # Should consume more rate limit capacity
        status = advanced_limiter.get_comprehensive_status()
        assert status["rate_limiter"]["current_load"] >= 3


class TestIntegrationScenarios:
    """Integration tests for real-world scenarios"""

    @pytest.mark.asyncio
    async def test_api_service_degradation_scenario(self):
        """Test scenario where API service degrades and recovers"""
        limiter = AdvancedRateLimiter(
            rate_config=RateLimitConfig(requests_per_second=10.0),
            backoff_strategy=BackoffStrategy(initial_delay=0.05, max_retries=2),
            circuit_config=CircuitBreakerConfig(failure_threshold=3, success_threshold=1, timeout=0.2),
        )

        call_count = 0

        async def degraded_service():
            nonlocal call_count
            call_count += 1

            # Fail for first 3 calls, then succeed
            if call_count <= 3:
                raise Exception("Service degraded")
            return "service recovered"

        # First few calls should fail and open circuit
        for _ in range(3):
            with pytest.raises(Exception):
                await limiter.execute(degraded_service, enable_retries=False)

        # Circuit should be open
        status = limiter.get_comprehensive_status()
        assert status["circuit_breaker"]["state"] == "open"

        # Wait for circuit breaker timeout
        await asyncio.sleep(0.3)

        # Service should recover
        result = await limiter.execute(degraded_service)
        assert result == "service recovered"

        # Circuit should be closed again
        status = limiter.get_comprehensive_status()
        assert status["circuit_breaker"]["state"] == "closed"

    @pytest.mark.asyncio
    async def test_high_load_scenario(self):
        """Test scenario with high request load"""
        limiter = AdvancedRateLimiter(
            rate_config=RateLimitConfig(requests_per_second=5.0, window_size=1.0)
        )

        async def api_call(request_id):
            return f"response_{request_id}"

        # Simulate burst of requests
        start_time = time.time()
        tasks = []
        for i in range(20):
            task = asyncio.create_task(limiter.execute(api_call, i))
            tasks.append(task)

        results = await asyncio.gather(*tasks)
        duration = time.time() - start_time

        assert len(results) == 20
        # Should take longer due to rate limiting (20 requests at 5/sec = 4+ seconds)
        assert duration >= 3.0

        # All requests should succeed eventually
        for i, result in enumerate(results):
            assert f"response_{i}" in results  # Order may not be preserved


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
