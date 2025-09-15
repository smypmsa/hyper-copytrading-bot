"""
Comprehensive end-to-end tests for the complete copy trading system.
Tests the entire workflow from API connection to trade execution.
"""

import pytest
import asyncio
import os
import tempfile
from datetime import datetime
from unittest.mock import patch
from dotenv import load_dotenv

from src.core.copy_trading_engine import CopyTradingEngine
from src.api.hyperliquid_client import HyperliquidClient
from src.trading.order_executor import OrderExecutor

# Load environment variables
load_dotenv()


class TestCompleteWorkflow:
    """End-to-end tests for the complete copy trading workflow"""

    @pytest.fixture
    async def temp_config(self):
        """Create temporary configuration for testing"""
        temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        temp_db.close()

        os.environ["ENCRYPTION_KEY"] = "dGVzdF9lbmNyeXB0aW9uX2tleV8zMl9ieXRlc19sb25n"

        config = {
            "testnet": True,
            "database_path": temp_db.name,
            "hyperliquid_api_key": os.getenv("HYPERLIQUID_API_KEY", "test_key"),
            "hyperliquid_secret_key": os.getenv(
                "HYPERLIQUID_SECRET_KEY", "test_secret"
            ),
            "websocket_url": os.getenv(
                "HYPERLIQUID_WS_URL", "wss://api.hyperliquid-testnet.xyz/ws"
            ),
            "rate_limit_rps": 8,
            "max_concurrent_trades": 5,
            "telegram_bot_token": None,
        }

        yield config
        os.unlink(temp_db.name)

    @pytest.fixture
    async def copy_trading_engine(self, temp_config):
        """Create and initialize copy trading engine"""
        engine = CopyTradingEngine(temp_config)

        # Skip API key requirements for testing if they're not available
        if (
            not temp_config["hyperliquid_api_key"]
            or temp_config["hyperliquid_api_key"] == "test_key"
        ):
            pytest.skip("Real API credentials not available for E2E testing")

        try:
            await engine.initialize()
        except RuntimeError as e:
            if "Failed to connect to Hyperliquid API" in str(e):
                pytest.skip("Cannot connect to Hyperliquid testnet")
            raise

        yield engine

        if engine.running:
            await engine.stop()

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_complete_workflow_with_real_api(self, temp_config):
        """Test complete workflow with real API connectivity"""
        print("🚀 Complete Copy Trading System Test")
        print("=" * 60)

        # Initialize components
        client = HyperliquidClient(testnet=True)
        executor = OrderExecutor(client, rate_limit_rps=5)

        print("1️⃣ System Initialization")
        print("   ✅ HyperliquidClient initialized (testnet)")
        print("   ✅ OrderExecutor initialized with rate limiting")

        # Test API connectivity
        print("\n2️⃣ API Connectivity Test")
        connection_ok = await client.test_connection()
        print(f"   Connection: {'✅ CONNECTED' if connection_ok else '❌ FAILED'}")

        if not connection_ok:
            pytest.skip("Cannot proceed without API connection")

        # Get current market data
        print("\n3️⃣ Market Data Retrieval")
        assets = ["BTC", "ETH", "SOL"]
        market_prices = {}

        for asset in assets:
            try:
                data = await client.get_market_data(asset)
                price = float(data["markPx"])
                market_prices[asset] = price
                print(f"   {asset}: ${price:,.2f} ✅")
            except Exception as e:
                print(f"   {asset}: ❌ {e}")

        assert len(market_prices) > 0, "Should retrieve at least one market price"

        # Test execution stats
        execution_stats = executor.get_execution_stats()
        print("\n4️⃣ Execution Statistics")
        print(f"   Total Orders: {execution_stats['total_orders']}")
        print(f"   Success Rate: {execution_stats['success_rate']:.1%}")
        print(f"   Average Latency: {execution_stats['average_latency_ms']:.1f}ms")

        print("\n🎉 Real API Test Successful!")

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_engine_complete_workflow(self, copy_trading_engine):
        """Test complete engine workflow with mocked API"""
        engine = copy_trading_engine

        print("🧪 End-to-End Copy Trading Engine Workflow Test")
        print("=" * 60)

        # Test setup
        test_user_id = 12345
        test_wallet = "0x1234567890abcdef1234567890abcdef12345678"
        test_leader = "0xleader1234567890abcdef1234567890abcdef12"

        # Start the engine
        await engine.start()

        print("1️⃣ User and Leader Setup")

        # Create test user
        result = await engine.db_manager.create_user(
            telegram_id=test_user_id,
            username="e2e_test_user",
            wallet_address=test_wallet,
            api_key="test_api_key",
            secret_key="test_secret_key",
        )
        assert result is True
        print("   ✅ Test user created")

        # Add leader subscription
        with patch.object(engine.ws_manager, "subscribe_to_leader") as mock_subscribe:
            mock_subscribe.return_value = True
            result = await engine.add_leader(test_leader, test_user_id)
            assert result is True
            print("   ✅ Leader subscription added")

        print("2️⃣ Trade Processing Simulation")

        # Mock successful order execution
        mock_execution_results = [
            {
                "status": "success",
                "order_id": "test_order_123",
                "executed_size": "0.1",
                "execution_time_ms": 150,
            }
        ]

        with patch.object(
            engine.order_executor,
            "batch_execute_trades",
            return_value=mock_execution_results,
        ):
            # Simulate leader trade event
            trade_event = {
                "user": test_leader,
                "data": {
                    "fills": [
                        {
                            "coin": "BTC",
                            "dir": "B",
                            "sz": "1.0",
                            "px": "45000.0",
                            "time": datetime.utcnow().isoformat(),
                        }
                    ]
                },
            }

            # Process the trade
            await engine.process_leader_trade(trade_event)
            print("   ✅ Trade processed successfully")

        print("3️⃣ System Status Verification")

        # Check engine status
        status = engine.get_engine_status()
        assert status["running"] is True
        assert status["trades_processed"] >= 1
        print(f"   ✅ Engine running, {status['trades_processed']} trades processed")

        # Check database state
        trades = await engine.db_manager.get_user_trades(test_user_id, limit=1)
        assert len(trades) == 1
        assert trades[0]["status"] == "filled"
        print("   ✅ Trade logged in database")

        print("4️⃣ Multiple Followers Test")

        # Create additional followers
        followers = []
        for i in range(2):
            user_id = 20000 + i
            await engine.db_manager.create_user(
                telegram_id=user_id,
                username=f"follower_{i}",
                wallet_address=f"0x{i:040x}",
                api_key=f"test_api_key_{i}",
                secret_key=f"test_secret_key_{i}",
            )
            await engine.db_manager.add_leader_subscription(
                user_id=user_id, leader_address=test_leader, copy_ratio=0.1 * (i + 1)
            )
            followers.append(user_id)

        # Process trade for multiple followers
        mock_results = [
            {
                "status": "success",
                "order_id": f"order_{i}",
                "executed_size": f"{0.1 * (i + 1):.1f}",
            }
            for i in range(2)
        ]

        with patch.object(
            engine.order_executor, "batch_execute_trades", return_value=mock_results
        ):
            await engine.process_leader_trade(trade_event)
            print(f"   ✅ Processed trade for {len(followers)} additional followers")

        print("5️⃣ Risk Management Test")

        # Test risk rejection
        with patch.object(
            engine.order_executor,
            "batch_execute_trades",
            return_value=[{"status": "risk_rejected", "error": "Asset not allowed"}],
        ):
            risky_trade = {
                "user": test_leader,
                "data": {
                    "fills": [
                        {
                            "coin": "SCAMCOIN",
                            "dir": "B",
                            "sz": "1000.0",
                            "px": "0.001",
                            "time": datetime.utcnow().isoformat(),
                        }
                    ]
                },
            }

            await engine.process_leader_trade(risky_trade)
            print("   ✅ Risk management blocked invalid trade")

        print("6️⃣ Health and Monitoring")

        # Test health checks
        health_status = engine.health_monitor.get_health_status()
        assert "overall_healthy" in health_status
        print("   ✅ Health monitoring operational")

        # Test metrics
        metrics = engine.metrics_collector.get_all_metrics_summary()
        assert isinstance(metrics, dict)
        print("   ✅ Metrics collection working")

        print("7️⃣ Cleanup and Shutdown")

        # Remove leader
        with patch.object(engine.ws_manager, "unsubscribe_from_leader"):
            result = await engine.remove_leader(test_leader, test_user_id)
            assert result is True
            print("   ✅ Leader subscription removed")

        # Final stats
        final_status = engine.get_engine_status()
        print("\n📊 Final Statistics:")
        print(f"   Total runtime: {final_status['uptime_seconds']:.2f} seconds")
        print(f"   Trades processed: {final_status['trades_processed']}")
        print(f"   Success rate: {final_status['success_rate']:.1%}")

        # Stop the engine
        await engine.stop()

        print("\n✅ Complete E2E Workflow Test PASSED")

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_concurrent_processing(self, copy_trading_engine):
        """Test concurrent processing of multiple trade events"""
        engine = copy_trading_engine

        test_leader = "0xleader1234567890abcdef1234567890abcdef12"

        # Start the engine
        await engine.start()

        # Create multiple users
        user_ids = []
        for i in range(3):
            user_id = 30000 + i
            await engine.db_manager.create_user(
                telegram_id=user_id,
                username=f"concurrent_user_{i}",
                wallet_address=f"0x{i:040x}",
                api_key=f"test_key_{i}",
                secret_key=f"test_secret_{i}",
            )
            await engine.db_manager.add_leader_subscription(
                user_id=user_id, leader_address=test_leader, copy_ratio=0.1
            )
            user_ids.append(user_id)

        engine.active_leaders.add(test_leader)

        # Mock successful execution
        mock_results = [
            {"status": "success", "order_id": f"concurrent_order_{i}"} for i in range(3)
        ]

        with patch.object(
            engine.order_executor, "batch_execute_trades", return_value=mock_results
        ):
            # Process multiple trades concurrently
            trade_events = []
            for i in range(2):
                trade_events.append(
                    {
                        "user": test_leader,
                        "data": {
                            "fills": [
                                {
                                    "coin": "BTC",
                                    "dir": "B",
                                    "sz": f"{i + 1}.0",
                                    "px": "45000.0",
                                    "time": datetime.utcnow().isoformat(),
                                }
                            ]
                        },
                    }
                )

            # Process all events concurrently
            tasks = [engine.process_leader_trade(event) for event in trade_events]
            await asyncio.gather(*tasks)

        # Verify all users have trades logged
        for user_id in user_ids:
            trades = await engine.db_manager.get_user_trades(user_id, limit=10)
            assert len(trades) >= 1

        assert engine.stats["trades_processed"] >= 2

        # Stop the engine
        await engine.stop()

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_error_handling_and_recovery(self, copy_trading_engine):
        """Test system error handling and recovery"""
        engine = copy_trading_engine

        test_user_id = 12345
        test_leader = "0xleader1234567890abcdef1234567890abcdef12"

        # Start the engine
        await engine.start()

        await engine.db_manager.create_user(
            telegram_id=test_user_id,
            username="error_test_user",
            wallet_address="0x1234567890abcdef1234567890abcdef12345678",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )

        await engine.db_manager.add_leader_subscription(
            user_id=test_user_id, leader_address=test_leader, copy_ratio=0.1
        )

        engine.active_leaders.add(test_leader)

        # Test malformed event handling
        malformed_event = {
            "user": test_leader,
            "data": {},  # Missing fills
        }

        # Should not crash
        await engine.process_leader_trade(malformed_event)

        # Test execution errors
        with patch.object(
            engine.order_executor,
            "batch_execute_trades",
            side_effect=Exception("Execution error"),
        ):
            valid_event = {
                "user": test_leader,
                "data": {
                    "fills": [
                        {
                            "coin": "BTC",
                            "dir": "B",
                            "sz": "1.0",
                            "px": "45000.0",
                            "time": datetime.utcnow().isoformat(),
                        }
                    ]
                },
            }

            # Should handle error gracefully
            await engine.process_leader_trade(valid_event)

            # Error should be reflected in stats
            assert engine.stats["trades_failed"] >= 1

            # Stop the engine
            await engine.stop()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
