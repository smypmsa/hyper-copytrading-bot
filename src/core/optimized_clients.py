"""
Optimized clients for database and API operations with caching and connection pooling.
"""

import asyncio
from typing import Dict, List, Any, Optional
import structlog

from .cache_manager import CacheManager, cache_market_data, cache_database_queries
from .performance_optimizer import (
    PerformanceTracker,
    PerformanceOptimizer,
    ConnectionPoolManager,
    QueryOptimizer,
    APIOptimizer,
    monitor_performance,
)

logger = structlog.get_logger()


class OptimizedDatabaseManager:
    """
    Database manager with intelligent caching and query optimization.
    """

    def __init__(self, base_db_manager, cache_manager: CacheManager = None):
        self.base_db_manager = base_db_manager
        self.cache_manager = cache_manager or CacheManager()
        self.performance_tracker = PerformanceTracker()
        self.query_optimizer = QueryOptimizer(self.cache_manager)

        # Configure caching patterns for database operations
        cache_database_queries(self.cache_manager)

    @monitor_performance(PerformanceTracker(), "db_get_user")
    async def get_user_by_telegram_id(
        self, telegram_id: int
    ) -> Optional[Dict[str, Any]]:
        """Get user with caching"""
        cache_key = f"db_user:{telegram_id}"

        # Try cache first
        cached_user = await self.cache_manager.get(cache_key)
        if cached_user:
            return cached_user

        # Fallback to database
        user = await self.base_db_manager.get_user_by_telegram_id(telegram_id)

        if user:
            # Cache for 10 minutes
            await self.cache_manager.set(cache_key, user, ttl=600)

        return user

    @monitor_performance(PerformanceTracker(), "db_get_user_leaders")
    async def get_user_leaders(self, user_id: int) -> List[str]:
        """Get user leaders with caching"""
        cache_key = f"db_leaders:{user_id}"

        # Try cache first
        cached_leaders = await self.cache_manager.get(cache_key)
        if cached_leaders is not None:
            return cached_leaders

        # Fallback to database
        leaders = await self.base_db_manager.get_user_leaders(user_id)

        # Cache for 5 minutes
        await self.cache_manager.set(cache_key, leaders, ttl=300)

        return leaders

    @monitor_performance(PerformanceTracker(), "db_get_leader_followers")
    async def get_leader_followers(self, leader_address: str) -> List[Dict[str, Any]]:
        """Get leader followers with caching"""
        cache_key = f"db_subscriptions:{leader_address}"

        # Try cache first
        cached_followers = await self.cache_manager.get(cache_key)
        if cached_followers is not None:
            return cached_followers

        # Fallback to database
        followers = await self.base_db_manager.get_leader_followers(leader_address)

        # Cache for 5 minutes
        await self.cache_manager.set(cache_key, followers, ttl=300)

        return followers

    async def invalidate_user_cache(self, user_id: int):
        """Invalidate cache entries for a user"""
        cache_keys = [
            f"db_user:{user_id}",
            f"db_leaders:{user_id}",
        ]

        for key in cache_keys:
            await self.cache_manager.delete(key)

    async def invalidate_leader_cache(self, leader_address: str):
        """Invalidate cache entries for a leader"""
        cache_keys = [
            f"db_subscriptions:{leader_address}",
        ]

        for key in cache_keys:
            await self.cache_manager.delete(key)

    # Delegate other methods to base manager
    async def add_leader_subscription(
        self, user_id: int, leader_address: str, copy_ratio: float = 0.1
    ) -> bool:
        result = await self.base_db_manager.add_leader_subscription(
            user_id, leader_address, copy_ratio
        )

        if result:
            # Invalidate relevant caches
            await self.invalidate_user_cache(user_id)
            await self.invalidate_leader_cache(leader_address)

        return result

    async def remove_leader_subscription(
        self, user_id: int, leader_address: str
    ) -> bool:
        result = await self.base_db_manager.remove_leader_subscription(
            user_id, leader_address
        )

        if result:
            # Invalidate relevant caches
            await self.invalidate_user_cache(user_id)
            await self.invalidate_leader_cache(leader_address)

        return result

    async def get_all_active_leaders(self) -> List[str]:
        """Get all active leaders with caching"""
        cache_key = "db_all_active_leaders"

        cached_leaders = await self.cache_manager.get(cache_key)
        if cached_leaders is not None:
            return cached_leaders

        leaders = await self.base_db_manager.get_all_active_leaders()
        await self.cache_manager.set(cache_key, leaders, ttl=300)  # 5 minutes

        return leaders

    async def log_copy_trade(
        self,
        user_id: int,
        leader_address: str,
        original_trade: Dict[str, Any],
        executed_trade: Dict[str, Any],
        status: str,
    ) -> bool:
        """Log trade and invalidate relevant caches"""
        result = await self.base_db_manager.log_copy_trade(
            user_id, leader_address, original_trade, executed_trade, status
        )

        # Don't need to invalidate caches for logging operations
        return result

    async def get_performance_stats(self) -> Dict[str, Any]:
        """Get database performance statistics"""
        return {
            "performance_stats": self.performance_tracker.get_stats(),
            "slow_operations": self.performance_tracker.get_slow_operations(),
            "cache_stats": await self.cache_manager.get_stats(),
            "slow_queries": self.query_optimizer.get_slow_queries(),
        }

    # Delegate remaining methods to base manager
    def __getattr__(self, name):
        """Delegate unknown methods to base manager"""
        return getattr(self.base_db_manager, name)


