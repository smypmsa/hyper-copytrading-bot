"""
Tests for the settings Telegram handler
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aiogram.types import Message, CallbackQuery, User
from aiogram.fsm.context import FSMContext

from src.telegram.handlers.settings_handlers import SettingsHandlers
from src.telegram.ui.states import SettingsStates


@pytest.fixture
def mock_db():
    """Mock database manager"""
    db = AsyncMock()

    # Mock user data
    db.get_user.return_value = {
        "telegram_id": 123456,
        "username": "testuser",
        "wallet_address": "0x123...",
        "is_active": True,
        "created_at": "2024-01-01 12:00:00"
    }

    # Mock default settings
    db.get_user_settings.return_value = {
        "max_position_size": "1000",
        "max_daily_loss": "100",
        "max_leverage": 5,
        "risk_level": "medium",
        "notifications_enabled": True
    }

    db.update_user_settings.return_value = True

    return db


@pytest.fixture
def handlers(mock_db):
    """Create handlers instance with mock database"""
    return SettingsHandlers(mock_db)


@pytest.fixture
def mock_message():
    """Mock message"""
    message = MagicMock(spec=Message)
    message.from_user = User(id=123456, username="testuser", is_bot=False, first_name="Test")
    message.reply = AsyncMock()
    return message


@pytest.fixture
def mock_callback():
    """Mock callback query"""
    callback = MagicMock(spec=CallbackQuery)
    callback.from_user = User(id=123456, username="testuser", is_bot=False, first_name="Test")
    callback.answer = AsyncMock()
    callback.message = MagicMock()
    callback.message.edit_text = AsyncMock()
    callback.message.answer = AsyncMock()
    return callback


@pytest.fixture
def mock_state():
    """Mock FSM state"""
    state = AsyncMock(spec=FSMContext)
    state.set_state = AsyncMock()
    state.clear = AsyncMock()
    return state


class TestSettingsHandler:
    """Test settings command handler"""

    @pytest.mark.asyncio
    async def test_handle_settings_success(self, handlers, mock_message, mock_db):
        """Test successful settings command"""
        await handlers.handle_settings(mock_message)

        # Verify database calls
        mock_db.get_user.assert_called_once_with(123456)
        mock_db.get_user_settings.assert_called_once_with(123456)

        # Verify reply was called with proper message and keyboard
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args

        # Check that HTML parse mode is used
        assert call_args[1]["parse_mode"] == "HTML"

        # Check that inline keyboard is provided
        assert "reply_markup" in call_args[1]

        # Check message content
        message_text = call_args[0][0]
        assert "Settings Menu" in message_text
        assert "Max Position Size: <code>$1000</code>" in message_text
        assert "Max Daily Loss: <code>$100</code>" in message_text
        assert "Max Leverage: <code>5x</code>" in message_text
        assert "Risk Level: <code>Medium</code>" in message_text
        assert "Notifications: <code>Enabled</code>" in message_text

    @pytest.mark.asyncio
    async def test_handle_settings_unregistered_user(self, handlers, mock_message, mock_db):
        """Test settings command for unregistered user"""
        mock_db.get_user.return_value = None

        await handlers.handle_settings(mock_message)

        mock_message.reply.assert_called_once_with("❌ Please register first using /register")

    @pytest.mark.asyncio
    async def test_handle_settings_database_error(self, handlers, mock_message, mock_db):
        """Test settings command with database error"""
        mock_db.get_user.side_effect = Exception("Database error")

        await handlers.handle_settings(mock_message)

        mock_message.reply.assert_called_once_with("❌ Unable to load settings. Please try again later.")

    @pytest.mark.asyncio
    async def test_settings_callback_max_position(self, handlers, mock_callback, mock_state):
        """Test max position callback"""
        mock_callback.data = "settings_max_position"

        await handlers.handle_settings_callback(mock_callback, mock_state)

        # Verify state was set
        mock_state.set_state.assert_called_once_with(SettingsStates.waiting_for_max_position_size)

        # Verify new message was sent (not edited)
        mock_callback.message.answer.assert_called_once()
        call_args = mock_callback.message.answer.call_args
        assert "Max Position Size" in call_args[0][0]
        assert call_args[1]["parse_mode"] == "HTML"
        assert "reply_markup" in call_args[1]

    @pytest.mark.asyncio
    async def test_settings_callback_max_loss(self, handlers, mock_callback, mock_state):
        """Test max daily loss callback"""
        mock_callback.data = "settings_max_loss"

        await handlers.handle_settings_callback(mock_callback, mock_state)

        mock_state.set_state.assert_called_once_with(SettingsStates.waiting_for_max_daily_loss)
        mock_callback.message.answer.assert_called_once()

    @pytest.mark.asyncio
    async def test_settings_callback_max_leverage(self, handlers, mock_callback, mock_state):
        """Test max leverage callback"""
        mock_callback.data = "settings_max_leverage"

        await handlers.handle_settings_callback(mock_callback, mock_state)

        mock_state.set_state.assert_called_once_with(SettingsStates.waiting_for_max_leverage)
        mock_callback.message.answer.assert_called_once()

    @pytest.mark.asyncio
    async def test_settings_callback_notifications_toggle(self, handlers, mock_callback, mock_state, mock_db):
        """Test notifications toggle callback"""
        mock_callback.data = "settings_notifications"

        # Mock _show_settings_menu
        with patch.object(handlers, '_show_settings_menu', new_callable=AsyncMock) as mock_show:
            await handlers.handle_settings_callback(mock_callback, mock_state)

        # Verify settings were updated (notifications toggled from True to False)
        mock_db.update_user_settings.assert_called_once_with(123456, {"notifications_enabled": False})

        # Verify callback answer
        mock_callback.answer.assert_called()

        # Verify menu was refreshed
        mock_show.assert_called_once_with(mock_callback.message, 123456)

    @pytest.mark.asyncio
    async def test_settings_callback_risk_level_menu(self, handlers, mock_callback, mock_state):
        """Test risk level menu callback"""
        mock_callback.data = "settings_risk_level"

        await handlers.handle_settings_callback(mock_callback, mock_state)

        mock_callback.message.edit_text.assert_called_once()
        call_args = mock_callback.message.edit_text.call_args

        assert "Risk Level" in call_args[0][0]
        assert "Low" in call_args[0][0]
        assert "Medium" in call_args[0][0]
        assert "High" in call_args[0][0]

        # Check that reply markup with risk level buttons is provided
        assert "reply_markup" in call_args[1]

    @pytest.mark.asyncio
    async def test_settings_callback_risk_level_selection(self, handlers, mock_callback, mock_state, mock_db):
        """Test risk level selection callback"""
        mock_callback.data = "settings_risk_high"

        with patch.object(handlers, '_show_settings_menu', new_callable=AsyncMock) as mock_show:
            await handlers.handle_settings_callback(mock_callback, mock_state)

        # Verify risk level was updated
        mock_db.update_user_settings.assert_called_once_with(123456, {"risk_level": "high"})

        # Verify callback answer
        mock_callback.answer.assert_called()

        # Verify menu was refreshed
        mock_show.assert_called_once()

    @pytest.mark.asyncio
    async def test_settings_callback_view_all(self, handlers, mock_callback, mock_state, mock_db):
        """Test view all settings callback"""
        mock_callback.data = "settings_view_all"

        await handlers.handle_settings_callback(mock_callback, mock_state)

        mock_callback.message.answer.assert_called_once()
        call_args = mock_callback.message.answer.call_args

        message_text = call_args[0][0]
        assert "All Settings" in message_text
        assert "Max Position Size:" in message_text
        assert "Max Daily Loss:" in message_text
        assert "Max Leverage:" in message_text
        assert "Risk Level:" in message_text
        assert "Notifications:" in message_text
        assert "reply_markup" in call_args[1]

    @pytest.mark.asyncio
    async def test_process_max_position_size_valid(self, handlers, mock_message, mock_state, mock_db):
        """Test processing valid max position size"""
        mock_message.text = "2000"

        await handlers.process_max_position_size(mock_message, mock_state)

        # Verify database update
        mock_db.update_user_settings.assert_called_once_with(123456, {"max_position_size": "2000.0"})

        # Verify success message with back button
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "✅ Max position size updated to $2000.0" in call_args[0][0]
        assert "reply_markup" in call_args[1]

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_max_position_size_invalid_zero(self, handlers, mock_message, mock_state, mock_db):
        """Test processing invalid (zero) max position size"""
        mock_message.text = "0"

        await handlers.process_max_position_size(mock_message, mock_state)

        # Verify no database update
        mock_db.update_user_settings.assert_not_called()

        # Verify error message
        mock_message.reply.assert_called_once_with("❌ Position size must be greater than 0. Please try again:")

        # Verify state not cleared
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_max_position_size_invalid_too_large(self, handlers, mock_message, mock_state, mock_db):
        """Test processing invalid (too large) max position size"""
        mock_message.text = "200000"

        await handlers.process_max_position_size(mock_message, mock_state)

        mock_db.update_user_settings.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Position size too large (max $100,000). Please try again:")
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_max_position_size_invalid_format(self, handlers, mock_message, mock_state, mock_db):
        """Test processing invalid format max position size"""
        mock_message.text = "not_a_number"

        await handlers.process_max_position_size(mock_message, mock_state)

        mock_db.update_user_settings.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Invalid number format. Please enter a valid amount:")
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_max_daily_loss_valid(self, handlers, mock_message, mock_state, mock_db):
        """Test processing valid max daily loss"""
        mock_message.text = "200"

        await handlers.process_max_daily_loss(mock_message, mock_state)

        mock_db.update_user_settings.assert_called_once_with(123456, {"max_daily_loss": "200.0"})

        # Verify success message with back button
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "✅ Max daily loss updated to $200.0" in call_args[0][0]
        assert "reply_markup" in call_args[1]

        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_max_daily_loss_invalid_zero(self, handlers, mock_message, mock_state, mock_db):
        """Test processing invalid (zero) max daily loss"""
        mock_message.text = "0"

        await handlers.process_max_daily_loss(mock_message, mock_state)

        mock_db.update_user_settings.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Daily loss limit must be greater than 0. Please try again:")
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_max_daily_loss_invalid_too_large(self, handlers, mock_message, mock_state, mock_db):
        """Test processing invalid (too large) max daily loss"""
        mock_message.text = "20000"

        await handlers.process_max_daily_loss(mock_message, mock_state)

        mock_db.update_user_settings.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Daily loss limit too high (max $10,000). Please try again:")
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_max_leverage_valid(self, handlers, mock_message, mock_state, mock_db):
        """Test processing valid max leverage"""
        mock_message.text = "10"

        await handlers.process_max_leverage(mock_message, mock_state)

        mock_db.update_user_settings.assert_called_once_with(123456, {"max_leverage": 10})

        # Verify success message with back button
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "✅ Max leverage updated to 10x" in call_args[0][0]
        assert "reply_markup" in call_args[1]

        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_max_leverage_invalid_range(self, handlers, mock_message, mock_state, mock_db):
        """Test processing invalid leverage (out of range)"""
        mock_message.text = "25"

        await handlers.process_max_leverage(mock_message, mock_state)

        mock_db.update_user_settings.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Leverage must be between 1 and 20. Please try again:")
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_max_leverage_invalid_format(self, handlers, mock_message, mock_state, mock_db):
        """Test processing invalid format leverage"""
        mock_message.text = "five"

        await handlers.process_max_leverage(mock_message, mock_state)

        mock_db.update_user_settings.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Invalid number format. Please enter a valid leverage (1-20):")
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_show_settings_menu_helper(self, handlers, mock_db):
        """Test _show_settings_menu helper method"""
        mock_message = MagicMock()
        mock_message.edit_text = AsyncMock()

        await handlers._show_settings_menu(mock_message, 123456)

        # Verify database call
        mock_db.get_user_settings.assert_called_once_with(123456)

        # Verify message edit
        mock_message.edit_text.assert_called_once()
        call_args = mock_message.edit_text.call_args

        assert call_args[1]["parse_mode"] == "HTML"
        assert "reply_markup" in call_args[1]

        message_text = call_args[0][0]
        assert "Settings Menu" in message_text

    @pytest.mark.asyncio
    async def test_settings_callback_cancel(self, handlers, mock_callback, mock_state):
        """Test cancel callback"""
        mock_callback.data = "settings_cancel"

        with patch.object(handlers, '_show_settings_menu', new_callable=AsyncMock) as mock_show:
            await handlers.handle_settings_callback(mock_callback, mock_state)

        # Verify state was cleared
        mock_state.clear.assert_called_once()

        # Verify callback answer was called
        mock_callback.answer.assert_called()

        # Verify settings menu was shown
        mock_show.assert_called_once_with(mock_callback.message, 123456)