"""
End-to-end tests for the complete copy trading engine
"""
import pytest
import asyncio
import os
import tempfile
from datetime import datetime
from dotenv import load_dotenv
from unittest.mock import patch, AsyncMock

from src.core.copy_trading_engine import CopyTradingEngine

# Load environment variables
load_dotenv()


class TestCopyTradingEngineE2E:
    """End-to-end tests for the complete copy trading system"""

    @pytest.fixture
    async def temp_config(self):
        """Create temporary configuration for testing"""
        # Create temporary database
        temp_db = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
        temp_db.close()

        # Set encryption key
        os.environ['ENCRYPTION_KEY'] = 'dGVzdF9lbmNyeXB0aW9uX2tleV8zMl9ieXRlc19sb25n'

        config = {
            'testnet': True,
            'database_path': temp_db.name,
            'hyperliquid_api_key': os.getenv('HYPERLIQUID_API_KEY', 'test_key'),
            'hyperliquid_secret_key': os.getenv('HYPERLIQUID_SECRET_KEY', 'test_secret'),
            'websocket_url': os.getenv('HYPERLIQUID_WS_URL', 'wss://api.hyperliquid-testnet.xyz/ws'),
            'rate_limit_rps': 8,
            'max_concurrent_trades': 5,
            'telegram_bot_token': None,  # No Telegram for E2E tests
        }

        yield config

        # Cleanup
        os.unlink(temp_db.name)

    @pytest.fixture
    async def copy_trading_engine(self, temp_config):
        """Create and initialize copy trading engine"""
        engine = CopyTradingEngine(temp_config)

        # Skip API key requirements for testing if they're not available
        if not temp_config['hyperliquid_api_key'] or temp_config['hyperliquid_api_key'] == 'test_key':
            pytest.skip("Real API credentials not available for E2E testing")

        try:
            await engine.initialize()
        except RuntimeError as e:
            if "Failed to connect to Hyperliquid API" in str(e):
                pytest.skip("Cannot connect to Hyperliquid testnet")
            raise

        yield engine

        # Cleanup
        if engine.running:
            await engine.stop()

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_engine_initialization(self, temp_config):
        """Test complete engine initialization process"""
        engine = CopyTradingEngine(temp_config)

        # Mock API connection for testing
        with patch.object(engine.hyperliquid_client, 'test_connection', return_value=True):
            await engine.initialize()

        # Verify all components are initialized
        assert engine.db_manager is not None
        assert engine.hyperliquid_client is not None
        assert engine.order_executor is not None
        assert engine.ws_manager is not None
        assert engine.health_monitor is not None
        assert engine.metrics_collector is not None

        # Verify database is initialized
        user = await engine.db_manager.get_user_by_telegram_id(99999)
        # Should return None for non-existent user without error
        assert user is None

        await engine.stop()

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_user_and_leader_management(self, copy_trading_engine):
        """Test complete user and leader management workflow"""
        engine = copy_trading_engine

        test_user_id = 12345
        test_wallet = "0x1234567890abcdef1234567890abcdef12345678"
        test_leader = "0xleader1234567890abcdef1234567890abcdef12"

        # Create test user
        result = await engine.db_manager.create_user(
            telegram_id=test_user_id,
            username="e2e_test_user",
            wallet_address=test_wallet,
            api_key="test_api_key",
            secret_key="test_secret_key"
        )
        assert result is True

        # Add leader using engine method
        with patch.object(engine.ws_manager, 'subscribe_to_leader') as mock_subscribe:
            mock_subscribe.return_value = True

            result = await engine.add_leader(test_leader, test_user_id)
            assert result is True

            # Verify leader was added to active leaders
            assert test_leader in engine.active_leaders

            # Verify subscription was called
            mock_subscribe.assert_called_once_with(test_leader)

        # Verify database state
        followers = await engine.db_manager.get_leader_followers(test_leader)
        assert len(followers) == 1
        assert followers[0]['user_id'] == test_user_id

        # Remove leader
        with patch.object(engine.ws_manager, 'unsubscribe_from_leader') as mock_unsubscribe:
            mock_unsubscribe.return_value = True

            result = await engine.remove_leader(test_leader, test_user_id)
            assert result is True

            # Verify leader was removed from active leaders
            assert test_leader not in engine.active_leaders

            # Verify unsubscription was called
            mock_unsubscribe.assert_called_once_with(test_leader)

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_trade_processing_workflow(self, copy_trading_engine):
        """Test complete trade processing from leader event to execution"""
        engine = copy_trading_engine

        # Setup test user and leader
        test_user_id = 12345
        test_wallet = "0x1234567890abcdef1234567890abcdef12345678"
        test_leader = "0xleader1234567890abcdef1234567890abcdef12"

        await engine.db_manager.create_user(
            telegram_id=test_user_id,
            username="trade_test_user",
            wallet_address=test_wallet,
            api_key="test_api_key",
            secret_key="test_secret_key"
        )

        await engine.db_manager.add_leader_subscription(
            user_id=test_user_id,
            leader_address=test_leader,
            copy_ratio=0.1
        )

        engine.active_leaders.add(test_leader)

        # Mock successful order execution
        mock_execution_results = [{
            "status": "success",
            "order_id": "test_order_123",
            "executed_size": "0.1",
            "execution_time_ms": 150
        }]

        with patch.object(engine.order_executor, 'batch_execute_trades',
                         return_value=mock_execution_results) as mock_execute:

            # Simulate leader trade event
            trade_event = {
                'user': test_leader,
                'data': {
                    'fills': [{
                        'coin': 'BTC',
                        'dir': 'B',  # Buy
                        'sz': '1.0',
                        'px': '45000.0',
                        'time': datetime.utcnow().isoformat()
                    }]
                }
            }

            # Process the trade
            await engine.process_leader_trade(trade_event)

            # Verify batch execution was called
            assert mock_execute.called
            call_args = mock_execute.call_args[0][0]  # First argument (batch_trades)
            assert len(call_args) == 1

            batch_trade = call_args[0]
            assert batch_trade['user_id'] == test_user_id
            assert batch_trade['copy_ratio'] == 0.1
            assert batch_trade['original_trade']['coin'] == 'BTC'
            assert batch_trade['original_trade']['side'] == 'B'

        # Verify trade was logged in database
        trades = await engine.db_manager.get_user_trades(test_user_id, limit=1)
        assert len(trades) == 1

        logged_trade = trades[0]
        assert logged_trade['status'] == 'success'
        assert 'BTC' in logged_trade['original_trade']

        # Verify engine stats were updated
        assert engine.stats['trades_processed'] >= 1
        assert engine.stats['trades_executed'] >= 1

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_multiple_followers_processing(self, copy_trading_engine):
        """Test processing trades for multiple followers of the same leader"""
        engine = copy_trading_engine

        test_leader = "0xleader1234567890abcdef1234567890abcdef12"
        followers = []

        # Create multiple followers
        for i in range(3):
            user_id = 20000 + i
            wallet = f"0x{i:040x}"

            await engine.db_manager.create_user(
                telegram_id=user_id,
                username=f"follower_{i}",
                wallet_address=wallet,
                api_key=f"test_api_key_{i}",
                secret_key=f"test_secret_key_{i}"
            )

            await engine.db_manager.add_leader_subscription(
                user_id=user_id,
                leader_address=test_leader,
                copy_ratio=0.1 * (i + 1)  # Different copy ratios
            )

            followers.append(user_id)

        engine.active_leaders.add(test_leader)

        # Mock successful execution for all followers
        mock_results = [
            {"status": "success", "order_id": f"order_{i}", "executed_size": f"{0.1 * (i + 1):.1f}"}
            for i in range(3)
        ]

        with patch.object(engine.order_executor, 'batch_execute_trades',
                         return_value=mock_results) as mock_execute:

            # Simulate leader trade
            trade_event = {
                'user': test_leader,
                'data': {
                    'fills': [{
                        'coin': 'ETH',
                        'dir': 'S',  # Sell
                        'sz': '5.0',
                        'px': '3000.0',
                        'time': datetime.utcnow().isoformat()
                    }]
                }
            }

            await engine.process_leader_trade(trade_event)

            # Verify all followers were processed
            call_args = mock_execute.call_args[0][0]
            assert len(call_args) == 3

            # Verify different copy ratios
            for i, trade in enumerate(call_args):
                expected_ratio = 0.1 * (i + 1)
                assert trade['copy_ratio'] == expected_ratio
                assert trade['user_id'] == 20000 + i

        # Verify all trades were logged
        for i, user_id in enumerate(followers):
            trades = await engine.db_manager.get_user_trades(user_id, limit=1)
            assert len(trades) == 1
            assert trades[0]['status'] == 'success'

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_risk_management_integration(self, copy_trading_engine):
        """Test risk management blocks invalid trades"""
        engine = copy_trading_engine

        test_user_id = 12345
        test_leader = "0xleader1234567890abcdef1234567890abcdef12"

        await engine.db_manager.create_user(
            telegram_id=test_user_id,
            username="risk_test_user",
            wallet_address="0x1234567890abcdef1234567890abcdef12345678",
            api_key="test_api_key",
            secret_key="test_secret_key"
        )

        await engine.db_manager.add_leader_subscription(
            user_id=test_user_id,
            leader_address=test_leader,
            copy_ratio=0.5  # High ratio to potentially trigger risk limits
        )

        engine.active_leaders.add(test_leader)

        # Mock risk rejection
        mock_results = [{
            "status": "risk_rejected",
            "error": "Asset not allowed"
        }]

        with patch.object(engine.order_executor, 'batch_execute_trades',
                         return_value=mock_results):

            # Simulate trade with invalid asset
            trade_event = {
                'user': test_leader,
                'data': {
                    'fills': [{
                        'coin': 'SCAMCOIN',  # Not in allowed assets
                        'dir': 'B',
                        'sz': '1000.0',  # Large size
                        'px': '0.001',
                        'time': datetime.utcnow().isoformat()
                    }]
                }
            }

            await engine.process_leader_trade(trade_event)

        # Verify trade was logged as failed
        trades = await engine.db_manager.get_user_trades(test_user_id, limit=1)
        assert len(trades) == 1
        assert trades[0]['status'] == 'failed'

        # Verify stats show failure
        assert engine.stats['trades_failed'] >= 1

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_engine_monitoring_and_health_checks(self, copy_trading_engine):
        """Test monitoring and health check functionality"""
        engine = copy_trading_engine

        # Test engine status
        status = engine.get_engine_status()

        assert 'running' in status
        assert 'uptime_seconds' in status
        assert 'active_leaders' in status
        assert 'trades_processed' in status
        assert 'websocket_status' in status
        assert 'health_monitor_status' in status

        # Test health monitor
        health_status = engine.health_monitor.get_health_status()
        assert 'overall_healthy' in health_status
        assert 'checks' in health_status

        # Test metrics collection
        metrics_summary = engine.metrics_collector.get_all_metrics_summary()
        assert isinstance(metrics_summary, dict)

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_concurrent_trade_processing(self, copy_trading_engine):
        """Test concurrent processing of multiple trade events"""
        engine = copy_trading_engine

        test_leader = "0xleader1234567890abcdef1234567890abcdef12"

        # Create multiple users
        user_ids = []
        for i in range(5):
            user_id = 30000 + i
            await engine.db_manager.create_user(
                telegram_id=user_id,
                username=f"concurrent_user_{i}",
                wallet_address=f"0x{i:040x}",
                api_key=f"test_key_{i}",
                secret_key=f"test_secret_{i}"
            )

            await engine.db_manager.add_leader_subscription(
                user_id=user_id,
                leader_address=test_leader,
                copy_ratio=0.1
            )
            user_ids.append(user_id)

        engine.active_leaders.add(test_leader)

        # Mock successful execution for all users
        mock_results = [
            {"status": "success", "order_id": f"concurrent_order_{i}"}
            for i in range(5)
        ]

        with patch.object(engine.order_executor, 'batch_execute_trades',
                         return_value=mock_results):

            # Process multiple trades concurrently
            trade_events = []
            for i in range(3):
                trade_events.append({
                    'user': test_leader,
                    'data': {
                        'fills': [{
                            'coin': 'BTC',
                            'dir': 'B',
                            'sz': f'{i + 1}.0',
                            'px': '45000.0',
                            'time': datetime.utcnow().isoformat()
                        }]
                    }
                })

            # Process all events concurrently
            tasks = [engine.process_leader_trade(event) for event in trade_events]
            await asyncio.gather(*tasks)

        # Verify all users have trades logged
        for user_id in user_ids:
            trades = await engine.db_manager.get_user_trades(user_id, limit=10)
            assert len(trades) >= 1  # Should have at least one trade

        # Verify stats reflect concurrent processing
        assert engine.stats['trades_processed'] >= 3

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_engine_startup_and_shutdown(self, temp_config):
        """Test complete engine startup and shutdown cycle"""
        engine = CopyTradingEngine(temp_config)

        # Mock API connection
        with patch.object(engine.hyperliquid_client, 'test_connection', return_value=True):
            await engine.initialize()

        assert engine.db_manager is not None
        assert engine.hyperliquid_client is not None

        # Mock WebSocket connection for startup
        with patch.object(engine.ws_manager, 'connect'), \
             patch.object(engine.ws_manager, 'start_monitoring'):

            # Test startup in background (don't wait for completion)
            startup_task = asyncio.create_task(engine.start())

            # Give it a moment to start
            await asyncio.sleep(0.1)
            assert engine.running is True

            # Test shutdown
            await engine.stop()
            assert engine.running is False

            # Cancel the startup task
            startup_task.cancel()

            try:
                await startup_task
            except asyncio.CancelledError:
                pass  # Expected when cancelling

    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_error_handling_and_recovery(self, copy_trading_engine):
        """Test error handling and recovery in various scenarios"""
        engine = copy_trading_engine

        test_user_id = 12345
        test_leader = "0xleader1234567890abcdef1234567890abcdef12"

        await engine.db_manager.create_user(
            telegram_id=test_user_id,
            username="error_test_user",
            wallet_address="0x1234567890abcdef1234567890abcdef12345678",
            api_key="test_api_key",
            secret_key="test_secret_key"
        )

        await engine.db_manager.add_leader_subscription(
            user_id=test_user_id,
            leader_address=test_leader,
            copy_ratio=0.1
        )

        engine.active_leaders.add(test_leader)

        # Test handling of malformed trade event
        malformed_event = {
            'user': test_leader,
            'data': {}  # Missing fills
        }

        # Should not crash
        await engine.process_leader_trade(malformed_event)

        # Test handling of execution errors
        with patch.object(engine.order_executor, 'batch_execute_trades',
                         side_effect=Exception("Execution error")):

            valid_event = {
                'user': test_leader,
                'data': {
                    'fills': [{
                        'coin': 'BTC',
                        'dir': 'B',
                        'sz': '1.0',
                        'px': '45000.0',
                        'time': datetime.utcnow().isoformat()
                    }]
                }
            }

            # Should handle error gracefully
            await engine.process_leader_trade(valid_event)

            # Error should be reflected in stats
            assert engine.stats['trades_failed'] >= 1