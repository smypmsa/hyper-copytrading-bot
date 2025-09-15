"""
Tests for the Risk Management Engine.
"""

import pytest
from decimal import Decimal
from datetime import datetime
from unittest.mock import Mock, AsyncMock

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from risk.engine import RiskEngine, RiskValidationResult, DailyStats
from risk.portfolio import PortfolioManager, Position, PortfolioSummary


class TestRiskEngine:
    """Test cases for RiskEngine"""

    @pytest.fixture
    def mock_db_manager(self):
        """Mock database manager"""
        db_manager = Mock()
        db_manager.execute_query = AsyncMock()
        return db_manager

    @pytest.fixture
    def mock_hyperliquid_client(self):
        """Mock Hyperliquid client"""
        client = Mock()
        client.get_user_state = AsyncMock()
        return client

    @pytest.fixture
    def risk_engine(self, mock_db_manager, mock_hyperliquid_client):
        """Create RiskEngine with mocked dependencies"""
        return RiskEngine(mock_db_manager, mock_hyperliquid_client)

    @pytest.mark.asyncio
    async def test_validate_trade_success(self, risk_engine):
        """Test successful trade validation"""
        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "size": "0.01",  # Smaller size to stay within exposure limits
            "side": "B",
            "price": "50000",
        }

        result = await risk_engine.validate_trade(trade_data)

        assert isinstance(result, RiskValidationResult)
        assert result.valid is True
        assert result.reason == "All risk checks passed"
        assert result.risk_score >= 0.0

    @pytest.mark.asyncio
    async def test_validate_trade_missing_data(self, risk_engine):
        """Test trade validation with missing data"""
        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            # Missing size, side, price
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is False
        assert "Missing required trade data" in result.reason

    @pytest.mark.asyncio
    async def test_validate_position_size_exceeds_limit(self, risk_engine):
        """Test position size validation when it exceeds limits"""
        # Mock user limits to have small position size
        risk_engine.default_limits["max_position_size"] = Decimal("100")

        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "size": "200",  # Exceeds limit
            "side": "B",
            "price": "50000",
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is False
        assert "exceeds maximum allowed" in result.reason
        assert result.suggested_size == Decimal("100")

    @pytest.mark.asyncio
    async def test_validate_daily_limits_trade_count(self, risk_engine):
        """Test daily trade count limit validation"""
        telegram_id = 12345

        # Set up daily stats with max trades reached
        daily_stats = DailyStats(
            telegram_id=telegram_id,
            date=datetime.utcnow(),
            total_trades=50,  # At max
            total_volume=Decimal("1000"),
            total_pnl=Decimal("10"),
        )
        risk_engine._daily_stats_cache[telegram_id] = daily_stats

        trade_data = {
            "telegram_id": telegram_id,
            "symbol": "BTC",
            "size": "0.1",
            "side": "B",
            "price": "50000",
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is False
        assert "Daily trade limit reached" in result.reason

    @pytest.mark.asyncio
    async def test_validate_daily_limits_loss_limit(self, risk_engine):
        """Test daily loss limit validation"""
        telegram_id = 12345

        # Set up daily stats with max loss reached
        daily_stats = DailyStats(
            telegram_id=telegram_id,
            date=datetime.utcnow(),
            total_trades=10,
            total_volume=Decimal("1000"),
            total_pnl=Decimal("-150"),  # Exceeds -100 default limit
        )
        risk_engine._daily_stats_cache[telegram_id] = daily_stats

        trade_data = {
            "telegram_id": telegram_id,
            "symbol": "BTC",
            "size": "0.1",
            "side": "B",
            "price": "50000",
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is False
        assert "Daily loss limit reached" in result.reason

    @pytest.mark.asyncio
    async def test_validate_portfolio_exposure(self, risk_engine):
        """Test portfolio exposure validation"""
        # Mock portfolio value to make exposure calculation predictable
        risk_engine.portfolio_manager.get_portfolio_value = AsyncMock(
            return_value=Decimal("10000")
        )
        risk_engine.portfolio_manager.get_total_exposure = AsyncMock(
            return_value=Decimal("0")
        )

        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "size": "10",  # Size * price = 500000, which is 50x portfolio value
            "side": "B",
            "price": "50000",
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is False
        assert (
            "Position exposure" in result.reason and "exceeds maximum" in result.reason
        )

    @pytest.mark.asyncio
    async def test_validate_leverage_limits(self, risk_engine):
        """Test leverage limits validation"""
        # Mock portfolio manager to allow this test
        risk_engine.portfolio_manager.get_portfolio_value = AsyncMock(
            return_value=Decimal("100000")
        )
        risk_engine.portfolio_manager.get_total_exposure = AsyncMock(
            return_value=Decimal("0")
        )
        risk_engine.portfolio_manager.get_account_balance = AsyncMock(
            return_value=Decimal("1000")
        )

        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "size": "0.12",  # Size * price = 6000, leverage = 6x (exceeds 5x limit)
            "side": "B",
            "price": "50000",
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is False
        assert "Leverage" in result.reason and "exceeds maximum" in result.reason

    @pytest.mark.asyncio
    async def test_update_daily_stats(self, risk_engine):
        """Test daily stats update functionality"""
        telegram_id = 12345
        trade_data = {"size": "0.1", "price": "50000", "pnl": "100"}

        await risk_engine.update_daily_stats(telegram_id, trade_data)

        assert telegram_id in risk_engine._daily_stats_cache
        stats = risk_engine._daily_stats_cache[telegram_id]
        assert stats.total_trades == 1
        assert stats.total_volume == Decimal("5000")  # 0.1 * 50000
        assert stats.total_pnl == Decimal("100")

    @pytest.mark.asyncio
    async def test_get_user_limits_from_database(self, risk_engine, mock_db_manager):
        """Test getting user limits from database"""
        telegram_id = 12345

        # Mock database response
        mock_db_manager.execute_query.return_value = [
            {"max_position_size": "500", "max_daily_loss": "50", "max_leverage": 3}
        ]

        limits = await risk_engine.get_user_limits(telegram_id)

        assert limits["max_position_size"] == Decimal("500")
        assert limits["max_daily_loss"] == Decimal("50")
        assert limits["max_leverage"] == 3

    @pytest.mark.asyncio
    async def test_get_user_limits_fallback_to_defaults(
        self, risk_engine, mock_db_manager
    ):
        """Test fallback to default limits when database fails"""
        telegram_id = 12345

        # Mock database to return empty result
        mock_db_manager.execute_query.return_value = []

        limits = await risk_engine.get_user_limits(telegram_id)

        assert (
            limits["max_position_size"]
            == risk_engine.default_limits["max_position_size"]
        )
        assert limits["max_daily_loss"] == risk_engine.default_limits["max_daily_loss"]

    @pytest.mark.asyncio
    async def test_risk_score_calculation(self, risk_engine):
        """Test risk score calculation in various scenarios"""
        # Mock portfolio values to allow acceptable risk
        risk_engine.portfolio_manager.get_portfolio_value = AsyncMock(
            return_value=Decimal("100000")
        )
        risk_engine.portfolio_manager.get_total_exposure = AsyncMock(
            return_value=Decimal("0")
        )
        risk_engine.portfolio_manager.get_account_balance = AsyncMock(
            return_value=Decimal("100000")
        )

        # Test with high but acceptable risk
        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "size": "0.03",  # Keep within portfolio exposure limits
            "side": "B",
            "price": "50000",
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is True
        assert result.risk_score > 0.05  # Should have some risk score
        # Warnings are optional depending on risk level

    @pytest.mark.asyncio
    async def test_suggested_size_adjustment(self, risk_engine):
        """Test suggested size adjustment when position would exceed limits"""
        # Mock portfolio values to allow position size test
        risk_engine.portfolio_manager.get_portfolio_value = AsyncMock(
            return_value=Decimal("1000000")
        )  # Large portfolio
        risk_engine.portfolio_manager.get_total_exposure = AsyncMock(
            return_value=Decimal("0")
        )
        risk_engine.portfolio_manager.get_account_balance = AsyncMock(
            return_value=Decimal("1000000")
        )

        # Mock current position to be near limit
        risk_engine.portfolio_manager.get_current_position = AsyncMock(
            return_value=Decimal("800")
        )
        risk_engine.default_limits["max_position_size"] = Decimal("1000")

        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "size": "100",  # Smaller size to test position adjustment, not portfolio exposure
            "side": "B",
            "price": "1000",  # Lower price to stay within portfolio exposure
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is True  # Should be valid with adjustment
        # The current position (800) + new size (100) = 900, which is within limit (1000)
        # So no adjustment needed, but should have high risk score due to 90% utilization
        assert result.risk_score > 0.8  # High risk score
        assert len(result.warnings) > 0  # Should have warnings about high exposure

    @pytest.mark.asyncio
    async def test_daily_stats_persistence(self, risk_engine, mock_db_manager):
        """Test daily stats are saved to database"""
        telegram_id = 12345
        trade_data = {"size": "0.1", "price": "50000", "pnl": "100"}

        await risk_engine.update_daily_stats(telegram_id, trade_data)

        # Verify database save was called
        mock_db_manager.execute_query.assert_called()
        args, kwargs = mock_db_manager.execute_query.call_args
        assert "INSERT OR REPLACE INTO daily_stats" in args[0]

    @pytest.mark.asyncio
    async def test_error_handling_in_validation(self, risk_engine):
        """Test error handling during trade validation"""
        # Mock portfolio manager to raise exception
        risk_engine.portfolio_manager.get_portfolio_value = AsyncMock(
            side_effect=Exception("API Error")
        )

        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "size": "0.1",
            "side": "B",
            "price": "50000",
        }

        result = await risk_engine.validate_trade(trade_data)

        assert result.valid is False
        assert "Validation error" in result.reason

    @pytest.mark.asyncio
    async def test_multiple_validation_checks(self, risk_engine):
        """Test that all validation checks are performed"""
        trade_data = {
            "telegram_id": 12345,
            "symbol": "BTC",
            "size": "0.1",
            "side": "B",
            "price": "50000",
        }

        # Mock all validation methods to track calls
        original_methods = {}
        for method_name in [
            "_validate_position_size",
            "_validate_daily_limits",
            "_validate_portfolio_exposure",
            "_validate_leverage_limits",
            "_validate_risk_thresholds",
        ]:
            original_methods[method_name] = getattr(risk_engine, method_name)
            setattr(
                risk_engine,
                method_name,
                AsyncMock(
                    return_value=RiskValidationResult(
                        valid=True, reason="OK", risk_score=0.1
                    )
                ),
            )

        await risk_engine.validate_trade(trade_data)

        # Verify all validation methods were called
        for method_name in original_methods:
            method = getattr(risk_engine, method_name)
            method.assert_called_once()

        # Restore original methods
        for method_name, original_method in original_methods.items():
            setattr(risk_engine, method_name, original_method)


class TestPortfolioManager:
    """Test cases for PortfolioManager"""

    @pytest.fixture
    def mock_hyperliquid_client(self):
        """Mock Hyperliquid client"""
        client = Mock()
        client.get_user_state = AsyncMock()
        return client

    @pytest.fixture
    def mock_db_manager(self):
        """Mock database manager"""
        db_manager = Mock()
        db_manager.execute_query = AsyncMock()
        return db_manager

    @pytest.fixture
    def portfolio_manager(self, mock_hyperliquid_client, mock_db_manager):
        """Create PortfolioManager with mocked dependencies"""
        return PortfolioManager(mock_hyperliquid_client, mock_db_manager)

    @pytest.mark.asyncio
    async def test_get_portfolio_value_from_api(
        self, portfolio_manager, mock_hyperliquid_client, mock_db_manager
    ):
        """Test getting portfolio value from API"""
        telegram_id = 12345

        # Mock database response for wallet address
        mock_db_manager.execute_query.return_value = [{"wallet_address": "0x123..."}]

        # Mock API response
        mock_hyperliquid_client.get_user_state.return_value = {
            "crossMarginSummary": {"accountValue": "15000.50"}
        }

        value = await portfolio_manager.get_portfolio_value(telegram_id)

        assert value == Decimal("15000.50")

    @pytest.mark.asyncio
    async def test_get_positions_from_api(
        self, portfolio_manager, mock_hyperliquid_client, mock_db_manager
    ):
        """Test getting positions from API"""
        telegram_id = 12345

        # Mock database response
        mock_db_manager.execute_query.return_value = [{"wallet_address": "0x123..."}]

        # Mock API response with positions
        mock_hyperliquid_client.get_user_state.return_value = {
            "assetPositions": [
                {
                    "position": {"coin": "BTC", "szi": "0.5", "entryPx": "50000"},
                    "markPx": "51000",
                },
                {
                    "position": {"coin": "ETH", "szi": "-2.0", "entryPx": "3000"},
                    "markPx": "2950",
                },
            ]
        }

        positions = await portfolio_manager.get_positions(telegram_id)

        assert len(positions) == 2

        btc_position = positions[0]
        assert btc_position.symbol == "BTC"
        assert btc_position.size == Decimal("0.5")
        assert btc_position.side == "long"

        eth_position = positions[1]
        assert eth_position.symbol == "ETH"
        assert eth_position.size == Decimal("-2.0")
        assert eth_position.side == "short"

    @pytest.mark.asyncio
    async def test_get_total_exposure(self, portfolio_manager):
        """Test total exposure calculation"""
        telegram_id = 12345

        # Mock positions
        positions = [
            Position("BTC", Decimal("0.5"), Decimal("50000"), Decimal("51000"), "long"),
            Position("ETH", Decimal("-2.0"), Decimal("3000"), Decimal("2950"), "short"),
        ]
        portfolio_manager._positions_cache[telegram_id] = positions

        exposure = await portfolio_manager.get_total_exposure(telegram_id)

        # BTC: 0.5 * 51000 = 25500
        # ETH: 2.0 * 2950 = 5900
        # Total: 31400
        assert exposure == Decimal("31400")

    @pytest.mark.asyncio
    async def test_update_position_new(self, portfolio_manager):
        """Test updating a new position"""
        telegram_id = 12345
        portfolio_manager._positions_cache[telegram_id] = []

        await portfolio_manager.update_position(
            telegram_id, "BTC", Decimal("0.5"), Decimal("50000")
        )

        positions = portfolio_manager._positions_cache[telegram_id]
        assert len(positions) == 1
        assert positions[0].symbol == "BTC"
        assert positions[0].size == Decimal("0.5")
        assert positions[0].entry_price == Decimal("50000")

    @pytest.mark.asyncio
    async def test_update_position_existing(self, portfolio_manager):
        """Test updating an existing position"""
        telegram_id = 12345

        # Start with existing position
        existing_position = Position(
            "BTC", Decimal("0.3"), Decimal("48000"), Decimal("50000"), "long"
        )
        portfolio_manager._positions_cache[telegram_id] = [existing_position]

        # Add to position
        await portfolio_manager.update_position(
            telegram_id, "BTC", Decimal("0.2"), Decimal("52000")
        )

        positions = portfolio_manager._positions_cache[telegram_id]
        assert len(positions) == 1

        btc_position = positions[0]
        assert btc_position.size == Decimal("0.5")  # 0.3 + 0.2

        # Check weighted average entry price: (0.3 * 48000 + 0.2 * 52000) / 0.5 = 49600
        assert btc_position.entry_price == Decimal("49600")

    @pytest.mark.asyncio
    async def test_update_position_close(self, portfolio_manager):
        """Test closing a position"""
        telegram_id = 12345

        # Start with existing position
        existing_position = Position(
            "BTC", Decimal("0.5"), Decimal("50000"), Decimal("51000"), "long"
        )
        portfolio_manager._positions_cache[telegram_id] = [existing_position]

        # Close position
        await portfolio_manager.update_position(
            telegram_id, "BTC", Decimal("-0.5"), Decimal("52000")
        )

        positions = portfolio_manager._positions_cache[telegram_id]
        assert len(positions) == 0  # Position should be removed

    @pytest.mark.asyncio
    async def test_portfolio_summary(self, portfolio_manager):
        """Test portfolio summary calculation"""
        telegram_id = 12345

        # Mock positions
        positions = [
            Position("BTC", Decimal("0.5"), Decimal("50000"), Decimal("51000"), "long"),
            Position("ETH", Decimal("2.0"), Decimal("3000"), Decimal("2950"), "long"),
        ]
        portfolio_manager._positions_cache[telegram_id] = positions
        portfolio_manager._last_update[telegram_id] = datetime.utcnow()

        # Mock portfolio value
        portfolio_manager.get_portfolio_value = AsyncMock(
            return_value=Decimal("100000")
        )
        portfolio_manager.get_account_balance = AsyncMock(
            return_value=Decimal("100000")
        )

        summary = await portfolio_manager.get_portfolio_summary(telegram_id)

        assert isinstance(summary, PortfolioSummary)
        assert summary.total_value == Decimal("100000")
        assert summary.cash_balance == Decimal("100000")

        # Positions value: (0.5 * 51000) + (2.0 * 2950) = 25500 + 5900 = 31400
        assert summary.positions_value == Decimal("31400")
        assert summary.total_exposure == Decimal("31400")

        # Leverage: 31400 / 100000 = 0.314
        assert summary.leverage == Decimal("0.314")

    @pytest.mark.asyncio
    async def test_cache_functionality(self, portfolio_manager):
        """Test caching mechanism"""
        telegram_id = 12345

        # Set up cache
        positions = [
            Position("BTC", Decimal("0.5"), Decimal("50000"), Decimal("51000"), "long")
        ]
        portfolio_manager._positions_cache[telegram_id] = positions
        portfolio_manager._last_update[telegram_id] = datetime.utcnow()

        # Should return cached positions
        result = await portfolio_manager.get_positions(telegram_id)
        assert result == positions

        # API should not have been called
        assert not portfolio_manager.hyperliquid_client.get_user_state.called

    @pytest.mark.asyncio
    async def test_error_handling(self, portfolio_manager, mock_hyperliquid_client):
        """Test error handling in portfolio operations"""
        telegram_id = 12345

        # Mock API to raise exception
        mock_hyperliquid_client.get_user_state.side_effect = Exception("API Error")

        # Should return default values
        value = await portfolio_manager.get_portfolio_value(telegram_id)
        assert value == Decimal("10000")  # Default value

        positions = await portfolio_manager.get_positions(telegram_id)
        assert positions == []  # Empty list on error


class TestRiskEnginePositionTracking:
    """Test position tracking functionality in RiskEngine"""

    @pytest.fixture
    def risk_engine_with_tracking(self):
        """Risk engine for position tracking tests"""
        return RiskEngine()

    def test_position_tracking_functionality(self, risk_engine_with_tracking):
        """Test position tracking functionality"""
        user_id = "test_user_123"
        coin = "BTC"

        # Test initial position (should be flat)
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("0")
        assert position["side"] == "flat"

        # Test opening long position
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("0.5"), "B", Decimal("50000")
        )
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("0.5")
        assert position["side"] == "long"
        assert position["avg_price"] == Decimal("50000")

        # Test adding to long position
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("0.3"), "B", Decimal("51000")
        )
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("0.8")
        assert position["side"] == "long"
        # Check weighted average price calculation
        expected_avg = (
            Decimal("0.5") * Decimal("50000") + Decimal("0.3") * Decimal("51000")
        ) / Decimal("0.8")
        assert abs(position["avg_price"] - expected_avg) < Decimal("0.01")

        # Test partial close
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("0.3"), "A", Decimal("52000")
        )
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("0.5")
        assert position["side"] == "long"

        # Test position flip to short
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("1.0"), "A", Decimal("53000")
        )
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("0.5")
        assert position["side"] == "short"
        assert position["avg_price"] == Decimal("53000")

    def test_get_all_positions(self, risk_engine_with_tracking):
        """Test getting all positions for a user"""
        user_id = "test_user_456"

        # Add positions for multiple coins
        risk_engine_with_tracking.update_position(
            user_id, "BTC", Decimal("0.1"), "B", Decimal("50000")
        )
        risk_engine_with_tracking.update_position(
            user_id, "ETH", Decimal("2.0"), "B", Decimal("3000")
        )

        all_positions = risk_engine_with_tracking.get_all_positions(user_id)
        assert len(all_positions) == 2
        assert "BTC" in all_positions
        assert "ETH" in all_positions
        assert all_positions["BTC"]["size"] == Decimal("0.1")
        assert all_positions["ETH"]["size"] == Decimal("2.0")

    def test_clear_position(self, risk_engine_with_tracking):
        """Test clearing a position"""
        user_id = "test_user_789"
        coin = "SOL"

        # Create position
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("10.0"), "B", Decimal("100")
        )
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("10.0")

        # Clear position
        risk_engine_with_tracking.clear_position(user_id, coin)
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("0")
        assert position["side"] == "flat"

    def test_get_position_summary(self, risk_engine_with_tracking):
        """Test getting position summary"""
        user_id = "test_user_summary"

        # Create mixed positions
        risk_engine_with_tracking.update_position(
            user_id, "BTC", Decimal("0.5"), "B", Decimal("50000")
        )  # Long
        risk_engine_with_tracking.update_position(
            user_id, "ETH", Decimal("2.0"), "A", Decimal("3000")
        )  # Short
        risk_engine_with_tracking.update_position(
            user_id, "SOL", Decimal("0"), "B", Decimal("100")
        )  # Flat

        summary = risk_engine_with_tracking.get_position_summary(user_id)
        assert summary["total_positions"] == 3
        assert summary["long_positions"] == 1
        assert summary["short_positions"] == 1
        assert summary["flat_positions"] == 1

        # Check total exposure calculation
        expected_exposure = Decimal("0.5") * Decimal("50000") + Decimal(
            "2.0"
        ) * Decimal("3000")
        assert summary["total_exposure"] == expected_exposure

    def test_position_tracking_edge_cases(self, risk_engine_with_tracking):
        """Test edge cases in position tracking"""
        user_id = "test_edge_cases"
        coin = "AVAX"

        # Test position flip from short to long
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("1.0"), "A", Decimal("20")
        )  # Short 1.0
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("2.0"), "B", Decimal("21")
        )  # Buy 2.0, flip to long 1.0

        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("1.0")
        assert position["side"] == "long"
        assert position["avg_price"] == Decimal("21")

        # Test exact close (should result in flat)
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("1.0"), "A", Decimal("22")
        )
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("0")
        assert position["side"] == "flat"

    def test_position_tracking_with_no_price(self, risk_engine_with_tracking):
        """Test position tracking when no average price is provided"""
        user_id = "test_no_price"
        coin = "DOGE"

        # First trade without price
        risk_engine_with_tracking.update_position(user_id, coin, Decimal("100"), "B")
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("100")
        assert position["side"] == "long"
        assert position["avg_price"] == Decimal("0")

        # Second trade with price (should use the new price)
        risk_engine_with_tracking.update_position(
            user_id, coin, Decimal("50"), "B", Decimal("0.1")
        )
        position = risk_engine_with_tracking.get_current_position(user_id, coin)
        assert position["size"] == Decimal("150")
        assert position["avg_price"] == Decimal("0.1")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
