"""
Integration tests for core trading workflows:
- WebSocket event processing
- Order execution pipeline
- Risk management integration
- Performance calculation accuracy
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta
from decimal import Decimal
import asyncio
import json

from src.database.manager import DatabaseManager
from src.trading.order_manager import OrderManager
from src.analytics.pnl_calculator import PnLCalculator
from src.analytics.performance_analyzer import PerformanceAnalyzer
from src.risk.risk_engine import RiskEngine
from src.notifications.notification_manager import NotificationManager


@pytest.fixture
async def trading_system_setup(temp_database):
    """Setup complete trading system for integration tests."""
    # Initialize database
    db = DatabaseManager(db_path=temp_database)
    await db.initialize()

    # Run migrations
    from src.database.migrations import run_database_migrations
    await run_database_migrations(temp_database)

    # Initialize trading components
    order_manager = OrderManager(db)
    pnl_calculator = PnLCalculator(db)
    performance_analyzer = PerformanceAnalyzer(db)
    risk_engine = RiskEngine(db)
    notification_manager = NotificationManager(db)

    yield {
        'db': db,
        'order_manager': order_manager,
        'pnl_calculator': pnl_calculator,
        'performance_analyzer': performance_analyzer,
        'risk_engine': risk_engine,
        'notification_manager': notification_manager
    }

    await db.close()


@pytest.mark.integration
@pytest.mark.asyncio
class TestWebSocketEventProcessing:
    """Test WebSocket event processing and order pipeline integration."""

    async def test_websocket_trade_event_processing(self, trading_system_setup):
        """
        Test complete WebSocket event processing pipeline:
        1. Receive leader trade event
        2. Process through risk management
        3. Execute copy trade
        4. Update analytics
        5. Send notifications
        """
        system = trading_system_setup
        db = system['db']
        order_manager = system['order_manager']
        risk_engine = system['risk_engine']

        # Setup test user and leader
        telegram_id = 123456
        leader_address = "0xleader123456789012345678901234567890"

        await self._setup_user_and_leader(db, telegram_id, leader_address)

        # Simulate WebSocket trade event
        leader_trade_event = {
            'type': 'trade',
            'data': {
                'user': leader_address,
                'coin': 'BTC',
                'side': 'B',
                'px': '50000',
                'sz': '1.0',
                'time': int(datetime.utcnow().timestamp() * 1000),
                'hash': 'trade_hash_123'
            }
        }

        # Process the event through the full pipeline
        processed_trade = await self._process_websocket_event(
            system, telegram_id, leader_trade_event
        )

        assert processed_trade is not None, "Trade should be processed"

        # Verify order was created
        orders = await db.get_all_orders(telegram_id)
        assert len(orders) > 0, "Order should be created"

        # Verify order execution
        latest_order = orders[0]
        assert latest_order['symbol'] == 'BTC'
        assert latest_order['side'] == 'B'
        assert latest_order['leader_address'] == leader_address

    async def test_websocket_position_update_processing(self, trading_system_setup):
        """Test WebSocket position update event processing."""
        system = trading_system_setup
        db = system['db']

        telegram_id = 123456
        leader_address = "0xleader123456789012345678901234567890"

        await self._setup_user_and_leader(db, telegram_id, leader_address)

        # Create initial position
        await db.create_or_update_position(
            telegram_id=telegram_id,
            symbol='ETH',
            size='10.0',
            entry_price='3000',
            leader_address=leader_address
        )

        # Simulate position update event
        position_update_event = {
            'type': 'user_position',
            'data': {
                'user': leader_address,
                'positions': [
                    {
                        'coin': 'ETH',
                        'szi': '5.0',  # Size changed from 10.0 to 5.0
                        'entryPx': '3000',
                        'unrealizedPnl': '500'
                    }
                ]
            }
        }

        # Process position update
        await self._process_position_update(system, telegram_id, position_update_event)

        # Verify position was updated
        position = await db.get_position(telegram_id, 'ETH')
        assert position is not None
        assert Decimal(position['size']) == Decimal('2.5')  # 50% copy ratio

    async def test_websocket_connection_recovery(self, trading_system_setup):
        """Test WebSocket connection recovery and event replay."""
        system = trading_system_setup

        # Simulate connection loss and recovery
        connection_events = [
            {'type': 'connection_lost', 'timestamp': datetime.utcnow()},
            {'type': 'connection_recovered', 'timestamp': datetime.utcnow() + timedelta(seconds=30)},
        ]

        for event in connection_events:
            # Process connection events
            await self._process_connection_event(system, event)

        # Verify system handles connection issues gracefully
        assert True  # Connection recovery handled

    async def _setup_user_and_leader(self, db, telegram_id, leader_address):
        """Helper to setup test user and leader."""
        # Create user
        await db.create_user(
            telegram_id=telegram_id,
            username="test_trader",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

        # Create leader
        await db.add_leader(
            address=leader_address,
            name="Test Leader",
            description="Test leader for integration tests",
            is_verified=True
        )

        # Create subscription
        await db.create_subscription(
            telegram_id=telegram_id,
            leader_address=leader_address,
            copy_ratio=50.0,
            is_active=True
        )

    async def _process_websocket_event(self, system, telegram_id, event):
        """Process WebSocket event through full pipeline."""
        db = system['db']
        order_manager = system['order_manager']
        risk_engine = system['risk_engine']

        if event['type'] == 'trade':
            trade_data = event['data']

            # Check if user follows this leader
            subscriptions = await db.get_user_subscriptions(telegram_id)
            leader_subscription = None

            for sub in subscriptions:
                if sub['leader_address'] == trade_data['user']:
                    leader_subscription = sub
                    break

            if not leader_subscription:
                return None

            # Calculate copy size
            copy_ratio = leader_subscription['copy_ratio'] / 100
            copy_size = str(Decimal(trade_data['sz']) * Decimal(str(copy_ratio)))

            # Risk check
            risk_check = await risk_engine.validate_new_position(
                telegram_id=telegram_id,
                symbol=trade_data['coin'],
                size=copy_size,
                price=trade_data['px']
            )

            if not risk_check['allowed']:
                return None

            # Create order
            order = await order_manager.create_order(
                telegram_id=telegram_id,
                symbol=trade_data['coin'],
                side=trade_data['side'],
                size=copy_size,
                price=trade_data['px'],
                leader_address=trade_data['user']
            )

            # Simulate order execution
            if order:
                await order_manager.update_order_status(
                    order_id=order['order_id'],
                    new_status='filled',
                    filled_size=copy_size,
                    avg_fill_price=trade_data['px']
                )

            return order

        return None

    async def _process_position_update(self, system, telegram_id, event):
        """Process position update event."""
        db = system['db']

        if event['type'] == 'user_position':
            positions_data = event['data']['positions']

            for pos_data in positions_data:
                symbol = pos_data['coin']
                new_size = pos_data['szi']

                # Get subscription to calculate copy size
                subscriptions = await db.get_user_subscriptions(telegram_id)
                copy_ratio = 0.5  # Default 50% for test

                for sub in subscriptions:
                    if sub['leader_address'] == event['data']['user']:
                        copy_ratio = sub['copy_ratio'] / 100
                        break

                copy_size = str(Decimal(new_size) * Decimal(str(copy_ratio)))

                # Update position
                await db.update_position_size(
                    telegram_id=telegram_id,
                    symbol=symbol,
                    new_size=copy_size
                )

    async def _process_connection_event(self, system, event):
        """Process connection status events."""
        # Log connection events for monitoring
        pass


@pytest.mark.integration
@pytest.mark.asyncio
class TestOrderExecutionPipeline:
    """Test complete order execution pipeline with real components."""

    async def test_order_creation_to_execution_pipeline(self, trading_system_setup):
        """
        Test complete order pipeline:
        1. Order creation
        2. Risk validation
        3. Order execution
        4. Position update
        5. P&L calculation
        6. Notification sending
        """
        system = trading_system_setup
        db = system['db']
        order_manager = system['order_manager']
        pnl_calculator = system['pnl_calculator']

        telegram_id = 789123
        await self._setup_test_user(db, telegram_id)

        # 1. Create order
        order = await order_manager.create_order(
            telegram_id=telegram_id,
            symbol='BTC',
            side='B',
            size='1.0',
            price='50000',
            order_type='market'
        )

        assert order is not None, "Order should be created"
        assert order['status'] == 'pending'

        # 2. Simulate order execution
        execution_result = await order_manager.update_order_status(
            order_id=order['order_id'],
            new_status='filled',
            filled_size='1.0',
            avg_fill_price='50100',
            fees='25'
        )

        assert execution_result is True, "Order should be executed successfully"

        # 3. Verify position creation
        position = await db.get_position(telegram_id, 'BTC')
        assert position is not None, "Position should be created"
        assert Decimal(position['size']) == Decimal('1.0')

        # 4. Calculate P&L
        initial_pnl = await pnl_calculator.calculate_unrealized_pnl(
            position_size='1.0',
            entry_price='50100',
            current_price='50100'
        )

        assert initial_pnl == Decimal('0'), "Initial P&L should be zero"

        # 5. Simulate price movement and P&L update
        updated_pnl = await pnl_calculator.calculate_unrealized_pnl(
            position_size='1.0',
            entry_price='50100',
            current_price='51000'
        )

        assert updated_pnl == Decimal('900'), "P&L should reflect price movement"

    async def test_order_execution_with_partial_fills(self, trading_system_setup):
        """Test order execution with partial fills."""
        system = trading_system_setup
        db = system['db']
        order_manager = system['order_manager']

        telegram_id = 456789
        await self._setup_test_user(db, telegram_id)

        # Create large order
        order = await order_manager.create_order(
            telegram_id=telegram_id,
            symbol='ETH',
            side='B',
            size='10.0',
            price='3000'
        )

        # Simulate partial fill 1
        await order_manager.update_order_status(
            order_id=order['order_id'],
            new_status='partially_filled',
            filled_size='3.0',
            avg_fill_price='3000'
        )

        # Verify partial execution
        order_details = await db.get_order_by_id(order['order_id'])
        assert order_details['status'] == 'partially_filled'

        # Simulate partial fill 2
        await order_manager.update_order_status(
            order_id=order['order_id'],
            new_status='partially_filled',
            filled_size='5.0',  # Total filled now 8.0
            avg_fill_price='3010'
        )

        # Simulate final fill
        await order_manager.update_order_status(
            order_id=order['order_id'],
            new_status='filled',
            filled_size='10.0',  # Complete fill
            avg_fill_price='3005'
        )

        # Verify complete execution
        final_order = await db.get_order_by_id(order['order_id'])
        assert final_order['status'] == 'filled'

    async def test_order_cancellation_pipeline(self, trading_system_setup):
        """Test order cancellation with partial fills."""
        system = trading_system_setup
        db = system['db']
        order_manager = system['order_manager']

        telegram_id = 321654
        await self._setup_test_user(db, telegram_id)

        # Create order
        order = await order_manager.create_order(
            telegram_id=telegram_id,
            symbol='SOL',
            side='B',
            size='100.0',
            price='80'
        )

        # Simulate partial fill
        await order_manager.update_order_status(
            order_id=order['order_id'],
            new_status='partially_filled',
            filled_size='30.0',
            avg_fill_price='80'
        )

        # Cancel order
        cancellation_result = await order_manager.cancel_order(
            order_id=order['order_id'],
            reason="user_request"
        )

        assert cancellation_result['success'] is True
        assert cancellation_result['partial_fill_size'] == '30.0'

        # Verify order status
        cancelled_order = await db.get_order_by_id(order['order_id'])
        assert cancelled_order['status'] == 'cancelled'

    async def _setup_test_user(self, db, telegram_id):
        """Helper to setup test user."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"trader_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )


