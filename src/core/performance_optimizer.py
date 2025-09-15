"""
Performance optimization utilities and connection pooling.
"""

import asyncio
import time
from typing import Dict, List, Any, Optional, Callable
from datetime import datetime
from dataclasses import dataclass
from collections import deque
import aiohttp
import structlog

logger = structlog.get_logger()


@dataclass
class PerformanceMetrics:
    """Performance metrics for operations"""

    operation_name: str
    execution_time_ms: float
    success: bool
    timestamp: datetime
    error: Optional[str] = None
    metadata: Dict[str, Any] = None


class PerformanceTracker:
    """Track and analyze performance metrics"""

    def __init__(self, window_size: int = 1000):
        self.window_size = window_size
        self.metrics: Dict[str, deque] = {}
        self.operation_stats: Dict[str, Dict[str, Any]] = {}

    def record_metric(self, metric: PerformanceMetrics):
        """Record a performance metric"""
        operation = metric.operation_name

        if operation not in self.metrics:
            self.metrics[operation] = deque(maxlen=self.window_size)

        self.metrics[operation].append(metric)
        self._update_stats(operation)

    def _update_stats(self, operation: str):
        """Update rolling statistics for an operation"""
        metrics = list(self.metrics[operation])
        if not metrics:
            return

        # Calculate statistics
        execution_times = [m.execution_time_ms for m in metrics]
        successes = [m for m in metrics if m.success]

        self.operation_stats[operation] = {
            "count": len(metrics),
            "success_count": len(successes),
            "success_rate": len(successes) / len(metrics),
            "avg_time_ms": sum(execution_times) / len(execution_times),
            "min_time_ms": min(execution_times),
            "max_time_ms": max(execution_times),
            "p50_time_ms": self._percentile(execution_times, 50),
            "p95_time_ms": self._percentile(execution_times, 95),
            "p99_time_ms": self._percentile(execution_times, 99),
            "last_updated": datetime.utcnow(),
        }

    def _percentile(self, data: List[float], percentile: float) -> float:
        """Calculate percentile of a list"""
        if not data:
            return 0.0

        sorted_data = sorted(data)
        index = int((percentile / 100.0) * len(sorted_data))
        index = min(index, len(sorted_data) - 1)
        return sorted_data[index]

    def get_stats(self, operation: str = None) -> Dict[str, Any]:
        """Get performance statistics"""
        if operation:
            return self.operation_stats.get(operation, {})

        return self.operation_stats.copy()

    def get_slow_operations(self, threshold_ms: float = 1000) -> List[Dict[str, Any]]:
        """Get operations that are running slower than threshold"""
        slow_ops = []

        for op, stats in self.operation_stats.items():
            if stats.get("avg_time_ms", 0) > threshold_ms:
                slow_ops.append(
                    {
                        "operation": op,
                        "avg_time_ms": stats["avg_time_ms"],
                        "p95_time_ms": stats["p95_time_ms"],
                        "success_rate": stats["success_rate"],
                    }
                )

        return sorted(slow_ops, key=lambda x: x["avg_time_ms"], reverse=True)


class PerformanceOptimizer:
    """Performance optimization context manager and utilities"""

    def __init__(self, performance_tracker: PerformanceTracker):
        self.tracker = performance_tracker
        self.start_time: Optional[float] = None
        self.operation_name: Optional[str] = None
        self.metadata: Dict[str, Any] = {}

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.start_time and self.operation_name:
            execution_time = (time.time() - self.start_time) * 1000
            success = exc_type is None

            metric = PerformanceMetrics(
                operation_name=self.operation_name,
                execution_time_ms=execution_time,
                success=success,
                timestamp=datetime.utcnow(),
                error=str(exc_val) if exc_val else None,
                metadata=self.metadata.copy(),
            )

            self.tracker.record_metric(metric)

    async def __aenter__(self):
        self.start_time = time.time()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.start_time and self.operation_name:
            execution_time = (time.time() - self.start_time) * 1000
            success = exc_type is None

            metric = PerformanceMetrics(
                operation_name=self.operation_name,
                execution_time_ms=execution_time,
                success=success,
                timestamp=datetime.utcnow(),
                error=str(exc_val) if exc_val else None,
                metadata=self.metadata.copy(),
            )

            self.tracker.record_metric(metric)

    def track(self, operation_name: str, **metadata):
        """Set operation name and metadata for tracking"""
        self.operation_name = operation_name
        self.metadata.update(metadata)
        return self