class OptimizedHyperliquidClient:
    """
    Hyperliquid client with intelligent caching and connection pooling.
    """

    def __init__(self, base_client, cache_manager: CacheManager = None):
        self.base_client = base_client
        self.cache_manager = cache_manager or CacheManager()
        self.performance_tracker = PerformanceTracker()
        self.connection_pool = ConnectionPoolManager()
        self.api_optimizer = APIOptimizer(self.connection_pool, self.cache_manager)

        # Configure caching patterns for market data
        cache_market_data(self.cache_manager)

        # Configure connection pools
        self._setup_connection_pools()

    def _setup_connection_pools(self):
        """Setup optimized connection pools for Hyperliquid API"""
        base_url = (
            "https://api.hyperliquid-testnet.xyz"
            if self.base_client.testnet
            else "https://api.hyperliquid.xyz"
        )

        self.connection_pool.configure_pool(
            "hyperliquid_main",
            base_url=base_url,
            max_connections=50,
            max_connections_per_host=20,
            connect_timeout=10,
            read_timeout=30,
            keepalive_timeout=60,
            dns_cache_ttl=300,
            default_headers={
                "User-Agent": "Hyperliquid-Copy-Trading-Bot/1.0",
                "Accept": "application/json",
                "Connection": "keep-alive",
            },
        )

    @monitor_performance(PerformanceTracker(), "api_test_connection")
    async def test_connection(self) -> bool:
        """Test connection with caching"""
        cache_key = "connection_test"

        # Very short cache for connection tests
        cached_result = await self.cache_manager.get(cache_key)
        if cached_result is not None:
            return cached_result

        result = await self.base_client.test_connection()

        # Cache for 30 seconds
        await self.cache_manager.set(cache_key, result, ttl=30)

        return result

    @monitor_performance(PerformanceTracker(), "api_get_market_data")
    async def get_market_data(self, coin: str) -> Dict[str, Any]:
        """Get market data with aggressive caching"""
        cache_key = f"market_data:{coin}"

        # Try cache first (very short TTL for real-time data)
        cached_data = await self.cache_manager.get(cache_key)
        if cached_data:
            return cached_data

        # Fallback to API
        data = await self.base_client.get_market_data(coin)

        # Cache for 10 seconds for frequently accessed market data
        await self.cache_manager.set(cache_key, data, ttl=10)

        return data

    @monitor_performance(PerformanceTracker(), "api_get_user_state")
    async def get_user_state(self, user_address: str) -> Dict[str, Any]:
        """Get user state with caching"""
        cache_key = f"user_state:{user_address}"

        # Try cache first
        cached_state = await self.cache_manager.get(cache_key)
        if cached_state:
            return cached_state

        # Fallback to API
        state = await self.base_client.get_user_state(user_address)

        # Cache for 1 minute
        await self.cache_manager.set(cache_key, state, ttl=60)

        return state

    @monitor_performance(PerformanceTracker(), "api_get_meta_info")
    async def get_meta_info(self) -> Dict[str, Any]:
        """Get meta info with long-term caching"""
        cache_key = "meta_info"

        # Try cache first
        cached_info = await self.cache_manager.get(cache_key)
        if cached_info:
            return cached_info

        # Fallback to API
        info = await self.base_client.get_meta_info()

        # Cache for 1 hour (meta info changes rarely)
        await self.cache_manager.set(cache_key, info, ttl=3600)

        return info

    async def batch_get_market_data(
        self, coins: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """Batch get market data with intelligent caching"""
        results = {}
        uncached_coins = []

        # Check cache for each coin
        for coin in coins:
            cache_key = f"market_data:{coin}"
            cached_data = await self.cache_manager.get(cache_key)

            if cached_data:
                results[coin] = cached_data
            else:
                uncached_coins.append(coin)

        # Fetch uncached coins
        if uncached_coins:
            tasks = []
            for coin in uncached_coins:
                task = asyncio.create_task(self.get_market_data(coin))
                tasks.append((coin, task))

            # Wait for all requests
            for coin, task in tasks:
                try:
                    results[coin] = await task
                except Exception as e:
                    logger.error("Failed to get market data", coin=coin, error=str(e))
                    results[coin] = None

        return results

    async def place_order(self, order_request: Dict[str, Any]) -> Dict[str, Any]:
        """Place order (no caching for write operations)"""
        async with PerformanceOptimizer(self.performance_tracker).track(
            "api_place_order",
            coin=order_request.get("coin"),
            side="buy" if order_request.get("is_buy") else "sell",
        ):
            return await self.base_client.place_order(order_request)

    async def cancel_order(self, order_id: int, coin: str) -> Dict[str, Any]:
        """Cancel order (no caching for write operations)"""
        async with PerformanceOptimizer(self.performance_tracker).track(
            "api_cancel_order", order_id=order_id, coin=coin
        ):
            return await self.base_client.cancel_order(order_id, coin)

    async def get_open_orders(self, user_address: str) -> List[Dict[str, Any]]:
        """Get open orders with short-term caching"""
        cache_key = f"open_orders:{user_address}"

        # Very short cache for open orders
        cached_orders = await self.cache_manager.get(cache_key)
        if cached_orders is not None:
            return cached_orders

        orders = await self.base_client.get_open_orders(user_address)

        # Cache for 5 seconds
        await self.cache_manager.set(cache_key, orders, ttl=5)

        return orders

    async def get_fills(self, user_address: str) -> List[Dict[str, Any]]:
        """Get fills with short-term caching"""
        cache_key = f"fills:{user_address}"

        cached_fills = await self.cache_manager.get(cache_key)
        if cached_fills is not None:
            return cached_fills

        fills = await self.base_client.get_fills(user_address)

        # Cache for 10 seconds
        await self.cache_manager.set(cache_key, fills, ttl=10)

        return fills

    async def invalidate_user_cache(self, user_address: str):
        """Invalidate all cached data for a user"""
        cache_keys = [
            f"user_state:{user_address}",
            f"open_orders:{user_address}",
            f"fills:{user_address}",
        ]

        for key in cache_keys:
            await self.cache_manager.delete(key)

    async def get_performance_stats(self) -> Dict[str, Any]:
        """Get API performance statistics"""
        return {
            "performance_stats": self.performance_tracker.get_stats(),
            "slow_operations": self.performance_tracker.get_slow_operations(
                threshold_ms=1000
            ),
            "cache_stats": await self.cache_manager.get_stats(),
        }

    async def cleanup(self):
        """Cleanup resources"""
        await self.connection_pool.close_all_pools()

    # Delegate other methods to base client
    def __getattr__(self, name):
        """Delegate unknown methods to base client"""
        return getattr(self.base_client, name)


class OptimizedOrderExecutor:
    """
    Order executor with performance optimizations and intelligent batching.
    """

    def __init__(self, base_executor, cache_manager: CacheManager = None):
        self.base_executor = base_executor
        self.cache_manager = cache_manager or CacheManager()
        self.performance_tracker = PerformanceTracker()

        # Performance optimizations
        self.batch_size = 5  # Execute up to 5 orders in parallel
        self.execution_queue = asyncio.Queue()
        self.processing_batch = False

    @monitor_performance(PerformanceTracker(), "execute_copy_trade")
    async def execute_copy_trade(
        self,
        original_trade: Dict[str, Any],
        copy_ratio: float,
        follower_address: str,
        risk_limits: Dict[str, Any] = None,
    ) -> Dict[str, Any]:
        """Execute copy trade with performance tracking"""
        return await self.base_executor.execute_copy_trade(
            original_trade, copy_ratio, follower_address, risk_limits
        )

    async def batch_execute_trades_optimized(
        self, trades: List[Dict[str, Any]], max_concurrent: int = 5
    ) -> List[Dict[str, Any]]:
        """Optimized batch execution with intelligent concurrency control"""

        # Group trades by asset for better performance
        trades_by_asset = {}
        for i, trade in enumerate(trades):
            asset = trade["original_trade"].get("coin", "UNKNOWN")
            if asset not in trades_by_asset:
                trades_by_asset[asset] = []
            trades_by_asset[asset].append((i, trade))

        # Execute trades grouped by asset
        all_results = [None] * len(trades)

        for asset, asset_trades in trades_by_asset.items():
            logger.debug(
                "Executing trades for asset", asset=asset, count=len(asset_trades)
            )

            # Create semaphore for this asset group
            semaphore = asyncio.Semaphore(min(max_concurrent, len(asset_trades)))

            async def execute_with_semaphore(index_trade):
                index, trade_data = index_trade
                async with semaphore:
                    return index, await self.execute_copy_trade(
                        trade_data["original_trade"],
                        trade_data["copy_ratio"],
                        trade_data["follower_address"],
                        trade_data.get("risk_limits"),
                    )

            # Execute all trades for this asset
            tasks = [execute_with_semaphore(it) for it in asset_trades]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Place results back in correct order
            for result in results:
                if isinstance(result, Exception):
                    continue
                index, trade_result = result
                all_results[index] = trade_result

        # Handle any None results (failed trades)
        for i, result in enumerate(all_results):
            if result is None:
                all_results[i] = {
                    "status": "execution_error",
                    "error": "Failed to execute trade",
                    "trade_index": i,
                }

        return all_results

    async def get_performance_stats(self) -> Dict[str, Any]:
        """Get executor performance statistics"""
        base_stats = self.base_executor.get_execution_stats()

        return {
            "base_stats": base_stats,
            "performance_stats": self.performance_tracker.get_stats(),
            "slow_operations": self.performance_tracker.get_slow_operations(),
        }

    # Delegate other methods to base executor
    def __getattr__(self, name):
        """Delegate unknown methods to base executor"""
        return getattr(self.base_executor, name)


async def create_optimized_clients(
    base_db_manager, base_hyperliquid_client, base_order_executor
):
    """Factory function to create optimized clients with shared caching"""

    # Create shared cache manager
    cache_manager = CacheManager(default_ttl=300)  # 5 minutes default

    # Create optimized clients
    optimized_db = OptimizedDatabaseManager(base_db_manager, cache_manager)
    optimized_client = OptimizedHyperliquidClient(
        base_hyperliquid_client, cache_manager
    )
    optimized_executor = OptimizedOrderExecutor(base_order_executor, cache_manager)

    return optimized_db, optimized_client, optimized_executor, cache_manager
