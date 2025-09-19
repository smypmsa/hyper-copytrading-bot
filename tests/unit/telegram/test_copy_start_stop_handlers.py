"""
Tests for the copy_start and copy_stop Telegram handlers
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from aiogram.types import Message, User

from src.telegram.handlers.copy_control_handlers import CopyControlHandlers


@pytest.fixture
def mock_db():
    """Mock database manager"""
    db = AsyncMock()

    # Mock user data
    db.get_user.return_value = {
        "telegram_id": 123456,
        "username": "testuser",
        "wallet_address": "0x1234567890abcdef1234567890abcdef12345678",
        "encrypted_api_key": "encrypted_api_key_data",
        "encrypted_secret_key": "encrypted_secret_key_data",
        "created_at": "2024-01-01 12:00:00",
        "is_active": True
    }

    # Mock subscriptions data - mixed active/inactive
    db.get_user_subscriptions.return_value = [
        {
            "id": 1,
            "leader_address": "0xabcdef1234567890abcdef1234567890abcdef12",
            "leader_name": "Pro Trader",
            "copy_ratio": 0.10,
            "is_active": True,
            "created_at": "2024-01-01 12:00:00"
        },
        {
            "id": 2,
            "leader_address": "0x9876543210fedcba9876543210fedcba98765432",
            "leader_name": "Elite Trader",
            "copy_ratio": 0.25,
            "is_active": False,
            "created_at": "2024-01-01 13:00:00"
        }
    ]

    db.toggle_subscription_status.return_value = True

    return db


@pytest.fixture
def handlers(mock_db):
    """Create handlers instance with mock database"""
    return CopyControlHandlers(mock_db)


@pytest.fixture
def mock_message():
    """Mock message"""
    message = MagicMock(spec=Message)
    message.from_user = User(id=123456, username="testuser", is_bot=False, first_name="Test")
    message.reply = AsyncMock()
    return message


class TestCopyStartHandler:
    """Test copy_start command handler"""

    @pytest.mark.asyncio
    async def test_handle_copy_start_unregistered_user(self, handlers, mock_message, mock_db):
        """Test copy_start command for unregistered user"""
        mock_db.get_user.return_value = None

        await handlers.handle_copy_start(mock_message)

        mock_message.reply.assert_called_once_with("❌ Please register first using /register")

    @pytest.mark.asyncio
    async def test_handle_copy_start_no_api_keys(self, handlers, mock_message, mock_db):
        """Test copy_start command without API keys"""
        mock_db.get_user.return_value = {
            "telegram_id": 123456,
            "encrypted_api_key": None,
            "encrypted_secret_key": None
        }

        await handlers.handle_copy_start(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "API Keys Required" in call_args[0][0]
        assert call_args[1]["parse_mode"] == "HTML"

    @pytest.mark.asyncio
    async def test_handle_copy_start_no_subscriptions(self, handlers, mock_message, mock_db):
        """Test copy_start command with no subscriptions"""
        mock_db.get_user_subscriptions.return_value = []

        await handlers.handle_copy_start(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "No Leaders Found" in call_args[0][0]
        assert "Use /copytrade to add leaders" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_handle_copy_start_all_already_active(self, handlers, mock_message, mock_db):
        """Test copy_start command when all subscriptions are already active"""
        # All active subscriptions
        mock_db.get_user_subscriptions.return_value = [
            {
                "id": 1,
                "leader_name": "Pro Trader",
                "copy_ratio": 0.10,
                "is_active": True
            },
            {
                "id": 2,
                "leader_name": "Elite Trader",
                "copy_ratio": 0.25,
                "is_active": True
            }
        ]

        await handlers.handle_copy_start(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "Copy Trading Already Active" in call_args[0][0]
        assert "All 2 of your subscriptions are already active" in call_args[0][0]
        assert "Pro Trader (10.0%)" in call_args[0][0]
        assert "Elite Trader (25.0%)" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_handle_copy_start_activate_inactive(self, handlers, mock_message, mock_db):
        """Test copy_start command activating inactive subscriptions"""
        await handlers.handle_copy_start(mock_message)

        # Verify toggle_subscription_status was called for inactive subscription
        mock_db.toggle_subscription_status.assert_called_once_with(2, True)  # Elite Trader (inactive)

        # Verify success message
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        message_text = call_args[0][0]

        assert "Copy Trading Started!" in message_text
        assert "Activated 1 subscription" in message_text
        assert "Now Active:" in message_text
        assert "Copy trading is now active for" in message_text

    @pytest.mark.asyncio
    async def test_handle_copy_start_toggle_failure(self, handlers, mock_message, mock_db):
        """Test copy_start command with toggle failure"""
        mock_db.toggle_subscription_status.return_value = False

        await handlers.handle_copy_start(mock_message)

        mock_message.reply.assert_called_once_with("❌ Failed to activate any subscriptions. Please try again later.")

    @pytest.mark.asyncio
    async def test_handle_copy_start_database_error(self, handlers, mock_message, mock_db):
        """Test copy_start command with database error"""
        mock_db.get_user.side_effect = Exception("Database error")

        await handlers.handle_copy_start(mock_message)

        mock_message.reply.assert_called_once_with("❌ Unable to start copy trading. Please try again later.")

    @pytest.mark.asyncio
    async def test_handle_copy_start_many_subscriptions(self, handlers, mock_message, mock_db):
        """Test copy_start command with many subscriptions (>5)"""
        # Create 7 subscriptions, some inactive
        subscriptions = []
        for i in range(7):
            subscriptions.append({
                "id": i + 1,
                "leader_name": f"Trader {i+1}",
                "copy_ratio": 0.10,
                "is_active": i < 3  # First 3 active, rest inactive
            })

        mock_db.get_user_subscriptions.return_value = subscriptions

        await handlers.handle_copy_start(mock_message)

        # Should call toggle for each inactive subscription (4 times)
        assert mock_db.toggle_subscription_status.call_count == 4

        # Verify message contains ellipsis for many subscriptions
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        message_text = call_args[0][0]
        assert "... and" in message_text


class TestCopyStopHandler:
    """Test copy_stop command handler"""

    @pytest.mark.asyncio
    async def test_handle_copy_stop_unregistered_user(self, handlers, mock_message, mock_db):
        """Test copy_stop command for unregistered user"""
        mock_db.get_user.return_value = None

        await handlers.handle_copy_stop(mock_message)

        mock_message.reply.assert_called_once_with("❌ Please register first using /register")

    @pytest.mark.asyncio
    async def test_handle_copy_stop_no_subscriptions(self, handlers, mock_message, mock_db):
        """Test copy_stop command with no subscriptions"""
        mock_db.get_user_subscriptions.return_value = []

        await handlers.handle_copy_stop(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "No Subscriptions Found" in call_args[0][0]
        assert "Use /copytrade to add leaders" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_handle_copy_stop_all_already_inactive(self, handlers, mock_message, mock_db):
        """Test copy_stop command when all subscriptions are already inactive"""
        # All inactive subscriptions
        mock_db.get_user_subscriptions.return_value = [
            {
                "id": 1,
                "leader_name": "Pro Trader",
                "copy_ratio": 0.10,
                "is_active": False
            },
            {
                "id": 2,
                "leader_name": "Elite Trader",
                "copy_ratio": 0.25,
                "is_active": False
            }
        ]

        await handlers.handle_copy_stop(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "Copy Trading Already Stopped" in call_args[0][0]
        assert "All 2 of your subscriptions are already inactive" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_handle_copy_stop_deactivate_active(self, handlers, mock_message, mock_db):
        """Test copy_stop command deactivating active subscriptions"""
        await handlers.handle_copy_stop(mock_message)

        # Verify toggle_subscription_status was called for active subscription
        mock_db.toggle_subscription_status.assert_called_once_with(1, False)  # Pro Trader (active)

        # Verify success message
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        message_text = call_args[0][0]

        assert "Copy Trading Stopped!" in message_text
        assert "Deactivated 1 subscription" in message_text
        assert "Stopped Leaders:" in message_text
        assert "Copy trading is now stopped for all leaders" in message_text
        assert "Use /copy_start to resume when ready" in message_text

    @pytest.mark.asyncio
    async def test_handle_copy_stop_toggle_failure(self, handlers, mock_message, mock_db):
        """Test copy_stop command with toggle failure"""
        mock_db.toggle_subscription_status.return_value = False

        await handlers.handle_copy_stop(mock_message)

        mock_message.reply.assert_called_once_with("❌ Failed to stop any subscriptions. Please try again later.")

    @pytest.mark.asyncio
    async def test_handle_copy_stop_database_error(self, handlers, mock_message, mock_db):
        """Test copy_stop command with database error"""
        mock_db.get_user.side_effect = Exception("Database error")

        await handlers.handle_copy_stop(mock_message)

        mock_message.reply.assert_called_once_with("❌ Unable to stop copy trading. Please try again later.")

    @pytest.mark.asyncio
    async def test_handle_copy_stop_many_subscriptions(self, handlers, mock_message, mock_db):
        """Test copy_stop command with many active subscriptions (>5)"""
        # Create 7 active subscriptions
        subscriptions = []
        for i in range(7):
            subscriptions.append({
                "id": i + 1,
                "leader_name": f"Trader {i+1}",
                "copy_ratio": 0.10,
                "is_active": True
            })

        mock_db.get_user_subscriptions.return_value = subscriptions

        await handlers.handle_copy_stop(mock_message)

        # Should call toggle for each active subscription (7 times)
        assert mock_db.toggle_subscription_status.call_count == 7

        # Verify message contains ellipsis for many subscriptions
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        message_text = call_args[0][0]
        assert "... and" in message_text

    @pytest.mark.asyncio
    async def test_handle_copy_stop_partial_failure(self, handlers, mock_message, mock_db):
        """Test copy_stop command with partial toggle failures"""
        # Setup multiple active subscriptions
        subscriptions = [
            {"id": 1, "leader_name": "Trader 1", "copy_ratio": 0.10, "is_active": True},
            {"id": 2, "leader_name": "Trader 2", "copy_ratio": 0.15, "is_active": True},
            {"id": 3, "leader_name": "Trader 3", "copy_ratio": 0.20, "is_active": True}
        ]
        mock_db.get_user_subscriptions.return_value = subscriptions

        # Mock toggle to succeed for some, fail for others
        def toggle_side_effect(sub_id, status):
            return sub_id != 2  # Fail for subscription id 2

        mock_db.toggle_subscription_status.side_effect = toggle_side_effect

        await handlers.handle_copy_stop(mock_message)

        # Should have attempted all 3 subscriptions
        assert mock_db.toggle_subscription_status.call_count == 3

        # Should show success for the 2 that worked
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        message_text = call_args[0][0]
        assert "Deactivated 2 subscription" in message_text

    @pytest.mark.asyncio
    async def test_copy_start_stop_cycle(self, handlers, mock_message, mock_db):
        """Test copy_start followed by copy_stop cycle"""
        # Start with mixed active/inactive
        original_subs = [
            {"id": 1, "leader_name": "Trader 1", "copy_ratio": 0.10, "is_active": True},
            {"id": 2, "leader_name": "Trader 2", "copy_ratio": 0.15, "is_active": False}
        ]
        mock_db.get_user_subscriptions.return_value = original_subs

        # Test copy_start
        await handlers.handle_copy_start(mock_message)

        # Should activate the inactive one
        mock_db.toggle_subscription_status.assert_called_with(2, True)

        # Reset mock for copy_stop test
        mock_db.toggle_subscription_status.reset_mock()
        mock_message.reply.reset_mock()

        # Now simulate all active for copy_stop
        all_active_subs = [
            {"id": 1, "leader_name": "Trader 1", "copy_ratio": 0.10, "is_active": True},
            {"id": 2, "leader_name": "Trader 2", "copy_ratio": 0.15, "is_active": True}
        ]
        mock_db.get_user_subscriptions.return_value = all_active_subs

        # Test copy_stop
        await handlers.handle_copy_stop(mock_message)

        # Should deactivate both active ones
        assert mock_db.toggle_subscription_status.call_count == 2
        mock_db.toggle_subscription_status.assert_any_call(1, False)
        mock_db.toggle_subscription_status.assert_any_call(2, False)