class ConnectionPoolManager:
    """Manage HTTP connection pools for optimal performance"""

    def __init__(self):
        self.session_pools: Dict[str, aiohttp.ClientSession] = {}
        self.pool_configs: Dict[str, Dict[str, Any]] = {}

    def configure_pool(self, name: str, base_url: str = None, **kwargs):
        """Configure a connection pool"""
        self.pool_configs[name] = {
            "base_url": base_url,
            "connector_kwargs": {
                "limit": kwargs.get("max_connections", 100),
                "limit_per_host": kwargs.get("max_connections_per_host", 20),
                "ttl_dns_cache": kwargs.get("dns_cache_ttl", 300),
                "use_dns_cache": kwargs.get("use_dns_cache", True),
                "keepalive_timeout": kwargs.get("keepalive_timeout", 30),
                "enable_cleanup_closed": True,
            },
            "timeout": aiohttp.ClientTimeout(
                total=kwargs.get("total_timeout", 30),
                connect=kwargs.get("connect_timeout", 10),
                sock_read=kwargs.get("read_timeout", 30),
            ),
            "headers": kwargs.get("default_headers", {}),
        }

    async def get_session(self, pool_name: str) -> aiohttp.ClientSession:
        """Get or create a session for the specified pool"""
        if pool_name not in self.session_pools:
            if pool_name not in self.pool_configs:
                raise ValueError(f"Pool '{pool_name}' not configured")

            config = self.pool_configs[pool_name]
            connector = aiohttp.TCPConnector(**config["connector_kwargs"])

            self.session_pools[pool_name] = aiohttp.ClientSession(
                base_url=config["base_url"],
                connector=connector,
                timeout=config["timeout"],
                headers=config["default_headers"],
            )

            logger.info("HTTP session pool created", pool_name=pool_name)

        return self.session_pools[pool_name]

    async def close_all_pools(self):
        """Close all connection pools"""
        for name, session in self.session_pools.items():
            await session.close()
            logger.info("HTTP session pool closed", pool_name=name)

        self.session_pools.clear()


class BatchProcessor:
    """Batch processing for improved performance"""

    def __init__(self, batch_size: int = 50, flush_interval: float = 1.0):
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        self.batches: Dict[str, List[Any]] = {}
        self.processors: Dict[str, Callable] = {}
        self.last_flush: Dict[str, float] = {}
        self.running = False

    def register_processor(self, batch_type: str, processor: Callable):
        """Register a batch processor function"""
        self.processors[batch_type] = processor
        self.batches[batch_type] = []
        self.last_flush[batch_type] = time.time()

    async def add_item(self, batch_type: str, item: Any):
        """Add item to batch for processing"""
        if batch_type not in self.batches:
            raise ValueError(f"Batch type '{batch_type}' not registered")

        self.batches[batch_type].append(item)

        # Check if we should flush this batch
        should_flush = (
            len(self.batches[batch_type]) >= self.batch_size
            or time.time() - self.last_flush[batch_type] > self.flush_interval
        )

        if should_flush:
            await self._flush_batch(batch_type)

    async def _flush_batch(self, batch_type: str):
        """Flush a specific batch"""
        if not self.batches[batch_type]:
            return

        batch = self.batches[batch_type].copy()
        self.batches[batch_type].clear()
        self.last_flush[batch_type] = time.time()

        try:
            processor = self.processors[batch_type]

            if asyncio.iscoroutinefunction(processor):
                await processor(batch)
            else:
                processor(batch)

            logger.debug("Batch processed", batch_type=batch_type, size=len(batch))

        except Exception as e:
            logger.error("Batch processing failed", batch_type=batch_type, error=str(e))

    async def start_auto_flush(self):
        """Start automatic batch flushing"""
        self.running = True

        while self.running:
            try:
                await asyncio.sleep(self.flush_interval / 2)  # Check frequently

                current_time = time.time()

                for batch_type in list(self.batches.keys()):
                    if (
                        current_time - self.last_flush[batch_type] > self.flush_interval
                        and self.batches[batch_type]
                    ):
                        await self._flush_batch(batch_type)

            except Exception as e:
                logger.error("Auto flush error", error=str(e))

    async def stop_auto_flush(self):
        """Stop automatic flushing and flush all remaining batches"""
        self.running = False

        # Flush all remaining batches
        for batch_type in list(self.batches.keys()):
            if self.batches[batch_type]:
                await self._flush_batch(batch_type)


