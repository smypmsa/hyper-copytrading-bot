"""
Unit tests for OrderExecutor
"""

import pytest
import asyncio
from unittest.mock import AsyncMock
from datetime import datetime

from src.trading.order_executor import OrderExecutor
from src.api.hyperliquid_client import HyperliquidClient


class TestOrderExecutor:
    """Test the OrderExecutor class"""

    @pytest.fixture
    def mock_client(self):
        """Create a mock HyperliquidClient"""
        client = AsyncMock(spec=HyperliquidClient)
        return client

    @pytest.fixture
    def executor(self, mock_client):
        """Create an OrderExecutor instance for testing"""
        return OrderExecutor(mock_client, rate_limit_rps=5)

    def test_init(self, mock_client):
        """Test OrderExecutor initialization"""
        executor = OrderExecutor(mock_client, rate_limit_rps=10)

        assert executor.client == mock_client
        assert executor.rate_limiter is not None
        assert executor.execution_stats["total_orders"] == 0
        assert executor.execution_stats["successful_orders"] == 0
        assert executor.execution_stats["failed_orders"] == 0

    def test_init_default_rate_limit(self, mock_client):
        """Test OrderExecutor initialization with default rate limit"""
        executor = OrderExecutor(mock_client)
        # Should use default rate limit
        assert executor.rate_limiter is not None

    @pytest.mark.asyncio
    async def test_execute_single_order_success(self, executor, mock_client):
        """Test successful single order execution"""
        order_data = {"coin": "BTC", "side": "B", "sz": "0.1", "px": "50000"}

        expected_response = {
            "status": "ok",
            "data": {"statuses": [{"status": "success", "orderId": "12345"}]},
        }

        mock_client.place_order.return_value = expected_response

        result = await executor.execute_single_order(order_data)

        assert result["status"] == "success"
        assert result["order_id"] == "12345"
        assert "execution_time_ms" in result

        # Check stats were updated
        assert executor.execution_stats["total_orders"] == 1
        assert executor.execution_stats["successful_orders"] == 1
        assert executor.execution_stats["failed_orders"] == 0

        mock_client.place_order.assert_called_once_with(order_data)

    @pytest.mark.asyncio
    async def test_execute_single_order_api_failure(self, executor, mock_client):
        """Test single order execution with API failure"""
        order_data = {"coin": "BTC", "side": "B", "sz": "0.1", "px": "50000"}

        expected_response = {
            "status": "error",
            "data": {
                "statuses": [{"status": "failed", "error": "Insufficient balance"}]
            },
        }

        mock_client.place_order.return_value = expected_response

        result = await executor.execute_single_order(order_data)

        assert result["status"] == "failed"
        assert result["error"] == "Insufficient balance"

        # Check stats were updated
        assert executor.execution_stats["total_orders"] == 1
        assert executor.execution_stats["successful_orders"] == 0
        assert executor.execution_stats["failed_orders"] == 1

    @pytest.mark.asyncio
    async def test_execute_single_order_exception(self, executor, mock_client):
        """Test single order execution with exception"""
        order_data = {"coin": "BTC", "side": "B", "sz": "0.1", "px": "50000"}

        mock_client.place_order.side_effect = Exception("Network error")

        result = await executor.execute_single_order(order_data)

        assert result["status"] == "system_error"
        assert "Network error" in result["error"]

        # Check stats were updated
        assert executor.execution_stats["total_orders"] == 1
        assert executor.execution_stats["failed_orders"] == 1

    @pytest.mark.asyncio
    async def test_batch_execute_trades_success(self, executor, mock_client):
        """Test successful batch trade execution"""
        batch_trades = [
            {
                "original_trade": {
                    "coin": "BTC",
                    "side": "B",
                    "sz": "1.0",
                    "px": "50000",
                },
                "copy_ratio": 0.1,
                "follower_address": "0x1111",
                "risk_limits": {"max_position_size": "10.0", "allowed_assets": ["BTC"]},
                "user_id": 123,
            },
            {
                "original_trade": {
                    "coin": "ETH",
                    "side": "S",
                    "sz": "5.0",
                    "px": "3000",
                },
                "copy_ratio": 0.2,
                "follower_address": "0x2222",
                "risk_limits": {"max_position_size": "10.0", "allowed_assets": ["ETH"]},
                "user_id": 456,
            },
        ]

        # Mock successful responses for both orders
        mock_client.place_order.side_effect = [
            {
                "status": "ok",
                "data": {"statuses": [{"status": "success", "orderId": "123"}]},
            },
            {
                "status": "ok",
                "data": {"statuses": [{"status": "success", "orderId": "456"}]},
            },
        ]

        results = await executor.batch_execute_trades(batch_trades, max_concurrent=2)

        assert len(results) == 2
        assert all(result["status"] == "success" for result in results)
        assert executor.execution_stats["successful_orders"] == 2
        assert mock_client.place_order.call_count == 2

    @pytest.mark.asyncio
    async def test_batch_execute_trades_risk_rejection(self, executor, mock_client):
        """Test batch execution with risk management rejection"""
        batch_trades = [
            {
                "original_trade": {
                    "coin": "INVALID",
                    "side": "B",
                    "sz": "1.0",
                    "px": "50000",
                },
                "copy_ratio": 0.1,
                "follower_address": "0x1111",
                "risk_limits": {"max_position_size": "10.0", "allowed_assets": ["BTC"]},
                "user_id": 123,
            }
        ]

        results = await executor.batch_execute_trades(batch_trades, max_concurrent=2)

        assert len(results) == 1
        assert results[0]["status"] == "risk_rejected"
        assert "not allowed" in results[0]["error"]
        # No API calls should be made
        mock_client.place_order.assert_not_called()

    @pytest.mark.asyncio
    async def test_calculate_copy_size(self, executor):
        """Test copy size calculation"""
        original_size = "10.0"
        copy_ratio = 0.1

        result = executor._calculate_copy_size(original_size, copy_ratio)
        assert result == "1.0"

    @pytest.mark.asyncio
    async def test_calculate_copy_size_precision(self, executor):
        """Test copy size calculation with precision handling"""
        original_size = "1.23456789"
        copy_ratio = 0.333

        result = executor._calculate_copy_size(original_size, copy_ratio)
        # Should be rounded appropriately
        assert len(result.split(".")[1]) <= 8  # Max 8 decimal places

    def test_validate_trade_valid_asset(self, executor):
        """Test trade validation with valid asset"""
        trade = {"coin": "BTC", "side": "B", "sz": "1.0", "px": "50000"}
        risk_limits = {"allowed_assets": ["BTC", "ETH"], "max_position_size": "10.0"}

        is_valid, error = executor._validate_trade(trade, risk_limits)
        assert is_valid is True
        assert error is None

    def test_validate_trade_invalid_asset(self, executor):
        """Test trade validation with invalid asset"""
        trade = {"coin": "DOGE", "side": "B", "sz": "1.0", "px": "50000"}
        risk_limits = {"allowed_assets": ["BTC", "ETH"], "max_position_size": "10.0"}

        is_valid, error = executor._validate_trade(trade, risk_limits)
        assert is_valid is False
        assert "not allowed" in error

    def test_validate_trade_blacklisted_asset(self, executor):
        """Test trade validation with blacklisted asset"""
        trade = {"coin": "SCAM", "side": "B", "sz": "1.0", "px": "50000"}
        risk_limits = {
            "allowed_assets": ["BTC", "ETH", "SCAM"],
            "blacklisted_assets": ["SCAM"],
            "max_position_size": "10.0",
        }

        is_valid, error = executor._validate_trade(trade, risk_limits)
        assert is_valid is False
        assert "blacklisted" in error

    def test_validate_trade_size_too_large(self, executor):
        """Test trade validation with size too large"""
        trade = {"coin": "BTC", "side": "B", "sz": "15.0", "px": "50000"}
        risk_limits = {"allowed_assets": ["BTC"], "max_position_size": "10.0"}

        is_valid, error = executor._validate_trade(trade, risk_limits)
        assert is_valid is False
        assert "exceeds maximum" in error

    def test_validate_trade_missing_coin(self, executor):
        """Test trade validation with missing coin"""
        trade = {"side": "B", "sz": "1.0", "px": "50000"}  # Missing coin
        risk_limits = {"allowed_assets": ["BTC"], "max_position_size": "10.0"}

        is_valid, error = executor._validate_trade(trade, risk_limits)
        assert is_valid is False
        assert "Missing required" in error

    def test_validate_trade_invalid_side(self, executor):
        """Test trade validation with invalid side"""
        trade = {"coin": "BTC", "side": "INVALID", "sz": "1.0", "px": "50000"}
        risk_limits = {"allowed_assets": ["BTC"], "max_position_size": "10.0"}

        is_valid, error = executor._validate_trade(trade, risk_limits)
        assert is_valid is False
        assert "Invalid side" in error

    @pytest.mark.asyncio
    async def test_rate_limiting(self, executor, mock_client):
        """Test rate limiting functionality"""
        order_data = {"coin": "BTC", "side": "B", "sz": "0.1", "px": "50000"}

        mock_client.place_order.return_value = {
            "status": "ok",
            "data": {"statuses": [{"status": "success", "orderId": "123"}]},
        }

        # Execute multiple orders rapidly
        start_time = datetime.utcnow()
        tasks = [executor.execute_single_order(order_data) for _ in range(3)]
        results = await asyncio.gather(*tasks)
        end_time = datetime.utcnow()

        # With rate limiting, this should take some time
        execution_time = (end_time - start_time).total_seconds()

        # All orders should succeed
        assert all(result["status"] == "success" for result in results)
        assert executor.execution_stats["successful_orders"] == 3

    def test_get_execution_stats(self, executor):
        """Test getting execution statistics"""
        # Initialize with some fake stats
        executor.execution_stats.update(
            {
                "total_orders": 100,
                "successful_orders": 95,
                "failed_orders": 5,
                "total_execution_time_ms": 5000,
            }
        )

        stats = executor.get_execution_stats()

        assert stats["total_orders"] == 100
        assert stats["successful_orders"] == 95
        assert stats["failed_orders"] == 5
        assert stats["success_rate"] == 0.95
        assert stats["average_execution_time_ms"] == 50.0

    def test_get_execution_stats_no_orders(self, executor):
        """Test getting execution statistics when no orders executed"""
        stats = executor.get_execution_stats()

        assert stats["total_orders"] == 0
        assert stats["success_rate"] == 0.0
        assert stats["average_execution_time_ms"] == 0.0

    @pytest.mark.asyncio
    async def test_prepare_copy_order(self, executor):
        """Test preparing copy order from original trade"""
        original_trade = {"coin": "BTC", "side": "B", "sz": "10.0", "px": "50000"}
        copy_ratio = 0.1
        follower_address = "0x1234567890abcdef"

        copy_order = executor._prepare_copy_order(
            original_trade, copy_ratio, follower_address
        )

        assert copy_order["coin"] == "BTC"
        assert copy_order["side"] == "B"
        assert copy_order["sz"] == "1.0"  # 10.0 * 0.1
        assert copy_order["px"] == "50000"
        assert copy_order["user"] == follower_address

    @pytest.mark.asyncio
    async def test_concurrent_execution_limit(self, executor, mock_client):
        """Test concurrent execution limiting"""
        batch_trades = [
            {
                "original_trade": {
                    "coin": f"COIN{i}",
                    "side": "B",
                    "sz": "1.0",
                    "px": "1000",
                },
                "copy_ratio": 0.1,
                "follower_address": f"0x{i:040x}",
                "risk_limits": {
                    "max_position_size": "10.0",
                    "allowed_assets": [f"COIN{i}"],
                },
                "user_id": i,
            }
            for i in range(10)  # 10 trades
        ]

        mock_client.place_order.return_value = {
            "status": "ok",
            "data": {"statuses": [{"status": "success", "orderId": "123"}]},
        }

        # Limit to 3 concurrent executions
        results = await executor.batch_execute_trades(batch_trades, max_concurrent=3)

        assert len(results) == 10
        assert all(result["status"] == "success" for result in results)
        assert mock_client.place_order.call_count == 10

    @pytest.mark.asyncio
    async def test_partial_batch_failure(self, executor, mock_client):
        """Test batch execution with some failures"""
        batch_trades = [
            {
                "original_trade": {
                    "coin": "BTC",
                    "side": "B",
                    "sz": "1.0",
                    "px": "50000",
                },
                "copy_ratio": 0.1,
                "follower_address": "0x1111",
                "risk_limits": {"max_position_size": "10.0", "allowed_assets": ["BTC"]},
                "user_id": 123,
            },
            {
                "original_trade": {
                    "coin": "ETH",
                    "side": "S",
                    "sz": "5.0",
                    "px": "3000",
                },
                "copy_ratio": 0.2,
                "follower_address": "0x2222",
                "risk_limits": {"max_position_size": "10.0", "allowed_assets": ["ETH"]},
                "user_id": 456,
            },
        ]

        # Mock mixed responses
        mock_client.place_order.side_effect = [
            {
                "status": "ok",
                "data": {"statuses": [{"status": "success", "orderId": "123"}]},
            },
            {
                "status": "error",
                "data": {
                    "statuses": [{"status": "failed", "error": "Insufficient balance"}]
                },
            },
        ]

        results = await executor.batch_execute_trades(batch_trades, max_concurrent=2)

        assert len(results) == 2
        assert results[0]["status"] == "success"
        assert results[1]["status"] == "failed"
        assert executor.execution_stats["successful_orders"] == 1
        assert executor.execution_stats["failed_orders"] == 1
