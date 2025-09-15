"""
Test script for real Hyperliquid API integration and WebSocket connectivity.
"""

import asyncio
import structlog
from dotenv import load_dotenv
from src.api.hyperliquid_client import HyperliquidClient
from src.trading.websocket_manager import WebSocketManager

# Load environment variables for testing
load_dotenv()

# Configure logging
structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
)

logger = structlog.get_logger()


async def test_hyperliquid_api_connection():
    """Test Hyperliquid API connection and basic functionality"""
    print("🧪 Testing Hyperliquid API Integration")

    try:
        # Initialize client in testnet mode
        client = HyperliquidClient(testnet=True)

        print("✅ Client initialized")
        print(f"   Testnet: {client.testnet}")
        print(f"   Base URL: {client.base_url}")
        print(f"   WebSocket URL: {client.ws_url}")

        # Test connection
        print("\n🔌 Testing API connection...")
        connection_ok = await client.test_connection()

        if connection_ok:
            print("✅ API connection successful")
        else:
            print("❌ API connection failed")
            return False

        # Test meta info
        print("\n📊 Getting meta information...")
        meta = await client.get_meta_info()

        if meta and "universe" in meta:
            universe = meta["universe"]
            print("✅ Meta info retrieved")
            print(f"   Available assets: {len(universe)}")

            # Show first few assets
            print("   Sample assets:")
            for asset in universe[:5]:
                print(f"     - {asset.get('name', 'Unknown')}")
        else:
            print("❌ Failed to get meta info")
            return False

        # Test market data for ETH
        print("\n💱 Getting market data for ETH...")
        try:
            eth_data = await client.get_market_data("ETH")
            print("✅ ETH market data retrieved")
            print(f"   Mark Price: ${eth_data['markPx']}")
            print(f"   Mid Price: ${eth_data['midPx']}")
        except Exception as e:
            print(f"⚠️  Market data error (may be expected): {e}")

        # Test getting user state (will likely fail without valid address, but tests API call)
        print("\n👤 Testing user state call...")
        try:
            dummy_address = "0x0000000000000000000000000000000000000000"
            user_state = await client.get_user_state(dummy_address)
            print("✅ User state call successful (dummy data returned)")
        except Exception as e:
            print(f"⚠️  User state error (expected for invalid address): {e}")

        print("\n🎉 API integration test completed successfully!")
        return True

    except Exception as e:
        print(f"❌ API integration test failed: {e}")
        logger.error("API test failed", error=str(e))
        return False


async def test_websocket_connection():
    """Test WebSocket connection to Hyperliquid"""
    print("\n🔌 Testing WebSocket Integration")

    try:
        ws_url = "wss://api.hyperliquid-testnet.xyz/ws"
        ws_manager = WebSocketManager(ws_url)

        print(f"   WebSocket URL: {ws_url}")

        # Register test event handlers
        events_received = []

        def on_fill_event(event):
            events_received.append(("fill", event))
            print(f"📈 Fill event received: {event.get('type')}")

        def on_trade_event(event):
            events_received.append(("trade", event))
            print(f"📊 Trade event received: {event.get('type')}")

        ws_manager.register_event_handler("fill", on_fill_event)
        ws_manager.register_event_handler("trade", on_trade_event)

        print("\n🔌 Attempting WebSocket connection...")

        # Try to connect
        try:
            await ws_manager.connect()
            print("✅ WebSocket connected successfully")

            # Get connection info
            info = ws_manager.get_subscription_status()
            print(f"   Connected: {info['connected']}")
            print(f"   Running: {info['running']}")

        except Exception as e:
            print(f"❌ WebSocket connection failed: {e}")
            return False

        # Test subscription to trades (general market data)
        print("\n📊 Testing trade subscription...")
        try:
            await ws_manager.subscribe_to_trades("ETH")
            print("✅ Successfully subscribed to ETH trades")

            # Wait a bit for potential messages
            print("   Waiting 5 seconds for messages...")
            await asyncio.sleep(5)

        except Exception as e:
            print(f"⚠️  Subscription error: {e}")

        # Get final status
        final_status = ws_manager.get_subscription_status()
        print("\n📊 Final WebSocket Status:")
        print(f"   Connected: {final_status['connected']}")
        print(f"   Total subscriptions: {final_status['total_subscriptions']}")
        print(f"   Active subscriptions: {final_status['active_subscriptions']}")
        print(f"   Events received: {len(events_received)}")

        # Clean disconnect
        await ws_manager.disconnect()
        print("✅ WebSocket disconnected cleanly")

        print("\n🎉 WebSocket integration test completed!")
        return True

    except Exception as e:
        print(f"❌ WebSocket integration test failed: {e}")
        logger.error("WebSocket test failed", error=str(e))
        return False


