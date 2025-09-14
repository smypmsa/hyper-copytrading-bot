"""
Unit tests for HyperliquidClient
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from decimal import Decimal

from src.api.hyperliquid_client import HyperliquidClient


class TestHyperliquidClient:
    """Test the HyperliquidClient class"""

    @pytest.fixture
    def client(self):
        """Create a HyperliquidClient instance for testing"""
        return HyperliquidClient(testnet=True)

    @pytest.fixture
    def client_with_keys(self):
        """Create a HyperliquidClient with API keys for testing"""
        return HyperliquidClient(
            api_key="test_key",
            private_key="0x" + "a" * 64,  # Valid 32-byte hex private key
            testnet=True
        )

    def test_init_testnet(self, client):
        """Test initialization in testnet mode"""
        assert client.testnet is True
        assert "testnet" in client.base_url
        assert client.api_key is None
        assert client.private_key is None

    def test_init_mainnet(self):
        """Test initialization in mainnet mode"""
        client = HyperliquidClient(testnet=False)
        assert client.testnet is False
        assert "testnet" not in client.base_url

    def test_init_with_keys(self, client_with_keys):
        """Test initialization with API keys"""
        assert client_with_keys.api_key == "test_key"
        assert client_with_keys.private_key == "0x" + "a" * 64
        assert client_with_keys.testnet is True
        assert client_with_keys.wallet is not None
        assert client_with_keys.exchange is not None

    @pytest.mark.asyncio
    async def test_make_request_success(self, client):
        """Test successful API request"""
        mock_response_data = {"result": "success"}

        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_response = AsyncMock()
            mock_response.status = 200
            mock_response.json.return_value = mock_response_data
            mock_post.return_value.__aenter__.return_value = mock_response

            result = await client._make_request("/test", {"data": "test"})

            assert result == mock_response_data
            mock_post.assert_called_once()

    @pytest.mark.asyncio
    async def test_make_request_failure(self, client):
        """Test failed API request"""
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_response = AsyncMock()
            mock_response.status = 500
            mock_response.text.return_value = "Internal Server Error"
            mock_post.return_value.__aenter__.return_value = mock_response

            with pytest.raises(Exception):
                await client._make_request("/test", {"data": "test"})

    @pytest.mark.asyncio
    async def test_test_connection_success(self, client):
        """Test successful connection test"""
        with patch.object(client, 'get_meta_info') as mock_meta:
            mock_meta.return_value = {"universe": []}

            result = await client.test_connection()
            assert result is True

    @pytest.mark.asyncio
    async def test_test_connection_failure(self, client):
        """Test failed connection test"""
        with patch.object(client, 'get_meta_info') as mock_meta:
            mock_meta.side_effect = Exception("Connection failed")

            result = await client.test_connection()
            assert result is False

    @pytest.mark.asyncio
    async def test_get_meta_info(self, client):
        """Test getting meta info"""
        expected_data = {
            "universe": [
                {"name": "BTC", "szDecimals": 5},
                {"name": "ETH", "szDecimals": 4}
            ]
        }

        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = expected_data

            result = await client.get_meta_info()

            assert result == expected_data
            mock_request.assert_called_once_with("/info", {"type": "meta"})

    @pytest.mark.asyncio
    async def test_get_user_state(self, client):
        """Test getting user state"""
        user_address = "0x1234567890abcdef"
        expected_data = {
            "assetPositions": [],
            "crossMarginSummary": {"accountValue": "1000.0"}
        }

        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = expected_data

            result = await client.get_user_state(user_address)

            assert result == expected_data
            mock_request.assert_called_once_with(
                "/info",
                {"type": "clearinghouseState", "user": user_address}
            )

    @pytest.mark.asyncio
    async def test_get_market_data(self, client):
        """Test getting market data"""
        coin = "BTC"
        expected_data = {
            "coin": "BTC",
            "markPx": "50000.0",
            "prevDayPx": "49000.0"
        }

        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = [expected_data]

            result = await client.get_market_data(coin)

            assert result == expected_data
            mock_request.assert_called_once_with(
                "/info",
                {"type": "l2Book", "coin": coin}
            )

    @pytest.mark.asyncio
    async def test_get_market_data_not_found(self, client):
        """Test getting market data for non-existent coin"""
        coin = "INVALID"

        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = []

            with pytest.raises(ValueError, match="Market data not found"):
                await client.get_market_data(coin)

    @pytest.mark.asyncio
    async def test_place_order_without_keys(self, client):
        """Test placing order without API keys"""
        order_data = {
            "coin": "BTC",
            "side": "B",
            "sz": "0.1",
            "px": "50000"
        }

        with pytest.raises(ValueError, match="API keys required"):
            await client.place_order(order_data)

    @pytest.mark.asyncio
    async def test_place_order_with_keys(self, client_with_keys):
        """Test placing order with API keys"""
        order_data = {
            "coin": "BTC",
            "side": "B",
            "sz": "0.1",
            "px": "50000"
        }

        expected_response = {
            "status": "ok",
            "data": {"statuses": [{"status": "success", "orderId": "123"}]}
        }

        with patch.object(client_with_keys, '_make_request') as mock_request:
            mock_request.return_value = expected_response

            result = await client_with_keys.place_order(order_data)

            assert result == expected_response
            mock_request.assert_called_once()

    @pytest.mark.asyncio
    async def test_cancel_order_without_keys(self, client):
        """Test canceling order without API keys"""
        with pytest.raises(ValueError, match="API keys required"):
            await client.cancel_order({"orderId": "123"})

    @pytest.mark.asyncio
    async def test_cancel_order_with_keys(self, client_with_keys):
        """Test canceling order with API keys"""
        cancel_data = {"orderId": "123"}
        expected_response = {"status": "ok"}

        with patch.object(client_with_keys, '_make_request') as mock_request:
            mock_request.return_value = expected_response

            result = await client_with_keys.cancel_order(cancel_data)

            assert result == expected_response
            mock_request.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_open_orders(self, client_with_keys):
        """Test getting open orders"""
        user_address = "0x1234567890abcdef"
        expected_orders = [
            {"orderId": "123", "coin": "BTC", "side": "B", "sz": "0.1"}
        ]

        with patch.object(client_with_keys, '_make_request') as mock_request:
            mock_request.return_value = expected_orders

            result = await client_with_keys.get_open_orders(user_address)

            assert result == expected_orders
            mock_request.assert_called_once_with(
                "/info",
                {"type": "openOrders", "user": user_address}
            )

    @pytest.mark.asyncio
    async def test_get_user_fills(self, client_with_keys):
        """Test getting user fills"""
        user_address = "0x1234567890abcdef"
        expected_fills = [
            {"orderId": "123", "px": "50000", "sz": "0.1", "coin": "BTC"}
        ]

        with patch.object(client_with_keys, '_make_request') as mock_request:
            mock_request.return_value = expected_fills

            result = await client_with_keys.get_user_fills(user_address)

            assert result == expected_fills
            mock_request.assert_called_once_with(
                "/info",
                {"type": "userFills", "user": user_address}
            )

    @pytest.mark.asyncio
    async def test_request_timeout(self, client):
        """Test request timeout handling"""
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.side_effect = asyncio.TimeoutError()

            with pytest.raises(Exception):
                await client._make_request("/test", {"data": "test"})

    def test_validate_order_data_valid(self, client):
        """Test order data validation with valid data"""
        valid_order = {
            "coin": "BTC",
            "side": "B",
            "sz": "0.1",
            "px": "50000"
        }

        # Should not raise exception
        client._validate_order_data(valid_order)

    def test_validate_order_data_missing_fields(self, client):
        """Test order data validation with missing fields"""
        invalid_order = {
            "coin": "BTC",
            "side": "B"
            # Missing sz and px
        }

        with pytest.raises(ValueError, match="Missing required fields"):
            client._validate_order_data(invalid_order)

    def test_validate_order_data_invalid_side(self, client):
        """Test order data validation with invalid side"""
        invalid_order = {
            "coin": "BTC",
            "side": "INVALID",
            "sz": "0.1",
            "px": "50000"
        }

        with pytest.raises(ValueError, match="Invalid side"):
            client._validate_order_data(invalid_order)