"""
Test script focusing on API functionality only.
Run this to quickly test API connectivity without full test suite.
"""

import asyncio
from src.api.hyperliquid_client import HyperliquidClient


async def test_api_functionality():
    """Test core API functionality"""
    print("🧪 Testing Hyperliquid API Functionality")

    # Initialize client
    client = HyperliquidClient(testnet=True)
    print(f"✅ Client initialized (testnet: {client.testnet})")

    # Test connection
    connection_ok = await client.test_connection()
    print(f"✅ Connection test: {'SUCCESS' if connection_ok else 'FAILED'}")

    # Get meta info
    meta = await client.get_meta_info()
    if meta and "universe" in meta:
        print(f"✅ Available assets: {len(meta['universe'])}")

        # Show some popular assets
        popular_assets = ["BTC", "ETH", "SOL"]
        print("   Popular assets found:")

        for asset in meta["universe"]:
            if asset.get("name") in popular_assets:
                print(
                    f"     - {asset['name']}: {asset.get('szDecimals', 'N/A')} decimals"
                )

    # Test market data
    for coin in ["BTC", "ETH", "SOL"]:
        try:
            market_data = await client.get_market_data(coin)
            print(f"✅ {coin} price: ${market_data['markPx']}")
        except Exception as e:
            print(f"⚠️  {coin} market data error: {e}")

    # Test user state with dummy address
    dummy_address = "0x0000000000000000000000000000000000000000"
    try:
        user_state = await client.get_user_state(dummy_address)
        print(
            f"✅ User state call works (returned account value: ${user_state.get('crossMarginSummary', {}).get('accountValue', '0')})"
        )
    except Exception as e:
        print(f"⚠️  User state error (expected): {type(e).__name__}")

    print("\n🎉 API functionality test completed!")


if __name__ == "__main__":
    asyncio.run(test_api_functionality())
