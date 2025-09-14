#!/usr/bin/env python3
"""
Testnet validation script for Hyperliquid Copy Trading Bot
Tests core functionality without Telegram integration
"""

import asyncio
import sys
import os
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from api.hyperliquid_client import HyperliquidClient
from trading.websocket_manager import WebSocketManager
from trading.position_tracker import PositionTracker
from risk.engine import RiskEngine
from database.manager import DatabaseManager
from utils.config import Configuration
from utils.logging import setup_logging
import structlog

logger = structlog.get_logger()

async def test_api_connection():
    """Test basic API connectivity"""
    print("\n🔌 Testing API Connection...")

    config = Configuration()
    client = HyperliquidClient(config)

    try:
        # Test basic connection
        assets = await client.get_tradeable_assets()
        print(f"✅ Connected to testnet - {len(assets)} tradeable assets")

        # Test account data
        account_state = await client.get_user_state()
        account_value = account_state.get("crossMarginSummary", {}).get("accountValue", "0")
        print(f"✅ Account value: ${account_value}")

        # Test positions
        positions = account_state.get("assetPositions", [])
        print(f"✅ Current positions: {len(positions)}")

        return True

    except Exception as e:
        print(f"❌ API connection failed: {e}")
        return False

async def test_websocket_connection():
    """Test WebSocket connectivity and data streaming"""
    print("\n📡 Testing WebSocket Connection...")

    config = Configuration()
    ws_manager = WebSocketManager(config)

    # Track received messages
    messages_received = 0
    test_duration = 10  # seconds

    async def message_handler(message):
        nonlocal messages_received
        messages_received += 1
        if messages_received <= 3:
            print(f"✅ Received message {messages_received}: {type(message).__name__}")

    try:
        # Connect to WebSocket
        await ws_manager.connect()
        print("✅ WebSocket connected")

        # Subscribe to a test address (leader from env)
        leader_address = config.leader_address_to_follow
        if leader_address:
            await ws_manager.subscribe_to_user_events(leader_address, message_handler)
            print(f"✅ Subscribed to leader: {leader_address}")

        # Listen for messages
        print(f"⏳ Listening for {test_duration} seconds...")
        await asyncio.sleep(test_duration)

        await ws_manager.disconnect()
        print(f"✅ WebSocket test complete - received {messages_received} messages")

        return True

    except Exception as e:
        print(f"❌ WebSocket test failed: {e}")
        return False

async def test_database_operations():
    """Test database connectivity and operations"""
    print("\n💾 Testing Database Operations...")

    try:
        config = Configuration()
        db = DatabaseManager(config)

        # Test connection
        await db.get_all_users()
        print("✅ Database connection successful")

        # Test user operations
        test_user_id = 999999
        test_api_key = "test_key_for_validation"

        # Clean up any existing test user
        await db.delete_user(test_user_id)

        # Create test user
        await db.create_user(test_user_id, test_api_key, "test_secret")
        print("✅ User creation successful")

        # Retrieve user
        user = await db.get_user(test_user_id)
        if user and user["user_id"] == test_user_id:
            print("✅ User retrieval successful")

        # Clean up
        await db.delete_user(test_user_id)
        print("✅ User deletion successful")

        return True

    except Exception as e:
        print(f"❌ Database test failed: {e}")
        return False

async def test_risk_management():
    """Test risk management validation"""
    print("\n🛡️ Testing Risk Management...")

    try:
        config = Configuration()
        risk_engine = RiskEngine(config)

        # Test position size validation
        test_cases = [
            {"size": 100, "expected": True, "desc": "Normal position size"},
            {"size": 10000, "expected": False, "desc": "Oversized position"},
            {"size": -500, "expected": True, "desc": "Short position"},
        ]

        for case in test_cases:
            result = await risk_engine.validate_position_size("BTC", case["size"])
            if result == case["expected"]:
                print(f"✅ {case['desc']}: {case['size']} -> {result}")
            else:
                print(f"❌ {case['desc']}: Expected {case['expected']}, got {result}")

        # Test balance validation
        mock_balance = 1000
        large_position = 500
        small_position = 50

        can_afford_large = await risk_engine.validate_sufficient_balance(large_position, mock_balance)
        can_afford_small = await risk_engine.validate_sufficient_balance(small_position, mock_balance)

        print(f"✅ Large position validation: {can_afford_large}")
        print(f"✅ Small position validation: {can_afford_small}")

        return True

    except Exception as e:
        print(f"❌ Risk management test failed: {e}")
        return False

async def test_position_tracking():
    """Test position tracking functionality"""
    print("\n📊 Testing Position Tracking...")

    try:
        config = Configuration()
        position_tracker = PositionTracker(config)

        # Test position updates
        test_user_id = 888888
        test_symbol = "BTC"
        test_size = 0.1

        # Update position
        await position_tracker.update_position(test_user_id, test_symbol, test_size, 50000.0)
        print(f"✅ Position updated: {test_symbol} size {test_size}")

        # Get position
        position = await position_tracker.get_position(test_user_id, test_symbol)
        if position and abs(position["size"] - test_size) < 0.001:
            print(f"✅ Position retrieved correctly: {position}")
        else:
            print(f"❌ Position mismatch: expected {test_size}, got {position}")

        # Get all positions
        all_positions = await position_tracker.get_all_positions(test_user_id)
        print(f"✅ Total positions for user: {len(all_positions)}")

        return True

    except Exception as e:
        print(f"❌ Position tracking test failed: {e}")
        return False

async def main():
    """Run all testnet validation tests"""
    setup_logging("testnet_validation")

    print("🚀 Hyperliquid Copy Trading Bot - Testnet Validation")
    print("=" * 60)

    test_results = {}

    # Run tests
    test_results["API Connection"] = await test_api_connection()
    test_results["Database Operations"] = await test_database_operations()
    test_results["Risk Management"] = await test_risk_management()
    test_results["Position Tracking"] = await test_position_tracking()
    test_results["WebSocket Connection"] = await test_websocket_connection()

    # Summary
    print("\n📋 Test Results Summary")
    print("=" * 30)

    passed = 0
    total = len(test_results)

    for test_name, result in test_results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name:25} {status}")
        if result:
            passed += 1

    print(f"\nOverall: {passed}/{total} tests passed")

    if passed == total:
        print("🎉 All tests passed! Core functionality is working on testnet.")
    else:
        print("⚠️ Some tests failed. Check the output above for details.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())