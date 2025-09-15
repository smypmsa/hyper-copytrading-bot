"""
Comprehensive mock-based unit tests for HyperliquidClient.
These tests use only mocks and never hit real APIs to avoid rate limiting issues.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch, MagicMock
import asyncio

from src.api.hyperliquid_client import HyperliquidClient, ValidationError, TradingError, RateLimitError


class TestHyperliquidClientMockOnly:
    """Test HyperliquidClient with complete mocking - no real API calls"""

    @pytest.fixture
    def mock_info(self):
        """Mock Info client"""
        mock = Mock()
        mock.meta = AsyncMock()
        mock.user_state = AsyncMock()
        mock.open_orders = AsyncMock()
        mock.all_mids = AsyncMock()
        mock.user_fills = AsyncMock()
        mock.funding_history = AsyncMock()
        return mock

    @pytest.fixture
    def mock_exchange(self):
        """Mock Exchange client"""
        mock = Mock()
        mock.order = AsyncMock()
        mock.cancel = AsyncMock()
        return mock

    @pytest.fixture
    def mock_wallet(self):
        """Mock wallet"""
        mock = Mock()
        mock.address = "0x1234567890abcdef1234567890abcdef12345678"
        return mock

    @pytest.fixture
    def client(self, mock_info):
        """Create client with mocked Info"""
        with patch('src.api.hyperliquid_client.Info', return_value=mock_info):
            return HyperliquidClient(testnet=True)

    @pytest.fixture
    def client_with_keys(self, mock_info, mock_exchange, mock_wallet):
        """Create client with mocked Info, Exchange, and wallet"""
        with patch('src.api.hyperliquid_client.Info', return_value=mock_info), \
             patch('src.api.hyperliquid_client.Exchange', return_value=mock_exchange), \
             patch('src.api.hyperliquid_client.Account.from_key', return_value=mock_wallet):
            return HyperliquidClient(
                api_key="test_key",
                private_key="0x" + "a" * 64,
                testnet=True,
            )

    def test_init_testnet(self, client):
        """Test initialization in testnet mode"""
        assert client.testnet is True
        assert "testnet" in client.base_url
        assert client.api_key is None
        assert client.private_key is None
        assert client.info is not None

    def test_init_mainnet(self, mock_info):
        """Test initialization in mainnet mode"""
        with patch('src.api.hyperliquid_client.Info', return_value=mock_info):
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

    def test_init_rate_limiter(self, client):
        """Test rate limiter initialization"""
        assert client.rate_limiter is not None

    def test_init_without_rate_limiter(self, mock_info):
        """Test initialization without rate limiter"""
        with patch('src.api.hyperliquid_client.Info', return_value=mock_info):
            client = HyperliquidClient(testnet=True, enable_rate_limiting=False)
            assert client.rate_limiter is None

    def test_validate_ethereum_address_valid(self, client):
        """Test valid Ethereum address validation"""
        valid_addresses = [
            "0x1234567890abcdef1234567890abcdef12345678",
            "0xABCDEF1234567890ABCDEF1234567890ABCDEF12",
            "1234567890abcdef1234567890abcdef12345678",  # Without 0x prefix
        ]

        for address in valid_addresses:
            assert client._validate_ethereum_address(address) is True

    def test_validate_ethereum_address_invalid(self, client):
        """Test invalid Ethereum address validation"""
        invalid_addresses = [
            "",
            "0x123",  # Too short
            "0x1234567890abcdef1234567890abcdef123456789",  # Too long
            "0xGGGGEF1234567890ABCDEF1234567890ABCDEF12",  # Invalid hex
            None,
        ]

        for address in invalid_addresses:
            assert client._validate_ethereum_address(address) is False

    @pytest.mark.asyncio
    async def test_test_connection_success(self, client):
        """Test successful connection test"""
        # Mock get_meta_info to return valid data
        client.get_meta_info = AsyncMock(return_value={"universe": [{"name": "BTC"}]})

        result = await client.test_connection()
        assert result is True

    @pytest.mark.asyncio
    async def test_test_connection_failure(self, client):
        """Test failed connection test"""
        # Mock get_meta_info to raise exception
        client.get_meta_info = AsyncMock(side_effect=Exception("Connection failed"))

        result = await client.test_connection()
        assert result is False

    @pytest.mark.asyncio
    async def test_get_meta_info_mocked(self, client, mock_info):
        """Test getting meta info with mocked response"""
        expected_data = {
            "universe": [
                {"name": "BTC", "szDecimals": 5},
                {"name": "ETH", "szDecimals": 4},
            ]
        }

        # Mock the _make_request to return expected data (fallback path)
        with patch.object(client, '_make_request', side_effect=Exception("Force SDK path")):
            # Configure the mock for SDK path
            mock_info.meta.return_value = expected_data

            # Mock rate limiter execution to bypass rate limiting
            with patch.object(client.rate_limiter, 'execute') as mock_execute:
                mock_execute.return_value = expected_data

                result = await client.get_meta_info()

                assert result == expected_data
                mock_execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_user_state_valid_address_mocked(self, client, mock_info):
        """Test getting user state with valid address and mocked response"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"
        expected_data = {
            "assetPositions": [],
            "crossMarginSummary": {"accountValue": "1000.0"},
        }

        # Mock the _make_request to force SDK fallback
        with patch.object(client, '_make_request', side_effect=Exception("Force SDK path")):
            # Configure the mock for SDK path
            mock_info.user_state.return_value = expected_data

            # Mock rate limiter execution
            with patch.object(client.rate_limiter, 'execute') as mock_execute:
                mock_execute.return_value = expected_data

                result = await client.get_user_state(user_address)

                assert result == expected_data
                mock_execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_user_state_invalid_address(self, client):
        """Test getting user state with invalid address"""
        invalid_address = "invalid_address"

        with pytest.raises(ValidationError, match="Invalid Ethereum address"):
            await client.get_user_state(invalid_address)

    @pytest.mark.asyncio
    async def test_get_open_orders_valid_address_mocked(self, client, mock_info):
        """Test getting open orders with mocked response"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"
        expected_orders = [
            {"coin": "BTC", "side": "B", "sz": "0.1", "px": "50000"}
        ]

        # Mock the _make_request to force SDK fallback
        with patch.object(client, '_make_request', side_effect=Exception("Force SDK path")):
            # Configure the mock for SDK path
            mock_info.open_orders.return_value = expected_orders

            # Mock rate limiter execution
            with patch.object(client.rate_limiter, 'execute') as mock_execute:
                mock_execute.return_value = expected_orders

                result = await client.get_open_orders(user_address)

                assert result == expected_orders
                mock_execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_place_order_without_exchange(self, client):
        """Test placing order without exchange client"""
        order_data = {"coin": "BTC", "side": "B", "sz": "0.1", "px": "50000"}

        with pytest.raises(ValueError, match="API keys required"):
            await client.place_order(order_data)

    @pytest.mark.asyncio
    async def test_place_order_with_exchange_mocked(self, client_with_keys, mock_exchange):
        """Test placing order with mocked exchange client"""
        order_data = {
            "coin": "BTC",
            "is_buy": True,
            "sz": "0.1",
            "limit_px": "50000",
            "order_type": {"limit": {"tif": "Gtc"}},
        }

        expected_response = {
            "status": "ok",
            "data": {"statuses": [{"status": "success", "oid": 123}]},
        }

        # Configure the mock
        mock_exchange.order.return_value = expected_response

        # Mock rate limiter execution
        with patch.object(client_with_keys.rate_limiter, 'execute') as mock_execute:
            mock_execute.return_value = expected_response

            result = await client_with_keys.place_order(order_data)

            assert result == expected_response
            mock_execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_cancel_order_without_exchange(self, client):
        """Test canceling order without exchange client"""
        with pytest.raises(ValueError, match="API keys required"):
            await client.cancel_order(123, "BTC")

    @pytest.mark.asyncio
    async def test_cancel_order_with_exchange_mocked(self, client_with_keys, mock_exchange):
        """Test canceling order with mocked exchange client"""
        expected_response = {"status": "ok"}

        # Configure the mock
        mock_exchange.cancel.return_value = expected_response

        # Mock rate limiter execution
        with patch.object(client_with_keys.rate_limiter, 'execute') as mock_execute:
            mock_execute.return_value = expected_response

            result = await client_with_keys.cancel_order(123, "BTC")

            assert result == expected_response
            mock_execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_market_data_mocked(self, client, mock_info):
        """Test getting market data with mocked response"""
        coin = "BTC"

        # Mock the _make_request to force SDK fallback path
        with patch.object(client, '_make_request', side_effect=Exception("Force SDK path")):
            # Configure the mocks - these are synchronous methods
            mock_info.all_mids = Mock(return_value={"BTC": 50000.0})
            mock_info.meta = Mock(return_value={
                "universe": [{"name": "BTC", "dayNtlVlm": "1000000"}]
            })

            result = await client.get_market_data(coin)

            assert result is not None
            assert result["coin"] == "BTC"
            assert result["markPx"] == "50000.0"
            assert "dayNtlVlm" in result

            # Verify the SDK methods were called
            mock_info.all_mids.assert_called_once()
            mock_info.meta.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_fills_mocked(self, client, mock_info):
        """Test getting user fills with mocked response"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"
        expected_fills = [
            {
                "coin": "BTC",
                "side": "B",
                "sz": "0.1",
                "px": "50000",
                "time": 1234567890,
            }
        ]

        # Mock the _make_request to force SDK fallback
        with patch.object(client, '_make_request', side_effect=Exception("Force SDK path")):
            # Configure the mock for SDK path - user_fills is synchronous
            mock_info.user_fills = Mock(return_value=expected_fills)

            result = await client.get_fills(user_address)

            assert result == expected_fills

    @pytest.mark.asyncio
    async def test_get_rate_limiter_health_enabled(self, client):
        """Test rate limiter health check when enabled"""
        # Mock the rate limiter health_check method (correct method name)
        with patch.object(client.rate_limiter, 'health_check') as mock_health:
            mock_health.return_value = {
                "enabled": True,
                "healthy": True,
                "circuit_breaker_healthy": True,
                "current_rate": 2.5,
                "tokens_available": 8
            }

            health = await client.get_rate_limiter_health()

            assert isinstance(health, dict)
            assert health["enabled"] is True
            assert health["healthy"] is True
            assert health["circuit_breaker_healthy"] is True

    @pytest.mark.asyncio
    async def test_get_rate_limiter_health_disabled(self, mock_info):
        """Test rate limiter health when disabled"""
        with patch('src.api.hyperliquid_client.Info', return_value=mock_info):
            client = HyperliquidClient(testnet=True, enable_rate_limiting=False)
            health = await client.get_rate_limiter_health()

            assert health["enabled"] is False

    @pytest.mark.asyncio
    async def test_rate_limiter_integration_mocked(self, client, mock_info):
        """Test that rate limiter is used for API calls"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"
        expected_data = {"assetPositions": []}

        # Mock the _make_request to force SDK fallback
        with patch.object(client, '_make_request', side_effect=Exception("Force SDK path")):
            # Configure the mock for SDK path
            mock_info.user_state.return_value = expected_data

            # Mock rate limiter execution
            with patch.object(client.rate_limiter, 'execute') as mock_execute:
                mock_execute.return_value = expected_data

                await client.get_user_state(user_address)

                mock_execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_funding_history_mocked(self, client, mock_info):
        """Test getting funding history with mocked response"""
        user_address = "0x1234567890abcdef1234567890abcdef12345678"
        start_time = 1234567890
        expected_history = [
            {"coin": "BTC", "fundingRate": "0.0001", "time": start_time}
        ]

        # Configure the mock - funding_history is synchronous method
        mock_info.funding_history = Mock(return_value=expected_history)

        result = await client.get_funding_history(user_address, start_time)

        assert result == expected_history

    @pytest.mark.asyncio
    async def test_client_error_handling_mocked(self, client, mock_info):
        """Test error handling with mocked ClientError"""
        from hyperliquid.utils.error import ClientError

        user_address = "0x1234567890abcdef1234567890abcdef12345678"

        # Mock the _make_request to force SDK fallback
        with patch.object(client, '_make_request', side_effect=Exception("Force SDK path")):
            # Mock rate limiter to raise ClientError with 429 status
            with patch.object(client.rate_limiter, 'execute') as mock_execute:
                mock_execute.side_effect = ClientError(429, None, "Rate limited", None, {})

                with pytest.raises(RateLimitError):
                    await client.get_user_state(user_address)

    def test_client_integration_mocked(self, client):
        """Test overall client integration with mocks"""
        # Test that client is properly initialized
        assert client.info is not None
        assert client.rate_limiter is not None
        assert client.testnet is True

    @pytest.mark.asyncio
    async def test_make_request_mocked(self, client):
        """Test _make_request with mocked aiohttp"""
        mock_response_data = {"result": "success"}

        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_response = AsyncMock()
            mock_response.status = 200
            mock_response.json = AsyncMock(return_value=mock_response_data)
            mock_post.return_value.__aenter__.return_value = mock_response

            result = await client._make_request("/test", {"data": "test"})

            assert result == mock_response_data
            mock_post.assert_called_once()

    @pytest.mark.asyncio
    async def test_make_request_rate_limit_mocked(self, client):
        """Test _make_request handling 429 rate limit"""
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_response = AsyncMock()
            mock_response.status = 429
            mock_response.text = AsyncMock(return_value="Rate limited")
            mock_response.headers = {"Retry-After": "60"}
            mock_post.return_value.__aenter__.return_value = mock_response

            with pytest.raises(RateLimitError) as exc_info:
                await client._make_request("/test", {"data": "test"})

            assert "Rate limit exceeded" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_make_request_timeout_mocked(self, client):
        """Test _make_request timeout handling"""
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.side_effect = asyncio.TimeoutError()

            with pytest.raises(TradingError, match="Request timeout"):
                await client._make_request("/test", {"data": "test"})

    def test_validate_order_data_valid(self, client):
        """Test order data validation with valid data"""
        valid_order = {"coin": "BTC", "side": "B", "sz": "0.1", "px": "50000"}

        # Should not raise exception
        client._validate_order_data(valid_order)

    def test_validate_order_data_missing_fields(self, client):
        """Test order data validation with missing fields"""
        invalid_order = {
            "coin": "BTC",
            "side": "B",
            # Missing sz and px
        }

        with pytest.raises(ValueError, match="Missing required fields"):
            client._validate_order_data(invalid_order)

    def test_validate_order_data_invalid_side(self, client):
        """Test order data validation with invalid side"""
        invalid_order = {"coin": "BTC", "side": "INVALID", "sz": "0.1", "px": "50000"}

        with pytest.raises(ValueError, match="Invalid side"):
            client._validate_order_data(invalid_order)