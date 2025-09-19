"""
Tests for P&L Calculator.
"""

import pytest
from decimal import Decimal
from unittest.mock import Mock, AsyncMock
from src.analytics.pnl_calculator import PnLCalculator


class TestPnLCalculator:
    """Test P&L calculation functionality."""

    def setup_method(self):
        """Setup test fixtures."""
        self.mock_db = Mock()
        self.calculator = PnLCalculator(self.mock_db)

    def test_calculate_unrealized_pnl_long_position_profit(self):
        """Test unrealized P&L calculation for profitable long position."""
        # Long position: size=100, entry=10, current=12 -> profit=200
        result = self.calculator.calculate_unrealized_pnl(
            position_size="100",
            entry_price="10",
            current_price="12"
        )
        assert result == Decimal("200")

    def test_calculate_unrealized_pnl_long_position_loss(self):
        """Test unrealized P&L calculation for losing long position."""
        # Long position: size=100, entry=10, current=8 -> loss=-200
        result = self.calculator.calculate_unrealized_pnl(
            position_size="100",
            entry_price="10",
            current_price="8"
        )
        assert result == Decimal("-200")

    def test_calculate_unrealized_pnl_short_position_profit(self):
        """Test unrealized P&L calculation for profitable short position."""
        # Short position: size=-100, entry=10, current=8 -> profit=200
        result = self.calculator.calculate_unrealized_pnl(
            position_size="-100",
            entry_price="10",
            current_price="8"
        )
        assert result == Decimal("200")

    def test_calculate_unrealized_pnl_short_position_loss(self):
        """Test unrealized P&L calculation for losing short position."""
        # Short position: size=-100, entry=10, current=12 -> loss=-200
        result = self.calculator.calculate_unrealized_pnl(
            position_size="-100",
            entry_price="10",
            current_price="12"
        )
        assert result == Decimal("-200")

    def test_calculate_unrealized_pnl_zero_position(self):
        """Test unrealized P&L calculation for zero position."""
        result = self.calculator.calculate_unrealized_pnl(
            position_size="0",
            entry_price="10",
            current_price="12"
        )
        assert result == Decimal("0")

    def test_calculate_realized_pnl_profitable_trade(self):
        """Test realized P&L calculation for profitable trade."""
        # Long trade: size=100, entry=10, exit=12, fees=5 -> profit=195
        result = self.calculator.calculate_realized_pnl(
            entry_price="10",
            exit_price="12",
            position_size="100",
            fees="5"
        )
        assert result == Decimal("195")

    def test_calculate_realized_pnl_losing_trade(self):
        """Test realized P&L calculation for losing trade."""
        # Long trade: size=100, entry=10, exit=8, fees=5 -> loss=-205
        result = self.calculator.calculate_realized_pnl(
            entry_price="10",
            exit_price="8",
            position_size="100",
            fees="5"
        )
        assert result == Decimal("-205")

    def test_calculate_realized_pnl_no_fees(self):
        """Test realized P&L calculation without fees."""
        result = self.calculator.calculate_realized_pnl(
            entry_price="10",
            exit_price="12",
            position_size="100"
        )
        assert result == Decimal("200")

    @pytest.mark.asyncio
    async def test_update_position_pnl_success(self):
        """Test successful position P&L update."""
        # Mock database responses
        self.mock_db.get_open_positions = AsyncMock(return_value=[
            {
                'symbol': 'BTC',
                'size': '100',
                'entry_price': '10',
                'unrealized_pnl': '0'
            }
        ])
        self.mock_db.update_position_pnl = AsyncMock(return_value=True)

        result = await self.calculator.update_position_pnl(
            telegram_id=123,
            symbol='BTC',
            current_price='12'
        )

        assert result is True
        self.mock_db.update_position_pnl.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_position_pnl_position_not_found(self):
        """Test position P&L update when position not found."""
        self.mock_db.get_open_positions = AsyncMock(return_value=[])

        result = await self.calculator.update_position_pnl(
            telegram_id=123,
            symbol='BTC',
            current_price='12'
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_calculate_portfolio_pnl_basic(self):
        """Test basic portfolio P&L calculation without timestamp complexity."""
        # Mock database responses - positions only for simpler test
        self.mock_db.get_open_positions = AsyncMock(return_value=[
            {'unrealized_pnl': '100'},
            {'unrealized_pnl': '50'},
            {'unrealized_pnl': '-25'}
        ])
        # No trades to avoid timestamp parsing complexity
        self.mock_db.get_user_trades = AsyncMock(return_value=[])

        result = await self.calculator.calculate_portfolio_pnl(123)

        assert result['total_unrealized'] == Decimal('125')
        assert result['total_realized'] == Decimal('0')  # No trades
        assert result['total_pnl'] == Decimal('125')
        assert result['position_count'] == 3

    @pytest.mark.asyncio
    async def test_calculate_portfolio_pnl_empty(self):
        """Test portfolio P&L calculation with no positions or trades."""
        self.mock_db.get_open_positions = AsyncMock(return_value=[])
        self.mock_db.get_user_trades = AsyncMock(return_value=[])

        result = await self.calculator.calculate_portfolio_pnl(123)

        assert result['total_unrealized'] == Decimal('0')
        assert result['total_realized'] == Decimal('0')
        assert result['total_pnl'] == Decimal('0')
        assert result['position_count'] == 0

    def test_calculate_percentage_return(self):
        """Test percentage return calculation."""
        result = self.calculator.calculate_percentage_return(
            pnl="200",
            initial_capital="1000"
        )
        assert result == Decimal("20.00")

    def test_calculate_percentage_return_zero_capital(self):
        """Test percentage return with zero capital."""
        result = self.calculator.calculate_percentage_return(
            pnl="200",
            initial_capital="0"
        )
        assert result == Decimal("0")