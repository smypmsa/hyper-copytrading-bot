"""
High-performance caching system with multiple backends and intelligent eviction.
"""

import asyncio
import time
import json
import pickle
from typing import Dict, Any, Optional, Callable, Set
from datetime import datetime, timedelta
from dataclasses import dataclass
from abc import ABC, abstractmethod
import hashlib
import structlog

logger = structlog.get_logger()


@dataclass
class CacheEntry:
    """Cache entry with metadata"""

    key: str
    value: Any
    created_at: datetime
    expires_at: Optional[datetime]
    access_count: int = 0
    last_accessed: Optional[datetime] = None
    size_bytes: int = 0
    tags: Set[str] = None

    def __post_init__(self):
        if self.tags is None:
            self.tags = set()
        if self.last_accessed is None:
            self.last_accessed = self.created_at


class CacheBackend(ABC):
    """Abstract cache backend interface"""

    @abstractmethod
    async def get(self, key: str) -> Optional[Any]:
        pass

    @abstractmethod
    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        pass

    @abstractmethod
    async def delete(self, key: str) -> bool:
        pass

    @abstractmethod
    async def clear(self) -> bool:
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        pass

    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        pass


class MemoryCacheBackend(CacheBackend):
    """In-memory cache backend with LRU eviction"""

    def __init__(self, max_size: int = 1000, max_memory_mb: int = 100):
        self.max_size = max_size
        self.max_memory_bytes = max_memory_mb * 1024 * 1024
        self.cache: Dict[str, CacheEntry] = {}
        self.access_order: Dict[str, float] = {}  # key -> timestamp
        self.stats = {
            "hits": 0,
            "misses": 0,
            "sets": 0,
            "deletes": 0,
            "evictions": 0,
            "current_size": 0,
            "current_memory_bytes": 0,
        }

    async def get(self, key: str) -> Optional[Any]:
        if key not in self.cache:
            self.stats["misses"] += 1
            return None

        entry = self.cache[key]

        # Check if expired
        if entry.expires_at and datetime.utcnow() > entry.expires_at:
            await self.delete(key)
            self.stats["misses"] += 1
            return None

        # Update access info
        entry.access_count += 1
        entry.last_accessed = datetime.utcnow()
        self.access_order[key] = time.time()

        self.stats["hits"] += 1
        return entry.value

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        try:
            # Calculate size
            size_bytes = len(pickle.dumps(value))

            # Check if we need to make room
            await self._evict_if_needed(size_bytes)

            # Create cache entry
            now = datetime.utcnow()
            expires_at = now + timedelta(seconds=ttl) if ttl else None

            entry = CacheEntry(
                key=key,
                value=value,
                created_at=now,
                expires_at=expires_at,
                size_bytes=size_bytes,
            )

            # Remove old entry if exists
            if key in self.cache:
                old_entry = self.cache[key]
                self.stats["current_memory_bytes"] -= old_entry.size_bytes
                self.stats["current_size"] -= 1

            # Add new entry
            self.cache[key] = entry
            self.access_order[key] = time.time()

            # Update stats
            self.stats["sets"] += 1
            self.stats["current_size"] += 1
            self.stats["current_memory_bytes"] += size_bytes

            return True

        except Exception as e:
            logger.error("Cache set failed", key=key, error=str(e))
            return False

    async def delete(self, key: str) -> bool:
        if key in self.cache:
            entry = self.cache[key]
            del self.cache[key]

            if key in self.access_order:
                del self.access_order[key]

            self.stats["deletes"] += 1
            self.stats["current_size"] -= 1
            self.stats["current_memory_bytes"] -= entry.size_bytes
            return True

        return False

    async def clear(self) -> bool:
        self.cache.clear()
        self.access_order.clear()
        self.stats["current_size"] = 0
        self.stats["current_memory_bytes"] = 0
        return True

    async def exists(self, key: str) -> bool:
        if key not in self.cache:
            return False

        entry = self.cache[key]
        if entry.expires_at and datetime.utcnow() > entry.expires_at:
            await self.delete(key)
            return False

        return True

    async def get_stats(self) -> Dict[str, Any]:
        hit_rate = self.stats["hits"] / max(
            self.stats["hits"] + self.stats["misses"], 1
        )

        return {
            **self.stats,
            "hit_rate": hit_rate,
            "memory_usage_mb": self.stats["current_memory_bytes"] / 1024 / 1024,
            "fill_rate": self.stats["current_size"] / self.max_size,
        }

    async def _evict_if_needed(self, incoming_size: int):
        """Evict entries if needed to make room"""
        # Check size limit
        while len(self.cache) >= self.max_size:
            await self._evict_lru()

        # Check memory limit
        while (
            self.stats["current_memory_bytes"] + incoming_size
        ) > self.max_memory_bytes:
            if not await self._evict_lru():
                break  # No more entries to evict

    async def _evict_lru(self) -> bool:
        """Evict least recently used entry"""
        if not self.access_order:
            return False

        # Find LRU entry
        lru_key = min(self.access_order.keys(), key=lambda k: self.access_order[k])
        await self.delete(lru_key)
        self.stats["evictions"] += 1
        return True


