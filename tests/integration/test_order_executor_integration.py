"""
Tests for OrderExecutor component.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from decimal import Decimal

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from trading.order_executor import OrderExecutor, OrderExecutionError
from api.hyperliquid_client import TradingError


class TestOrderExecutor:
    """Test OrderExecutor functionality"""

    @pytest.fixture
    def mock_client(self):
        """Create mock Hyperliquid client"""
        client = AsyncMock()
        client.place_order.return_value = {
            "status": "ok",
            "response": {
                "data": {
                    "statuses": [{
                        "resting": {"oid": 123456}
                    }]
                }
            }
        }
        return client

    @pytest.fixture
    def order_executor(self, mock_client):
        """Create OrderExecutor instance"""
        return OrderExecutor(mock_client, rate_limit_rps=10)

    @pytest.fixture
    def sample_trade(self):
        """Sample trade data"""
        return {
            "coin": "BTC",
            "side": "B",
            "sz": "1.0",
            "px": "50000",
            "timestamp": "2025-09-15T10:00:00Z"
        }

    @pytest.mark.asyncio
    async def test_execute_copy_trade_success(self, order_executor, sample_trade):
        """Test successful copy trade execution"""
        result = await order_executor.execute_copy_trade(
            original_trade=sample_trade,
            copy_ratio=0.5,
            follower_address="0x123456789abcdef"
        )

        assert result["status"] == "success"
        assert "order_id" in result
        assert "executed_size" in result
        assert "execution_time_ms" in result

    @pytest.mark.asyncio
    async def test_execute_copy_trade_invalid_ratio(self, order_executor, sample_trade):
        """Test copy trade with invalid ratio"""
        result = await order_executor.execute_copy_trade(
            original_trade=sample_trade,
            copy_ratio=1.5,  # Invalid ratio > 1
            follower_address="0x123456789abcdef"
        )

        assert result["status"] == "system_error"
        assert "Invalid copy ratio" in result["error"]

    @pytest.mark.asyncio
    async def test_execute_copy_trade_size_too_small(self, order_executor, sample_trade):
        """Test copy trade with size too small after ratio"""
        small_trade = sample_trade.copy()
        small_trade["sz"] = "0.001"  # Very small size

        result = await order_executor.execute_copy_trade(
            original_trade=small_trade,
            copy_ratio=0.1,  # Results in size too small
            follower_address="0x123456789abcdef"
        )

        assert result["status"] == "skipped"
        assert "too small" in result["reason"]

    @pytest.mark.asyncio
    async def test_execute_copy_trade_with_risk_limits(self, order_executor, sample_trade):
        """Test copy trade with risk limits"""
        risk_limits = {
            "max_position_size": "0.1",  # Smaller than trade size
            "allowed_assets": ["BTC", "ETH"],
            "blacklisted_assets": []
        }

        result = await order_executor.execute_copy_trade(
            original_trade=sample_trade,
            copy_ratio=0.5,
            follower_address="0x123456789abcdef",
            risk_limits=risk_limits
        )

        assert result["status"] == "risk_rejected"
        assert "exceeds limit" in result["reason"]

    @pytest.mark.asyncio
    async def test_execute_copy_trade_blacklisted_asset(self, order_executor, sample_trade):
        """Test copy trade with blacklisted asset"""
        risk_limits = {
            "max_position_size": "10.0",
            "blacklisted_assets": ["BTC"]
        }

        result = await order_executor.execute_copy_trade(
            original_trade=sample_trade,
            copy_ratio=0.5,
            follower_address="0x123456789abcdef",
            risk_limits=risk_limits
        )

        assert result["status"] == "risk_rejected"
        assert "blacklisted" in result["reason"]

    @pytest.mark.asyncio
    async def test_execute_copy_trade_api_error(self, order_executor, sample_trade):
        """Test copy trade with API error"""
        # Mock API error
        order_executor.client.place_order.side_effect = TradingError("API Error")

        result = await order_executor.execute_copy_trade(
            original_trade=sample_trade,
            copy_ratio=0.5,
            follower_address="0x123456789abcdef"
        )

        assert result["status"] == "api_error"
        assert result["error_type"] == "TradingError"
        assert "correlation_id" in result

    @pytest.mark.asyncio
    async def test_cancel_order(self, order_executor):
        """Test order cancellation"""
        order_executor.client.cancel_order.return_value = {"status": "ok"}

        result = await order_executor.cancel_order(123456, "BTC")
        assert result["status"] == "ok"

    @pytest.mark.asyncio
    async def test_cancel_all_orders(self, order_executor):
        """Test cancelling all orders"""
        open_orders = [
            {"oid": 123, "coin": "BTC"},
            {"oid": 124, "coin": "ETH"}
        ]
        order_executor.client.get_open_orders.return_value = open_orders
        order_executor.client.cancel_order.return_value = {"status": "ok"}

        result = await order_executor.cancel_all_orders("0x123456789abcdef")

        assert result["cancelled_count"] == 2
        assert result["total_orders"] == 2
        assert len(result["errors"]) == 0

    @pytest.mark.asyncio
    async def test_batch_execute_trades(self, order_executor, sample_trade):
        """Test batch execution of trades"""
        trades = [
            {
                "original_trade": sample_trade,
                "copy_ratio": 0.5,
                "follower_address": "0x123456789abcdef"
            },
            {
                "original_trade": sample_trade,
                "copy_ratio": 0.3,
                "follower_address": "0x987654321fedcba"
            }
        ]

        results = await order_executor.batch_execute_trades(trades, max_concurrent=2)

        assert len(results) == 2
        assert all(result["status"] == "success" for result in results)

    @pytest.mark.asyncio
    async def test_get_order_status(self, order_executor):
        """Test getting order status"""
        open_orders = [{"oid": 123456, "coin": "BTC", "status": "open"}]
        order_executor.client.get_open_orders.return_value = open_orders

        result = await order_executor.get_order_status(123456, "0x123456789abcdef")

        assert result["status"] == "open"
        assert "order" in result

    def test_get_execution_stats(self, order_executor):
        """Test getting execution statistics"""
        stats = order_executor.get_execution_stats()

        assert "total_orders" in stats
        assert "successful_orders" in stats
        assert "failed_orders" in stats
        assert "success_rate" in stats
        assert "average_latency_ms" in stats

    @pytest.mark.asyncio
    async def test_get_pending_orders(self, order_executor):
        """Test getting pending orders"""
        result = await order_executor.get_pending_orders()

        assert "count" in result
        assert "orders" in result
        assert isinstance(result["orders"], list)

    def test_extract_order_id_success(self, order_executor):
        """Test extracting order ID from successful response"""
        response = {
            "status": "ok",
            "response": {
                "data": {
                    "statuses": [{
                        "resting": {"oid": 123456}
                    }]
                }
            }
        }

        order_id = order_executor._extract_order_id(response)
        assert order_id == 123456

    def test_extract_order_id_filled(self, order_executor):
        """Test extracting order ID from filled response"""
        response = {
            "status": "ok",
            "response": {
                "data": {
                    "statuses": [{
                        "filled": {"oid": 123456}
                    }]
                }
            }
        }

        order_id = order_executor._extract_order_id(response)
        assert order_id == 123456

    def test_check_risk_limits_allowed_assets(self, order_executor, sample_trade):
        """Test risk limits with allowed assets"""
        risk_limits = {"allowed_assets": ["BTC", "ETH"]}

        result = order_executor._check_risk_limits(
            Decimal("0.5"), sample_trade, risk_limits
        )

        assert result["allowed"] is True

    def test_check_risk_limits_not_allowed_assets(self, order_executor, sample_trade):
        """Test risk limits with asset not in allowed list"""
        risk_limits = {"allowed_assets": ["ETH", "SOL"]}

        result = order_executor._check_risk_limits(
            Decimal("0.5"), sample_trade, risk_limits
        )

        assert result["allowed"] is False
        assert "not in allowed list" in result["reason"]

    @pytest.mark.asyncio
    async def test_performance_optimization_features(self, order_executor, sample_trade):
        """Test performance optimization features"""
        # Test fast retry logic
        order_executor.client.place_order.return_value = {
            "status": "ok",
            "response": {"data": {"statuses": [{"resting": {"oid": 12345}}]}}
        }

        result = await order_executor.execute_copy_trade(
            original_trade=sample_trade,
            copy_ratio=0.5,
            follower_address="0x123456789abcdef"
        )

        assert result["status"] == "success"
        assert "execution_time_ms" in result
        assert "rate_limit_time_ms" in result
        assert "order_time_ms" in result

    @pytest.mark.asyncio
    async def test_async_risk_checking(self, order_executor, sample_trade):
        """Test async risk checking functionality"""
        from decimal import Decimal

        risk_limits = {
            "max_position_size": "10.0",
            "allowed_assets": ["BTC", "ETH"]
        }

        result = await order_executor._async_check_risk_limits(
            Decimal("0.5"), sample_trade, risk_limits
        )

        assert result["allowed"] is True

    @pytest.mark.asyncio
    async def test_fast_retry_mechanism(self, order_executor):
        """Test fast retry mechanism"""
        # Mock client to fail first then succeed
        call_count = 0

        async def mock_place_order(order_request):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("Temporary failure")
            return {
                "status": "ok",
                "response": {"data": {"statuses": [{"resting": {"oid": 12345}}]}}
            }

        order_executor.client.place_order = mock_place_order

        order_request = {
            "coin": "BTC",
            "is_buy": True,
            "sz": "0.1",
            "limit_px": "50000"
        }

        result = await order_executor._execute_order_with_fast_retry(order_request)
        assert result["status"] == "ok"
        assert call_count == 2  # Failed once, succeeded on retry

    @pytest.mark.asyncio
    async def test_performance_benchmark(self, order_executor):
        """Test performance benchmark functionality"""
        benchmark_result = await order_executor.performance_benchmark(iterations=10)

        assert "iterations" in benchmark_result
        assert "average_time_ms" in benchmark_result
        assert "p95_ms" in benchmark_result
        assert "under_200ms_rate" in benchmark_result
        assert "target_met" in benchmark_result
        assert benchmark_result["iterations"] == 10

    @pytest.mark.asyncio
    async def test_async_logging_and_tracking(self, order_executor, sample_trade):
        """Test async logging and order tracking"""
        from decimal import Decimal

        # Test async logging
        await order_executor._async_log_execution(
            Decimal("1.0"), Decimal("0.5"), 0.5, sample_trade
        )

        # Test async order tracking
        result = {
            "status": "ok",
            "response": {
                "data": {
                    "statuses": [{"resting": {"oid": 12345}}]
                }
            }
        }

        await order_executor._async_track_order(
            result, sample_trade, Decimal("0.5"), "0x123456789abcdef", 1234567890.0
        )

        assert 12345 in order_executor.pending_orders

    @pytest.mark.asyncio
    async def test_async_stats_update(self, order_executor):
        """Test async stats update"""
        initial_total = order_executor.execution_stats["total_orders"]

        await order_executor._async_update_stats(150.0, True)

        # Stats should be updated
        assert order_executor.execution_stats["total_orders"] == initial_total + 1
        assert order_executor.execution_stats["successful_orders"] == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])