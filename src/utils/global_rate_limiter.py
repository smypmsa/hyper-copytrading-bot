"""
Global rate limiter shared across all application components.

This ensures the entire application respects Hyperliquid's rate limits,
rather than each component trying to maximize its own throughput.
"""

import asyncio
import time
from typing import Dict, Optional, Callable, Any
from dataclasses import dataclass
from enum import Enum
import structlog

logger = structlog.get_logger()


class RateLimitTier(Enum):
    """Rate limit tiers based on operation criticality"""
    CRITICAL = "critical"      # Order placement, cancellation - highest priority
    MONITORING = "monitoring"  # Position tracking, fills - medium priority
    DISCOVERY = "discovery"    # Market data, meta info - lowest priority


@dataclass
class GlobalRateLimitConfig:
    """Global rate limiting configuration"""
    requests_per_second: float = 8.0  # Hyperliquid testnet limit
    burst_allowance: int = 3           # Allow small bursts
    critical_reserve: float = 0.4      # Reserve 40% capacity for critical ops
    monitoring_reserve: float = 0.3    # Reserve 30% for monitoring
    discovery_allowance: float = 0.3   # Remaining 30% for discovery


class GlobalRateLimiter:
    """
    Global rate limiter that manages API capacity across entire application.

    Key principles:
    1. Prevention over reaction - stay under limits
    2. Prioritization - critical operations get capacity first
    3. Backpressure - slow down requests rather than queue infinitely
    4. Transparency - log when limiting occurs
    """

    def __init__(self, config: GlobalRateLimitConfig = None):
        self.config = config or GlobalRateLimitConfig()
        self.tokens = self.config.requests_per_second
        self.last_refill = time.time()
        self.pending_requests = 0
        self.lock = asyncio.Lock()

        # Track usage by tier
        self.tier_usage = {tier: 0.0 for tier in RateLimitTier}
        self.tier_rejected = {tier: 0 for tier in RateLimitTier}

    async def acquire(self, tier: RateLimitTier = RateLimitTier.DISCOVERY) -> bool:
        """
        Acquire permission to make API request.

        Returns:
            bool: True if request can proceed, False if should be delayed/rejected
        """
        async with self.lock:
            await self._refill_tokens()

            # Check if we have capacity for this tier
            if not self._has_capacity_for_tier(tier):
                self.tier_rejected[tier] += 1
                logger.warning(
                    "Rate limit capacity exceeded for tier",
                    tier=tier.value,
                    tokens_remaining=self.tokens,
                    pending_requests=self.pending_requests
                )
                return False

            # Reserve token for this request
            self.tokens -= 1
            self.pending_requests += 1
            self.tier_usage[tier] += 1

            logger.debug(
                "Rate limit token acquired",
                tier=tier.value,
                tokens_remaining=self.tokens,
                pending_requests=self.pending_requests
            )
            return True

    def release(self, tier: RateLimitTier = RateLimitTier.DISCOVERY):
        """Release a request slot when API call completes"""
        self.pending_requests = max(0, self.pending_requests - 1)
        logger.debug(
            "Rate limit token released",
            tier=tier.value,
            pending_requests=self.pending_requests
        )

    async def _refill_tokens(self):
        """Refill token bucket based on elapsed time"""
        now = time.time()
        elapsed = now - self.last_refill

        # Add tokens based on rate limit
        tokens_to_add = elapsed * self.config.requests_per_second
        self.tokens = min(
            self.config.requests_per_second + self.config.burst_allowance,
            self.tokens + tokens_to_add
        )
        self.last_refill = now

    def _has_capacity_for_tier(self, tier: RateLimitTier) -> bool:
        """Check if we have capacity for requests of this tier"""
        if self.tokens < 1:
            return False

        # Calculate reserved capacity based on tier
        total_capacity = self.config.requests_per_second + self.config.burst_allowance

        if tier == RateLimitTier.CRITICAL:
            # Critical always gets capacity if any tokens available
            return self.tokens >= 1

        elif tier == RateLimitTier.MONITORING:
            # Monitoring needs to preserve critical reserve
            reserved_for_critical = total_capacity * self.config.critical_reserve
            return self.tokens > reserved_for_critical

        else:  # DISCOVERY
            # Discovery gets remaining capacity after reserves
            reserved_for_critical = total_capacity * self.config.critical_reserve
            reserved_for_monitoring = total_capacity * self.config.monitoring_reserve
            return self.tokens > (reserved_for_critical + reserved_for_monitoring)

    async def execute_with_rate_limit(
        self,
        func: Callable,
        tier: RateLimitTier = RateLimitTier.DISCOVERY,
        timeout_seconds: float = 30.0,
        *args,
        **kwargs
    ) -> Any:
        """
        Execute function with rate limiting and backoff.

        This is the main interface for making rate-limited API calls.
        """
        start_time = time.time()

        while time.time() - start_time < timeout_seconds:
            if await self.acquire(tier):
                try:
                    result = await func(*args, **kwargs)
                    self.release(tier)
                    return result
                except Exception as e:
                    self.release(tier)

                    # If it's a rate limit error, respect it
                    if "429" in str(e) or "rate limit" in str(e).lower():
                        logger.warning(
                            "Rate limit hit despite global limiting",
                            tier=tier.value,
                            error=str(e)
                        )
                        # Back off more aggressively
                        await asyncio.sleep(5.0)
                        continue
                    else:
                        # Re-raise non-rate-limit errors
                        raise
            else:
                # No capacity available, wait and retry
                wait_time = 1.0 / self.config.requests_per_second
                logger.debug(
                    "Rate limit capacity unavailable, waiting",
                    tier=tier.value,
                    wait_seconds=wait_time
                )
                await asyncio.sleep(wait_time)

        raise TimeoutError(f"Rate limit timeout after {timeout_seconds}s for tier {tier.value}")

    def get_stats(self) -> Dict[str, Any]:
        """Get rate limiting statistics"""
        return {
            "tokens_available": self.tokens,
            "pending_requests": self.pending_requests,
            "tier_usage": {tier.value: count for tier, count in self.tier_usage.items()},
            "tier_rejected": {tier.value: count for tier, count in self.tier_rejected.items()},
            "capacity_utilization": {
                "total": (self.config.requests_per_second - self.tokens) / self.config.requests_per_second,
                "critical_reserve": self.config.critical_reserve,
                "monitoring_reserve": self.config.monitoring_reserve,
                "discovery_allowance": self.config.discovery_allowance,
            }
        }


# Global singleton instance
_global_rate_limiter: Optional[GlobalRateLimiter] = None


def get_global_rate_limiter() -> GlobalRateLimiter:
    """Get the global rate limiter singleton"""
    global _global_rate_limiter
    if _global_rate_limiter is None:
        _global_rate_limiter = GlobalRateLimiter()
    return _global_rate_limiter


def reset_global_rate_limiter():
    """Reset global rate limiter (primarily for testing)"""
    global _global_rate_limiter
    _global_rate_limiter = None


# Convenience decorators for common use cases
def rate_limited(tier: RateLimitTier = RateLimitTier.DISCOVERY):
    """Decorator to apply rate limiting to async functions"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            limiter = get_global_rate_limiter()
            return await limiter.execute_with_rate_limit(func, tier, *args, **kwargs)
        return wrapper
    return decorator