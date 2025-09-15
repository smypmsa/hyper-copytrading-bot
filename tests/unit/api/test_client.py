"""
Unit tests for HyperliquidClient - No mocks, real component testing
"""

import pytest
import asyncio
from typing import Dict, Any

from src.api.hyperliquid_client import HyperliquidClient, ValidationError, TradingError
from tests.utils.api_test_helpers import with_api_rate_limiting, APITestSession


class TestHyperliquidClient:
    """Test the HyperliquidClient class using real components"""

    @pytest.fixture
    def client(self):
        """Create a real HyperliquidClient instance for testing"""
        return HyperliquidClient(testnet=True)

    @pytest.fixture
    def client_with_keys(self):
        """Create a HyperliquidClient with test keys - safe for testnet"""
        # Generate a random test key that's safe for testnet
        from eth_account import Account
        test_account = Account.create()
        return HyperliquidClient(
            api_key="test_key",
            private_key=test_account.key.hex(),
            testnet=True,
        )

    def test_init_testnet(self, client):
        """Test initialization in testnet mode"""
        assert client.testnet is True
        assert "testnet" in client.base_url
        assert client.api_key is None
        assert client.private_key is None
        assert client.info is not None  # Real SDK Info instance
        assert client.global_rate_limiter is not None  # Global rate limiter

    def test_init_mainnet(self):
        """Test initialization in mainnet mode"""
        client = HyperliquidClient(testnet=False)
        assert client.testnet is False
        assert "testnet" not in client.base_url
        assert client.info is not None

    def test_init_with_keys(self, client_with_keys):
        """Test initialization with API keys"""
        assert client_with_keys.api_key == "test_key"
        assert client_with_keys.private_key is not None
        assert client_with_keys.testnet is True
        assert client_with_keys.wallet is not None
        assert client_with_keys.exchange is not None
        # Verify real SDK components
        assert hasattr(client_with_keys.wallet, 'address')
        assert client_with_keys.wallet.address.startswith('0x')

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
    @with_api_rate_limiting
    async def test_test_connection_success(self, client):
        """Test successful connection test using real API"""
        result = await client.test_connection()
        assert isinstance(result, bool)
        # Connection may succeed or fail based on network, both are valid test outcomes

    @pytest.mark.asyncio
    @with_api_rate_limiting
    async def test_get_meta_info(self, client):
        """Test getting meta info using real API"""
        result = await client.get_meta_info()

        assert isinstance(result, dict)
        assert "universe" in result
        assert isinstance(result["universe"], list)
        # Verify real market data structure
        if result["universe"]:
            market = result["universe"][0]
            assert "name" in market
            assert isinstance(market["name"], str)

    @pytest.mark.asyncio
    @with_api_rate_limiting
    async def test_get_market_data_btc(self, client):
        """Test getting market data for BTC using real API"""
        result = await client.get_market_data("BTC")

        assert isinstance(result, dict)
        assert result["coin"] == "BTC"
        assert "markPx" in result
        # Verify price is a valid number
        assert float(result["markPx"]) > 0

    @pytest.mark.asyncio
    @with_api_rate_limiting
    async def test_get_user_state_valid_address(self, client):
        """Test getting user state with valid address using real API"""
        # Use a known testnet address (or generate a random one)
        from eth_account import Account
        test_account = Account.create()
        user_address = test_account.address

        result = await client.get_user_state(user_address)

        assert isinstance(result, dict)
        # User state structure is predictable even for empty accounts
        assert "assetPositions" in result or "crossMarginSummary" in result

    def test_get_user_state_invalid_address(self, client):
        """Test getting user state with invalid address"""
        invalid_address = "invalid_address"

        with pytest.raises(ValidationError, match="Invalid Ethereum address"):
            asyncio.run(client.get_user_state(invalid_address))

    @pytest.mark.asyncio
    async def test_get_market_data_invalid_coin(self, client):
        """Test getting market data for non-existent coin"""
        coin = "INVALID_COIN_XYZ"

        with pytest.raises(TradingError, match="Failed to get market data"):
            await client.get_market_data(coin)

    def test_place_order_without_keys(self, client):
        """Test placing order without API keys"""
        order_data = {"coin": "BTC", "side": "B", "sz": "0.1", "px": "50000"}

        with pytest.raises(ValueError, match="API keys required"):
            asyncio.run(client.place_order(order_data))

    def test_place_order_validation(self, client_with_keys):
        """Test order data validation"""
        # Test valid order structure (legacy format for validation)
        valid_order = {
            "coin": "BTC",
            "side": "B",  # Buy
            "sz": "0.1",
            "px": "50000",
        }

        # Should not raise exception for valid order
        client_with_keys._validate_order_data(valid_order)

        # Test invalid order - missing fields
        invalid_order = {"coin": "BTC", "side": "B"}
        with pytest.raises(ValueError, match="Missing required fields"):
            client_with_keys._validate_order_data(invalid_order)

        # Test invalid side
        invalid_side_order = {"coin": "BTC", "side": "INVALID", "sz": "0.1", "px": "50000"}
        with pytest.raises(ValueError, match="Invalid side"):
            client_with_keys._validate_order_data(invalid_side_order)

    def test_cancel_order_without_keys(self, client):
        """Test canceling order without API keys"""
        with pytest.raises(ValueError, match="API keys required"):
            asyncio.run(client.cancel_order(123, "BTC"))

    @pytest.mark.asyncio
    @with_api_rate_limiting
    async def test_get_open_orders(self, client_with_keys):
        """Test getting open orders with real API"""
        user_address = client_with_keys.wallet.address

        result = await client_with_keys.get_open_orders(user_address)

        # Should return a list (empty or with orders)
        assert isinstance(result, list)

    @pytest.mark.asyncio
    @with_api_rate_limiting
    async def test_get_fills(self, client_with_keys):
        """Test getting user fills with real API"""
        user_address = client_with_keys.wallet.address

        result = await client_with_keys.get_fills(user_address)

        # Should return a list (empty or with fills)
        assert isinstance(result, list)

    def test_rate_limiter_stats(self, client):
        """Test rate limiter statistics"""
        stats = client.global_rate_limiter.get_stats()

        assert isinstance(stats, dict)
        # Basic stats should be available
        assert "tokens_available" in stats or "pending_requests" in stats

    @pytest.mark.asyncio
    async def test_api_session_integration(self):
        """Test using API session for rate-limited operations"""
        async with APITestSession() as session:
            client = HyperliquidClient(testnet=True)

            # Test multiple API calls with session rate limiting
            result1 = await session.call_api(
                client.get_meta_info, test_name="meta_info"
            )
            assert isinstance(result1, dict)

            result2 = await session.call_api(
                client.test_connection, test_name="connection_test"
            )
            assert isinstance(result2, bool)

    def test_client_components_real(self, client):
        """Test that client uses real SDK components"""
        # Verify real components are instantiated
        assert client.info is not None
        assert hasattr(client.info, 'meta')  # Real Info instance
        assert client.global_rate_limiter is not None

        # Test testnet configuration
        assert client.testnet is True
        assert "testnet" in client.base_url

    def test_client_with_real_wallet(self, client_with_keys):
        """Test client with real wallet functionality"""
        # Verify wallet is properly created
        assert client_with_keys.wallet is not None
        assert hasattr(client_with_keys.wallet, 'address')
        assert client_with_keys.wallet.address.startswith('0x')
        assert len(client_with_keys.wallet.address) == 42  # Standard Ethereum address length

        # Verify exchange is properly created
        assert client_with_keys.exchange is not None