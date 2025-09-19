"""
Unit tests for input validation in Telegram commands.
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
    return db


@pytest.fixture
def mock_message():
    """Create a mock Telegram message"""
    def _create_message(text, user_id=12345, username="testuser"):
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
    # Default state data includes registration flow data
    state.get_data.return_value = {
        "wallet_address": "0x1234567890123456789012345678901234567890",
        "api_key": "test_api_key_123456789",
        "username": "testuser"
    }
    state.update_data = AsyncMock()
    state.set_state = AsyncMock()
    state.clear = AsyncMock()
    return state


@pytest.fixture
def command_handlers(mock_database):
    """Create CommandHandlers instance with mocked database"""
    return BasicHandlers(mock_database)


class TestWalletAddressValidation:
    """Test wallet address validation with various inputs"""

    @pytest.mark.parametrize("wallet_address,should_be_valid", [
        ("0x1234567890123456789012345678901234567890", True),   # Valid
        ("0xabcdefabcdefabcdefabcdefabcdefabcdefabcd", True),   # Valid with letters
        ("1234567890123456789012345678901234567890", False),   # Missing 0x
        ("0x123456789012345678901234567890123456789", False),  # Too short
        ("0x12345678901234567890123456789012345678901", False), # Too long
        ("", False),                                            # Empty
        ("0x", False),                                          # Just 0x
        ("0xGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG", False), # Invalid hex
    ])
    @pytest.mark.asyncio
    async def test_wallet_address_validation(self, command_handlers, mock_message, mock_state, wallet_address, should_be_valid):
        """Test wallet address validation with various inputs"""
        message = mock_message(wallet_address)

        await command_handlers.process_wallet_address(message, mock_state)

        if should_be_valid:
            # Should accept and move to next state
            mock_state.update_data.assert_called_once()
            mock_state.set_state.assert_called_once_with(RegistrationStates.waiting_for_api_key)

            # Should show success message
            message.answer.assert_called_once()
            answer_args = message.answer.call_args
            response_text = answer_args[0][0]
            assert "Wallet Address Received" in response_text
        else:
            # Should reject and stay in same state
            mock_state.update_data.assert_not_called()
            mock_state.set_state.assert_not_called()

            # Should show error message
            message.answer.assert_called_once()
            answer_args = message.answer.call_args
            response_text = answer_args[0][0]
            assert "Invalid" in response_text


class TestApiKeyValidation:
    """Test API key validation with various inputs"""

    @pytest.mark.parametrize("api_key,should_be_valid", [
        ("valid_api_key_with_sufficient_length", True),
        ("this_is_also_valid_123456789", True),
        ("short", False),
        ("", False),
        ("a" * 19, False),  # 19 chars - too short
        ("a" * 20, True),   # 20 chars - minimum
        ("a" * 100, True),  # Long key - should be valid
        ("key_with_underscores", True),  # Underscores allowed in API keys
        ("123456789012345678901", True),  # Numbers only
    ])
    @pytest.mark.asyncio
    async def test_api_key_validation(self, command_handlers, mock_message, mock_state, api_key, should_be_valid):
        """Test API key validation with various inputs"""
        message = mock_message(api_key)

        await command_handlers.process_api_key(message, mock_state)

        if should_be_valid:
            # Should accept and move to next state
            mock_state.update_data.assert_called_once()
            mock_state.set_state.assert_called_once_with(RegistrationStates.waiting_for_secret_key)

            # Should show success message
            message.answer.assert_called_once()
            answer_args = message.answer.call_args
            response_text = answer_args[0][0]
            assert "API Key Received" in response_text
        else:
            # Should reject and stay in same state
            mock_state.update_data.assert_not_called()
            mock_state.set_state.assert_not_called()

            # Should show error message
            message.answer.assert_called_once()
            answer_args = message.answer.call_args
            response_text = answer_args[0][0]
            assert "Invalid API key" in response_text


class TestSecretKeyValidation:
    """Test secret key validation with various inputs"""

    @pytest.mark.parametrize("secret_key,should_be_valid", [
        ("0x1234567890123456789012345678901234567890123456789012345678901234", True),   # Valid 64 hex chars with 0x
        ("0xabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcd", True),   # Valid with letters and 0x
        ("1234567890123456789012345678901234567890123456789012345678901234", True),    # Valid 64 hex chars without 0x (should auto-add)
        ("abcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcd", True),    # Valid with letters, no 0x (should auto-add)
        ("0x123456789012345678901234567890123456789012345678901234567890123", False),  # Too short
        ("0x12345678901234567890123456789012345678901234567890123456789012345", False), # Too long
        ("123456789012345678901234567890123456789012345678901234567890123", False),   # Too short without 0x
        ("12345678901234567890123456789012345678901234567890123456789012345", False),  # Too long without 0x
        ("", False),                                                                      # Empty
        ("0x", False),                                                                    # Just 0x
        ("0xGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG", False), # Invalid hex with 0x
        ("GGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG", False),  # Invalid hex without 0x
    ])
    @pytest.mark.asyncio
    async def test_secret_key_validation(self, command_handlers, mock_message, mock_state, secret_key, should_be_valid):
        """Test secret key validation with various inputs"""
        message = mock_message(secret_key)

        await command_handlers.process_secret_key(message, mock_state)

        if should_be_valid:
            # Should accept and move to next state
            mock_state.update_data.assert_called_once()
            mock_state.set_state.assert_called_once_with(RegistrationStates.waiting_for_confirmation)

            # Should show success message
            message.answer.assert_called_once()
            answer_args = message.answer.call_args
            response_text = answer_args[0][0]
            assert "All Credentials Received" in response_text
        else:
            # Should reject and stay in same state
            mock_state.update_data.assert_not_called()
            mock_state.set_state.assert_not_called()

            # Should show error message
            message.answer.assert_called_once()
            answer_args = message.answer.call_args
            response_text = answer_args[0][0]
            assert "Invalid private key" in response_text


class TestConfirmationValidation:
    """Test confirmation input validation"""

    @pytest.mark.parametrize("confirmation_text,expected_action", [
        ("CONFIRM", "proceed"),
        ("confirm", "proceed"),  # Case insensitive
        ("Confirm", "proceed"),
        ("CANCEL", "cancel"),
        ("cancel", "cancel"),
        ("Cancel", "cancel"),
        ("YES", "retry"),  # Invalid - should ask to retry
        ("NO", "retry"),
        ("", "retry"),
        ("MAYBE", "retry"),
        ("something else", "retry"),
    ])
    @pytest.mark.asyncio
    async def test_confirmation_validation(self, command_handlers, mock_message, mock_state, mock_database, confirmation_text, expected_action):
        """Test confirmation input validation"""
        message = mock_message(confirmation_text)

        # Mock stored registration data for CONFIRM case
        mock_state.get_data.return_value = {
            "wallet_address": "0x1234567890123456789012345678901234567890",
            "api_key": "test_api_key_123456789",
            "secret_key": "0x1234567890123456789012345678901234567890123456789012345678901234",
            "username": "testuser"
        }

        mock_database.create_user.return_value = True

        await command_handlers.process_registration_confirmation(message, mock_state)

        message.answer.assert_called_once()
        answer_args = message.answer.call_args
        response_text = answer_args[0][0]

        if expected_action == "proceed":
            assert "Registration Successful" in response_text
            mock_state.clear.assert_called_once()
            mock_database.create_user.assert_called_once()
        elif expected_action == "cancel":
            assert "Registration cancelled" in response_text
            mock_state.clear.assert_called_once()
            mock_database.create_user.assert_not_called()
        elif expected_action == "retry":
            assert "CONFIRM" in response_text and "CANCEL" in response_text
            mock_state.clear.assert_not_called()
            mock_database.create_user.assert_not_called()