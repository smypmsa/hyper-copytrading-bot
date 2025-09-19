"""
Unit tests for Telegram user registration flow.
These tests use mocked dependencies and do NOT make real Telegram API calls.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from aiogram.types import Message, User, Chat
from aiogram.fsm.context import FSMContext

from src.telegram.handlers.basic_handlers import BasicHandlers
from src.telegram.ui.states import RegistrationStates


@pytest.fixture
def mock_database():
    """Mock database manager"""
    db = AsyncMock()
    # Default mock responses
    db.get_user.return_value = None  # User not found by default
    db.create_user.return_value = True  # Successful creation by default
    return db


@pytest.fixture
def mock_message():
    """Create a mock Telegram message"""
    def _create_message(text="/register", user_id=12345, username="testuser"):
        user = User(
            id=user_id,
            is_bot=False,
            first_name="Test",
            username=username
        )
        chat = Chat(id=user_id, type="private")
        message = MagicMock(spec=Message)
        message.from_user = user
        message.chat = chat
        message.text = text
        message.answer = AsyncMock()
        message.delete = AsyncMock()
        return message
    return _create_message


@pytest.fixture
def mock_state():
    """Mock FSM state context"""
    state = AsyncMock(spec=FSMContext)
    state.get_data.return_value = {}
    state.update_data = AsyncMock()
    state.set_state = AsyncMock()
    state.clear = AsyncMock()
    return state


@pytest.fixture
def command_handlers(mock_database):
    """Create CommandHandlers instance with mocked database"""
    return BasicHandlers(mock_database)


class TestRegistrationCommand:
    """Test /register command initiation"""

    @pytest.mark.asyncio
    async def test_handle_register_new_user(self, command_handlers, mock_message, mock_state, mock_database):
        """Test /register command for new user"""
        message = mock_message("/register")

        # Mock user not found (new user)
        mock_database.get_user.return_value = None

        await command_handlers.handle_register(message, mock_state)

        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]

        assert "Account Registration" in response_text
        assert "Wallet Address" in response_text

        # Verify state was set
        mock_state.set_state.assert_called_once_with(RegistrationStates.waiting_for_wallet_address)

    @pytest.mark.asyncio
    async def test_handle_register_existing_user(self, command_handlers, mock_message, mock_state, mock_database):
        """Test /register command for already registered user"""
        message = mock_message("/register")

        # Mock user found (already registered)
        mock_database.get_user.return_value = {"user_id": 12345}

        await command_handlers.handle_register(message, mock_state)

        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]

        assert "already registered" in response_text

        # Verify state was not set
        mock_state.set_state.assert_not_called()


class TestWalletAddressProcessing:
    """Test wallet address processing during registration"""

    @pytest.mark.asyncio
    async def test_process_wallet_address_valid(self, command_handlers, mock_message, mock_state):
        """Test valid wallet address processing"""
        message = mock_message("0x1234567890123456789012345678901234567890")

        await command_handlers.process_wallet_address(message, mock_state)

        # Verify message was deleted for security
        message.delete.assert_called_once()

        # Verify data was stored
        mock_state.update_data.assert_called_once()
        update_args = mock_state.update_data.call_args[1]  # keyword arguments
        assert update_args["wallet_address"] == "0x1234567890123456789012345678901234567890"

        # Verify state progression
        mock_state.set_state.assert_called_once_with(RegistrationStates.waiting_for_api_key)

        # Verify reply
        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]
        assert "Wallet Address Received" in response_text

    @pytest.mark.asyncio
    async def test_process_wallet_address_invalid(self, command_handlers, mock_message, mock_state):
        """Test invalid wallet address processing"""
        message = mock_message("invalid_address")

        await command_handlers.process_wallet_address(message, mock_state)

        # Verify error message
        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]
        assert "Invalid wallet address" in response_text

        # Verify state was not updated
        mock_state.update_data.assert_not_called()
        mock_state.set_state.assert_not_called()

    @pytest.mark.asyncio
    async def test_message_delete_error_handling(self, command_handlers, mock_message, mock_state):
        """Test handling when message deletion fails"""
        message = mock_message("0x1234567890123456789012345678901234567890")

        # Mock message delete failure
        message.delete.side_effect = Exception("Cannot delete message")

        # Should continue processing despite delete failure
        await command_handlers.process_wallet_address(message, mock_state)

        # Verify processing continued
        mock_state.update_data.assert_called_once()
        mock_state.set_state.assert_called_once()


class TestApiKeyProcessing:
    """Test API key processing during registration"""

    @pytest.mark.asyncio
    async def test_process_api_key_valid(self, command_handlers, mock_message, mock_state):
        """Test valid API key processing"""
        message = mock_message("this_is_a_valid_api_key_123456789")

        await command_handlers.process_api_key(message, mock_state)

        # Verify message was deleted for security
        message.delete.assert_called_once()

        # Verify data was stored
        mock_state.update_data.assert_called_once()
        update_args = mock_state.update_data.call_args[1]
        assert update_args["api_key"] == "this_is_a_valid_api_key_123456789"

        # Verify state progression
        mock_state.set_state.assert_called_once_with(RegistrationStates.waiting_for_secret_key)

    @pytest.mark.asyncio
    async def test_process_api_key_invalid(self, command_handlers, mock_message, mock_state):
        """Test invalid API key processing"""
        message = mock_message("short")

        await command_handlers.process_api_key(message, mock_state)

        # Verify error message
        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]
        assert "Invalid API key" in response_text

        # Verify state was not updated
        mock_state.update_data.assert_not_called()
        mock_state.set_state.assert_not_called()


class TestRegistrationConfirmation:
    """Test registration confirmation process"""

    @pytest.mark.asyncio
    async def test_process_confirmation_success(self, command_handlers, mock_message, mock_state, mock_database):
        """Test successful registration confirmation"""
        message = mock_message("CONFIRM")

        # Mock stored registration data
        mock_state.get_data.return_value = {
            "wallet_address": "0x1234567890123456789012345678901234567890",
            "api_key": "test_api_key_123456789",
            "secret_key": "0x1234567890123456789012345678901234567890123456789012345678901234",
            "username": "testuser"
        }

        # Mock successful database creation
        mock_database.create_user.return_value = True

        await command_handlers.process_registration_confirmation(message, mock_state)

        # Verify user creation was attempted
        mock_database.create_user.assert_called_once()

        # Verify success message
        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]
        assert "Registration Successful" in response_text

        # Verify state was cleared
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_confirmation_cancel(self, command_handlers, mock_message, mock_state, mock_database):
        """Test registration cancellation"""
        message = mock_message("CANCEL")

        await command_handlers.process_registration_confirmation(message, mock_state)

        # Verify cancellation message
        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]
        assert "Registration cancelled" in response_text

        # Verify state was cleared
        mock_state.clear.assert_called_once()

        # Verify no database call was made
        mock_database.create_user.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_confirmation_invalid_response(self, command_handlers, mock_message, mock_state, mock_database):
        """Test invalid confirmation response"""
        message = mock_message("MAYBE")

        await command_handlers.process_registration_confirmation(message, mock_state)

        # Verify retry message
        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]
        assert "CONFIRM" in response_text and "CANCEL" in response_text

        # Verify state was not cleared
        mock_state.clear.assert_not_called()

        # Verify no database call was made
        mock_database.create_user.assert_not_called()