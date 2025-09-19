"""
Performance benchmarking tests for copy trading bot.

Tests system performance targets:
- Order execution latency < 200ms (p95)
- System throughput under load
- Memory usage optimization
- Database query performance
"""

import pytest
import time
import asyncio
import psutil
import os
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime, timedelta
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor

from src.database.manager import DatabaseManager
from src.trading.order_manager import OrderManager
from src.analytics.pnl_calculator import PnLCalculator
from src.analytics.performance_analyzer import PerformanceAnalyzer
from src.notifications.notification_manager import NotificationManager


@pytest.fixture
async def performance_system_setup(temp_database):
    """Setup system for performance testing."""
    # Initialize database
    db = DatabaseManager(db_path=temp_database)
    await db.initialize()

    # Run migrations
    from src.database.migrations import run_database_migrations
    await run_database_migrations(temp_database)

    # Initialize components
    order_manager = OrderManager(db)
    pnl_calculator = PnLCalculator(db)
    performance_analyzer = PerformanceAnalyzer(db)
    notification_manager = NotificationManager(db)

    yield {
        'db': db,
        'order_manager': order_manager,
        'pnl_calculator': pnl_calculator,
        'performance_analyzer': performance_analyzer,
        'notification_manager': notification_manager
    }

    await db.close()


class PerformanceTimer:
    """Context manager for measuring execution time."""

    def __init__(self):
        self.start_time = None
        self.end_time = None
        self.duration = None

    def __enter__(self):
        self.start_time = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.end_time = time.perf_counter()
        self.duration = self.end_time - self.start_time

    @property
    def duration_ms(self):
        """Get duration in milliseconds."""
        return self.duration * 1000 if self.duration else 0


class MemoryProfiler:
    """Memory usage profiler."""

    def __init__(self):
        self.process = psutil.Process(os.getpid())
        self.initial_memory = None
        self.peak_memory = None

    def start(self):
        """Start memory profiling."""
        self.initial_memory = self.process.memory_info().rss / 1024 / 1024  # MB

    def stop(self):
        """Stop memory profiling and get peak usage."""
        current_memory = self.process.memory_info().rss / 1024 / 1024  # MB
        self.peak_memory = current_memory
        return {
            'initial_mb': self.initial_memory,
            'peak_mb': self.peak_memory,
            'increase_mb': self.peak_memory - self.initial_memory
        }


