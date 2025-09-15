"""
Tests for HyperliquidClient functionality.
"""

import pytest
from unittest.mock import MagicMock, patch

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from api.hyperliquid_client import HyperliquidClient, TradingError, ValidationError


class TestHyperliquidClient:
    """Test HyperliquidClient functionality"""

    @pytest.fixture
    def mock_info(self):
        """Mock Info client"""
        info = MagicMock()
        info.user_state.return_value = {
            "assetPositions": [],
            "crossMarginSummary": {"accountValue": "10000"},
        }
        info.open_orders.return_value = []
        info.all_mids.return_value = {"BTC": "50000"}
        info.meta.return_value = {"universe": [{"name": "BTC", "szDecimals": 5}]}
        return info

    @pytest.fixture
    def mock_exchange(self):
        """Mock Exchange client"""
        exchange = MagicMock()
        exchange.order.return_value = {
            "status": "ok",
            "response": {"data": {"statuses": [{"resting": {"oid": 12345}}]}},
        }
        return exchange

    @pytest.fixture
    def hyperliquid_client(self, mock_info):
        """Create HyperliquidClient with mocks"""
        with patch("api.hyperliquid_client.Info", return_value=mock_info):
            client = HyperliquidClient(testnet=True, enable_rate_limiting=False)
            return client

    def test_client_initialization(self):
        """Test client initialization"""
        client = HyperliquidClient(testnet=True)

        assert client.testnet is True
        assert client.base_url == "https://api.hyperliquid-testnet.xyz"
        assert client.ws_url == "wss://api.hyperliquid-testnet.xyz/ws"
        assert client.info is not None

    def test_client_initialization_mainnet(self):
        """Test client initialization for mainnet"""
        client = HyperliquidClient(testnet=False)

        assert client.testnet is False
        assert client.base_url == "https://api.hyperliquid.xyz"
        assert client.ws_url == "wss://api.hyperliquid.xyz/ws"

    def test_validate_ethereum_address(self, hyperliquid_client):
        """Test Ethereum address validation"""
        # Valid addresses
        assert hyperliquid_client._validate_ethereum_address(
            "0x1234567890abcdef1234567890abcdef12345678"
        )
        assert hyperliquid_client._validate_ethereum_address(
            "1234567890abcdef1234567890abcdef12345678"
        )

        # Invalid addresses
        assert not hyperliquid_client._validate_ethereum_address("")
        assert not hyperliquid_client._validate_ethereum_address("invalid")
        assert not hyperliquid_client._validate_ethereum_address("0x123")  # Too short
        assert not hyperliquid_client._validate_ethereum_address(
            "0xGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG"
        )  # Invalid hex

    @pytest.mark.asyncio
    async def test_get_user_state_success(self, hyperliquid_client, mock_info):
        """Test successful user state retrieval"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"

        result = await hyperliquid_client.get_user_state(user_address)

        assert result is not None
        assert "assetPositions" in result
        assert "crossMarginSummary" in result
        mock_info.user_state.assert_called_once_with(user_address)

    @pytest.mark.asyncio
    async def test_get_user_state_invalid_address(self, hyperliquid_client):
        """Test user state with invalid address"""
        with pytest.raises(ValidationError) as exc_info:
            await hyperliquid_client.get_user_state("invalid_address")

        assert "Invalid Ethereum address format" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_user_state_api_error(self, hyperliquid_client, mock_info):
        """Test user state with API error"""
        mock_info.user_state.side_effect = Exception("API Error")
        user_address = "0x1234567890abcdef1234567890abcdef12345678"

        with pytest.raises(TradingError) as exc_info:
            await hyperliquid_client.get_user_state(user_address)

        assert "Failed to get user state" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_open_orders_success(self, hyperliquid_client, mock_info):
        """Test successful open orders retrieval"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"
        mock_info.open_orders.return_value = [{"oid": 123, "coin": "BTC", "sz": "0.1"}]

        result = await hyperliquid_client.get_open_orders(user_address)

        assert len(result) == 1
        assert result[0]["oid"] == 123
        mock_info.open_orders.assert_called_once_with(user_address)

    @pytest.mark.asyncio
    async def test_get_open_orders_empty(self, hyperliquid_client, mock_info):
        """Test open orders when none exist"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"
        mock_info.open_orders.return_value = None

        result = await hyperliquid_client.get_open_orders(user_address)

        assert result == []

    @pytest.mark.asyncio
    async def test_place_order_success(self, hyperliquid_client, mock_exchange):
        """Test successful order placement"""
        hyperliquid_client.exchange = mock_exchange

        order_request = {
            "coin": "BTC",
            "is_buy": True,
            "sz": "0.1",
            "limit_px": "50000",
            "order_type": {"limit": {"tif": "Gtc"}},
            "reduce_only": False,
        }

        result = await hyperliquid_client.place_order(order_request)

        assert result["status"] == "ok"
        mock_exchange.order.assert_called_once()

    @pytest.mark.asyncio
    async def test_place_order_no_exchange(self, hyperliquid_client):
        """Test order placement without exchange client"""
        order_request = {"coin": "BTC", "is_buy": True, "sz": "0.1"}

        with pytest.raises(TradingError) as exc_info:
            await hyperliquid_client.place_order(order_request)

        assert "Exchange client not initialized" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_place_order_failure(self, hyperliquid_client, mock_exchange):
        """Test order placement failure"""
        hyperliquid_client.exchange = mock_exchange
        mock_exchange.order.return_value = {
            "status": "error",
            "response": "Order failed",
        }

        order_request = {"coin": "BTC", "is_buy": True, "sz": "0.1"}

        with pytest.raises(TradingError) as exc_info:
            await hyperliquid_client.place_order(order_request)

        assert "Order failed" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_cancel_order_success(self, hyperliquid_client, mock_exchange):
        """Test successful order cancellation"""
        hyperliquid_client.exchange = mock_exchange
        mock_exchange.cancel.return_value = {"status": "ok"}

        result = await hyperliquid_client.cancel_order(12345, "BTC")

        assert result["status"] == "ok"
        mock_exchange.cancel.assert_called_once()

    @pytest.mark.asyncio
    async def test_cancel_order_failure(self, hyperliquid_client, mock_exchange):
        """Test order cancellation failure"""
        hyperliquid_client.exchange = mock_exchange
        mock_exchange.cancel.return_value = {
            "status": "error",
            "response": "Cancel failed",
        }

        with pytest.raises(TradingError) as exc_info:
            await hyperliquid_client.cancel_order(12345, "BTC")

        assert "Cancel failed" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_market_data_success(self, hyperliquid_client, mock_info):
        """Test successful market data retrieval"""
        result = await hyperliquid_client.get_market_data("BTC")

        assert result["coin"] == "BTC"
        assert result["markPx"] == "50000"
        assert result["midPx"] == "50000"

    @pytest.mark.asyncio
    async def test_get_market_data_unknown_coin(self, hyperliquid_client, mock_info):
        """Test market data for unknown coin"""
        mock_info.all_mids.return_value = {}

        result = await hyperliquid_client.get_market_data("UNKNOWN")

        assert result["coin"] == "UNKNOWN"
        assert result["markPx"] == "0"

    def test_convert_order_format(self, hyperliquid_client):
        """Test order format conversion"""
        order_request = {
            "coin": "BTC",
            "is_buy": True,
            "sz": "0.1",
            "limit_px": "50000",
            "order_type": {"limit": {"tif": "Gtc"}},
            "reduce_only": False,
        }

        hl_order = hyperliquid_client._convert_order_format(order_request)

        assert hl_order["a"] == "BTC"
        assert hl_order["b"] is True
        assert hl_order["s"] == "0.1"
        assert hl_order["p"] == "50000"
        assert hl_order["r"] is False

    @pytest.mark.asyncio
    async def test_get_meta_info_success(self, hyperliquid_client, mock_info):
        """Test meta info retrieval"""
        result = await hyperliquid_client.get_meta_info()

        assert "universe" in result
        assert len(result["universe"]) == 1
        assert result["universe"][0]["name"] == "BTC"

    @pytest.mark.asyncio
    async def test_test_connection_success(self, hyperliquid_client, mock_info):
        """Test connection test success"""
        result = await hyperliquid_client.test_connection()

        assert result is True

    @pytest.mark.asyncio
    async def test_test_connection_failure(self, hyperliquid_client, mock_info):
        """Test connection test failure"""
        mock_info.meta.side_effect = Exception("Connection failed")

        result = await hyperliquid_client.test_connection()

        assert result is False

    def test_get_client_info(self, hyperliquid_client):
        """Test client info retrieval"""
        info = hyperliquid_client.get_client_info()

        assert "testnet" in info
        assert "base_url" in info
        assert "has_api_key" in info
        assert "exchange_initialized" in info
        assert info["testnet"] is True

    @pytest.mark.asyncio
    async def test_rate_limiter_integration(self):
        """Test rate limiter integration"""
        client = HyperliquidClient(testnet=True, enable_rate_limiting=True)

        assert client.rate_limiter is not None

        # Test rate limiter health
        health = await client.get_rate_limiter_health()
        assert "enabled" in health

        # Test reset stats
        client.reset_rate_limiter_stats()  # Should not raise exception

    @pytest.mark.asyncio
    async def test_get_fills_success(self, hyperliquid_client, mock_info):
        """Test getting user fills"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"
        mock_info.user_fills.return_value = [
            {"oid": 123, "coin": "BTC", "sz": "0.1", "px": "50000"}
        ]

        result = await hyperliquid_client.get_fills(user_address)

        assert len(result) == 1
        assert result[0]["coin"] == "BTC"

    @pytest.mark.asyncio
    async def test_get_recent_trades_success(self, hyperliquid_client, mock_info):
        """Test getting recent trades"""
        mock_info.recent_trades.return_value = [
            {"coin": "BTC", "px": "50000", "sz": "0.1", "time": 1234567890}
        ]

        result = await hyperliquid_client.get_recent_trades("BTC", count=10)

        assert len(result) == 1
        assert result[0]["coin"] == "BTC"

    @pytest.mark.asyncio
    async def test_error_correlation_ids(self, hyperliquid_client):
        """Test that errors include correlation IDs"""
        with pytest.raises(ValidationError) as exc_info:
            await hyperliquid_client.get_user_state("invalid")

        # Check that correlation ID is present
        assert hasattr(exc_info.value, "correlation_id")
        assert exc_info.value.correlation_id is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
