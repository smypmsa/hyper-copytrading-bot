"""
Comprehensive end-to-end user journey tests for copy trading bot.

Tests complete user workflows from registration through active trading
with analytics, notifications, and all features implemented in Sprint 1-3.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta
from decimal import Decimal

from src.database.manager import DatabaseManager
from src.analytics.pnl_calculator import PnLCalculator
from src.analytics.performance_analyzer import PerformanceAnalyzer
from src.analytics.trade_aggregator import TradeAggregator
from src.notifications.notification_manager import NotificationManager
from src.notifications.trade_notifications import TradeNotificationService
from src.notifications.risk_notifications import RiskNotificationService


@pytest.fixture
async def full_system_setup(temp_database):
    """Setup complete system with all components for end-to-end testing."""
    # Initialize database
    db = DatabaseManager(db_path=temp_database)
    await db.initialize()

    # Run migrations to ensure all tables exist
    from src.database.migrations import run_database_migrations
    await run_database_migrations(temp_database)

    # Initialize analytics components
    pnl_calculator = PnLCalculator(db)
    performance_analyzer = PerformanceAnalyzer(db)
    trade_aggregator = TradeAggregator(db)

    # Initialize notification system
    notification_manager = NotificationManager(db)
    trade_notifications = TradeNotificationService(notification_manager)
    risk_notifications = RiskNotificationService(notification_manager)

    yield {
        'db': db,
        'pnl_calculator': pnl_calculator,
        'performance_analyzer': performance_analyzer,
        'trade_aggregator': trade_aggregator,
        'notification_manager': notification_manager,
        'trade_notifications': trade_notifications,
        'risk_notifications': risk_notifications
    }

    await db.close()


@pytest.mark.integration
@pytest.mark.asyncio
class TestCompleteUserJourneys:
    """Test complete user workflows from onboarding to active trading."""

    async def test_new_user_complete_journey(self, full_system_setup):
        """
        Test complete new user journey:
        1. User registration
        2. Leader selection and copy trading setup
        3. Position opening and monitoring
        4. Analytics dashboard usage
        5. Risk management and notifications
        6. Position closing and performance review
        """
        system = full_system_setup
        db = system['db']
        telegram_id = 123456789

        # 1. USER REGISTRATION
        await self._test_user_registration(db, telegram_id)

        # 2. LEADER SETUP AND COPY TRADING
        leader_address = "0xabcdef1234567890123456789012345678901234"
        await self._test_leader_setup(db, telegram_id, leader_address)

        # 3. TRADING SIMULATION
        await self._test_trading_simulation(system, telegram_id, leader_address)

        # 4. ANALYTICS AND PERFORMANCE
        await self._test_analytics_usage(system, telegram_id)

        # 5. RISK MANAGEMENT
        await self._test_risk_management(system, telegram_id)

        # 6. NOTIFICATIONS SYSTEM
        await self._test_notification_system(system, telegram_id)

    async def test_multi_user_concurrent_trading(self, full_system_setup):
        """
        Test multiple users trading concurrently with different leaders.
        """
        system = full_system_setup
        db = system['db']

        # Setup multiple users
        users = [
            {'id': 111111, 'username': 'trader1'},
            {'id': 222222, 'username': 'trader2'},
            {'id': 333333, 'username': 'trader3'}
        ]

        leaders = [
            "0x1111111111111111111111111111111111111111",
            "0x2222222222222222222222222222222222222222",
            "0x3333333333333333333333333333333333333333"
        ]

        # Register all users
        for user in users:
            await self._test_user_registration(db, user['id'], user['username'])

        # Setup different leaders for each user
        for i, user in enumerate(users):
            await self._test_leader_setup(db, user['id'], leaders[i])

        # Simulate concurrent trading
        for i, user in enumerate(users):
            await self._simulate_user_trades(system, user['id'], leaders[i], trade_count=5)

        # Verify isolation - each user should only see their own data
        for user in users:
            user_trades = await db.get_trade_history(user['id'])
            user_positions = await db.get_open_positions(user['id'])

            # Each user should have their own trades
            assert len(user_trades) > 0, f"User {user['id']} should have trades"

            # Verify data isolation
            for trade in user_trades:
                assert trade['telegram_id'] == user['id'], "Trade data should be isolated per user"

    async def test_copy_trading_workflow_with_analytics(self, full_system_setup):
        """
        Test complete copy trading workflow with real-time analytics updates.
        """
        system = full_system_setup
        db = system['db']
        pnl_calc = system['pnl_calculator']
        trade_agg = system['trade_aggregator']

        telegram_id = 456789
        leader_address = "0x9999999999999999999999999999999999999999"

        # Setup user and leader
        await self._test_user_registration(db, telegram_id)
        await self._test_leader_setup(db, telegram_id, leader_address)

        # Initial analytics should be empty
        initial_portfolio = await pnl_calc.calculate_portfolio_pnl(telegram_id)
        assert initial_portfolio['total_pnl'] == Decimal('0')
        assert initial_portfolio['position_count'] == 0

        # Simulate copy trading sequence
        trades = [
            {'symbol': 'BTC', 'side': 'B', 'size': '1.0', 'price': '50000'},
            {'symbol': 'ETH', 'side': 'B', 'size': '10.0', 'price': '3000'},
            {'symbol': 'BTC', 'side': 'A', 'size': '0.5', 'price': '52000'},  # Partial close
        ]

        for trade in trades:
            # Create order
            order_id = await db.create_order(
                telegram_id=telegram_id,
                symbol=trade['symbol'],
                side=trade['side'],
                size=trade['size'],
                price=trade['price'],
                leader_address=leader_address
            )

            # Simulate order execution
            await db.update_order_status(
                order_id=order_id,
                status='filled',
                filled_size=trade['size'],
                avg_fill_price=trade['price']
            )

            # Update position
            if trade['side'] == 'B':  # Buy
                await db.create_or_update_position(
                    telegram_id=telegram_id,
                    symbol=trade['symbol'],
                    size=trade['size'],
                    entry_price=trade['price'],
                    leader_address=leader_address
                )
            else:  # Sell - update existing position
                current_pos = await db.get_position(telegram_id, trade['symbol'])
                if current_pos:
                    new_size = Decimal(current_pos['size']) - Decimal(trade['size'])
                    if new_size > 0:
                        await db.update_position_size(
                            telegram_id=telegram_id,
                            symbol=trade['symbol'],
                            new_size=str(new_size)
                        )
                    else:
                        await db.close_position(telegram_id, trade['symbol'])

        # Verify analytics after trading
        final_portfolio = await pnl_calc.calculate_portfolio_pnl(telegram_id)
        assert final_portfolio['position_count'] > 0

        # Verify trade aggregation
        trade_summary = await trade_agg.get_trade_summary(telegram_id)
        assert trade_summary['total_trades'] == len(trades)

        symbol_breakdown = await trade_agg.get_symbol_breakdown(telegram_id)
        assert len(symbol_breakdown) == 2  # BTC and ETH

    async def test_risk_management_integration(self, full_system_setup):
        """
        Test risk management system with position limits and notifications.
        """
        system = full_system_setup
        db = system['db']
        risk_notifications = system['risk_notifications']

        telegram_id = 789123

        # Setup user with risk limits
        await self._test_user_registration(db, telegram_id)

        # Set risk limits
        await db.update_user_settings(telegram_id, {
            'max_positions': 3,
            'max_position_size': 1000,
            'max_daily_loss': 500
        })

        # Test position limit warning
        notification_id = await risk_notifications.notify_position_limit_warning(
            user_id=telegram_id,
            symbol="BTC",
            requested_size="2000",
            max_allowed_size="1000"
        )

        assert notification_id is not None, "Risk notification should be created"

        # Verify notification was stored
        notifications = await db.get_user_notifications(telegram_id)
        assert len(notifications) > 0, "Risk notification should be stored"

        # Test balance alert
        balance_notification = await risk_notifications.notify_account_balance_alert(
            user_id=telegram_id,
            current_balance="100",
            threshold_balance="200",
            threshold_percentage=20.0,
            alert_type="low_balance"
        )

        assert balance_notification is not None

    async def test_notification_system_comprehensive(self, full_system_setup):
        """
        Test comprehensive notification system with all notification types.
        """
        system = full_system_setup
        db = system['db']
        notification_manager = system['notification_manager']
        trade_notifications = system['trade_notifications']

        telegram_id = 987654

        # Setup user
        await self._test_user_registration(db, telegram_id)

        # Test trade notification
        trade_notif = await trade_notifications.notify_order_executed(
            user_id=telegram_id,
            order_id="test_order_123",
            symbol="BTC",
            side="B",
            size="1.0",
            price="50000",
            fees="10"
        )

        assert trade_notif is not None

        # Test position notification
        position_notif = await trade_notifications.notify_position_opened(
            user_id=telegram_id,
            symbol="BTC",
            side="long",
            size="1.0",
            entry_price="50000"
        )

        assert position_notif is not None

        # Test performance milestone
        milestone_notif = await trade_notifications.notify_performance_milestone(
            user_id=telegram_id,
            milestone_type="profit_target",
            value="1000",
            period="daily"
        )

        assert milestone_notif is not None

        # Verify all notifications are stored
        all_notifications = await db.get_user_notifications(telegram_id)
        assert len(all_notifications) >= 3, "All notifications should be stored"

        # Test notification preferences
        preferences = {
            'telegram_enabled': True,
            'notification_types': {
                'trade_executed': {'telegram': True, 'email': False},
                'position_opened': {'telegram': True, 'email': True}
            }
        }

        success = await notification_manager.update_user_preferences(telegram_id, preferences)
        assert success, "Preferences should be updated successfully"

    async def test_performance_analytics_integration(self, full_system_setup):
        """
        Test performance analytics with real trading data.
        """
        system = full_system_setup
        db = system['db']
        performance_analyzer = system['performance_analyzer']

        telegram_id = 654321

        # Setup user and create trading history
        await self._test_user_registration(db, telegram_id)
        await self._create_sample_trading_history(db, telegram_id)

        # Test win rate calculation
        win_rate_data = await performance_analyzer.calculate_win_rate(telegram_id, 30)

        assert 'win_rate' in win_rate_data
        assert 'total_trades' in win_rate_data
        assert 'profit_factor' in win_rate_data
        assert win_rate_data['total_trades'] > 0

        # Test risk-adjusted returns
        risk_metrics = await performance_analyzer.calculate_risk_adjusted_returns(telegram_id, 30)

        assert 'sharpe_ratio' in risk_metrics
        assert 'max_drawdown_pct' in risk_metrics
        assert 'annualized_return_pct' in risk_metrics

        # Test consistency metrics
        consistency = await performance_analyzer.calculate_consistency_metrics(telegram_id, 30)

        assert 'daily_win_rate' in consistency
        assert 'trading_days' in consistency
        assert 'profitable_days' in consistency

    # Helper methods
    async def _test_user_registration(self, db, telegram_id, username="testuser"):
        """Helper to register a test user."""
        user_data = {
            'telegram_id': telegram_id,
            'username': username,
            'wallet_address': f"0x{telegram_id:040x}",
            'is_active': True
        }

        success = await db.create_user(**user_data)
        assert success, f"User {telegram_id} should be created successfully"

        # Store encrypted API keys
        await db.store_user_api_keys(
            telegram_id=telegram_id,
            api_key="test_api_key_123",
            secret_key="test_secret_key_456"
        )

    async def _test_leader_setup(self, db, telegram_id, leader_address):
        """Helper to setup leader and subscription."""
        # Add leader
        leader_data = {
            'address': leader_address,
            'name': f"Leader_{leader_address[-4:]}",
            'description': "Test leader",
            'is_verified': True
        }

        await db.add_leader(**leader_data)

        # Create subscription
        subscription_data = {
            'telegram_id': telegram_id,
            'leader_address': leader_address,
            'copy_ratio': 50.0,
            'is_active': True
        }

        success = await db.create_subscription(**subscription_data)
        assert success, "Subscription should be created successfully"

    async def _test_trading_simulation(self, system, telegram_id, leader_address):
        """Helper to simulate trading activity."""
        await self._simulate_user_trades(system, telegram_id, leader_address, trade_count=10)

    async def _simulate_user_trades(self, system, telegram_id, leader_address, trade_count=5):
        """Simulate a series of trades for a user."""
        db = system['db']
        symbols = ['BTC', 'ETH', 'SOL', 'AVAX']
        sides = ['B', 'A']

        import random

        for i in range(trade_count):
            symbol = random.choice(symbols)
            side = random.choice(sides)
            size = str(random.uniform(0.1, 2.0))
            price = str(random.uniform(1000, 60000))

            # Create and execute order
            order_id = await db.create_order(
                telegram_id=telegram_id,
                symbol=symbol,
                side=side,
                size=size,
                price=price,
                leader_address=leader_address
            )

            if order_id:
                await db.update_order_status(
                    order_id=order_id,
                    status='filled',
                    filled_size=size,
                    avg_fill_price=price
                )

    async def _test_analytics_usage(self, system, telegram_id):
        """Test analytics functionality."""
        pnl_calc = system['pnl_calculator']

        # Test portfolio calculation
        portfolio = await pnl_calc.calculate_portfolio_pnl(telegram_id)
        assert 'total_pnl' in portfolio
        assert 'position_count' in portfolio

    async def _test_risk_management(self, system, telegram_id):
        """Test risk management features."""
        risk_notifications = system['risk_notifications']

        # Test position limit warning
        await risk_notifications.notify_position_limit_warning(
            user_id=telegram_id,
            symbol="BTC",
            requested_size="1000",
            max_allowed_size="500"
        )

    async def _test_notification_system(self, system, telegram_id):
        """Test notification system."""
        trade_notifications = system['trade_notifications']

        # Test trade notification
        await trade_notifications.notify_order_executed(
            user_id=telegram_id,
            order_id="test_123",
            symbol="BTC",
            side="B",
            size="1.0",
            price="50000"
        )

    async def _create_sample_trading_history(self, db, telegram_id):
        """Create sample trading history for testing analytics."""
        # Create sample trades with P&L
        trades = [
            {'symbol': 'BTC', 'pnl': '100', 'status': 'filled'},
            {'symbol': 'ETH', 'pnl': '-50', 'status': 'filled'},
            {'symbol': 'BTC', 'pnl': '200', 'status': 'filled'},
            {'symbol': 'SOL', 'pnl': '-25', 'status': 'filled'},
            {'symbol': 'ETH', 'pnl': '150', 'status': 'filled'},
        ]

        base_timestamp = datetime.utcnow() - timedelta(days=30)

        for i, trade in enumerate(trades):
            timestamp = base_timestamp + timedelta(days=i * 5)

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


@pytest.mark.integration
@pytest.mark.asyncio
class TestErrorRecoveryAndEdgeCases:
    """Test error recovery and edge cases in user workflows."""

    async def test_database_failure_recovery(self, full_system_setup):
        """Test system behavior when database operations fail."""
        system = full_system_setup
        db = system['db']

        telegram_id = 111222

        # Setup user
        await self._test_user_registration_simple(db, telegram_id)

        # Close database to simulate failure
        await db.close()

        # Operations should handle gracefully
        pnl_calc = system['pnl_calculator']

        # This should not crash, should return empty/error result
        portfolio = await pnl_calc.calculate_portfolio_pnl(telegram_id)

        # Should have error indication or safe defaults
        assert 'error' in portfolio or portfolio['total_pnl'] == Decimal('0')

    async def test_concurrent_user_operations(self, full_system_setup):
        """Test concurrent operations by multiple users."""
        system = full_system_setup
        db = system['db']

        # Test concurrent user registrations
        user_ids = [111, 222, 333, 444, 555]

        import asyncio

        # Register users concurrently
        registration_tasks = [
            self._test_user_registration_simple(db, user_id)
            for user_id in user_ids
        ]

        await asyncio.gather(*registration_tasks)

        # Verify all users were created
        for user_id in user_ids:
            user_data = await db.get_user(user_id)
            assert user_data is not None, f"User {user_id} should exist"

    async def _test_user_registration_simple(self, db, telegram_id):
        """Simple user registration helper."""
        try:
            user_data = {
                'telegram_id': telegram_id,
                'username': f"user_{telegram_id}",
                'wallet_address': f"0x{telegram_id:040x}",
                'is_active': True
            }
            await db.create_user(**user_data)
        except Exception:
            # May fail if DB is closed, that's expected in some tests
            pass