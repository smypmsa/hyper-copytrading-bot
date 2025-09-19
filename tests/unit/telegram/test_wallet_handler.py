"""
Tests for the wallet Telegram handler
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aiogram.types import Message, CallbackQuery, User
from aiogram.fsm.context import FSMContext

from src.telegram.handlers.wallet_handlers import WalletHandlers
from src.telegram.ui.states import WalletStates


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
        "encryption_salt": "salt_data",
        "created_at": "2024-01-01 12:00:00",
        "is_active": True,
        "last_login": "2024-01-02 10:00:00"
    }

    db.get_user_api_key.return_value = "0x1234567890abcdef1234567890abcdef12345678"
    db.get_user_secret_key.return_value = "0xabcdef1234567890abcdef1234567890abcdef12"
    db.update_user_api_keys.return_value = True

    return db


@pytest.fixture
def handlers(mock_db):
    """Create handlers instance with mock database"""
    return WalletHandlers(mock_db)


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
    state.update_data = AsyncMock()
    state.get_data = AsyncMock(return_value={
        "new_api_key": "0x1234567890abcdef1234567890abcdef12345678",
        "new_secret_key": "0xabcdef1234567890abcdef1234567890abcdef12"
    })
    return state


class TestWalletHandler:
    """Test wallet command handler"""

    @pytest.mark.asyncio
    async def test_handle_wallet_success(self, handlers, mock_message, mock_db):
        """Test successful wallet command"""
        await handlers.handle_wallet(mock_message)

        # Verify database calls
        mock_db.get_user.assert_called_once_with(123456)

        # Verify reply was called with proper message and keyboard
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args

        # Check that HTML parse mode is used
        assert call_args[1]["parse_mode"] == "HTML"

        # Check that inline keyboard is provided
        assert "reply_markup" in call_args[1]

        # Check message content
        message_text = call_args[0][0]
        assert "Wallet Management" in message_text
        assert "0x1234...5678" in message_text  # Masked address
        assert "Active" in message_text
        assert "Configured" in message_text

    @pytest.mark.asyncio
    async def test_handle_wallet_unregistered_user(self, handlers, mock_message, mock_db):
        """Test wallet command for unregistered user"""
        mock_db.get_user.return_value = None

        await handlers.handle_wallet(mock_message)

        mock_message.reply.assert_called_once_with("❌ Please register first using /register")

    @pytest.mark.asyncio
    async def test_handle_wallet_database_error(self, handlers, mock_message, mock_db):
        """Test wallet command with database error"""
        mock_db.get_user.side_effect = Exception("Database error")

        await handlers.handle_wallet(mock_message)

        mock_message.reply.assert_called_once_with("❌ Unable to load wallet information. Please try again later.")

    @pytest.mark.asyncio
    async def test_wallet_callback_info(self, handlers, mock_callback, mock_state, mock_db):
        """Test wallet info callback"""
        mock_callback.data = "wallet_info"

        await handlers.handle_wallet_callback(mock_callback, mock_state)

        # Verify message was edited
        mock_callback.message.edit_text.assert_called_once()
        call_args = mock_callback.message.edit_text.call_args

        assert "Wallet Information" in call_args[0][0]
        assert "Account Details:" in call_args[0][0]
        assert "API Configuration:" in call_args[0][0]
        assert call_args[1]["parse_mode"] == "HTML"

    @pytest.mark.asyncio
    async def test_wallet_callback_update_keys(self, handlers, mock_callback, mock_state):
        """Test update keys callback"""
        mock_callback.data = "wallet_update_keys"

        await handlers.handle_wallet_callback(mock_callback, mock_state)

        # Verify state was set
        mock_state.set_state.assert_called_once_with(WalletStates.waiting_for_new_api_key)

        # Verify new message was sent (not edited)
        mock_callback.message.answer.assert_called_once()
        call_args = mock_callback.message.answer.call_args
        assert "Update API Keys" in call_args[0][0]
        assert "Warning:" in call_args[0][0]
        assert "reply_markup" in call_args[1]

    @pytest.mark.asyncio
    async def test_wallet_callback_balance(self, handlers, mock_callback, mock_state):
        """Test balance check callback"""
        mock_callback.data = "wallet_balance"

        await handlers.handle_wallet_callback(mock_callback, mock_state)

        # Verify callback answer was called
        mock_callback.answer.assert_called()

        # Verify new message was sent with placeholder content
        mock_callback.message.answer.assert_called_once()
        call_args = mock_callback.message.answer.call_args
        assert "Account Balance" in call_args[0][0]
        assert "Feature coming soon!" in call_args[0][0]
        assert "reply_markup" in call_args[1]

    @pytest.mark.asyncio
    async def test_wallet_callback_test_with_keys(self, handlers, mock_callback, mock_state, mock_db):
        """Test connection test callback with configured keys"""
        mock_callback.data = "wallet_test"

        await handlers.handle_wallet_callback(mock_callback, mock_state)

        # Verify API key retrieval
        mock_db.get_user_api_key.assert_called_once_with(123456)
        mock_db.get_user_secret_key.assert_called_once_with(123456)

        # Verify callback answer
        mock_callback.answer.assert_called()

        # Verify success message sent as new message
        mock_callback.message.answer.assert_called_once()
        call_args = mock_callback.message.answer.call_args
        assert "Connection Test" in call_args[0][0]
        assert "API keys are configured" in call_args[0][0]
        assert "reply_markup" in call_args[1]

    @pytest.mark.asyncio
    async def test_wallet_callback_test_without_keys(self, handlers, mock_callback, mock_state, mock_db):
        """Test connection test callback without configured keys"""
        mock_callback.data = "wallet_test"
        mock_db.get_user_api_key.return_value = None
        mock_db.get_user_secret_key.return_value = None

        await handlers.handle_wallet_callback(mock_callback, mock_state)

        # Verify error message sent as new message
        mock_callback.message.answer.assert_called_once()
        call_args = mock_callback.message.answer.call_args
        assert "Connection Test" in call_args[0][0]
        assert "API keys not configured" in call_args[0][0]
        assert "reply_markup" in call_args[1]

    @pytest.mark.asyncio
    async def test_wallet_callback_back(self, handlers, mock_callback, mock_state):
        """Test back button callback"""
        mock_callback.data = "wallet_back"

        with patch.object(handlers, '_show_wallet_menu', new_callable=AsyncMock) as mock_show:
            await handlers.handle_wallet_callback(mock_callback, mock_state)

        mock_show.assert_called_once_with(mock_callback.message, 123456)

    @pytest.mark.asyncio
    async def test_wallet_callback_cancel_update(self, handlers, mock_callback, mock_state):
        """Test cancel update button callback"""
        mock_callback.data = "wallet_cancel_update"

        with patch.object(handlers, '_show_wallet_menu', new_callable=AsyncMock) as mock_show:
            await handlers.handle_wallet_callback(mock_callback, mock_state)

        # Verify state was cleared
        mock_state.clear.assert_called_once()

        # Verify callback answer was called (without specific message as it's called at the end)
        mock_callback.answer.assert_called()

        # Verify wallet menu was shown
        mock_show.assert_called_once_with(mock_callback.message, 123456)

    @pytest.mark.asyncio
    async def test_process_new_api_key_valid(self, handlers, mock_message, mock_state):
        """Test processing valid new API key"""
        mock_message.text = "0x1234567890abcdef1234567890abcdef12345678"

        await handlers.process_new_api_key(mock_message, mock_state)

        # Verify state update and transition
        mock_state.update_data.assert_called_once_with(new_api_key="0x1234567890abcdef1234567890abcdef12345678")
        mock_state.set_state.assert_called_once_with(WalletStates.waiting_for_new_secret_key)

        # Verify success message
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "New Secret Key" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_process_new_api_key_invalid_format(self, handlers, mock_message, mock_state):
        """Test processing invalid API key format"""
        mock_message.text = "invalid_key"

        await handlers.process_new_api_key(mock_message, mock_state)

        # Verify no state changes
        mock_state.update_data.assert_not_called()
        mock_state.set_state.assert_not_called()

        # Verify error message
        mock_message.reply.assert_called_once_with("❌ Invalid API key format. Must start with '0x' and be at least 42 characters. Please try again:")

    @pytest.mark.asyncio
    async def test_process_new_api_key_too_short(self, handlers, mock_message, mock_state):
        """Test processing API key that's too short"""
        mock_message.text = "0x123"

        await handlers.process_new_api_key(mock_message, mock_state)

        mock_state.update_data.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Invalid API key format. Must start with '0x' and be at least 42 characters. Please try again:")

    @pytest.mark.asyncio
    async def test_process_new_secret_key_valid(self, handlers, mock_message, mock_state):
        """Test processing valid new secret key"""
        mock_message.text = "0xabcdef1234567890abcdef1234567890abcdef12"

        await handlers.process_new_secret_key(mock_message, mock_state)

        # Verify state update and transition
        mock_state.update_data.assert_called_once_with(new_secret_key="0xabcdef1234567890abcdef1234567890abcdef12")
        mock_state.set_state.assert_called_once_with(WalletStates.waiting_for_wallet_confirmation)

        # Verify confirmation message
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "Confirm API Key Update" in call_args[0][0]
        assert "Warning:" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_process_new_secret_key_invalid_format(self, handlers, mock_message, mock_state):
        """Test processing invalid secret key format"""
        mock_message.text = "invalid_secret"

        await handlers.process_new_secret_key(mock_message, mock_state)

        mock_state.update_data.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Invalid secret key format. Must start with '0x' and be at least 42 characters. Please try again:")

    @pytest.mark.asyncio
    async def test_process_wallet_confirmation_confirm(self, handlers, mock_message, mock_state, mock_db):
        """Test wallet confirmation with CONFIRM"""
        mock_message.text = "CONFIRM"

        await handlers.process_wallet_confirmation(mock_message, mock_state)

        # Verify state data retrieval
        mock_state.get_data.assert_called_once()

        # Verify database update
        mock_db.update_user_api_keys.assert_called_once_with(
            123456,
            "0x1234567890abcdef1234567890abcdef12345678",
            "0xabcdef1234567890abcdef1234567890abcdef12"
        )

        # Verify success message
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "API Keys Updated Successfully!" in call_args[0][0]

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_wallet_confirmation_cancel(self, handlers, mock_message, mock_state, mock_db):
        """Test wallet confirmation with CANCEL"""
        mock_message.text = "CANCEL"

        await handlers.process_wallet_confirmation(mock_message, mock_state)

        # Verify no database update
        mock_db.update_user_api_keys.assert_not_called()

        # Verify cancellation message
        mock_message.reply.assert_called_once_with("❌ API key update cancelled. Your current keys remain unchanged.")

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_wallet_confirmation_invalid_response(self, handlers, mock_message, mock_state, mock_db):
        """Test wallet confirmation with invalid response"""
        mock_message.text = "MAYBE"

        await handlers.process_wallet_confirmation(mock_message, mock_state)

        # Verify no database update
        mock_db.update_user_api_keys.assert_not_called()

        # Verify retry message
        mock_message.reply.assert_called_once_with("❌ Please type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:", parse_mode="HTML")

        # Verify state NOT cleared (waiting for proper response)
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_wallet_confirmation_missing_data(self, handlers, mock_message, mock_state, mock_db):
        """Test wallet confirmation with missing state data"""
        mock_message.text = "CONFIRM"
        mock_state.get_data.return_value = {}  # Missing keys

        await handlers.process_wallet_confirmation(mock_message, mock_state)

        # Verify no database update
        mock_db.update_user_api_keys.assert_not_called()

        # Verify error message
        mock_message.reply.assert_called_once_with("❌ Error: Missing key data. Please start over with /wallet")

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_wallet_confirmation_database_failure(self, handlers, mock_message, mock_state, mock_db):
        """Test wallet confirmation with database update failure"""
        mock_message.text = "CONFIRM"
        mock_db.update_user_api_keys.return_value = False

        await handlers.process_wallet_confirmation(mock_message, mock_state)

        # Verify failure message
        mock_message.reply.assert_called_once_with("❌ Failed to update API keys. Please try again later.")

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_show_wallet_menu_helper(self, handlers, mock_db):
        """Test _show_wallet_menu helper method"""
        mock_message = MagicMock()
        mock_message.edit_text = AsyncMock()

        await handlers._show_wallet_menu(mock_message, 123456)

        # Verify database call
        mock_db.get_user.assert_called_once_with(123456)

        # Verify message edit
        mock_message.edit_text.assert_called_once()
        call_args = mock_message.edit_text.call_args

        assert call_args[1]["parse_mode"] == "HTML"
        assert "reply_markup" in call_args[1]

        message_text = call_args[0][0]
        assert "Wallet Management" in message_text
        assert "0x1234...5678" in message_text  # Masked address

    @pytest.mark.asyncio
    async def test_address_masking_short_address(self, handlers, mock_message, mock_db):
        """Test address masking for short addresses"""
        mock_db.get_user.return_value = {
            "telegram_id": 123456,
            "username": "testuser",
            "wallet_address": "0x123",  # Short address
            "encrypted_api_key": "encrypted_api_key_data",
            "created_at": "2024-01-01 12:00:00",
            "is_active": True
        }

        await handlers.handle_wallet(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        message_text = call_args[0][0]

        # Short address should not be masked
        assert "0x123" in message_text

    @pytest.mark.asyncio
    async def test_address_masking_no_address(self, handlers, mock_message, mock_db):
        """Test behavior when wallet address is not set"""
        mock_db.get_user.return_value = {
            "telegram_id": 123456,
            "username": "testuser",
            "wallet_address": None,  # No address
            "encrypted_api_key": None,
            "created_at": "2024-01-01 12:00:00",
            "is_active": True
        }

        await handlers.handle_wallet(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        message_text = call_args[0][0]

        assert "Not set" in message_text