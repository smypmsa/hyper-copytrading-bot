"""
Integration tests for Hyperliquid API connectivity and basic functionality.
"""

import pytest
import asyncio
from src.api.hyperliquid_client import HyperliquidClient


class TestAPIConnectivity:
    """Test Hyperliquid API connectivity and basic functionality"""

    @pytest.fixture
    def client(self):
        """Create HyperliquidClient for testing"""
        return HyperliquidClient(testnet=True)

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_api_connection(self, client):
        """Test basic API connection"""
        connection_ok = await client.test_connection()
        assert connection_ok is True, (
            "Should successfully connect to Hyperliquid testnet"
        )

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_meta_info_retrieval(self, client):
        """Test meta information retrieval"""
        meta = await client.get_meta_info()

        assert meta is not None, "Should return meta information"
        assert "universe" in meta, "Meta info should contain universe"
        assert len(meta["universe"]) > 0, "Universe should contain assets"

        # Check for popular assets
        asset_names = [asset.get("name") for asset in meta["universe"]]
        popular_assets = ["BTC", "ETH", "SOL"]

        found_assets = [asset for asset in popular_assets if asset in asset_names]
        assert len(found_assets) > 0, (
            f"Should find at least one popular asset from {popular_assets}"
        )

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_market_data_retrieval(self, client):
        """Test market data retrieval for popular assets"""
        test_assets = ["BTC", "ETH", "SOL"]
        successful_calls = 0

        for coin in test_assets:
            try:
                market_data = await client.get_market_data(coin)
                assert market_data is not None, f"Should return market data for {coin}"
                assert "markPx" in market_data, (
                    f"Market data for {coin} should contain price"
                )

                # Verify price is a valid number
                price = float(market_data["markPx"])
                assert price > 0, f"Price for {coin} should be positive"

                successful_calls += 1
            except Exception as e:
                # Log but don't fail the test - some assets might not be available
                print(f"Warning: Could not retrieve {coin} data: {e}")

        assert successful_calls > 0, (
            "Should successfully retrieve at least one asset's market data"
        )

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_user_state_api_call(self, client):
        """Test user state API call with dummy address"""
        dummy_address = "0x0000000000000000000000000000000000000000"

        # This should not raise an exception, even with invalid address
        try:
            user_state = await client.get_user_state(dummy_address)
            # Even with dummy address, should return some structure
            assert isinstance(user_state, dict), "Should return dictionary structure"
        except Exception as e:
            # Some errors are expected with dummy address, but should be handled gracefully
            assert "error" in str(e).lower() or "invalid" in str(e).lower(), (
                f"Should handle dummy address gracefully, got: {e}"
            )

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_concurrent_api_calls(self, client):
        """Test multiple concurrent API calls"""
        tasks = []

        # Create concurrent tasks
        for _ in range(3):
            tasks.append(client.test_connection())
            tasks.append(client.get_meta_info())

        # Execute concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Check that most calls succeeded
        successful_results = [r for r in results if not isinstance(r, Exception)]
        assert len(successful_results) >= len(tasks) // 2, (
            "At least half of concurrent calls should succeed"
        )

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_api_rate_limiting_handling(self, client):
        """Test that API handles rate limiting gracefully"""
        # Make several rapid calls
        tasks = [client.get_meta_info() for _ in range(5)]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Should either succeed or handle rate limiting gracefully
        for result in results:
            if isinstance(result, Exception):
                # Should be a rate limiting or network error, not a crash
                assert any(
                    keyword in str(result).lower()
                    for keyword in ["rate", "limit", "timeout", "connection"]
                ), f"Unexpected error type: {result}"
            else:
                # Successful result should be valid
                assert isinstance(result, dict), (
                    "Successful result should be a dictionary"
                )