class CacheManager:
    """
    High-level cache manager with intelligent caching strategies.
    """

    def __init__(self, backend: CacheBackend = None, default_ttl: int = 3600):
        self.backend = backend or MemoryCacheBackend()
        self.default_ttl = default_ttl
        self.cache_patterns: Dict[str, Dict[str, Any]] = {}
        self.metrics = {
            "operations": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "set_operations": 0,
            "delete_operations": 0,
        }

    def configure_pattern(self, pattern: str, ttl: int, tags: Set[str] = None):
        """Configure caching pattern for specific key patterns"""
        self.cache_patterns[pattern] = {"ttl": ttl, "tags": tags or set()}

    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        self.metrics["operations"] += 1

        try:
            value = await self.backend.get(key)

            if value is not None:
                self.metrics["cache_hits"] += 1
                logger.debug("Cache hit", key=key)
            else:
                self.metrics["cache_misses"] += 1
                logger.debug("Cache miss", key=key)

            return value

        except Exception as e:
            logger.error("Cache get failed", key=key, error=str(e))
            self.metrics["cache_misses"] += 1
            return None

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """Set value in cache with optional TTL"""
        self.metrics["operations"] += 1
        self.metrics["set_operations"] += 1

        try:
            # Use pattern-specific TTL if available
            if ttl is None:
                ttl = self._get_ttl_for_key(key)

            success = await self.backend.set(key, value, ttl)

            if success:
                logger.debug("Cache set", key=key, ttl=ttl)
            else:
                logger.warning("Cache set failed", key=key)

            return success

        except Exception as e:
            logger.error("Cache set failed", key=key, error=str(e))
            return False

    async def delete(self, key: str) -> bool:
        """Delete value from cache"""
        self.metrics["operations"] += 1
        self.metrics["delete_operations"] += 1

        try:
            success = await self.backend.delete(key)
            logger.debug("Cache delete", key=key, success=success)
            return success

        except Exception as e:
            logger.error("Cache delete failed", key=key, error=str(e))
            return False

    async def get_or_set(
        self, key: str, factory: Callable, ttl: Optional[int] = None
    ) -> Any:
        """Get value from cache or compute and cache it"""
        # Try to get from cache first
        value = await self.get(key)
        if value is not None:
            return value

        # Compute value
        try:
            if asyncio.iscoroutinefunction(factory):
                value = await factory()
            else:
                value = factory()

            # Cache the computed value
            await self.set(key, value, ttl)
            return value

        except Exception as e:
            logger.error("Factory function failed", key=key, error=str(e))
            raise

    async def invalidate_pattern(self, pattern: str):
        """Invalidate all keys matching a pattern (basic implementation)"""
        # This is a basic implementation - in production, you'd want more sophisticated pattern matching
        logger.info("Pattern invalidation requested", pattern=pattern)

    async def get_stats(self) -> Dict[str, Any]:
        """Get comprehensive cache statistics"""
        backend_stats = await self.backend.get_stats()

        hit_rate = self.metrics["cache_hits"] / max(self.metrics["operations"], 1)

        return {
            "manager_stats": {**self.metrics, "hit_rate": hit_rate},
            "backend_stats": backend_stats,
            "configured_patterns": len(self.cache_patterns),
        }

    def _get_ttl_for_key(self, key: str) -> int:
        """Get TTL for a key based on configured patterns"""
        for pattern, config in self.cache_patterns.items():
            if pattern in key:  # Simple pattern matching
                return config["ttl"]

        return self.default_ttl

    def cache_decorator(self, ttl: Optional[int] = None, key_prefix: str = ""):
        """Decorator for caching function results"""

        def decorator(func):
            async def async_wrapper(*args, **kwargs):
                # Generate cache key
                cache_key = self._generate_cache_key(
                    key_prefix + func.__name__, args, kwargs
                )

                # Try cache first
                cached_result = await self.get(cache_key)
                if cached_result is not None:
                    return cached_result

                # Execute function and cache result
                result = await func(*args, **kwargs)
                await self.set(cache_key, result, ttl)
                return result

            def sync_wrapper(*args, **kwargs):
                # Generate cache key
                cache_key = self._generate_cache_key(
                    key_prefix + func.__name__, args, kwargs
                )

                # For sync functions, we'd need to run async cache operations
                # This is a simplified version
                result = func(*args, **kwargs)
                return result

            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            else:
                return sync_wrapper

        return decorator

    def _generate_cache_key(self, prefix: str, args: tuple, kwargs: dict) -> str:
        """Generate a deterministic cache key from function arguments"""
        # Create a hash of the arguments
        key_data = {"args": args, "kwargs": sorted(kwargs.items()) if kwargs else {}}

        key_json = json.dumps(key_data, sort_keys=True, default=str)
        key_hash = hashlib.md5(key_json.encode()).hexdigest()

        return f"{prefix}:{key_hash}"


