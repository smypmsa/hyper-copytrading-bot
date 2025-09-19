"""
Tests for the copytrade Telegram handler
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aiogram.types import Message, CallbackQuery, User
from aiogram.fsm.context import FSMContext

from src.telegram.handlers.copytrade_handlers import CopytradeHandlers
from src.telegram.ui.states import LeaderSetupStates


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

    # Mock subscriptions data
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

    db.create_leader.return_value = True
    db.create_subscription.return_value = True

    return db


@pytest.fixture
def handlers(mock_db):
    """Create handlers instance with mock database"""
    return CopytradeHandlers(mock_db)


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
    return callback


@pytest.fixture
def mock_state():
    """Mock FSM state"""
    state = AsyncMock(spec=FSMContext)
    state.set_state = AsyncMock()
    state.clear = AsyncMock()
    state.update_data = AsyncMock()
    state.get_data = AsyncMock(return_value={
        "leader_address": "0xabcdef1234567890abcdef1234567890abcdef12",
        "copy_ratio": 0.15,
        "copy_ratio_pct": 15.0
    })
    return state


class TestCopytradeHandler:
    """Test copytrade command handler"""

    @pytest.mark.asyncio
    async def test_handle_copytrade_success(self, handlers, mock_message, mock_db):
        """Test successful copytrade command"""
        await handlers.handle_copytrade(mock_message)

        # Verify database calls
        mock_db.get_user.assert_called_once_with(123456)
        mock_db.get_user_subscriptions.assert_called_once_with(123456)

        # Verify reply was called with proper message and keyboard
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args

        # Check that HTML parse mode is used
        assert call_args[1]["parse_mode"] == "HTML"

        # Check that inline keyboard is provided
        assert "reply_markup" in call_args[1]

        # Check message content
        message_text = call_args[0][0]
        assert "Copy Trading Management" in message_text
        assert "Total Leaders: <code>2</code>" in message_text
        assert "Active: <code>1</code>" in message_text
        assert "Inactive: <code>1</code>" in message_text

    @pytest.mark.asyncio
    async def test_handle_copytrade_unregistered_user(self, handlers, mock_message, mock_db):
        """Test copytrade command for unregistered user"""
        mock_db.get_user.return_value = None

        await handlers.handle_copytrade(mock_message)

        mock_message.reply.assert_called_once_with("❌ Please register first using /register")

    @pytest.mark.asyncio
    async def test_handle_copytrade_database_error(self, handlers, mock_message, mock_db):
        """Test copytrade command with database error"""
        mock_db.get_user.side_effect = Exception("Database error")

        await handlers.handle_copytrade(mock_message)

        mock_message.reply.assert_called_once_with("❌ Unable to load copy trading information. Please try again later.")

    @pytest.mark.asyncio
    async def test_copytrade_callback_add_leader(self, handlers, mock_callback, mock_state):
        """Test add leader callback"""
        mock_callback.data = "copytrade_add_leader"

        await handlers.handle_copytrade_callback(mock_callback, mock_state)

        # Verify state was set
        mock_state.set_state.assert_called_once_with(LeaderSetupStates.waiting_for_address)

        # Verify message was edited
        mock_callback.message.edit_text.assert_called_once()
        call_args = mock_callback.message.edit_text.call_args
        assert "Add New Leader" in call_args[0][0]
        assert "wallet address" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_copytrade_callback_view_subs_with_data(self, handlers, mock_callback, mock_state, mock_db):
        """Test view subscriptions callback with existing data"""
        mock_callback.data = "copytrade_view_subs"

        await handlers.handle_copytrade_callback(mock_callback, mock_state)

        # Verify message was edited with subscription data
        mock_callback.message.edit_text.assert_called_once()
        call_args = mock_callback.message.edit_text.call_args

        message_text = call_args[0][0]
        assert "Your Subscriptions" in message_text
        assert "Pro Trader" in message_text
        assert "Elite Trader" in message_text
        assert "10.0%" in message_text
        assert "25.0%" in message_text
        assert "🟢 Active" in message_text
        assert "🔴 Inactive" in message_text

    @pytest.mark.asyncio
    async def test_copytrade_callback_view_subs_empty(self, handlers, mock_callback, mock_state, mock_db):
        """Test view subscriptions callback with no data"""
        mock_callback.data = "copytrade_view_subs"
        mock_db.get_user_subscriptions.return_value = []

        await handlers.handle_copytrade_callback(mock_callback, mock_state)

        mock_callback.message.edit_text.assert_called_once()
        call_args = mock_callback.message.edit_text.call_args

        message_text = call_args[0][0]
        assert "No leaders found" in message_text
        assert "haven't subscribed to any leaders yet" in message_text

    @pytest.mark.asyncio
    async def test_copytrade_callback_manage_with_data(self, handlers, mock_callback, mock_state, mock_db):
        """Test manage callback with existing subscriptions"""
        mock_callback.data = "copytrade_manage"

        await handlers.handle_copytrade_callback(mock_callback, mock_state)

        mock_callback.message.edit_text.assert_called_once()
        call_args = mock_callback.message.edit_text.call_args

        message_text = call_args[0][0]
        assert "Manage Active Leaders" in message_text
        assert "Select a leader" in message_text

        # Check that reply markup contains leader buttons
        assert "reply_markup" in call_args[1]

    @pytest.mark.asyncio
    async def test_copytrade_callback_manage_empty(self, handlers, mock_callback, mock_state, mock_db):
        """Test manage callback with no subscriptions"""
        mock_callback.data = "copytrade_manage"
        mock_db.get_user_subscriptions.return_value = []

        await handlers.handle_copytrade_callback(mock_callback, mock_state)

        mock_callback.message.edit_text.assert_called_once()
        call_args = mock_callback.message.edit_text.call_args

        message_text = call_args[0][0]
        assert "No subscriptions found" in message_text

    @pytest.mark.asyncio
    async def test_copytrade_callback_back(self, handlers, mock_callback, mock_state):
        """Test back button callback"""
        mock_callback.data = "copytrade_back"

        with patch.object(handlers, '_show_copytrade_menu', new_callable=AsyncMock) as mock_show:
            await handlers.handle_copytrade_callback(mock_callback, mock_state)

        mock_show.assert_called_once_with(mock_callback.message, 123456)

    @pytest.mark.asyncio
    async def test_copytrade_callback_leader_management(self, handlers, mock_callback, mock_state, mock_db):
        """Test individual leader management callback"""
        mock_callback.data = "copytrade_leader_0xabcdef12"

        with patch.object(handlers, '_show_leader_management', new_callable=AsyncMock) as mock_show:
            await handlers.handle_copytrade_callback(mock_callback, mock_state)

        # Verify that leader management was called with the correct subscription
        mock_show.assert_called_once()
        call_args = mock_show.call_args
        subscription = call_args[0][2]  # Third argument is the subscription
        assert subscription["leader_address"] == "0xabcdef1234567890abcdef1234567890abcdef12"

    @pytest.mark.asyncio
    async def test_process_leader_address_valid(self, handlers, mock_message, mock_state, mock_db):
        """Test processing valid leader address"""
        mock_message.text = "0xabcdef1234567890abcdef1234567890abcdef12"
        mock_db.get_user_subscriptions.return_value = []  # No existing subscriptions

        await handlers.process_leader_address(mock_message, mock_state)

        # Verify state update and transition
        mock_state.update_data.assert_called_once_with(leader_address="0xabcdef1234567890abcdef1234567890abcdef12")
        mock_state.set_state.assert_called_once_with(LeaderSetupStates.waiting_for_ratio)

        # Verify success message
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "Copy Ratio" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_process_leader_address_invalid_format(self, handlers, mock_message, mock_state):
        """Test processing invalid address format"""
        mock_message.text = "invalid_address"

        await handlers.process_leader_address(mock_message, mock_state)

        # Verify no state changes
        mock_state.update_data.assert_not_called()
        mock_state.set_state.assert_not_called()

        # Verify error message
        mock_message.reply.assert_called_once_with("❌ Invalid address format. Must be a valid Ethereum address (0x...). Please try again:")

    @pytest.mark.asyncio
    async def test_process_leader_address_too_short(self, handlers, mock_message, mock_state):
        """Test processing address that's too short"""
        mock_message.text = "0x123"

        await handlers.process_leader_address(mock_message, mock_state)

        mock_state.update_data.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Invalid address format. Must be a valid Ethereum address (0x...). Please try again:")

    @pytest.mark.asyncio
    async def test_process_leader_address_already_subscribed(self, handlers, mock_message, mock_state, mock_db):
        """Test processing address user is already subscribed to"""
        mock_message.text = "0xabcdef1234567890abcdef1234567890abcdef12"

        await handlers.process_leader_address(mock_message, mock_state)

        mock_state.update_data.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ You are already subscribed to this leader. Please enter a different address:")

    @pytest.mark.asyncio
    async def test_process_copy_ratio_valid(self, handlers, mock_message, mock_state):
        """Test processing valid copy ratio"""
        mock_message.text = "15"

        await handlers.process_copy_ratio(mock_message, mock_state)

        # Verify state update and transition
        mock_state.update_data.assert_called_once_with(copy_ratio=0.15, copy_ratio_pct=15.0)
        mock_state.set_state.assert_called_once_with(LeaderSetupStates.waiting_for_confirmation)

        # Verify confirmation message
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "Confirm Leader Subscription" in call_args[0][0]
        assert "15.0%" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_process_copy_ratio_invalid_range_low(self, handlers, mock_message, mock_state):
        """Test processing copy ratio that's too low"""
        mock_message.text = "0"

        await handlers.process_copy_ratio(mock_message, mock_state)

        mock_state.update_data.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Copy ratio must be between 1 and 100 percent. Please try again:")

    @pytest.mark.asyncio
    async def test_process_copy_ratio_invalid_range_high(self, handlers, mock_message, mock_state):
        """Test processing copy ratio that's too high"""
        mock_message.text = "150"

        await handlers.process_copy_ratio(mock_message, mock_state)

        mock_state.update_data.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Copy ratio must be between 1 and 100 percent. Please try again:")

    @pytest.mark.asyncio
    async def test_process_copy_ratio_invalid_format(self, handlers, mock_message, mock_state):
        """Test processing invalid copy ratio format"""
        mock_message.text = "not_a_number"

        await handlers.process_copy_ratio(mock_message, mock_state)

        mock_state.update_data.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ Invalid number format. Please enter a number between 1 and 100:")

    @pytest.mark.asyncio
    async def test_process_leader_confirmation_confirm(self, handlers, mock_message, mock_state, mock_db):
        """Test leader confirmation with CONFIRM"""
        mock_message.text = "CONFIRM"

        await handlers.process_leader_confirmation(mock_message, mock_state)

        # Verify state data retrieval
        mock_state.get_data.assert_called_once()

        # Verify leader creation and subscription
        mock_db.create_leader.assert_called_once_with(
            "0xabcdef1234567890abcdef1234567890abcdef12",
            "Trader 0xabcdef..."
        )
        mock_db.create_subscription.assert_called_once_with(
            123456,
            "0xabcdef1234567890abcdef1234567890abcdef12",
            0.15
        )

        # Verify success message
        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "Leader Subscription Created!" in call_args[0][0]

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_leader_confirmation_cancel(self, handlers, mock_message, mock_state, mock_db):
        """Test leader confirmation with CANCEL"""
        mock_message.text = "CANCEL"

        await handlers.process_leader_confirmation(mock_message, mock_state)

        # Verify no database operations
        mock_db.create_leader.assert_not_called()
        mock_db.create_subscription.assert_not_called()

        # Verify cancellation message
        mock_message.reply.assert_called_once_with("❌ Leader subscription cancelled.")

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_leader_confirmation_invalid_response(self, handlers, mock_message, mock_state, mock_db):
        """Test leader confirmation with invalid response"""
        mock_message.text = "MAYBE"

        await handlers.process_leader_confirmation(mock_message, mock_state)

        # Verify no database operations
        mock_db.create_leader.assert_not_called()
        mock_db.create_subscription.assert_not_called()

        # Verify retry message
        mock_message.reply.assert_called_once_with("❌ Please type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:", parse_mode="HTML")

        # Verify state NOT cleared (waiting for proper response)
        mock_state.clear.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_leader_confirmation_missing_data(self, handlers, mock_message, mock_state, mock_db):
        """Test leader confirmation with missing state data"""
        mock_message.text = "CONFIRM"
        mock_state.get_data.return_value = {}  # Missing data

        await handlers.process_leader_confirmation(mock_message, mock_state)

        # Verify no database operations
        mock_db.create_leader.assert_not_called()
        mock_db.create_subscription.assert_not_called()

        # Verify error message
        mock_message.reply.assert_called_once_with("❌ Error: Missing subscription data. Please start over with /copytrade")

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_leader_confirmation_database_failure(self, handlers, mock_message, mock_state, mock_db):
        """Test leader confirmation with database subscription failure"""
        mock_message.text = "CONFIRM"
        mock_db.create_subscription.return_value = False

        await handlers.process_leader_confirmation(mock_message, mock_state)

        # Verify failure message
        mock_message.reply.assert_called_once_with("❌ Failed to create subscription. Please try again later.")

        # Verify state cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_show_copytrade_menu_helper(self, handlers, mock_db):
        """Test _show_copytrade_menu helper method"""
        mock_message = MagicMock()
        mock_message.edit_text = AsyncMock()

        await handlers._show_copytrade_menu(mock_message, 123456)

        # Verify database calls
        mock_db.get_user.assert_called_once_with(123456)
        mock_db.get_user_subscriptions.assert_called_once_with(123456)

        # Verify message edit
        mock_message.edit_text.assert_called_once()
        call_args = mock_message.edit_text.call_args

        assert call_args[1]["parse_mode"] == "HTML"
        assert "reply_markup" in call_args[1]

        message_text = call_args[0][0]
        assert "Copy Trading Management" in message_text

    @pytest.mark.asyncio
    async def test_show_leader_management_helper(self, handlers):
        """Test _show_leader_management helper method"""
        mock_message = MagicMock()
        mock_message.edit_text = AsyncMock()

        subscription = {
            "leader_address": "0xabcdef1234567890abcdef1234567890abcdef12",
            "leader_name": "Pro Trader",
            "copy_ratio": 0.15,
            "is_active": True,
            "created_at": "2024-01-01 12:00:00"
        }

        await handlers._show_leader_management(mock_message, 123456, subscription)

        # Verify message edit
        mock_message.edit_text.assert_called_once()
        call_args = mock_message.edit_text.call_args

        assert call_args[1]["parse_mode"] == "HTML"
        assert "reply_markup" in call_args[1]

        message_text = call_args[0][0]
        assert "Leader Management" in message_text
        assert "Pro Trader" in message_text
        assert "15.0%" in message_text
        assert "🟢 Active" in message_text

    @pytest.mark.asyncio
    async def test_empty_subscriptions_display(self, handlers, mock_message, mock_db):
        """Test copytrade display with empty subscriptions"""
        mock_db.get_user_subscriptions.return_value = []

        await handlers.handle_copytrade(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        message_text = call_args[0][0]

        assert "Total Leaders: <code>0</code>" in message_text
        assert "Active: <code>0</code>" in message_text
        assert "Inactive: <code>0</code>" in message_text

    @pytest.mark.asyncio
    async def test_leader_address_case_insensitive_check(self, handlers, mock_message, mock_state, mock_db):
        """Test that leader address checking is case insensitive"""
        mock_message.text = "0xABCDEF1234567890ABCDEF1234567890ABCDEF12"  # Uppercase

        await handlers.process_leader_address(mock_message, mock_state)

        # Should detect existing subscription despite case difference
        mock_state.update_data.assert_not_called()
        mock_message.reply.assert_called_once_with("❌ You are already subscribed to this leader. Please enter a different address:")

    @pytest.mark.asyncio
    async def test_copy_ratio_decimal_precision(self, handlers, mock_message, mock_state):
        """Test copy ratio with decimal input"""
        mock_message.text = "12.5"

        await handlers.process_copy_ratio(mock_message, mock_state)

        # Should handle decimal input correctly
        mock_state.update_data.assert_called_once_with(copy_ratio=0.125, copy_ratio_pct=12.5)
        mock_state.set_state.assert_called_once_with(LeaderSetupStates.waiting_for_confirmation)

    @pytest.mark.asyncio
    async def test_leader_name_generation(self, handlers, mock_message, mock_state, mock_db):
        """Test automatic leader name generation"""
        mock_message.text = "CONFIRM"

        await handlers.process_leader_confirmation(mock_message, mock_state)

        # Verify leader was created with generated name
        mock_db.create_leader.assert_called_once()
        call_args = mock_db.create_leader.call_args
        leader_address = call_args[0][0]
        leader_name = call_args[0][1]

        assert leader_address == "0xabcdef1234567890abcdef1234567890abcdef12"
        assert "Trader 0xabcdef..." in leader_name