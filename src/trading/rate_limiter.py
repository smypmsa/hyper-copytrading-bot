"""
Rate limiter for API calls.
"""

import asyncio
import time
from typing import Dict, Any
import structlog

logger = structlog.get_logger()


class RateLimiter:
    """
    Token bucket rate limiter for API calls.
    """

    def __init__(self, requests_per_second: float = 10, burst_size: int = 20):
        self.requests_per_second = requests_per_second
        self.burst_size = burst_size
        self.tokens = burst_size
        self.last_update = time.time()
        self.lock = asyncio.Lock()

    async def acquire(self, tokens_needed: int = 1) -> bool:
        """
        Acquire tokens for making requests.
        Returns True if tokens acquired, False if would exceed limit.
        """
        async with self.lock:
            now = time.time()

            # Add tokens based on time passed
            time_passed = now - self.last_update
            self.tokens = min(
                self.burst_size, self.tokens + time_passed * self.requests_per_second
            )
            self.last_update = now

            if self.tokens >= tokens_needed:
                self.tokens -= tokens_needed
                logger.debug(
                    "Rate limit tokens acquired",
                    tokens_used=tokens_needed,
                    tokens_remaining=self.tokens,
                )
                return True
            else:
                logger.warning(
                    "Rate limit exceeded",
                    tokens_needed=tokens_needed,
                    tokens_available=self.tokens,
                )
                return False

    async def wait_for_tokens(self, tokens_needed: int = 1):
        """
        Wait until enough tokens are available.
        """
        while True:
            if await self.acquire(tokens_needed):
                return

            # Calculate wait time for next token
            wait_time = 1.0 / self.requests_per_second
            logger.debug("Waiting for rate limit tokens", wait_time=wait_time)
            await asyncio.sleep(wait_time)

    def get_status(self) -> Dict[str, Any]:
        """Get current rate limiter status"""
        now = time.time()
        time_passed = now - self.last_update
        current_tokens = min(
            self.burst_size, self.tokens + time_passed * self.requests_per_second
        )

        return {
            "requests_per_second": self.requests_per_second,
            "burst_size": self.burst_size,
            "current_tokens": current_tokens,
            "tokens_until_full": self.burst_size - current_tokens,
            "time_to_next_token": 1.0 / self.requests_per_second,
        }
