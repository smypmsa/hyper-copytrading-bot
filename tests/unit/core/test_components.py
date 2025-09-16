"""
Basic tests for component loading and initialization.
"""

import pytest
import os
from unittest.mock import patch, AsyncMock
from src.api.hyperliquid_client import HyperliquidClient
from src.trading.websocket_manager import WebSocketManager
from src.trading.order_executor import OrderExecutor
from src.trading.position_tracker import PositionTracker
from src.database.manager import DatabaseManager
from src.risk.engine import RiskEngine
from src.monitoring.health import HealthChecker


class TestComponentLoading:
    """Test that all components can be imported and instantiated"""

    def test_hyperliquid_client_init(self):
        """Test HyperliquidClient initialization"""
        client = HyperliquidClient(testnet=True)
        assert client.testnet is True
        assert "testnet" in client.base_url

    def test_websocket_manager_init(self):
        """Test WebSocketManager initialization"""
        ws_manager = WebSocketManager("wss://dummy-url")
        assert ws_manager.ws_url == "wss://dummy-url"
        assert ws_manager.running is False

    def test_order_executor_init(self):
        """Test OrderExecutor initialization"""
        client = HyperliquidClient(testnet=True)
        executor = OrderExecutor(client)
        assert executor.client == client
        assert executor.execution_stats["total_orders"] == 0

    def test_position_tracker_init(self):
        """Test PositionTracker initialization"""
        client = HyperliquidClient(testnet=True)
        tracker = PositionTracker(client)
        assert tracker.client == client
        assert len(tracker.positions) == 0

    def test_database_manager_init(self):
        """Test DatabaseManager initialization"""
        # Set encryption key for testing
        os.environ["ENCRYPTION_KEY"] = "dGVzdF9lbmNyeXB0aW9uX2tleV8zMl9ieXRlc19sb25n"

        db = DatabaseManager()
        assert db.db_path == "hyperliquid_bot.db"
        assert db.connection is None
        assert db.encryption_manager is not None

    def test_risk_engine_init(self):
        """Test RiskEngine initialization"""
        risk = RiskEngine()
        assert "max_position_size" in risk.limits
        assert risk.limits["max_leverage"] == 5

    def test_health_checker_init(self):
        """Test HealthChecker initialization"""
        health = HealthChecker()
        assert len(health.services) == 4
        assert "database" in health.services


class TestAsyncComponents:
    """Test async functionality of components"""

    @pytest.mark.asyncio
    async def test_hyperliquid_client_methods(self):
        """Test HyperliquidClient async methods"""
        client = HyperliquidClient(testnet=True)

        # Test user state with valid address format
        user_state = await client.get_user_state(
            "0x0000000000000000000000000000000000000000"
        )
        assert "assetPositions" in user_state
        assert "crossMarginSummary" in user_state

        # Test market data
        market_data = await client.get_market_data("ETH")
        assert market_data["coin"] == "ETH"

    @pytest.mark.asyncio
    async def test_websocket_manager_connection(self):
        """Test WebSocketManager connection"""
        with patch('websockets.connect') as mock_connect:
            # Mock successful WebSocket connection
            mock_websocket = AsyncMock()

            # Create an async function that returns the mock websocket
            async def mock_connect_func(*args, **kwargs):
                return mock_websocket

            mock_connect.side_effect = mock_connect_func

            ws_manager = WebSocketManager("wss://dummy-url")

            await ws_manager.connect()
            assert ws_manager.connection is not None
            assert ws_manager.running is True

            await ws_manager.disconnect()
            assert ws_manager.running is False

    @pytest.mark.asyncio
    async def test_risk_engine_validation(self):
        """Test RiskEngine trade validation"""
        risk = RiskEngine()

        # Test valid trade (small size that won't hit portfolio limits)
        valid_trade = {"size": "1", "coin": "ETH", "telegram_id": 12345}
        result = await risk.validate_trade(valid_trade)
        assert result["valid"] is True

        # Test invalid trade (size too large - exceeds max_position_size)
        invalid_trade = {"size": "2000", "coin": "ETH", "telegram_id": 12345}
        result = await risk.validate_trade(invalid_trade)
        assert result["valid"] is False

    @pytest.mark.asyncio
    async def test_health_checker(self):
        """Test HealthChecker service checks"""
        health = HealthChecker()

        results = await health.check_all_services()
        assert "overall_status" in results
        assert "services" in results
        assert len(results["services"]) == 4


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