@pytest.mark.performance
@pytest.mark.asyncio
class TestOrderExecutionLatency:
    """Test order execution latency targets (< 200ms p95)."""

    async def test_single_order_execution_latency(self, performance_system_setup):
        """Test single order execution latency."""
        system = performance_system_setup
        order_manager = system['order_manager']
        db = system['db']

        # Setup test user
        telegram_id = 123456
        await self._setup_performance_user(db, telegram_id)

        # Warm up the system
        await self._warmup_system(order_manager, telegram_id)

        # Measure order execution latency
        latencies = []
        num_tests = 100

        for i in range(num_tests):
            with PerformanceTimer() as timer:
                order = await order_manager.create_order(
                    telegram_id=telegram_id,
                    symbol='BTC',
                    side='B',
                    size='1.0',
                    price=str(50000 + i),  # Vary price to avoid conflicts
                    order_type='market'
                )

                if order:
                    await order_manager.update_order_status(
                        order_id=order['order_id'],
                        new_status='filled',
                        filled_size='1.0',
                        avg_fill_price=str(50000 + i)
                    )

            latencies.append(timer.duration_ms)

        # Calculate statistics
        latencies.sort()
        p50 = latencies[50]
        p95 = latencies[95]
        p99 = latencies[99]
        avg = sum(latencies) / len(latencies)

        print(f"\nOrder Execution Latency Statistics:")
        print(f"Average: {avg:.2f}ms")
        print(f"P50: {p50:.2f}ms")
        print(f"P95: {p95:.2f}ms")
        print(f"P99: {p99:.2f}ms")

        # Performance targets
        assert p95 < 200.0, f"P95 latency {p95:.2f}ms exceeds target of 200ms"
        assert avg < 100.0, f"Average latency {avg:.2f}ms exceeds target of 100ms"

    async def test_concurrent_order_execution_latency(self, performance_system_setup):
        """Test order execution latency under concurrent load."""
        system = performance_system_setup
        order_manager = system['order_manager']
        db = system['db']

        # Setup multiple test users
        user_ids = [100000 + i for i in range(10)]
        for user_id in user_ids:
            await self._setup_performance_user(db, user_id)

        # Concurrent order execution
        async def execute_order_batch(user_id, batch_size=10):
            latencies = []
            for i in range(batch_size):
                with PerformanceTimer() as timer:
                    order = await order_manager.create_order(
                        telegram_id=user_id,
                        symbol='ETH',
                        side='B',
                        size='1.0',
                        price=str(3000 + i + user_id),
                        order_type='market'
                    )

                    if order:
                        await order_manager.update_order_status(
                            order_id=order['order_id'],
                            new_status='filled',
                            filled_size='1.0',
                            avg_fill_price=str(3000 + i + user_id)
                        )

                latencies.append(timer.duration_ms)
            return latencies

        # Execute concurrent batches
        tasks = [execute_order_batch(user_id) for user_id in user_ids]
        all_latencies = await asyncio.gather(*tasks)

        # Flatten results
        flat_latencies = []
        for batch_latencies in all_latencies:
            flat_latencies.extend(batch_latencies)

        flat_latencies.sort()
        p95_concurrent = flat_latencies[int(len(flat_latencies) * 0.95)]
        avg_concurrent = sum(flat_latencies) / len(flat_latencies)

        print(f"\nConcurrent Order Execution Statistics:")
        print(f"Total Orders: {len(flat_latencies)}")
        print(f"Average: {avg_concurrent:.2f}ms")
        print(f"P95: {p95_concurrent:.2f}ms")

        # Under concurrent load, allow slightly higher latency
        assert p95_concurrent < 300.0, f"P95 concurrent latency {p95_concurrent:.2f}ms exceeds target"

    async def _setup_performance_user(self, db, telegram_id):
        """Setup user for performance testing."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"perf_user_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

    async def _warmup_system(self, order_manager, telegram_id):
        """Warm up the system with a few operations."""
        for i in range(5):
            order = await order_manager.create_order(
                telegram_id=telegram_id,
                symbol='WARMUP',
                side='B',
                size='0.1',
                price=str(1000 + i)
            )
            if order:
                await order_manager.update_order_status(
                    order_id=order['order_id'],
                    new_status='filled',
                    filled_size='0.1',
                    avg_fill_price=str(1000 + i)
                )


@pytest.mark.performance
@pytest.mark.asyncio
class TestSystemThroughput:
    """Test system throughput under load."""

    async def test_database_query_throughput(self, performance_system_setup):
        """Test database query throughput."""
        system = performance_system_setup
        db = system['db']

        # Setup test data
        telegram_id = 999888
        await self._setup_throughput_test_data(db, telegram_id)

        # Test different query types
        query_tests = [
            ('get_user', lambda: db.get_user(telegram_id)),
            ('get_open_positions', lambda: db.get_open_positions(telegram_id)),
            ('get_trade_history', lambda: db.get_trade_history(telegram_id, limit=50)),
            ('get_user_subscriptions', lambda: db.get_user_subscriptions(telegram_id)),
        ]

        results = {}

        for query_name, query_func in query_tests:
            # Measure query performance
            start_time = time.perf_counter()
            num_queries = 1000

            for _ in range(num_queries):
                await query_func()

            end_time = time.perf_counter()
            total_time = end_time - start_time
            queries_per_second = num_queries / total_time
            avg_latency_ms = (total_time / num_queries) * 1000

            results[query_name] = {
                'qps': queries_per_second,
                'avg_latency_ms': avg_latency_ms
            }

            print(f"\n{query_name} Performance:")
            print(f"Queries per second: {queries_per_second:.1f}")
            print(f"Average latency: {avg_latency_ms:.2f}ms")

        # Performance targets
        for query_name, metrics in results.items():
            if query_name == 'get_user':
                assert metrics['avg_latency_ms'] < 5.0, f"{query_name} latency too high"
                assert metrics['qps'] > 200, f"{query_name} throughput too low"
            else:
                assert metrics['avg_latency_ms'] < 50.0, f"{query_name} latency too high"
                assert metrics['qps'] > 20, f"{query_name} throughput too low"

    async def test_analytics_calculation_throughput(self, performance_system_setup):
        """Test analytics calculation performance."""
        system = performance_system_setup
        db = system['db']
        pnl_calculator = system['pnl_calculator']
        performance_analyzer = system['performance_analyzer']

        # Setup test data
        telegram_id = 777666
        await self._setup_analytics_test_data(db, telegram_id)

        # Test analytics calculations
        analytics_tests = [
            ('portfolio_pnl', lambda: pnl_calculator.calculate_portfolio_pnl(telegram_id)),
            ('win_rate', lambda: performance_analyzer.calculate_win_rate(telegram_id, 30)),
            ('risk_metrics', lambda: performance_analyzer.calculate_risk_adjusted_returns(telegram_id, 30)),
        ]

        for test_name, test_func in analytics_tests:
            with PerformanceTimer() as timer:
                result = await test_func()

            print(f"\n{test_name} calculation time: {timer.duration_ms:.2f}ms")

            # Analytics should complete quickly
            assert timer.duration_ms < 100.0, f"{test_name} calculation too slow"
            assert result is not None, f"{test_name} calculation failed"

    async def test_notification_system_throughput(self, performance_system_setup):
        """Test notification system performance."""
        system = performance_system_setup
        notification_manager = system['notification_manager']
        db = system['db']

        # Setup test user
        telegram_id = 555444
        await self._setup_performance_user(db, telegram_id)

        # Test notification throughput
        num_notifications = 100
        start_time = time.perf_counter()

        for i in range(num_notifications):
            await notification_manager.send_notification(
                user_id=telegram_id,
                notification_type="test_notification",
                title=f"Test Notification {i}",
                message=f"This is test notification number {i}",
                priority="medium"
            )

        end_time = time.perf_counter()
        total_time = end_time - start_time
        notifications_per_second = num_notifications / total_time

        print(f"\nNotification System Performance:")
        print(f"Notifications per second: {notifications_per_second:.1f}")
        print(f"Average latency: {(total_time / num_notifications) * 1000:.2f}ms")

        # Notification system should handle reasonable load
        assert notifications_per_second > 50, "Notification throughput too low"

    async def _setup_throughput_test_data(self, db, telegram_id):
        """Setup test data for throughput testing."""
        # Create user
        await db.create_user(
            telegram_id=telegram_id,
            username=f"throughput_user_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

        # Create positions
        symbols = ['BTC', 'ETH', 'SOL', 'AVAX', 'MATIC']
        for symbol in symbols:
            await db.create_or_update_position(
                telegram_id=telegram_id,
                symbol=symbol,
                size='1.0',
                entry_price='1000'
            )

        # Create trade history
        for i in range(100):
            await db.record_trade(
                telegram_id=telegram_id,
                symbol=symbols[i % len(symbols)],
                side='B',
                size='1.0',
                price='1000',
                pnl=str(i - 50),  # Mix of profits and losses
                timestamp=datetime.utcnow() - timedelta(days=i),
                status='filled'
            )

    async def _setup_analytics_test_data(self, db, telegram_id):
        """Setup test data for analytics performance testing."""
        await self._setup_throughput_test_data(db, telegram_id)

        # Add more complex trading history
        for i in range(500):
            await db.record_trade(
                telegram_id=telegram_id,
                symbol='BTC',
                side='B' if i % 2 == 0 else 'A',
                size='0.1',
                price=str(50000 + (i % 100) * 100),
                pnl=str((i % 20) - 10),
                timestamp=datetime.utcnow() - timedelta(hours=i),
                status='filled'
            )

    async def _setup_performance_user(self, db, telegram_id):
        """Setup user for performance testing."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"perf_user_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )


