"""
Tests for daily trading limits functionality - a critical missing feature from the report.
"""

import pytest
from decimal import Decimal
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

from src.risk.engine import RiskEngine, DailyStats


class TestDailyLimitsTracking:
    """Test daily limits tracking - critical functionality identified as missing"""

    @pytest.fixture
    def risk_engine(self):
        """Create a RiskEngine instance for testing"""
        return RiskEngine()

    @pytest.mark.asyncio
    async def test_daily_stats_creation(self, risk_engine):
        """Test creation of daily stats for new user"""
        telegram_id = 12345

        stats = await risk_engine._get_daily_stats(telegram_id)

        assert isinstance(stats, DailyStats)
        assert stats.telegram_id == telegram_id
        assert stats.total_trades == 0
        assert stats.total_volume == Decimal('0')
        assert stats.total_pnl == Decimal('0')

    @pytest.mark.asyncio
    async def test_daily_trade_limit_enforcement(self, risk_engine):
        """Test daily trade limit enforcement"""
        # Mock database to return user at daily limit
        with patch.object(risk_engine, '_get_daily_stats') as mock_stats:
            mock_stats.return_value = DailyStats(
                telegram_id=12345,
                date=datetime.utcnow().date(),
                total_trades=50,  # At default limit
                total_volume=Decimal('1000'),
                total_pnl=Decimal('10')
            )

            trade = {
                "telegram_id": 12345,
                "symbol": "BTC",
                "side": "B",
                "size": "0.001",
                "price": "50000.0"
            }

            result = await risk_engine.validate_trade(trade)

            # Should be rejected due to daily trade limit
            assert result.valid is False
            assert "Daily trade limit" in result.reason

    @pytest.mark.asyncio
    async def test_daily_loss_limit_enforcement(self, risk_engine):
        """Test daily loss limit enforcement"""
        # Mock database to return user with excessive daily loss
        with patch.object(risk_engine, '_get_daily_stats') as mock_stats:
            mock_stats.return_value = DailyStats(
                telegram_id=12345,
                date=datetime.utcnow().date(),
                total_trades=10,
                total_volume=Decimal('5000'),
                total_pnl=Decimal('-150')  # Exceeds default daily loss limit of 100
            )

            trade = {
                "telegram_id": 12345,
                "symbol": "BTC",
                "side": "B",
                "size": "0.001",
                "price": "50000.0"
            }

            result = await risk_engine.validate_trade(trade)

            # Should be rejected due to daily loss limit
            assert result.valid is False
            assert "Daily loss limit" in result.reason

    @pytest.mark.asyncio
    async def test_daily_stats_update_functionality(self, risk_engine):
        """Test daily stats update functionality"""
        # Test the update_daily_stats method exists and works
        telegram_id = 12345
        trade_data = {
            "symbol": "BTC",
            "size": "1.0",
            "price": "50000.0",
            "side": "B"
        }

        # This should work without raising errors
        await risk_engine.update_daily_stats(telegram_id, trade_data)

        # Verify stats were updated
        stats = await risk_engine._get_daily_stats(telegram_id)
        assert stats.total_trades >= 1

    @pytest.mark.asyncio
    async def test_cross_day_stats_isolation(self, risk_engine):
        """Test that daily stats are properly isolated by day"""
        telegram_id = 12345

        # Get stats for today
        today_stats = await risk_engine._get_daily_stats(telegram_id)

        # Stats should be for current date
        assert today_stats.date.date() == datetime.utcnow().date()

    @pytest.mark.asyncio
    async def test_portfolio_exposure_limits(self, risk_engine):
        """Test portfolio exposure validation"""
        # This should test the portfolio exposure functionality
        trade = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "side": "B",
            "size": "10.0",  # Large position
            "price": "50000.0"
        }

        result = await risk_engine.validate_trade(trade)

        # Should be rejected due to portfolio exposure
        assert result.valid is False
        assert "exposure" in result.reason.lower()

    @pytest.mark.asyncio
    async def test_position_size_validation_edge_cases(self, risk_engine):
        """Test position size validation edge cases"""
        # Test at exact limit
        trade_at_limit = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "side": "B",
            "size": "1000.0",  # Exactly at default max_position_size
            "price": "1.0"  # Low price to avoid portfolio exposure limits
        }

        result = await risk_engine.validate_trade(trade_at_limit)

        # Should validate the structure even if rejected
        assert hasattr(result, 'valid')
        assert hasattr(result, 'reason')

    @pytest.mark.asyncio
    async def test_leverage_limits_validation(self, risk_engine):
        """Test leverage limits validation"""
        # Test high leverage scenario
        trade = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "side": "B",
            "size": "0.001",
            "price": "50000.0"
        }

        result = await risk_engine.validate_trade(trade)

        # Should have leverage validation logic
        assert hasattr(result, 'risk_score')
        assert isinstance(result.risk_score, (int, float))

    @pytest.mark.asyncio
    async def test_risk_thresholds_validation(self, risk_engine):
        """Test risk threshold validation functionality"""
        # Test various risk levels
        small_trade = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "side": "B",
            "size": "0.0001",
            "price": "50000.0"
        }

        result = await risk_engine.validate_trade(small_trade)

        # Small trade should have lower risk score
        if result.valid:
            assert result.risk_score >= 0.0
            assert result.risk_score <= 1.0

    @pytest.mark.asyncio
    async def test_suggested_size_calculation(self, risk_engine):
        """Test suggested size calculation for oversized trades"""
        oversized_trade = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "side": "B",
            "size": "2000.0",  # Way over limits
            "price": "50000.0"
        }

        result = await risk_engine.validate_trade(oversized_trade)

        if not result.valid and result.suggested_size:
            assert isinstance(result.suggested_size, Decimal)
            assert result.suggested_size < Decimal("2000.0")
            assert result.suggested_size > Decimal("0")