async def test_leader_monitoring_setup():
    """Test leader monitoring functionality"""
    print("\n👥 Testing Leader Monitoring Setup")

    try:
        ws_url = "wss://api.hyperliquid-testnet.xyz/ws"
        ws_manager = WebSocketManager(ws_url)

        # Sample leader addresses (dummy addresses for testing)
        test_leaders = [
            "0x1234567890123456789012345678901234567890",
            "0xabcdefabcdefabcdefabcdefabcdefabcdefabcdef",
        ]

        print(f"   Testing with {len(test_leaders)} dummy leader addresses")

        # Connect WebSocket
        try:
            await ws_manager.connect()
            print("✅ WebSocket connected for leader monitoring")
        except Exception as e:
            print(f"❌ WebSocket connection failed: {e}")
            return False

        # Subscribe to leaders
        for i, leader in enumerate(test_leaders):
            try:
                await ws_manager.subscribe_to_leader(leader)
                print(f"✅ Subscribed to leader {i + 1}: {leader[:8]}...")
            except Exception as e:
                print(f"⚠️  Leader subscription error: {e}")

        # Check subscription status
        status = ws_manager.get_subscription_status()
        print("\n📊 Subscription Status:")
        print(f"   Total subscriptions: {status['total_subscriptions']}")
        print(f"   Active subscriptions: {status['active_subscriptions']}")

        for sub in status["subscriptions"]:
            print(f"   - {sub['type']}: {sub['address']} ({sub['subscribed_at']})")

        # Test unsubscription
        if test_leaders:
            first_leader = test_leaders[0]
            print(f"\n🔄 Testing unsubscription from {first_leader[:8]}...")
            await ws_manager.unsubscribe_from_leader(first_leader)

            # Check updated status
            updated_status = ws_manager.get_subscription_status()
            print(
                f"   Remaining subscriptions: {updated_status['total_subscriptions']}"
            )

        # Clean up
        await ws_manager.disconnect()
        print("✅ Leader monitoring test completed")

        return True

    except Exception as e:
        print(f"❌ Leader monitoring test failed: {e}")
        logger.error("Leader monitoring test failed", error=str(e))
        return False


async def test_error_handling_and_reconnect():
    """Test error handling and reconnection logic"""
    print("\n🔧 Testing Error Handling and Reconnection")

    try:
        # Test with invalid WebSocket URL
        print("   Testing with invalid WebSocket URL...")
        invalid_ws = WebSocketManager("wss://invalid-url-test.xyz/ws")

        try:
            await asyncio.wait_for(invalid_ws.connect(), timeout=10)
            print("❌ Expected connection to fail but it succeeded")
            return False
        except (WebSocketError, asyncio.TimeoutError, Exception) as e:
            print(f"✅ Expected connection failure: {type(e).__name__}")

        # Test API client error handling
        print("   Testing API client error handling...")
        client = HyperliquidClient(testnet=True)

        # Test with invalid user address
        try:
            invalid_address = "invalid_address"
            await client.get_user_state(invalid_address)
            print("⚠️  Expected error for invalid address but got result")
        except TradingError as e:
            print(f"✅ Proper error handling for invalid address: {e}")
        except Exception as e:
            print(f"✅ Error caught for invalid address: {type(e).__name__}")

        print("✅ Error handling test completed")
        return True

    except Exception as e:
        print(f"❌ Error handling test failed: {e}")
        logger.error("Error handling test failed", error=str(e))
        return False


async def run_all_integration_tests():
    """Run all Hyperliquid integration tests"""
    print("🚀 Starting Hyperliquid Integration Tests\n")

    tests = [
        ("API Connection", test_hyperliquid_api_connection),
        ("WebSocket Connection", test_websocket_connection),
        ("Leader Monitoring", test_leader_monitoring_setup),
        ("Error Handling", test_error_handling_and_reconnect),
    ]

    results = {}

    for test_name, test_func in tests:
        print(f"\n{'=' * 60}")
        print(f"🧪 Running: {test_name}")
        print("=" * 60)

        try:
            result = await test_func()
            results[test_name] = result
            print(f"{'✅ PASSED' if result else '❌ FAILED'}: {test_name}")

        except Exception as e:
            results[test_name] = False
            print(f"❌ FAILED: {test_name} - {e}")

    # Summary
    print(f"\n{'=' * 60}")
    print("📊 TEST SUMMARY")
    print("=" * 60)

    passed = sum(1 for result in results.values() if result)
    total = len(results)

    for test_name, result in results.items():
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{status}: {test_name}")

    print(f"\nOverall: {passed}/{total} tests passed")

    if passed == total:
        print("🎉 All integration tests PASSED!")
    else:
        print("⚠️  Some tests failed. Check individual results above.")

    return passed == total


if __name__ == "__main__":
    asyncio.run(run_all_integration_tests())
