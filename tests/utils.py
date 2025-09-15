"""
Test utilities and helpers for the copy trading bot tests.
"""

import asyncio
import random
from datetime import datetime
from typing import Dict, List, Any, Optional
from unittest.mock import AsyncMock


class TestDataGenerator:
    """Generate realistic test data for various components"""

    @staticmethod
    def generate_user_data(telegram_id: Optional[int] = None) -> Dict[str, Any]:
        """Generate test user data"""
        if telegram_id is None:
            telegram_id = random.randint(10000, 99999)

        return {
            "telegram_id": telegram_id,
            "username": f"test_user_{telegram_id}",
            "wallet_address": TestDataGenerator.generate_wallet_address(),
            "api_key": f"test_api_key_{telegram_id}",
            "secret_key": f"test_secret_key_{telegram_id}",
        }

    @staticmethod
    def generate_wallet_address() -> str:
        """Generate a random wallet address"""
        return "0x" + "".join(random.choices("0123456789abcdef", k=40))

    @staticmethod
    def generate_trade_data(
        coin: str = "BTC",
        side: str = "B",
        size: str = "1.0",
        price: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate test trade data"""
        if price is None:
            # Generate realistic prices for common coins
            prices = {
                "BTC": random.uniform(40000, 60000),
                "ETH": random.uniform(2000, 4000),
                "SOL": random.uniform(20, 200),
                "AVAX": random.uniform(10, 50),
            }
            price = str(prices.get(coin, 100))

        return {
            "coin": coin,
            "dir": side,  # B for buy, S for sell
            "sz": size,
            "px": price,
            "time": datetime.utcnow().isoformat(),
        }

    @staticmethod
    def generate_leader_trade_event(
        leader_address: Optional[str] = None, fills: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """Generate a leader trade event"""
        if leader_address is None:
            leader_address = TestDataGenerator.generate_wallet_address()

        if fills is None:
            fills = [TestDataGenerator.generate_trade_data()]

        return {
            "user": leader_address,
            "data": {"fills": fills},
            "timestamp": datetime.utcnow().isoformat(),
        }

    @staticmethod
    def generate_market_data(coin: str = "BTC") -> Dict[str, Any]:
        """Generate market data for a coin"""
        base_prices = {"BTC": 50000, "ETH": 3000, "SOL": 100, "AVAX": 30}

        base_price = base_prices.get(coin, 100)
        variation = random.uniform(0.95, 1.05)

        return {
            "coin": coin,
            "markPx": str(base_price * variation),
            "fundingRate": str(random.uniform(-0.01, 0.01)),
            "openInterest": str(random.uniform(1000000, 10000000)),
            "volume24h": str(random.uniform(100000000, 1000000000)),
        }

    @staticmethod
    def generate_user_state(account_value: str = "10000") -> Dict[str, Any]:
        """Generate user state data"""
        return {
            "assetPositions": [
                {
                    "position": {
                        "coin": "BTC",
                        "szi": "0.1",
                        "leverage": {"type": "cross"},
                        "entryPx": "45000",
                    },
                    "type": "oneWay",
                }
            ],
            "crossMarginSummary": {
                "accountValue": account_value,
                "totalNtlPos": "4500",
                "totalRawUsd": account_value,
            },
            "marginSummary": {"accountValue": account_value, "totalNtlPos": "4500"},
        }


class MockFactory:
    """Factory for creating mock objects with realistic behavior"""

    @staticmethod
    def create_mock_hyperliquid_client() -> AsyncMock:
        """Create a mock HyperliquidClient with realistic responses"""
        client = AsyncMock()
        client.testnet = True
        client.base_url = "https://api.hyperliquid-testnet.xyz"

        # Set up method return values
        client.test_connection.return_value = True
        client.get_user_state.return_value = TestDataGenerator.generate_user_state()
        client.get_market_data.return_value = TestDataGenerator.generate_market_data()
        client.get_meta_info.return_value = {
            "universe": [
                {"name": "BTC", "szDecimals": 5},
                {"name": "ETH", "szDecimals": 5},
                {"name": "SOL", "szDecimals": 3},
                {"name": "AVAX", "szDecimals": 3},
            ]
        }

        return client

    @staticmethod
    def create_mock_order_executor() -> AsyncMock:
        """Create a mock OrderExecutor"""
        executor = AsyncMock()

        # Default successful execution
        executor.execute_copy_trade.return_value = {
            "status": "success",
            "order_id": f"test_order_{random.randint(1000, 9999)}",
            "executed_size": "0.1",
            "execution_time_ms": random.uniform(50, 200),
        }

        executor.batch_execute_trades.return_value = [
            {
                "status": "success",
                "order_id": f"batch_order_{i}",
                "executed_size": "0.1",
                "execution_time_ms": random.uniform(50, 200),
            }
            for i in range(3)
        ]

        executor.get_execution_stats.return_value = {
            "total_orders": 10,
            "successful_orders": 9,
            "failed_orders": 1,
            "success_rate": 0.9,
            "average_latency_ms": 125.5,
            "rate_limiter": {"requests_per_second": 8, "current_usage": 3},
        }

        return executor

    @staticmethod
    def create_mock_websocket_manager() -> AsyncMock:
        """Create a mock WebSocketManager"""
        ws_manager = AsyncMock()
        ws_manager.ws_url = "wss://api.hyperliquid-testnet.xyz/ws"
        ws_manager.running = False
        ws_manager.subscriptions = {}

        ws_manager.connect.return_value = True
        ws_manager.subscribe_to_leader.return_value = True
        ws_manager.unsubscribe_from_leader.return_value = True

        ws_manager.get_subscription_status.return_value = {
            "total_subscriptions": len(ws_manager.subscriptions),
            "running": ws_manager.running,
            "connected": True,
        }

        return ws_manager


class TestAssertions:
    """Custom assertions for testing copy trading functionality"""

    @staticmethod
    def assert_valid_trade_execution_result(result: Dict[str, Any]):
        """Assert that a trade execution result has required fields"""
        required_fields = ["status"]
        for field in required_fields:
            assert field in result, f"Result must contain '{field}' field"

        valid_statuses = ["success", "failed", "risk_rejected", "api_error", "skipped"]
        assert result["status"] in valid_statuses, (
            f"Status must be one of {valid_statuses}, got '{result['status']}'"
        )

        if result["status"] == "success":
            success_fields = ["order_id", "executed_size"]
            for field in success_fields:
                assert field in result, (
                    f"Successful result must contain '{field}' field"
                )

        if result["status"] in ["failed", "api_error"]:
            assert "error" in result, "Failed result must contain 'error' field"

    @staticmethod
    def assert_valid_engine_status(status: Dict[str, Any]):
        """Assert that engine status has required fields"""
        required_fields = [
            "running",
            "uptime_seconds",
            "active_leaders",
            "trades_processed",
            "success_rate",
        ]

        for field in required_fields:
            assert field in status, f"Engine status must contain '{field}' field"

        assert isinstance(status["running"], bool), "running must be boolean"
        assert isinstance(status["uptime_seconds"], (int, float)), (
            "uptime_seconds must be numeric"
        )
        assert isinstance(status["active_leaders"], int), (
            "active_leaders must be integer"
        )
        assert isinstance(status["trades_processed"], int), (
            "trades_processed must be integer"
        )
        assert 0 <= status["success_rate"] <= 1, "success_rate must be between 0 and 1"

    @staticmethod
    def assert_valid_user_data(user_data: Dict[str, Any]):
        """Assert that user data has required fields"""
        required_fields = ["telegram_id", "username", "wallet_address"]

        for field in required_fields:
            assert field in user_data, f"User data must contain '{field}' field"

        assert isinstance(user_data["telegram_id"], int), "telegram_id must be integer"
        assert len(user_data["username"]) > 0, "username must not be empty"
        assert user_data["wallet_address"].startswith("0x"), (
            "wallet_address must start with 0x"
        )
        assert len(user_data["wallet_address"]) == 42, (
            "wallet_address must be 42 characters"
        )


class AsyncTestHelper:
    """Helper for async test operations"""

    @staticmethod
    async def wait_for_condition(
        condition_func, timeout: float = 5.0, check_interval: float = 0.1
    ) -> bool:
        """Wait for a condition to become true"""
        start_time = asyncio.get_event_loop().time()

        while asyncio.get_event_loop().time() - start_time < timeout:
            if (
                await condition_func()
                if asyncio.iscoroutinefunction(condition_func)
                else condition_func()
            ):
                return True
            await asyncio.sleep(check_interval)

        return False

    @staticmethod
    async def simulate_network_delay(min_ms: float = 10, max_ms: float = 100):
        """Simulate realistic network delay"""
        delay = random.uniform(min_ms, max_ms) / 1000
        await asyncio.sleep(delay)

    @staticmethod
    def create_async_context_manager(enter_return=None, exit_return=None):
        """Create a simple async context manager for testing"""

        class AsyncContextManager:
            async def __aenter__(self):
                return enter_return

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                return exit_return

        return AsyncContextManager()


# Test decorators
def requires_real_api(func):
    """Decorator to mark tests that require real API credentials"""
    func.real_credentials = True
    return func


def slow_test(func):
    """Decorator to mark slow running tests"""
    func.slow = True
    return func
