"""
Tests for PositionTracker component.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock
from datetime import datetime, timedelta

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from trading.position_tracker import PositionTracker


class TestPositionTracker:
    """Test PositionTracker functionality"""

    @pytest.fixture
    def mock_client(self):
        """Create mock Hyperliquid client"""
        client = AsyncMock()
        client.get_user_state.return_value = {
            "assetPositions": [
                {
                    "position": {
                        "coin": "BTC",
                        "szi": "1.5",
                        "entryPx": "50000",
                        "unrealizedPnl": "1500",
                        "marginUsed": "5000"
                    }
                },
                {
                    "position": {
                        "coin": "ETH",
                        "szi": "10.0",
                        "entryPx": "3000",
                        "unrealizedPnl": "-500",
                        "marginUsed": "3000"
                    }
                }
            ],
            "crossMarginSummary": {
                "accountValue": "100000",
                "totalMarginUsed": "8000"
            }
        }
        return client

    @pytest.fixture
    def position_tracker(self, mock_client):
        """Create PositionTracker instance"""
        return PositionTracker(mock_client)

    @pytest.mark.asyncio
    async def test_sync_positions_success(self, position_tracker, mock_client):
        """Test successful position synchronization"""
        user_address = "0x123456789abcdef123456789abcdef123456789a"

        positions = await position_tracker.sync_positions(user_address)

        assert len(positions) == 2
        assert "BTC" in positions
        assert "ETH" in positions

        btc_position = positions["BTC"]
        assert btc_position.coin == "BTC"
        assert str(btc_position.size) == "1.5"
        assert str(btc_position.entry_price) == "50000"
        assert str(btc_position.unrealized_pnl) == "1500"

        # Check that position is stored internally
        assert user_address in position_tracker.positions
        assert user_address in position_tracker.last_update

    @pytest.mark.asyncio
    async def test_sync_positions_empty(self, position_tracker, mock_client):
        """Test syncing positions with no positions"""
        user_address = "0x123456789abcdef123456789abcdef123456789a"
        mock_client.get_user_state.return_value = {
            "assetPositions": [],
            "crossMarginSummary": {"accountValue": "1000"}
        }

        positions = await position_tracker.sync_positions(user_address)

        assert len(positions) == 0
        assert user_address in position_tracker.positions
        assert position_tracker.positions[user_address] == {}

    @pytest.mark.asyncio
    async def test_get_current_positions_cached(self, position_tracker):
        """Test getting current positions from cache"""
        user_address = "0x123456789abcdef123456789abcdef123456789a"
        cached_positions = {
            "BTC": {
                "coin": "BTC",
                "size": "2.0",
                "entry_price": "45000",
                "unrealized_pnl": "2000",
                "margin_used": "4500",
                "last_updated": datetime.utcnow().isoformat()
            }
        }

        # Set cached positions
        position_tracker.positions[user_address] = cached_positions
        position_tracker.last_update[user_address] = datetime.utcnow()

        positions = await position_tracker.get_current_positions(user_address)

        assert positions == cached_positions

    @pytest.mark.asyncio
    async def test_get_current_positions_sync_needed(self, position_tracker, mock_client):
        """Test getting current positions when sync is needed"""
        user_address = "0x123456789abcdef123456789abcdef123456789a"

        # No cached positions, should trigger sync
        positions = await position_tracker.get_current_positions(user_address)

        assert len(positions) == 2
        assert "BTC" in positions
        assert "ETH" in positions
        mock_client.get_user_state.assert_called_once_with(user_address)

    def test_get_tracking_status_empty(self, position_tracker):
        """Test getting tracking status with no tracked users"""
        status = position_tracker.get_tracking_status()

        assert status["tracked_users"] == []
        assert status["total_positions"] == 0
        assert status["last_sync_times"] == {}

    def test_get_tracking_status_with_data(self, position_tracker):
        """Test getting tracking status with tracked users"""
        user1 = "0x123456789abcdef123456789abcdef123456789a"
        user2 = "0x987654321fedcba987654321fedcba987654321f"

        # Set up test data
        position_tracker.positions[user1] = {"BTC": {}, "ETH": {}}
        position_tracker.positions[user2] = {"SOL": {}}

        now = datetime.utcnow()
        position_tracker.last_update[user1] = now
        position_tracker.last_update[user2] = now - timedelta(minutes=5)

        status = position_tracker.get_tracking_status()

        assert len(status["tracked_users"]) == 2
        assert user1 in status["tracked_users"]
        assert user2 in status["tracked_users"]
        assert status["total_positions"] == 3  # 2 + 1
        assert len(status["last_sync_times"]) == 2

    @pytest.mark.asyncio
    async def test_sync_positions_with_malformed_data(self, position_tracker, mock_client):
        """Test syncing positions with malformed API data"""
        user_address = "0x123456789abcdef123456789abcdef123456789a"
        mock_client.get_user_state.return_value = {
            "assetPositions": [
                {
                    "position": {
                        # Missing coin field
                        "szi": "1.5",
                        "entryPx": "50000"
                    }
                },
                {
                    "position": {
                        "coin": "ETH",
                        "szi": "10.0",
                        "entryPx": "3000"
                    }
                }
            ]
        }

        positions = await position_tracker.sync_positions(user_address)

        # Should only include positions with valid coin field
        assert len(positions) == 1
        assert "ETH" in positions
        assert "BTC" not in positions

    @pytest.mark.asyncio
    async def test_multiple_users_tracking(self, position_tracker, mock_client):
        """Test tracking positions for multiple users"""
        user1 = "0x123456789abcdef123456789abcdef123456789a"
        user2 = "0x987654321fedcba987654321fedcba987654321f"

        # Different responses for different users
        responses = {
            user1: {
                "assetPositions": [
                    {"position": {"coin": "BTC", "szi": "1.0", "entryPx": "50000"}}
                ]
            },
            user2: {
                "assetPositions": [
                    {"position": {"coin": "ETH", "szi": "5.0", "entryPx": "3000"}}
                ]
            }
        }

        mock_client.get_user_state.side_effect = lambda addr: responses[addr]

        # Sync both users
        positions1 = await position_tracker.sync_positions(user1)
        positions2 = await position_tracker.sync_positions(user2)

        assert "BTC" in positions1
        assert "ETH" in positions2
        assert len(position_tracker.positions) == 2

    @pytest.mark.asyncio
    async def test_position_update_timestamps(self, position_tracker, mock_client):
        """Test that position updates include timestamps"""
        user_address = "0x123456789abcdef123456789abcdef123456789a"

        before_sync = datetime.utcnow()
        positions = await position_tracker.sync_positions(user_address)
        after_sync = datetime.utcnow()

        # Check that last_updated timestamp is reasonable
        for coin, position in positions.items():
            last_updated = datetime.fromisoformat(position["last_updated"])
            assert before_sync <= last_updated <= after_sync

        # Check that last_update tracking timestamp is set
        assert user_address in position_tracker.last_update
        last_update = position_tracker.last_update[user_address]
        assert before_sync <= last_update <= after_sync

    @pytest.mark.asyncio
    async def test_enhanced_functionality(self, position_tracker, mock_client):
        """Test enhanced PositionTracker functionality"""
        user_address = "0x123456789abcdef123456789abcdef123456789a"

        # Test starting/stopping tracking
        await position_tracker.start_tracking()
        assert position_tracker.is_running is True

        # Test adding user tracking
        result = await position_tracker.add_user_tracking(user_address)
        assert result is True

        # Test getting specific position
        btc_position = await position_tracker.get_position(user_address, "BTC")
        assert btc_position is not None
        assert btc_position.coin == "BTC"

        # Test getting portfolio summary
        summary = await position_tracker.get_portfolio_summary(user_address)
        assert summary is not None
        assert summary.position_count == 2

        # Test calculating PnL
        from decimal import Decimal
        pnl = await position_tracker.calculate_position_pnl(user_address, "BTC", Decimal("55000"))
        assert pnl is not None

        # Test getting positions by coin
        btc_positions = await position_tracker.get_positions_by_coin("BTC")
        assert user_address in btc_positions

        # Test getting total exposure
        exposure = await position_tracker.get_total_exposure("BTC")
        assert exposure > 0

        # Test removing user tracking
        await position_tracker.remove_user_tracking(user_address)
        assert user_address not in position_tracker.positions

        # Test stopping tracking
        await position_tracker.stop_tracking()
        assert position_tracker.is_running is False

    @pytest.mark.asyncio
    async def test_position_update_callback(self, position_tracker, mock_client):
        """Test position update callbacks"""
        callback_called = False
        callback_data = None

        def update_callback(user_address, positions):
            nonlocal callback_called, callback_data
            callback_called = True
            callback_data = (user_address, positions)

        position_tracker.register_update_callback(update_callback)
        user_address = "0x123456789abcdef123456789abcdef123456789a"

        # First sync should trigger callback (no previous positions)
        await position_tracker.sync_positions(user_address)

        assert len(position_tracker.update_callbacks) == 1

    def test_enhanced_tracking_status(self, position_tracker):
        """Test enhanced tracking status"""
        status = position_tracker.get_tracking_status()

        assert "is_running" in status
        assert "active_sync_tasks" in status
        assert "update_callbacks" in status
        assert "portfolio_summaries" in status


if __name__ == "__main__":
    pytest.main([__file__, "-v"])