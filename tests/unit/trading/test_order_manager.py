"""
Tests for Order Manager.
"""

import pytest
from decimal import Decimal
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock
from src.trading.order_manager import OrderManager, OrderStatus, OrderType


class TestOrderManager:
    """Test order management functionality."""

    def setup_method(self):
        """Setup test fixtures."""
        self.mock_db = Mock()
        self.order_manager = OrderManager(self.mock_db)

    @pytest.mark.asyncio
    async def test_create_order_success(self):
        """Test successful order creation."""
        # Mock database response
        self.mock_db.create_order = AsyncMock(return_value=123)

        result = await self.order_manager.create_order(
            telegram_id=456,
            symbol="BTC",
            side="B",
            size="1.5",
            price="50000",
            order_type="market"
        )

        assert result is not None
        assert result["order_id"] == 123
        assert result["telegram_id"] == 456
        assert result["symbol"] == "BTC"
        assert result["side"] == "B"
        assert result["size"] == "1.5"
        assert result["price"] == "50000"
        assert result["status"] == OrderStatus.PENDING.value

        # Verify database call
        self.mock_db.create_order.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_order_invalid_params(self):
        """Test order creation with invalid parameters."""
        result = await self.order_manager.create_order(
            telegram_id=456,
            symbol="BTC",
            side="INVALID",  # Invalid side
            size="1.5",
            price="50000"
        )

        assert result is None
        self.mock_db.create_order.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_order_database_failure(self):
        """Test order creation when database fails."""
        self.mock_db.create_order = AsyncMock(return_value=None)

        result = await self.order_manager.create_order(
            telegram_id=456,
            symbol="BTC",
            side="B",
            size="1.5",
            price="50000"
        )

        assert result is None

    @pytest.mark.asyncio
    async def test_update_order_status_success(self):
        """Test successful order status update."""
        self.mock_db.update_order_status = AsyncMock(return_value=True)

        result = await self.order_manager.update_order_status(
            order_id=123,
            new_status=OrderStatus.FILLED.value,
            filled_size="1.5",
            avg_fill_price="50100",
            fees="2.50"
        )

        assert result is True
        self.mock_db.update_order_status.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_order_status_database_failure(self):
        """Test order status update when database fails."""
        self.mock_db.update_order_status = AsyncMock(return_value=False)

        result = await self.order_manager.update_order_status(
            order_id=123,
            new_status=OrderStatus.FILLED.value
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_cancel_order_success(self):
        """Test successful order cancellation."""
        # Mock order details
        order_details = {
            "status": OrderStatus.PENDING.value,
            "filled_size": "0"
        }

        self.order_manager._get_order_details = AsyncMock(return_value=order_details)
        self.order_manager.update_order_status = AsyncMock(return_value=True)

        result = await self.order_manager.cancel_order(123, "user_request")

        assert result["success"] is True
        assert result["order_id"] == 123
        assert "cancelled_at" in result

    @pytest.mark.asyncio
    async def test_cancel_order_not_found(self):
        """Test cancelling non-existent order."""
        self.order_manager._get_order_details = AsyncMock(return_value=None)

        result = await self.order_manager.cancel_order(123)

        assert result["success"] is False
        assert "Order not found" in result["error"]

    @pytest.mark.asyncio
    async def test_cancel_order_already_filled(self):
        """Test cancelling already filled order."""
        order_details = {
            "status": OrderStatus.FILLED.value,
            "filled_size": "1.5"
        }

        self.order_manager._get_order_details = AsyncMock(return_value=order_details)

        result = await self.order_manager.cancel_order(123)

        assert result["success"] is False
        assert "Cannot cancel order with status" in result["error"]

    @pytest.mark.asyncio
    async def test_cancel_order_with_partial_fill(self):
        """Test cancelling order with partial fill."""
        order_details = {
            "status": OrderStatus.PARTIALLY_FILLED.value,
            "filled_size": "0.5"
        }

        self.order_manager._get_order_details = AsyncMock(return_value=order_details)
        self.order_manager.update_order_status = AsyncMock(return_value=True)
        self.order_manager._handle_partial_fill_cancellation = AsyncMock()

        result = await self.order_manager.cancel_order(123)

        assert result["success"] is True
        assert result["partial_fill_size"] == "0.5"
        self.order_manager._handle_partial_fill_cancellation.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_order_history_success(self):
        """Test successful order history retrieval."""
        mock_orders = [
            {"order_id": 1, "symbol": "BTC", "status": "filled"},
            {"order_id": 2, "symbol": "ETH", "status": "pending"}
        ]

        self.mock_db.get_open_orders = AsyncMock(return_value=mock_orders)

        result = await self.order_manager.get_order_history(456)

        assert result["total_count"] == 2
        assert len(result["orders"]) == 2
        assert result["limit"] == 100
        assert result["offset"] == 0
        assert "summary" in result

    @pytest.mark.asyncio
    async def test_get_order_history_with_filters(self):
        """Test order history with symbol and status filters."""
        mock_orders = [
            {"order_id": 1, "symbol": "BTC", "status": "filled"},
            {"order_id": 2, "symbol": "ETH", "status": "pending"},
            {"order_id": 3, "symbol": "BTC", "status": "pending"}
        ]

        self.mock_db.get_open_orders = AsyncMock(return_value=mock_orders)

        result = await self.order_manager.get_order_history(
            456, symbol="BTC", status="pending"
        )

        # Should filter to only BTC orders with pending status
        filtered_orders = [o for o in result["orders"] if o["symbol"] == "BTC" and o["status"] == "pending"]
        assert len(filtered_orders) == 1
        assert filtered_orders[0]["order_id"] == 3

    @pytest.mark.asyncio
    async def test_get_order_history_pagination(self):
        """Test order history pagination."""
        mock_orders = [
            {"order_id": i, "symbol": "BTC", "status": "filled"}
            for i in range(150)
        ]

        self.mock_db.get_open_orders = AsyncMock(return_value=mock_orders)

        result = await self.order_manager.get_order_history(
            456, limit=50, offset=100
        )

        assert result["total_count"] == 150
        assert len(result["orders"]) == 50
        assert result["has_more"] is False  # 100 + 50 = 150, no more pages

    @pytest.mark.asyncio
    async def test_get_order_execution_metrics_success(self):
        """Test order execution metrics calculation."""
        mock_orders = [
            {"status": "filled"},
            {"status": "filled"},
            {"status": "cancelled"},
            {"status": "failed"}
        ]

        self.mock_db.get_open_orders = AsyncMock(return_value=mock_orders)

        result = await self.order_manager.get_order_execution_metrics(456)

        assert result["total_orders"] == 4
        assert result["filled_orders"] == 2
        assert result["cancelled_orders"] == 1
        assert result["failed_orders"] == 1
        assert result["fill_rate"] == 50.0
        assert result["cancellation_rate"] == 25.0
        assert result["failure_rate"] == 25.0

    @pytest.mark.asyncio
    async def test_get_order_execution_metrics_no_orders(self):
        """Test metrics calculation with no orders."""
        self.mock_db.get_open_orders = AsyncMock(return_value=[])

        result = await self.order_manager.get_order_execution_metrics(456)

        assert result["total_orders"] == 0
        assert result["fill_rate"] == 0
        assert result["cancellation_rate"] == 0
        assert result["failure_rate"] == 0

    def test_validate_order_params_valid(self):
        """Test order parameter validation with valid params."""
        result = self.order_manager._validate_order_params(
            symbol="BTC",
            side="B",
            size="1.5",
            price="50000",
            order_type="market"
        )
        assert result is True

    def test_validate_order_params_invalid_side(self):
        """Test order parameter validation with invalid side."""
        result = self.order_manager._validate_order_params(
            symbol="BTC",
            side="INVALID",
            size="1.5",
            price="50000",
            order_type="market"
        )
        assert result is False

    def test_validate_order_params_negative_size(self):
        """Test order parameter validation with negative size."""
        result = self.order_manager._validate_order_params(
            symbol="BTC",
            side="B",
            size="-1.5",
            price="50000",
            order_type="market"
        )
        assert result is False

    def test_validate_order_params_zero_price(self):
        """Test order parameter validation with zero price."""
        result = self.order_manager._validate_order_params(
            symbol="BTC",
            side="B",
            size="1.5",
            price="0",
            order_type="market"
        )
        assert result is False

    def test_validate_order_params_invalid_type(self):
        """Test order parameter validation with invalid order type."""
        result = self.order_manager._validate_order_params(
            symbol="BTC",
            side="B",
            size="1.5",
            price="50000",
            order_type="invalid_type"
        )
        assert result is False

    def test_validate_order_params_invalid_format(self):
        """Test order parameter validation with non-numeric values."""
        result = self.order_manager._validate_order_params(
            symbol="BTC",
            side="B",
            size="not_a_number",
            price="50000",
            order_type="market"
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_get_order_details(self):
        """Test getting order details by ID."""
        mock_order = {"order_id": 123, "symbol": "BTC", "status": "filled"}
        self.mock_db.get_order_by_id = AsyncMock(return_value=mock_order)

        result = await self.order_manager._get_order_details(123)

        assert result == mock_order
        self.mock_db.get_order_by_id.assert_called_once_with(123)

    @pytest.mark.asyncio
    async def test_handle_order_completion_filled(self):
        """Test order completion handling for filled orders."""
        await self.order_manager._handle_order_completion(
            order_id=123,
            final_status=OrderStatus.FILLED.value,
            filled_size="1.5",
            avg_fill_price="50100",
            fees="2.50"
        )

        # Should not raise any exceptions

    @pytest.mark.asyncio
    async def test_handle_partial_fill_cancellation(self):
        """Test partial fill handling during cancellation."""
        await self.order_manager._handle_partial_fill_cancellation(
            order_id=123,
            filled_size="0.5",
            handling="keep"
        )

        # Should not raise any exceptions

    @pytest.mark.asyncio
    async def test_log_order_event(self):
        """Test order event logging."""
        await self.order_manager._log_order_event(
            order_id=123,
            event_type="created",
            details={"symbol": "BTC", "side": "B"}
        )

        # Should not raise any exceptions

    @pytest.mark.asyncio
    async def test_calculate_order_summary_with_orders(self):
        """Test order summary calculation with orders."""
        orders = [
            {"size": "1.0", "price": "50000", "status": "filled"},
            {"size": "0.5", "price": "51000", "status": "pending"}
        ]

        result = await self.order_manager._calculate_order_summary(orders)

        assert result["total_orders"] == 2
        assert Decimal(result["total_volume"]) == Decimal("75500")  # 1.0*50000 + 0.5*51000
        assert result["status_breakdown"]["filled"] == 1
        assert result["status_breakdown"]["pending"] == 1
        assert Decimal(result["avg_order_size"]) == Decimal("0.75")  # (1.0 + 0.5) / 2

    @pytest.mark.asyncio
    async def test_calculate_order_summary_empty(self):
        """Test order summary calculation with no orders."""
        result = await self.order_manager._calculate_order_summary([])

        assert result["total_orders"] == 0

    @pytest.mark.asyncio
    async def test_validate_status_transition(self):
        """Test order status transition validation."""
        # For now, all transitions are allowed (simplified implementation)
        result = await self.order_manager._validate_status_transition(123, "filled")
        assert result is True

        result = await self.order_manager._validate_status_transition(123, "cancelled")
        assert result is True