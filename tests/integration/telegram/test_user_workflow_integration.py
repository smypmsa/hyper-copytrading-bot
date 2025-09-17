"""
Integration tests for complete Telegram user workflows.
Tests multiple command sequences with real components.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from aiogram.types import Message, User, Chat
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

from src.telegram.handlers import CommandHandlers, RegistrationStates


@pytest.fixture
async def real_database_manager(encryption_key, temp_database):
    """Real DatabaseManager for integration tests"""
    from src.database.manager import DatabaseManager
    db = DatabaseManager(db_path=temp_database)
    await db.initialize()
    yield db
    await db.close()


@pytest.fixture
def fsm_storage():
    """Real FSM storage for state management"""
    return MemoryStorage()


@pytest.fixture
async def user_fsm_context(fsm_storage):
    """Real FSM context for a test user"""
    from aiogram.fsm.context import FSMContext
    from aiogram.fsm.storage.base import StorageKey

    storage_key = StorageKey(
        bot_id=123456789,
        chat_id=12345,
        user_id=12345
    )

    context = FSMContext(
        storage=fsm_storage,
        key=storage_key
    )
    yield context


@pytest.fixture
async def another_user_fsm_context(fsm_storage):
    """Real FSM context for another test user"""
    from aiogram.fsm.context import FSMContext
    from aiogram.fsm.storage.base import StorageKey

    storage_key = StorageKey(
        bot_id=123456789,
        chat_id=67890,
        user_id=67890
    )

    context = FSMContext(
        storage=fsm_storage,
        key=storage_key
    )
    yield context


@pytest.fixture
def mock_message():
    """Create mock Telegram messages"""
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
        message.reply = AsyncMock()
        message.delete = AsyncMock()
        return message
    return _create_message


@pytest.fixture
def command_handlers(real_database_manager):
    """CommandHandlers with real database"""
    return CommandHandlers(real_database_manager)


@pytest.mark.integration
class TestCompleteUserWorkflows:
    """Test complete user workflows from start to finish"""

    @pytest.mark.asyncio
    async def test_new_user_onboarding_workflow(
        self, command_handlers, mock_message, user_fsm_context, real_database_manager
    ):
        """Test complete new user onboarding: start -> register -> status"""

        user_id = 12345

        # 1. User starts the bot
        start_message = mock_message("/start", user_id=user_id, username="newuser")
        await command_handlers.handle_start(start_message)

        # Verify welcome message
        start_message.reply.assert_called_once()
        start_reply = start_message.reply.call_args[0][0]
        assert "Welcome newuser!" in start_reply
        assert "/register" in start_reply

        # 2. User checks status before registration
        status_message = mock_message("/status", user_id=user_id)
        await command_handlers.handle_status(status_message)

        # Verify unregistered status
        status_message.reply.assert_called_once()
        status_reply = status_message.reply.call_args[0][0]
        assert "Please register first" in status_reply

        # 3. User gets help
        help_message = mock_message("/help", user_id=user_id)
        await command_handlers.handle_help(help_message)

        # Verify help content
        help_message.reply.assert_called_once()
        help_reply = help_message.reply.call_args[0][0]
        assert "Help - Copy Trading Bot" in help_reply
        assert "/register" in help_reply

        # 4. User completes registration
        await self._complete_registration_flow(
            command_handlers, mock_message, user_fsm_context, user_id, "newuser"
        )

        # 5. User checks status after registration
        status_message2 = mock_message("/status", user_id=user_id)
        await command_handlers.handle_status(status_message2)

        # Verify registered status
        status_message2.reply.assert_called_once()
        status_reply2 = status_message2.reply.call_args[0][0]
        assert "Status" in status_reply2
        assert "Active" in status_reply2

        # 6. User tries to register again
        register_again_message = mock_message("/register", user_id=user_id)
        await command_handlers.handle_register(register_again_message, user_fsm_context)

        # Verify already registered message
        register_again_message.reply.assert_called_once()
        already_registered_reply = register_again_message.reply.call_args[0][0]
        assert "already registered" in already_registered_reply

    @pytest.mark.asyncio
    async def test_multiple_users_concurrent_workflows(
        self, command_handlers, mock_message, user_fsm_context, another_user_fsm_context, real_database_manager
    ):
        """Test multiple users using the bot concurrently"""

        user1_id = 12345
        user2_id = 67890

        # Both users start the bot
        user1_start = mock_message("/start", user_id=user1_id, username="user1")
        user2_start = mock_message("/start", user_id=user2_id, username="user2")

        await command_handlers.handle_start(user1_start)
        await command_handlers.handle_start(user2_start)

        # Verify both got appropriate welcome messages
        user1_start.reply.assert_called_once()
        user2_start.reply.assert_called_once()

        user1_reply = user1_start.reply.call_args[0][0]
        user2_reply = user2_start.reply.call_args[0][0]

        assert "Welcome user1!" in user1_reply
        assert "Welcome user2!" in user2_reply

        # User1 starts registration
        user1_register = mock_message("/register", user_id=user1_id)
        await command_handlers.handle_register(user1_register, user_fsm_context)

        # User2 checks status (should be unregistered)
        user2_status = mock_message("/status", user_id=user2_id)
        await command_handlers.handle_status(user2_status)

        user2_status.reply.assert_called_once()
        user2_status_reply = user2_status.reply.call_args[0][0]
        assert "Please register first" in user2_status_reply

        # User1 completes registration
        await self._complete_registration_flow(
            command_handlers, mock_message, user_fsm_context, user1_id, "user1"
        )

        # User2 starts registration
        user2_register = mock_message("/register", user_id=user2_id)
        await command_handlers.handle_register(user2_register, another_user_fsm_context)

        # Verify both users exist in database but only user1 is complete
        user1_data = await real_database_manager.get_user(user1_id)
        user2_data = await real_database_manager.get_user(user2_id)

        assert user1_data is not None
        assert user1_data["username"] == "user1"
        assert user2_data is None  # User2 hasn't completed registration

        # User1 checks status (should be registered)
        user1_status = mock_message("/status", user_id=user1_id)
        await command_handlers.handle_status(user1_status)

        user1_status.reply.assert_called_once()
        user1_status_reply = user1_status.reply.call_args[0][0]
        assert "Active" in user1_status_reply

    @pytest.mark.asyncio
    async def test_registration_error_recovery_workflow(
        self, command_handlers, mock_message, user_fsm_context, real_database_manager
    ):
        """Test user recovering from registration errors"""

        user_id = 12345

        # Start registration
        register_message = mock_message("/register", user_id=user_id)
        await command_handlers.handle_register(register_message, user_fsm_context)

        # Try invalid wallet address
        invalid_wallet = mock_message("invalid_wallet", user_id=user_id)
        await command_handlers.process_wallet_address(invalid_wallet, user_fsm_context)

        # Verify error message
        invalid_wallet.reply.assert_called_once()
        invalid_reply = invalid_wallet.reply.call_args[0][0]
        assert "Invalid wallet address" in invalid_reply

        # Try valid wallet address
        valid_wallet = mock_message("0x1234567890123456789012345678901234567890", user_id=user_id)
        await command_handlers.process_wallet_address(valid_wallet, user_fsm_context)

        # Verify success
        valid_wallet.reply.assert_called_once()
        valid_reply = valid_wallet.reply.call_args[0][0]
        assert "Wallet Address Received" in valid_reply

        # Try invalid API key
        invalid_api = mock_message("short", user_id=user_id)
        await command_handlers.process_api_key(invalid_api, user_fsm_context)

        # Verify error message
        invalid_api.reply.assert_called_once()
        invalid_api_reply = invalid_api.reply.call_args[0][0]
        assert "Invalid API key" in invalid_api_reply

        # Complete registration with valid data
        valid_api = mock_message("valid_api_key_123456789", user_id=user_id)
        await command_handlers.process_api_key(valid_api, user_fsm_context)

        secret_key = mock_message("0x1234567890123456789012345678901234567890123456789012345678901234", user_id=user_id)
        await command_handlers.process_secret_key(secret_key, user_fsm_context)

        confirm = mock_message("CONFIRM", user_id=user_id)
        await command_handlers.process_registration_confirmation(confirm, user_fsm_context)

        # Verify final success
        confirm.reply.assert_called_once()
        confirm_reply = confirm.reply.call_args[0][0]
        assert "Registration Successful" in confirm_reply

        # Verify user is in database
        user_data = await real_database_manager.get_user(user_id)
        assert user_data is not None
        assert user_data["wallet_address"] == "0x1234567890123456789012345678901234567890"

    @pytest.mark.asyncio
    async def test_user_workflow_with_database_persistence(
        self, command_handlers, mock_message, user_fsm_context, real_database_manager
    ):
        """Test that user data persists across different command sessions"""

        user_id = 12345

        # Complete registration
        await self._complete_registration_flow(
            command_handlers, mock_message, user_fsm_context, user_id, "persistent_user"
        )

        # Simulate bot restart by creating new command handlers with same database
        new_command_handlers = CommandHandlers(real_database_manager)

        # User should still be registered
        status_message = mock_message("/status", user_id=user_id)
        await new_command_handlers.handle_status(status_message)

        status_message.reply.assert_called_once()
        status_reply = status_message.reply.call_args[0][0]
        assert "Active" in status_reply

        # Try to register again (should be rejected)
        register_message = mock_message("/register", user_id=user_id)
        await new_command_handlers.handle_register(register_message, user_fsm_context)

        register_message.reply.assert_called_once()
        register_reply = register_message.reply.call_args[0][0]
        assert "already registered" in register_reply

    async def _complete_registration_flow(
        self, command_handlers, mock_message, fsm_context, user_id, username
    ):
        """Helper method to complete a full registration flow"""

        # Start registration
        register_msg = mock_message("/register", user_id=user_id, username=username)
        await command_handlers.handle_register(register_msg, fsm_context)

        # Wallet address
        wallet_msg = mock_message("0x1234567890123456789012345678901234567890", user_id=user_id)
        await command_handlers.process_wallet_address(wallet_msg, fsm_context)

        # API key
        api_msg = mock_message("valid_api_key_123456789", user_id=user_id)
        await command_handlers.process_api_key(api_msg, fsm_context)

        # Secret key
        secret_msg = mock_message("0x1234567890123456789012345678901234567890123456789012345678901234", user_id=user_id)
        await command_handlers.process_secret_key(secret_msg, fsm_context)

        # Confirmation
        confirm_msg = mock_message("CONFIRM", user_id=user_id)
        await command_handlers.process_registration_confirmation(confirm_msg, fsm_context)


@pytest.mark.integration
class TestErrorHandlingIntegration:
    """Test error handling with real components"""

    @pytest.mark.asyncio
    async def test_database_connection_error_handling(
        self, command_handlers, mock_message, real_database_manager
    ):
        """Test handling when database is unavailable"""

        # Close the database to simulate connection error
        await real_database_manager.close()

        # Try to check status (should handle error gracefully)
        status_message = mock_message("/status", user_id=12345)
        await command_handlers.handle_status(status_message)

        # Should get error message, not crash
        status_message.reply.assert_called_once()
        status_reply = status_message.reply.call_args[0][0]
        assert "Unable to retrieve status" in status_reply

    @pytest.mark.asyncio
    async def test_concurrent_registration_attempts(
        self, command_handlers, mock_message, user_fsm_context, another_user_fsm_context, real_database_manager
    ):
        """Test what happens when same user tries to register from multiple sessions"""

        user_id = 12345

        # Start registration from first session
        register1 = mock_message("/register", user_id=user_id)
        await command_handlers.handle_register(register1, user_fsm_context)

        # Complete first session registration partially
        wallet1 = mock_message("0x1234567890123456789012345678901234567890", user_id=user_id)
        await command_handlers.process_wallet_address(wallet1, user_fsm_context)

        api1 = mock_message("api_key_session1_123456789", user_id=user_id)
        await command_handlers.process_api_key(api1, user_fsm_context)

        secret1 = mock_message("0x1234567890123456789012345678901234567890123456789012345678901234", user_id=user_id)
        await command_handlers.process_secret_key(secret1, user_fsm_context)

        confirm1 = mock_message("CONFIRM", user_id=user_id)
        await command_handlers.process_registration_confirmation(confirm1, user_fsm_context)

        # Verify first registration succeeded
        confirm1.reply.assert_called_once()
        confirm1_reply = confirm1.reply.call_args[0][0]
        assert "Registration Successful" in confirm1_reply

        # Try to register from second session (should be rejected)
        register2 = mock_message("/register", user_id=user_id)
        await command_handlers.handle_register(register2, another_user_fsm_context)

        register2.reply.assert_called_once()
        register2_reply = register2.reply.call_args[0][0]
        assert "already registered" in register2_reply

        # Verify only one user record exists
        user_data = await real_database_manager.get_user(user_id)
        assert user_data is not None
        assert user_data["username"] == "testuser"  # From first session