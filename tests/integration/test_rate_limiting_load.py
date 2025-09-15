"""
Load tests for API rate limiting - critical missing functionality from the report.
"""

import pytest
import asyncio
import time

from src.trading.advanced_rate_limiter import (
    AdvancedRateLimiter,
    RateLimitConfig,
    BackoffStrategy,
    CircuitBreakerConfig,
)


class TestRateLimitingLoad:
    """Load tests for rate limiting functionality"""

    @pytest.fixture
    def rate_limiter(self):
        """Create rate limiter for testing"""
        return AdvancedRateLimiter(
            rate_config=RateLimitConfig(
                requests_per_second=5.0,  # Low limit for testing
                burst_size=10,
                window_size=1.0,
            ),
            backoff_strategy=BackoffStrategy(
                initial_delay=0.1,
                max_delay=1.0,
                multiplier=2.0,
                jitter=False,  # Disable jitter for predictable tests
                max_retries=3,
            ),
            circuit_config=CircuitBreakerConfig(
                failure_threshold=3, success_threshold=2, timeout=5.0
            ),
        )

    @pytest.mark.asyncio
    async def test_burst_capacity_handling(self, rate_limiter):
        """Test handling of burst requests"""
        start_time = time.time()

        # Make burst requests
        tasks = []
        for i in range(10):  # Equal to burst_size
            tasks.append(rate_limiter.execute(self._mock_api_call))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        elapsed = time.time() - start_time

        # All burst requests should succeed quickly
        assert elapsed < 1.0, f"Burst requests took too long: {elapsed}s"

        # Check that most requests succeeded
        successful = sum(1 for r in results if not isinstance(r, Exception))
        assert successful >= 5, f"Too few successful requests: {successful}/10"

    @pytest.mark.asyncio
    async def test_rate_limiting_enforcement(self, rate_limiter):
        """Test that rate limiting is enforced"""
        start_time = time.time()

        # Make more requests than allowed per second
        tasks = []
        for i in range(15):  # More than rate limit allows
            tasks.append(rate_limiter.execute(self._mock_api_call))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        elapsed = time.time() - start_time

        # Should take longer due to rate limiting
        assert elapsed >= 1.0, f"Rate limiting not working: {elapsed}s"

        # Some requests should be rate limited
        rate_limited = sum(
            1
            for r in results
            if isinstance(r, Exception) and "rate limit" in str(r).lower()
        )
        assert rate_limited > 0, "No rate limiting detected"

    @pytest.mark.asyncio
    async def test_exponential_backoff(self, rate_limiter):
        """Test exponential backoff behavior"""

        # Mock API call that always fails
        async def failing_api_call():
            raise Exception("API Error")

        start_time = time.time()

        with pytest.raises(Exception):
            await rate_limiter.execute(failing_api_call)

        elapsed = time.time() - start_time

        # Should take time due to retries and backoff
        # With 3 retries and exponential backoff: 0.1 + 0.2 + 0.4 = 0.7s minimum
        assert elapsed >= 0.5, f"Backoff too fast: {elapsed}s"

    @pytest.mark.asyncio
    async def test_circuit_breaker_activation(self, rate_limiter):
        """Test circuit breaker activation under high failure rate"""

        # Mock API call that always fails
        async def failing_api_call():
            raise Exception("Service Unavailable")

        # Trigger circuit breaker with multiple failures
        for _ in range(5):  # More than failure_threshold (3)
            try:
                await rate_limiter.execute(failing_api_call)
            except Exception:
                pass

        # Circuit should now be open
        with pytest.raises(Exception) as exc_info:
            await rate_limiter.execute(failing_api_call)

        assert (
            "circuit breaker" in str(exc_info.value).lower()
            or "open" in str(exc_info.value).lower()
        )

    @pytest.mark.asyncio
    @pytest.mark.rate_limit_aggressive
    async def test_concurrent_request_handling(self, rate_limiter):
        """Test handling of concurrent requests"""
        concurrent_requests = 20

        start_time = time.time()

        # Launch concurrent requests
        tasks = [
            rate_limiter.execute(self._mock_api_call)
            for _ in range(concurrent_requests)
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        elapsed = time.time() - start_time

        # Should handle all requests (though some may be rate limited)
        assert len(results) == concurrent_requests

        # At least some should succeed
        successful = sum(1 for r in results if not isinstance(r, Exception))
        assert successful > 0, "No successful requests in concurrent test"

    @pytest.mark.asyncio
    async def test_performance_under_load(self, rate_limiter):
        """Test performance characteristics under sustained load"""
        duration = 2.0  # Test for 2 seconds
        request_count = 0
        start_time = time.time()

        # Send requests continuously for the duration
        while time.time() - start_time < duration:
            try:
                await rate_limiter.execute(self._mock_api_call)
                request_count += 1
            except Exception:
                # Count rate limited requests too
                request_count += 1

            # Small delay to prevent overwhelming
            await asyncio.sleep(0.01)

        elapsed = time.time() - start_time
        requests_per_second = request_count / elapsed

        # Should maintain reasonable throughput
        assert requests_per_second > 1.0, (
            f"Too low throughput: {requests_per_second} req/s"
        )
        assert requests_per_second < 20.0, (
            f"Rate limiting not working: {requests_per_second} req/s"
        )

    @pytest.mark.asyncio
    async def test_memory_usage_under_load(self, rate_limiter):
        """Test memory usage doesn't grow excessively under load"""
        import psutil
        import os

        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss

        # Generate sustained load
        tasks = []
        for _ in range(100):
            tasks.append(rate_limiter.execute(self._mock_api_call))

        await asyncio.gather(*tasks, return_exceptions=True)

        final_memory = process.memory_info().rss
        memory_growth = final_memory - initial_memory

        # Memory growth should be reasonable (less than 50MB)
        assert memory_growth < 50 * 1024 * 1024, (
            f"Excessive memory growth: {memory_growth / 1024 / 1024:.1f} MB"
        )

    @pytest.mark.asyncio
    async def test_recovery_after_circuit_breaker(self, rate_limiter):
        """Test recovery after circuit breaker opens"""

        # First, trip the circuit breaker
        async def failing_api_call():
            raise Exception("Service Down")

        # Trip circuit breaker
        for _ in range(5):
            try:
                await rate_limiter.execute(failing_api_call)
            except Exception:
                pass

        # Wait for timeout
        await asyncio.sleep(1.1)  # Longer than circuit timeout

        # Should be able to make successful requests again
        result = await rate_limiter.execute(self._mock_api_call)
        assert result == "success"

    @pytest.mark.asyncio
    async def test_queue_management_under_load(self, rate_limiter):
        """Test request queue management under high load"""
        # This tests that the rate limiter doesn't accumulate infinite queues
        start_time = time.time()

        # Fire many requests rapidly
        tasks = [rate_limiter.execute(self._mock_api_call) for _ in range(50)]

        # Don't wait for all to complete, cancel after short time
        await asyncio.sleep(0.5)

        # Cancel remaining tasks
        for task in tasks:
            if not task.done():
                task.cancel()

        # Gather results (including cancelled)
        results = await asyncio.gather(*tasks, return_exceptions=True)

        elapsed = time.time() - start_time

        # Should not take too long due to queue management
        assert elapsed < 2.0, f"Queue management failed: {elapsed}s"

    @pytest.mark.benchmark
    def test_rate_limiter_latency_benchmark(self, benchmark, rate_limiter):
        """Benchmark rate limiter latency"""

        async def run_request():
            return await rate_limiter.execute(self._mock_api_call)

        # This will run the function multiple times and measure performance
        result = benchmark(asyncio.run, run_request())
        assert result == "success"

    async def _mock_api_call(self):
        """Mock API call for testing"""
        # Simulate small API latency
        await asyncio.sleep(0.01)
        return "success"
