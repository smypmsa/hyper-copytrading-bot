"""
Unit tests for basic Telegram commands (/start, /help, /status).
These tests use mocked dependencies and do NOT make real Telegram API calls.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from aiogram.types import Message, User, Chat
from aiogram.fsm.context import FSMContext

from src.telegram.handlers.basic_handlers import BasicHandlers


@pytest.fixture
def mock_database():
    """Mock database manager"""
    db = AsyncMock()
    # Default mock responses
    db.get_user.return_value = None  # User not found by default
    db.create_user.return_value = True  # Successful creation by default
    return db


@pytest.fixture
def mock_state():
    """Mock FSMContext"""
    state = AsyncMock(spec=FSMContext)
    state.get_data.return_value = {}
    state.set_data = AsyncMock()
    state.set_state = AsyncMock()
    return state


@pytest.fixture
def mock_message():
    """Create a mock Telegram message"""
    def _create_message(text="/start", user_id=12345, username="testuser"):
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
        message.reply = AsyncMock()
        message.reply = AsyncMock()
        message.delete = AsyncMock()
        return message
    return _create_message


@pytest.fixture
def command_handlers(mock_database):
    """Create BasicHandlers instance with mocked database"""
    return BasicHandlers(mock_database)


class TestStartCommand:
    """Test /start command functionality"""

    @pytest.mark.asyncio
    async def test_handle_start_command(self, command_handlers, mock_message, mock_state):
        """Test /start command response"""
        message = mock_message("/start", user_id=12345, username="testuser")

        await command_handlers.handle_start(message, mock_state)

        # Verify reply was called
        message.reply.assert_called_once()

        # Check response contains expected elements
        reply_args = message.reply.call_args
        response_text = reply_args[0][0]  # First positional argument

        assert "Welcome testuser!" in response_text
        assert "Hyperliquid Copy Trading Bot" in response_text
        assert "Copy trades from successful traders" in response_text

    @pytest.mark.asyncio
    async def test_handle_start_command_anonymous_user(self, command_handlers, mock_message, mock_state):
        """Test /start command with user without username"""
        message = mock_message("/start", user_id=67890, username=None)

        await command_handlers.handle_start(message, mock_state)

        message.reply.assert_called_once()
        reply_args = message.reply.call_args
        response_text = reply_args[0][0]

        assert "Welcome Anonymous!" in response_text


class TestHelpCommand:
    """Test /help command functionality"""

    @pytest.mark.asyncio
    async def test_handle_help_command(self, command_handlers, mock_message):
        """Test /help command response"""
        message = mock_message("/help")

        await command_handlers.handle_help(message)

        message.reply.assert_called_once()
        reply_args = message.reply.call_args
        response_text = reply_args[0][0]

        assert "Help - Copy Trading Bot" in response_text
        assert "/register" in response_text
        assert "/status" in response_text
        assert "Getting Started" in response_text


class TestStatusCommand:
    """Test /status command functionality"""

    @pytest.mark.asyncio
    async def test_handle_status_unregistered_user(self, command_handlers, mock_message, mock_database):
        """Test /status command for unregistered user"""
        message = mock_message("/status")

        # Mock user not found
        mock_database.get_user.return_value = None

        await command_handlers.handle_status(message)

        message.reply.assert_called_once()
        reply_args = message.reply.call_args
        response_text = reply_args[0][0]

        assert "Please register first" in response_text
        mock_database.get_user.assert_called_once_with(12345)

    @pytest.mark.asyncio
    async def test_handle_status_registered_user(self, command_handlers, mock_message, mock_database):
        """Test /status command for registered user"""
        message = mock_message("/status")

        # Mock user found
        mock_database.get_user.return_value = {
            "is_active": True,
            "created_at": "2024-01-01"
        }

        await command_handlers.handle_status(message)

        message.reply.assert_called_once()
        reply_args = message.reply.call_args
        response_text = reply_args[0][0]

        assert "✅ Active" in response_text
        assert "2024-01-01" in response_text
        assert "Status" in response_text

    @pytest.mark.asyncio
    async def test_handle_status_database_error(self, command_handlers, mock_message, mock_database):
        """Test /status command handles database errors gracefully"""
        message = mock_message("/status")

        # Mock database error
        mock_database.get_user.side_effect = Exception("Database connection failed")

        # Should not crash, but should show error message
        await command_handlers.handle_status(message)

        # Verify the handler attempted to call database
        mock_database.get_user.assert_called_once()

        # Verify error message was sent
        message.reply.assert_called_once()
        reply_args = message.reply.call_args
        response_text = reply_args[0][0]
        assert "Unable to retrieve status" in response_text