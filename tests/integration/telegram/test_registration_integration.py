"""
Integration tests for Telegram registration flow with real database and encryption.
Uses real components but mocks Telegram API calls.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from aiogram.types import Message, User, Chat
from aiogram.fsm.storage.memory import MemoryStorage

from src.telegram.handlers import CommandHandlers, RegistrationStates
from src.database.manager import DatabaseManager
from src.database.encryption import EncryptionManager


@pytest.fixture
async def real_database_manager(temp_database):
    """Real DatabaseManager with real encryption"""
    db = DatabaseManager(db_path=temp_database)
    await db.initialize()
    yield db
    await db.close()


@pytest.fixture
def real_encryption_manager():
    """Real EncryptionManager for testing"""
    import os
    return EncryptionManager(os.getenv("ENCRYPTION_KEY"))


@pytest.fixture
def fsm_storage():
    """Real FSM storage for state management"""
    return MemoryStorage()


@pytest.fixture
async def fsm_context(fsm_storage):
    """Real FSM context for state management"""
    from aiogram.fsm.context import FSMContext
    from aiogram.fsm.storage.base import StorageKey

    # Create proper FSM context with StorageKey
    storage_key = StorageKey(
        bot_id=123456789,  # Bot ID
        chat_id=12345,     # Chat ID
        user_id=12345      # User ID
    )

    context = FSMContext(
        storage=fsm_storage,
        key=storage_key
    )
    yield context


@pytest.fixture
def mock_message():
    """Create a mock Telegram message (only the API call part is mocked)"""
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
        message.reply = AsyncMock()  # Mock the Telegram API call
        message.delete = AsyncMock()  # Mock the Telegram API call
        return message
    return _create_message


@pytest.fixture
def command_handlers(real_database_manager):
    """CommandHandlers with real database"""
    return CommandHandlers(real_database_manager)


@pytest.mark.integration
class TestRegistrationIntegration:
    """Test complete registration flow with real database and encryption"""

    @pytest.mark.asyncio
    async def test_complete_registration_flow(
        self, command_handlers, mock_message, fsm_context, real_database_manager
    ):
        """Test complete user registration flow end-to-end"""

        # 1. Start registration
        register_message = mock_message("/register", user_id=12345, username="testuser")
        await command_handlers.handle_register(register_message, fsm_context)

        # Verify registration started
        register_message.reply.assert_called_once()
        reply_text = register_message.reply.call_args[0][0]
        assert "Account Registration" in reply_text

        # Verify state was set
        current_state = await fsm_context.get_state()
        assert current_state == RegistrationStates.waiting_for_wallet_address.state

        # 2. Process wallet address
        wallet_message = mock_message("0x1234567890123456789012345678901234567890")
        await command_handlers.process_wallet_address(wallet_message, fsm_context)

        # Verify wallet was processed
        wallet_message.reply.assert_called_once()
        wallet_reply_text = wallet_message.reply.call_args[0][0]
        assert "Wallet Address Received" in wallet_reply_text

        # Verify state progression
        current_state = await fsm_context.get_state()
        assert current_state == RegistrationStates.waiting_for_api_key.state

        # Verify data was stored
        stored_data = await fsm_context.get_data()
        assert stored_data["wallet_address"] == "0x1234567890123456789012345678901234567890"
        assert stored_data["username"] == "testuser"

        # 3. Process API key
        api_key_message = mock_message("valid_test_api_key_12345")
        await command_handlers.process_api_key(api_key_message, fsm_context)

        # Verify API key was processed
        api_key_message.reply.assert_called_once()
        api_reply_text = api_key_message.reply.call_args[0][0]
        assert "API Key Received" in api_reply_text

        # Verify state progression
        current_state = await fsm_context.get_state()
        assert current_state == RegistrationStates.waiting_for_secret_key.state

        # 4. Process secret key
        secret_key = "0x1234567890123456789012345678901234567890123456789012345678901234"
        secret_message = mock_message(secret_key)
        await command_handlers.process_secret_key(secret_message, fsm_context)

        # Verify secret key was processed
        secret_message.reply.assert_called_once()
        secret_reply_text = secret_message.reply.call_args[0][0]
        assert "All Credentials Received" in secret_reply_text

        # Verify state progression
        current_state = await fsm_context.get_state()
        assert current_state == RegistrationStates.waiting_for_confirmation.state

        # 5. Confirm registration
        confirm_message = mock_message("CONFIRM")
        await command_handlers.process_registration_confirmation(confirm_message, fsm_context)

        # Verify registration success
        confirm_message.reply.assert_called_once()
        confirm_reply_text = confirm_message.reply.call_args[0][0]
        assert "Registration Successful" in confirm_reply_text

        # Verify state was cleared
        current_state = await fsm_context.get_state()
        assert current_state is None

        # 6. Verify user was created in database with real encryption
        user_data = await real_database_manager.get_user(12345)
        assert user_data is not None
        assert user_data["telegram_id"] == 12345
        assert user_data["username"] == "testuser"
        assert user_data["wallet_address"] == "0x1234567890123456789012345678901234567890"

        # Verify encryption was used (encrypted fields should be different from original)
        assert user_data["encrypted_api_key"] != "valid_test_api_key_12345"
        assert user_data["encrypted_secret_key"] != secret_key
        assert user_data["encryption_salt"] is not None
        assert len(user_data["encryption_salt"]) > 0

    @pytest.mark.asyncio
    async def test_registration_with_existing_user(
        self, command_handlers, mock_message, fsm_context, real_database_manager
    ):
        """Test registration when user already exists"""

        # Create existing user in database
        await real_database_manager.create_user(
            telegram_id=12345,
            username="existing_user",
            wallet_address="0x1234567890123456789012345678901234567890",
            api_key="existing_api_key_123456789",
            secret_key="0x1234567890123456789012345678901234567890123456789012345678901234"
        )

        # Try to register again
        register_message = mock_message("/register", user_id=12345, username="existing_user")
        await command_handlers.handle_register(register_message, fsm_context)

        # Verify registration was rejected
        register_message.reply.assert_called_once()
        reply_text = register_message.reply.call_args[0][0]
        assert "already registered" in reply_text

        # Verify state was not set
        current_state = await fsm_context.get_state()
        assert current_state is None

    @pytest.mark.asyncio
    async def test_status_command_with_real_database(
        self, command_handlers, mock_message, real_database_manager
    ):
        """Test status command with real database interactions"""

        # Test unregistered user
        status_message = mock_message("/status", user_id=99999)
        await command_handlers.handle_status(status_message)

        status_message.reply.assert_called_once()
        reply_text = status_message.reply.call_args[0][0]
        assert "Please register first" in reply_text

        # Create registered user
        await real_database_manager.create_user(
            telegram_id=12345,
            username="registered_user",
            wallet_address="0x1234567890123456789012345678901234567890",
            api_key="registered_api_key_123456789",
            secret_key="0x1234567890123456789012345678901234567890123456789012345678901234"
        )

        # Test registered user status
        status_message2 = mock_message("/status", user_id=12345)
        await command_handlers.handle_status(status_message2)

        status_message2.reply.assert_called_once()
        reply_text2 = status_message2.reply.call_args[0][0]
        assert "Status" in reply_text2
        assert "Active" in reply_text2  # User should be active

    @pytest.mark.asyncio
    async def test_registration_cancellation(
        self, command_handlers, mock_message, fsm_context, real_database_manager
    ):
        """Test registration cancellation at confirmation step"""

        # Start registration and go to confirmation
        register_message = mock_message("/register", user_id=12345)
        await command_handlers.handle_register(register_message, fsm_context)

        # Set up state data as if we went through the flow
        await fsm_context.set_data({
            "wallet_address": "0x1234567890123456789012345678901234567890",
            "api_key": "test_api_key_123456789",
            "secret_key": "0x1234567890123456789012345678901234567890123456789012345678901234",
            "username": "testuser"
        })
        await fsm_context.set_state(RegistrationStates.waiting_for_confirmation)

        # Cancel registration
        cancel_message = mock_message("CANCEL")
        await command_handlers.process_registration_confirmation(cancel_message, fsm_context)

        # Verify cancellation
        cancel_message.reply.assert_called_once()
        reply_text = cancel_message.reply.call_args[0][0]
        assert "Registration cancelled" in reply_text

        # Verify state was cleared
        current_state = await fsm_context.get_state()
        assert current_state is None

        # Verify no user was created in database
        user_data = await real_database_manager.get_user(12345)
        assert user_data is None


@pytest.mark.integration
class TestInputValidationIntegration:
    """Test input validation with real components"""

    @pytest.mark.asyncio
    async def test_invalid_wallet_address_with_real_state(
        self, command_handlers, mock_message, fsm_context
    ):
        """Test invalid wallet address handling with real FSM state"""

        # Set up state
        await fsm_context.set_state(RegistrationStates.waiting_for_wallet_address)

        # Try invalid wallet addresses
        invalid_addresses = [
            "invalid_address",
            "0x12345",  # Too short
            "0xGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG",  # Invalid hex
            "",  # Empty
        ]

        for invalid_address in invalid_addresses:
            message = mock_message(invalid_address)

            # Reset mock for each test
            message.reply.reset_mock()

            await command_handlers.process_wallet_address(message, fsm_context)

            # Verify error message
            message.reply.assert_called_once()
            reply_text = message.reply.call_args[0][0]
            assert "Invalid wallet address" in reply_text

            # Verify state didn't change
            current_state = await fsm_context.get_state()
            assert current_state == RegistrationStates.waiting_for_wallet_address.state

            # Verify no data was stored
            stored_data = await fsm_context.get_data()
            assert "wallet_address" not in stored_data

    @pytest.mark.asyncio
    async def test_encryption_with_real_components(
        self, command_handlers, mock_message, fsm_context, real_database_manager
    ):
        """Test that encryption actually works with real components"""

        # Complete registration flow
        await command_handlers.handle_register(mock_message("/register"), fsm_context)
        await command_handlers.process_wallet_address(
            mock_message("0x1234567890123456789012345678901234567890"),
            fsm_context
        )
        await command_handlers.process_api_key(
            mock_message("secret_api_key_that_should_be_encrypted"),
            fsm_context
        )
        await command_handlers.process_secret_key(
            mock_message("0x1234567890123456789012345678901234567890123456789012345678901234"),
            fsm_context
        )
        await command_handlers.process_registration_confirmation(
            mock_message("CONFIRM"),
            fsm_context
        )

        # Verify encryption worked
        user_data = await real_database_manager.get_user(12345)

        # Encrypted values should be different from originals
        assert user_data["encrypted_api_key"] != "secret_api_key_that_should_be_encrypted"
        assert user_data["encrypted_secret_key"] != "0x1234567890123456789012345678901234567890123456789012345678901234"

        # Should have salt for encryption
        assert user_data["encryption_salt"] is not None
        assert len(user_data["encryption_salt"]) > 0

        # Should be able to decrypt (test with real encryption manager)
        from src.database.encryption import EncryptionManager
        import os

        encryption_manager = EncryptionManager(os.getenv("ENCRYPTION_KEY"))

        decrypted_api_key = encryption_manager.decrypt_api_key(
            {
                "encrypted_key": user_data["encrypted_api_key"],
                "salt": user_data["encryption_salt"]
            },
            user_data["telegram_id"]
        )

        assert decrypted_api_key == "secret_api_key_that_should_be_encrypted"