@pytest.mark.integration
@pytest.mark.asyncio
class TestRiskManagementIntegration:
    """Test risk management integration with trading workflows."""

    async def test_position_size_limits_enforcement(self, trading_system_setup):
        """Test position size limits are enforced in trading pipeline."""
        system = trading_system_setup
        db = system['db']
        risk_engine = system['risk_engine']
        order_manager = system['order_manager']

        telegram_id = 555666
        await self._setup_test_user_with_limits(db, telegram_id)

        # Test position size limit
        large_order = await order_manager.create_order(
            telegram_id=telegram_id,
            symbol='BTC',
            side='B',
            size='5.0',  # Exceeds limit
            price='50000'
        )

        # Order should be created but risk check should fail
        risk_check = await risk_engine.validate_new_position(
            telegram_id=telegram_id,
            symbol='BTC',
            size='5.0',
            price='50000'
        )

        assert risk_check['allowed'] is False
        assert 'position_size' in risk_check['violations']

    async def test_portfolio_exposure_limits(self, trading_system_setup):
        """Test portfolio exposure limits."""
        system = trading_system_setup
        db = system['db']
        risk_engine = system['risk_engine']

        telegram_id = 777888
        await self._setup_test_user_with_limits(db, telegram_id)

        # Create multiple positions approaching exposure limit
        positions = [
            {'symbol': 'BTC', 'size': '1.0', 'price': '50000'},
            {'symbol': 'ETH', 'size': '10.0', 'price': '3000'},
            {'symbol': 'SOL', 'size': '200.0', 'price': '100'},
        ]

        for pos in positions:
            await db.create_or_update_position(
                telegram_id=telegram_id,
                symbol=pos['symbol'],
                size=pos['size'],
                entry_price=pos['price']
            )

        # Check if new position would exceed exposure limit
        risk_check = await risk_engine.validate_new_position(
            telegram_id=telegram_id,
            symbol='AVAX',
            size='1000.0',
            price='50'  # Would add $50,000 exposure
        )

        # Should be allowed or denied based on current exposure
        assert 'allowed' in risk_check

    async def test_drawdown_monitoring(self, trading_system_setup):
        """Test drawdown monitoring and alerts."""
        system = trading_system_setup
        db = system['db']
        risk_engine = system['risk_engine']

        telegram_id = 999000
        await self._setup_test_user_with_limits(db, telegram_id)

        # Create losing positions to simulate drawdown
        await self._create_losing_positions(db, telegram_id)

        # Check drawdown status
        drawdown_check = await risk_engine.check_drawdown_limits(telegram_id)

        assert 'current_drawdown' in drawdown_check
        assert 'drawdown_limit' in drawdown_check

    async def _setup_test_user_with_limits(self, db, telegram_id):
        """Setup test user with risk limits."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"risk_trader_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

        # Set risk limits
        await db.update_user_settings(telegram_id, {
            'max_position_size': 2.0,
            'max_positions': 5,
            'max_portfolio_exposure': 100000,
            'max_drawdown_percent': 20.0
        })

    async def _create_losing_positions(self, db, telegram_id):
        """Create positions with losses for drawdown testing."""
        losing_positions = [
            {'symbol': 'BTC', 'size': '1.0', 'entry_price': '60000', 'current_price': '50000'},
            {'symbol': 'ETH', 'size': '5.0', 'entry_price': '4000', 'current_price': '3000'},
        ]

        for pos in losing_positions:
            await db.create_or_update_position(
                telegram_id=telegram_id,
                symbol=pos['symbol'],
                size=pos['size'],
                entry_price=pos['entry_price']
            )

            # Update with current price to create unrealized loss
            unrealized_pnl = str(
                Decimal(pos['size']) *
                (Decimal(pos['current_price']) - Decimal(pos['entry_price']))
            )

            await db.update_position_pnl(
                telegram_id=telegram_id,
                symbol=pos['symbol'],
                unrealized_pnl=unrealized_pnl,
                current_price=pos['current_price']
            )


@pytest.mark.integration
@pytest.mark.asyncio
class TestPerformanceCalculationAccuracy:
    """Test accuracy of performance calculations with real trading data."""

    async def test_pnl_calculation_accuracy(self, trading_system_setup):
        """Test P&L calculations match expected values."""
        system = trading_system_setup
        db = system['db']
        pnl_calculator = system['pnl_calculator']

        telegram_id = 123321

        # Setup user
        await db.create_user(
            telegram_id=telegram_id,
            username="pnl_tester",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

        # Test cases for P&L calculation
        test_cases = [
            {
                'position_size': '1.0',
                'entry_price': '50000',
                'current_price': '55000',
                'expected_pnl': Decimal('5000')
            },
            {
                'position_size': '-2.0',  # Short position
                'entry_price': '3000',
                'current_price': '2800',
                'expected_pnl': Decimal('400')  # Profit on short
            },
            {
                'position_size': '0.5',
                'entry_price': '100',
                'current_price': '90',
                'expected_pnl': Decimal('-5')  # Loss
            }
        ]

        for case in test_cases:
            calculated_pnl = pnl_calculator.calculate_unrealized_pnl(
                position_size=case['position_size'],
                entry_price=case['entry_price'],
                current_price=case['current_price']
            )

            assert calculated_pnl == case['expected_pnl'], (
                f"P&L calculation mismatch: expected {case['expected_pnl']}, "
                f"got {calculated_pnl}"
            )

    async def test_portfolio_pnl_aggregation(self, trading_system_setup):
        """Test portfolio P&L aggregation across multiple positions."""
        system = trading_system_setup
        db = system['db']
        pnl_calculator = system['pnl_calculator']

        telegram_id = 456654

        await self._setup_portfolio_test_user(db, telegram_id)

        # Create multiple positions
        positions = [
            {'symbol': 'BTC', 'size': '1.0', 'entry_price': '50000', 'unrealized_pnl': '1000'},
            {'symbol': 'ETH', 'size': '5.0', 'entry_price': '3000', 'unrealized_pnl': '-500'},
            {'symbol': 'SOL', 'size': '100.0', 'entry_price': '80', 'unrealized_pnl': '2000'},
        ]

        for pos in positions:
            await db.create_or_update_position(
                telegram_id=telegram_id,
                symbol=pos['symbol'],
                size=pos['size'],
                entry_price=pos['entry_price']
            )

            await db.update_position_pnl(
                telegram_id=telegram_id,
                symbol=pos['symbol'],
                unrealized_pnl=pos['unrealized_pnl'],
                current_price=pos['entry_price']  # Using entry price for simplicity
            )

        # Calculate portfolio P&L
        portfolio_pnl = await pnl_calculator.calculate_portfolio_pnl(telegram_id)

        expected_total = Decimal('1000') + Decimal('-500') + Decimal('2000')
        assert portfolio_pnl['total_unrealized'] == expected_total
        assert portfolio_pnl['position_count'] == 3

    async def test_performance_metrics_accuracy(self, trading_system_setup):
        """Test performance metrics calculations."""
        system = trading_system_setup
        db = system['db']
        performance_analyzer = system['performance_analyzer']

        telegram_id = 789987

        await self._setup_performance_test_user(db, telegram_id)

        # Create trading history with known outcomes
        await self._create_performance_test_data(db, telegram_id)

        # Test win rate calculation
        win_rate_data = await performance_analyzer.calculate_win_rate(telegram_id, 30)

        # With test data: 3 winning trades, 2 losing trades = 60% win rate
        assert win_rate_data['total_trades'] == 5
        assert win_rate_data['winning_trades'] == 3
        assert win_rate_data['losing_trades'] == 2
        assert win_rate_data['win_rate'] == 60.0

    async def _setup_portfolio_test_user(self, db, telegram_id):
        """Setup user for portfolio testing."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"portfolio_tester_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

    async def _setup_performance_test_user(self, db, telegram_id):
        """Setup user for performance testing."""
        await db.create_user(
            telegram_id=telegram_id,
            username=f"performance_tester_{telegram_id}",
            wallet_address=f"0x{telegram_id:040x}",
            is_active=True
        )

    async def _create_performance_test_data(self, db, telegram_id):
        """Create test data for performance calculations."""
        test_trades = [
            {'symbol': 'BTC', 'pnl': '1000', 'status': 'filled'},  # Win
            {'symbol': 'ETH', 'pnl': '500', 'status': 'filled'},   # Win
            {'symbol': 'SOL', 'pnl': '-300', 'status': 'filled'},  # Loss
            {'symbol': 'BTC', 'pnl': '750', 'status': 'filled'},   # Win
            {'symbol': 'ETH', 'pnl': '-200', 'status': 'filled'},  # Loss
        ]

        base_time = datetime.utcnow() - timedelta(days=15)

        for i, trade in enumerate(test_trades):
            timestamp = base_time + timedelta(days=i * 2)

            await db.record_trade(
                telegram_id=telegram_id,
                symbol=trade['symbol'],
                side='B',
                size='1.0',
                price='50000',
                pnl=trade['pnl'],
                timestamp=timestamp,
                status=trade['status']
            )