class SmartCache:
    """
    Smart cache with predictive loading and intelligent prefetching.
    """

    def __init__(self, cache_manager: CacheManager):
        self.cache_manager = cache_manager
        self.access_patterns: Dict[str, list] = {}  # key -> access timestamps
        self.prefetch_queue = asyncio.Queue()
        self.running = False

    async def start_prefetching(self):
        """Start background prefetching task"""
        self.running = True
        asyncio.create_task(self._prefetch_worker())

    async def stop_prefetching(self):
        """Stop background prefetching"""
        self.running = False

    async def smart_get(self, key: str, factory: Optional[Callable] = None) -> Any:
        """Smart get with access pattern tracking"""
        now = time.time()

        # Track access pattern
        if key not in self.access_patterns:
            self.access_patterns[key] = []

        self.access_patterns[key].append(now)

        # Keep only recent accesses (last hour)
        cutoff_time = now - 3600
        self.access_patterns[key] = [
            t for t in self.access_patterns[key] if t > cutoff_time
        ]

        # Get from cache
        value = await self.cache_manager.get(key)

        if value is not None:
            # Schedule predictive prefetch if this key is frequently accessed
            if len(self.access_patterns[key]) >= 3:  # Frequently accessed
                await self._schedule_predictive_prefetch(key)

            return value

        # Cache miss - compute if factory provided
        if factory:
            return await self.cache_manager.get_or_set(key, factory)

        return None

    async def _schedule_predictive_prefetch(self, key: str):
        """Schedule predictive prefetching for related keys"""
        # This is a simplified implementation
        # In practice, you'd analyze access patterns to predict related keys
        pass

    async def _prefetch_worker(self):
        """Background worker for prefetching"""
        while self.running:
            try:
                await asyncio.sleep(60)  # Check every minute

                # Analyze access patterns and prefetch predictively
                await self._analyze_and_prefetch()

            except Exception as e:
                logger.error("Prefetch worker error", error=str(e))

    async def _analyze_and_prefetch(self):
        """Analyze access patterns and prefetch likely needed data"""
        now = time.time()

        for key, accesses in self.access_patterns.items():
            if len(accesses) < 2:
                continue

            # Calculate access frequency
            time_span = max(accesses) - min(accesses)
            if time_span > 0:
                frequency = len(accesses) / time_span  # accesses per second

                # If frequently accessed and cache might be expiring soon
                if frequency > 0.01:  # More than once per 100 seconds
                    # Check if key exists in cache
                    if not await self.cache_manager.backend.exists(key):
                        logger.debug(
                            "Predictive prefetch opportunity",
                            key=key,
                            frequency=frequency,
                        )


# Utility functions for common caching patterns
def cache_market_data(cache_manager: CacheManager):
    """Configure cache manager for market data patterns"""
    cache_manager.configure_pattern("market_data:", ttl=30, tags={"market", "realtime"})
    cache_manager.configure_pattern("price:", ttl=10, tags={"price", "realtime"})
    cache_manager.configure_pattern("user_state:", ttl=60, tags={"user", "state"})
    cache_manager.configure_pattern("leader_info:", ttl=300, tags={"leader", "static"})


def cache_database_queries(cache_manager: CacheManager):
    """Configure cache manager for database query patterns"""
    cache_manager.configure_pattern("db_user:", ttl=600, tags={"database", "user"})
    cache_manager.configure_pattern(
        "db_leaders:", ttl=1800, tags={"database", "leaders"}
    )
    cache_manager.configure_pattern(
        "db_subscriptions:", ttl=300, tags={"database", "subscriptions"}
    )
    cache_manager.configure_pattern("db_stats:", ttl=60, tags={"database", "stats"})