@pytest.mark.performance
@pytest.mark.asyncio
class TestMemoryUsage:
    """Test memory usage optimization."""

    async def test_memory_usage_under_load(self, performance_system_setup):
        """Test memory usage during intensive operations."""
        system = performance_system_setup
        db = system['db']
        order_manager = system['order_manager']

        profiler = MemoryProfiler()
        profiler.start()

        # Setup multiple users
        num_users = 50
        user_ids = [200000 + i for i in range(num_users)]

        for user_id in user_ids:
            await self._setup_performance_user(db, user_id)

        # Perform intensive operations
        for user_id in user_ids:
            # Create multiple orders per user
            for i in range(20):
                order = await order_manager.create_order(
                    telegram_id=user_id,
                    symbol='BTC',
                    side='B',
                    size='0.1',
                    price=str(50000 + i)
                )

                if order:
                    await order_manager.update_order_status(
                        order_id=order['order_id'],
                        new_status='filled',
                        filled_size='0.1',
                        avg_fill_price=str(50000 + i)
                    )

        memory_stats = profiler.stop()

        print(f"\nMemory Usage Statistics:")
        print(f"Initial: {memory_stats['initial_mb']:.1f} MB")
        print(f"Peak: {memory_stats['peak_mb']:.1f} MB")
        print(f"Increase: {memory_stats['increase_mb']:.1f} MB")

        # Memory usage should be reasonable
        assert memory_stats['peak_mb'] < 512, f"Peak memory usage {memory_stats['peak_mb']:.1f}MB too high"
        assert memory_stats['increase_mb'] < 200, f"Memory increase {memory_stats['increase_mb']:.1f}MB too high"

    async def test_database_connection_pooling_memory(self, performance_system_setup):
        """Test memory usage with database connection pooling."""
        system = performance_system_setup
        db = system['db']

        profiler = MemoryProfiler()
        profiler.start()

        # Simulate many concurrent database operations
        async def db_operations():
            for i in range(100):
                await db.get_user(123456 + i)
                await db.get_open_positions(123456 + i)

        # Run multiple concurrent database sessions
        tasks = [db_operations() for _ in range(10)]
        await asyncio.gather(*tasks)

        memory_stats = profiler.stop()

        print(f"\nDatabase Memory Usage:")
        print(f"Memory increase: {memory_stats['increase_mb']:.1f} MB")

        # Database operations should not cause significant memory growth
        assert memory_stats['increase_mb'] < 50, "Database operations using too much memory"

    async def _setup_performance_user(self, db, telegram_id):
        """Setup user for performance testing."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"perf_user_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )


@pytest.mark.performance
@pytest.mark.asyncio
class TestDatabasePerformance:
    """Test database-specific performance targets."""

    async def test_position_lookup_performance(self, performance_system_setup):
        """Test position lookup performance (<5ms target)."""
        system = performance_system_setup
        db = system['db']

        # Setup test data
        telegram_id = 888999
        await self._create_large_position_dataset(db, telegram_id)

        # Test position lookups
        lookup_times = []
        num_tests = 1000

        for i in range(num_tests):
            with PerformanceTimer() as timer:
                positions = await db.get_open_positions(telegram_id)

            lookup_times.append(timer.duration_ms)

        avg_time = sum(lookup_times) / len(lookup_times)
        max_time = max(lookup_times)

        print(f"\nPosition Lookup Performance:")
        print(f"Average: {avg_time:.2f}ms")
        print(f"Max: {max_time:.2f}ms")
        print(f"Results count: {len(positions) if 'positions' in locals() else 0}")

        # Performance targets
        assert avg_time < 5.0, f"Average position lookup {avg_time:.2f}ms exceeds 5ms target"
        assert max_time < 20.0, f"Max position lookup {max_time:.2f}ms too high"

    async def test_order_history_pagination_performance(self, performance_system_setup):
        """Test order history pagination performance."""
        system = performance_system_setup
        db = system['db']

        # Create large order history
        telegram_id = 666777
        await self._create_large_order_dataset(db, telegram_id)

        # Test paginated queries
        page_times = []
        page_size = 50
        num_pages = 20

        for page in range(num_pages):
            offset = page * page_size

            with PerformanceTimer() as timer:
                orders = await db.get_trade_history(
                    telegram_id=telegram_id,
                    limit=page_size,
                    offset=offset
                )

            page_times.append(timer.duration_ms)

        avg_page_time = sum(page_times) / len(page_times)

        print(f"\nPagination Performance:")
        print(f"Average page load: {avg_page_time:.2f}ms")
        print(f"Page size: {page_size}")

        # Pagination should be fast even with large datasets
        assert avg_page_time < 50.0, f"Pagination too slow: {avg_page_time:.2f}ms"

    async def _create_large_position_dataset(self, db, telegram_id):
        """Create large position dataset for testing."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"large_data_user_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

        # Create many positions
        symbols = [f"TOKEN_{i}" for i in range(100)]
        for symbol in symbols:
            await db.create_or_update_position(
                telegram_id=telegram_id,
                symbol=symbol,
                size='1.0',
                entry_price='100'
            )

    async def _create_large_order_dataset(self, db, telegram_id):
        """Create large order dataset for testing."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"large_orders_user_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

        # Create many trades
        for i in range(2000):
            await db.record_trade(
                telegram_id=telegram_id,
                symbol=f"TOKEN_{i % 50}",
                side='B' if i % 2 == 0 else 'A',
                size='1.0',
                price=str(100 + i % 100),
                pnl=str(i % 20 - 10),
                timestamp=datetime.utcnow() - timedelta(hours=i),
                status='filled'
            )


if __name__ == "__main__":
    # Run performance benchmarks
    pytest.main([
        __file__,
        "-v",
        "-m", "performance",
        "--tb=short"
    ])