class QueryOptimizer:
    """Database query optimization utilities"""

    def __init__(self, cache_manager=None):
        self.cache_manager = cache_manager
        self.query_stats: Dict[str, Dict[str, Any]] = {}
        self.slow_query_threshold = 100  # milliseconds

    def analyze_query_performance(self, query: str, execution_time_ms: float):
        """Analyze query performance and suggest optimizations"""
        query_hash = hash(query)

        if query_hash not in self.query_stats:
            self.query_stats[query_hash] = {
                "query": query,
                "count": 0,
                "total_time_ms": 0,
                "min_time_ms": float("inf"),
                "max_time_ms": 0,
            }

        stats = self.query_stats[query_hash]
        stats["count"] += 1
        stats["total_time_ms"] += execution_time_ms
        stats["min_time_ms"] = min(stats["min_time_ms"], execution_time_ms)
        stats["max_time_ms"] = max(stats["max_time_ms"], execution_time_ms)
        stats["avg_time_ms"] = stats["total_time_ms"] / stats["count"]

        # Check if this is a slow query
        if execution_time_ms > self.slow_query_threshold:
            logger.warning(
                "Slow query detected",
                query=query[:100] + "..." if len(query) > 100 else query,
                time_ms=execution_time_ms,
            )

    def get_slow_queries(self) -> List[Dict[str, Any]]:
        """Get list of slow queries for optimization"""
        slow_queries = []

        for query_hash, stats in self.query_stats.items():
            if stats["avg_time_ms"] > self.slow_query_threshold:
                slow_queries.append(
                    {
                        "query": stats["query"],
                        "avg_time_ms": stats["avg_time_ms"],
                        "max_time_ms": stats["max_time_ms"],
                        "count": stats["count"],
                        "total_time_ms": stats["total_time_ms"],
                    }
                )

        return sorted(slow_queries, key=lambda x: x["total_time_ms"], reverse=True)

    def suggest_optimizations(self, query: str) -> List[str]:
        """Suggest optimizations for a query"""
        suggestions = []

        query_lower = query.lower()

        # Check for missing indexes
        if "where" in query_lower and "index" not in query_lower:
            suggestions.append(
                "Consider adding an index on frequently filtered columns"
            )

        # Check for SELECT *
        if "select *" in query_lower:
            suggestions.append("Avoid SELECT * - specify only needed columns")

        # Check for subqueries
        if query_lower.count("select") > 1:
            suggestions.append(
                "Consider using JOINs instead of subqueries where possible"
            )

        # Check for LIMIT
        if "limit" not in query_lower and "count" not in query_lower:
            suggestions.append("Consider adding LIMIT clause for large result sets")

        return suggestions


class APIOptimizer:
    """API call optimization and batching"""

    def __init__(self, connection_pool: ConnectionPoolManager, cache_manager=None):
        self.connection_pool = connection_pool
        self.cache_manager = cache_manager
        self.request_queue: Dict[str, List[Dict[str, Any]]] = {}
        self.batch_configs: Dict[str, Dict[str, Any]] = {}

    def configure_batch_endpoint(
        self, endpoint_name: str, batch_size: int = 10, flush_interval: float = 0.5
    ):
        """Configure batching for an API endpoint"""
        self.batch_configs[endpoint_name] = {
            "batch_size": batch_size,
            "flush_interval": flush_interval,
        }
        self.request_queue[endpoint_name] = []

    async def make_request(
        self,
        pool_name: str,
        method: str,
        url: str,
        cache_key: Optional[str] = None,
        cache_ttl: Optional[int] = None,
        **kwargs,
    ) -> Any:
        """Make optimized HTTP request with caching"""

        # Try cache first
        if cache_key and self.cache_manager:
            cached_result = await self.cache_manager.get(cache_key)
            if cached_result is not None:
                return cached_result

        # Make HTTP request
        session = await self.connection_pool.get_session(pool_name)

        async with session.request(method, url, **kwargs) as response:
            if response.status >= 400:
                response.raise_for_status()

            result = await response.json()

            # Cache successful result
            if cache_key and self.cache_manager and response.status < 300:
                await self.cache_manager.set(cache_key, result, cache_ttl)

            return result

    async def batch_request(self, endpoint_name: str, request_data: Dict[str, Any]):
        """Add request to batch queue"""
        if endpoint_name not in self.batch_configs:
            raise ValueError(f"Endpoint '{endpoint_name}' not configured for batching")

        self.request_queue[endpoint_name].append(
            {"data": request_data, "timestamp": time.time(), "future": asyncio.Future()}
        )

        config = self.batch_configs[endpoint_name]

        # Check if we should flush
        if len(self.request_queue[endpoint_name]) >= config["batch_size"]:
            await self._flush_batch_requests(endpoint_name)

        # Return the future that will be resolved when batch is processed
        return self.request_queue[endpoint_name][-1]["future"]


# Performance monitoring decorators
def monitor_performance(tracker: PerformanceTracker, operation_name: str):
    """Decorator to monitor function performance"""

    def decorator(func):
        async def async_wrapper(*args, **kwargs):
            async with PerformanceOptimizer(tracker).track(operation_name):
                return await func(*args, **kwargs)

        def sync_wrapper(*args, **kwargs):
            with PerformanceOptimizer(tracker).track(operation_name):
                return func(*args, **kwargs)

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


def optimize_database_query(query_optimizer: QueryOptimizer):
    """Decorator to optimize database queries"""

    def decorator(func):
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                execution_time = (time.time() - start_time) * 1000

                # Analyze query if it's available in kwargs
                if "query" in kwargs:
                    query_optimizer.analyze_query_performance(
                        kwargs["query"], execution_time
                    )

                return result

            except Exception as e:
                execution_time = (time.time() - start_time) * 1000
                logger.error(
                    "Database query failed", time_ms=execution_time, error=str(e)
                )
                raise

        return wrapper

    return decorator
