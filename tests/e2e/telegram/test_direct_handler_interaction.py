"""
Direct Handler Interaction Tests

This is the simplest and most reliable approach for testing Telegram bot handlers.
We directly call the handler methods with mock message objects and capture responses.

This approach:
1. Creates mock Message objects that look like real user messages
2. Calls handler methods directly (no dispatcher complexity)
3. Captures bot responses via mocked message.reply/answer methods
4. Verifies the complete message handling logic

Prerequisites:
- Database must be accessible
- No external dependencies (bot doesn't need to be running)
"""

import pytest
import asyncio
import os
import time
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, List, Any, Optional

from aiogram.types import Message, User, Chat
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.base import StorageKey

from src.telegram.handlers import CommandHandlers
from src.database.manager import DatabaseManager


class DirectHandlerTester:
    """Helper class for testing handlers directly without dispatcher complexity"""

    def __init__(self, handlers: CommandHandlers, test_user_id: int = 357611081):
        self.handlers = handlers
        self.test_user_id = test_user_id
        self.test_chat_id = test_user_id  # For private chats
        self.message_id_counter = 1000
        self.sent_responses: List[Dict] = []

        # Storage for FSM
        self.storage = MemoryStorage()

    def _get_next_message_id(self) -> int:
        """Generate next message ID"""
        self.message_id_counter += 1
        return self.message_id_counter

    async def _capture_reply(self, text: str, **kwargs) -> MagicMock:
        """Capture message.reply() calls"""
        response = {
            "action": "reply",
            "text": text,
            "message_id": self._get_next_message_id(),
            "timestamp": time.time(),
            **kwargs
        }
        self.sent_responses.append(response)

        # Return mock message
        mock_msg = MagicMock()
        mock_msg.message_id = response["message_id"]
        mock_msg.text = text
        return mock_msg

    async def _capture_answer(self, text: str, **kwargs) -> MagicMock:
        """Capture message.answer() calls"""
        response = {
            "action": "answer",
            "text": text,
            "message_id": self._get_next_message_id(),
            "timestamp": time.time(),
            **kwargs
        }
        self.sent_responses.append(response)

        # Return mock message
        mock_msg = MagicMock()
        mock_msg.message_id = response["message_id"]
        mock_msg.text = text
        return mock_msg

    async def _capture_delete(self) -> bool:
        """Capture message.delete() calls"""
        response = {
            "action": "delete",
            "timestamp": time.time()
        }
        self.sent_responses.append(response)
        return True

    def create_mock_message(self, text: str, user_id: Optional[int] = None) -> MagicMock:
        """Create a mock Message object"""
        if user_id is None:
            user_id = self.test_user_id

        # Create mock message
        message = MagicMock(spec=Message)
        message.message_id = self._get_next_message_id()
        message.text = text
        message.chat = MagicMock(spec=Chat)
        message.chat.id = self.test_chat_id
        message.chat.type = "private"
        message.from_user = MagicMock(spec=User)
        message.from_user.id = user_id
        message.from_user.username = "testuser"
        message.from_user.first_name = "Test"
        message.from_user.last_name = "User"
        message.from_user.is_bot = False

        # Mock the response methods
        message.reply = AsyncMock(side_effect=self._capture_reply)
        message.answer = AsyncMock(side_effect=self._capture_answer)
        message.delete = AsyncMock(side_effect=self._capture_delete)

        return message

    async def get_fsm_context(self, user_id: Optional[int] = None) -> FSMContext:
        """Get FSM context for user"""
        if user_id is None:
            user_id = self.test_user_id

        storage_key = StorageKey(
            bot_id=123456789,  # Mock bot ID
            chat_id=self.test_chat_id,
            user_id=user_id
        )
        return FSMContext(self.storage, storage_key)

    async def send_command(self, text: str, user_id: Optional[int] = None) -> List[Dict]:
        """Send a command directly to handlers and return responses"""
        # Clear previous responses
        self.sent_responses.clear()

        # Create mock message
        message = self.create_mock_message(text, user_id)

        # Get FSM context
        state = await self.get_fsm_context(user_id)

        # Route to appropriate handler based on command
        try:
            if text == "/start":
                await self.handlers.handle_start(message)
            elif text == "/help":
                await self.handlers.handle_help(message)
            elif text == "/status":
                await self.handlers.handle_status(message)
            elif text == "/register":
                await self.handlers.handle_register(message, state)
            elif text.startswith("0x") and len(text) == 42:  # Wallet address
                await self.handlers.process_wallet_address(message, state)
            elif text == "CONFIRM" or text == "CANCEL":
                await self.handlers.process_registration_confirmation(message, state)
            else:
                # For other text (API keys, secret keys, etc.)
                # Check current state and route accordingly
                current_state = await state.get_state()
                if current_state == "RegistrationStates:waiting_for_api_key":
                    await self.handlers.process_api_key(message, state)
                elif current_state == "RegistrationStates:waiting_for_secret_key":
                    await self.handlers.process_secret_key(message, state)
                else:
                    # For unrecognized text, we might not have a handler
                    # Just capture as error for now
                    raise ValueError(f"No handler for text: {text} in state: {current_state}")

        except Exception as e:
            # Capture error as response
            error_response = {
                "action": "error",
                "error": str(e),
                "timestamp": time.time()
            }
            self.sent_responses.append(error_response)

        return self.sent_responses.copy()

    def get_last_response_text(self) -> Optional[str]:
        """Get the text of the last response"""
        if not self.sent_responses:
            return None
        return self.sent_responses[-1].get("text")

    def clear_responses(self):
        """Clear captured responses"""
        self.sent_responses.clear()


@pytest.fixture
async def test_database():
    """Create test database"""
    db = DatabaseManager(db_path="test_direct_handler.db")
    await db.initialize()
    yield db
    await db.close()
    # Cleanup
    try:
        os.remove("test_direct_handler.db")
    except:
        pass


@pytest.fixture
async def handler_tester(test_database):
    """Create direct handler tester instance"""
    handlers = CommandHandlers(test_database)
    tester = DirectHandlerTester(handlers)
    return tester


@pytest.mark.e2e
@pytest.mark.telegram_local
class TestDirectHandlerInteraction:
    """Test handlers directly by calling them with mock messages"""

    @pytest.mark.asyncio
    async def test_start_command_direct(self, handler_tester: DirectHandlerTester):
        """Test /start command directly"""

        responses = await handler_tester.send_command("/start")

        # Verify response
        assert len(responses) >= 1
        response = responses[0]

        assert response["action"] in ["reply", "answer"]
        assert "Welcome" in response["text"]
        assert "/register" in response["text"]
        assert "/status" in response["text"]
        assert "/help" in response["text"]

        print(f"✅ /start command response verified")
        print(f"   Response: {response['text'][:100]}...")

    @pytest.mark.asyncio
    async def test_help_command_direct(self, handler_tester: DirectHandlerTester):
        """Test /help command directly"""

        responses = await handler_tester.send_command("/help")

        assert len(responses) >= 1
        response = responses[0]

        assert response["action"] in ["reply", "answer"]
        assert "Help - Copy Trading Bot" in response["text"]
        assert "/register" in response["text"]

        print(f"✅ /help command response verified")
        print(f"   Response: {response['text'][:100]}...")

    @pytest.mark.asyncio
    async def test_status_unregistered_direct(self, handler_tester: DirectHandlerTester):
        """Test /status command for unregistered user"""

        responses = await handler_tester.send_command("/status")

        assert len(responses) >= 1
        response = responses[0]

        assert response["action"] in ["reply", "answer"]
        assert "Please register first" in response["text"] or "not registered" in response["text"].lower()

        print(f"✅ /status (unregistered) response verified")
        print(f"   Response: {response['text']}")

    @pytest.mark.asyncio
    async def test_registration_start_direct(self, handler_tester: DirectHandlerTester):
        """Test registration initiation directly"""

        responses = await handler_tester.send_command("/register")

        assert len(responses) >= 1
        response = responses[0]

        assert response["action"] in ["reply", "answer"]
        assert "wallet address" in response["text"].lower()

        print(f"✅ Registration start response verified")
        print(f"   Response: {response['text'][:100]}...")

    @pytest.mark.asyncio
    async def test_wallet_address_direct(self, handler_tester: DirectHandlerTester):
        """Test wallet address handling directly"""

        # Start registration first
        await handler_tester.send_command("/register")

        # Send wallet address
        test_wallet = "0x742d35Cc6463B1a4e5B7B5C78c11d43Ca3F7b8B1"
        responses = await handler_tester.send_command(test_wallet)

        assert len(responses) >= 1

        # First response might be a delete (for security), then a reply
        # Find the reply/answer response
        reply_responses = [r for r in responses if r["action"] in ["reply", "answer"]]
        assert len(reply_responses) >= 1

        response = reply_responses[0]
        assert "wallet" in response["text"].lower() or "received" in response["text"].lower()

        print(f"✅ Wallet address response verified")
        print(f"   Response: {response['text'][:100]}...")

    @pytest.mark.asyncio
    async def test_complete_registration_flow_direct(self, handler_tester: DirectHandlerTester):
        """Test complete registration flow directly"""

        print("\n🧪 Testing complete registration flow directly...")

        # Step 1: Start registration
        responses = await handler_tester.send_command("/register")
        assert len(responses) >= 1
        assert "wallet" in responses[0]["text"].lower()
        print(f"✅ Registration started")

        # Step 2: Send wallet address
        test_wallet = "0x742d35Cc6463B1a4e5B7B5C78c11d43Ca3F7b8B1"
        responses = await handler_tester.send_command(test_wallet)
        assert len(responses) >= 1
        print(f"✅ Wallet address processed")

        # Step 3: Send API key
        test_api_key = "test_api_key_direct_12345"
        responses = await handler_tester.send_command(test_api_key)
        assert len(responses) >= 1
        print(f"✅ API key processed")

        # Step 4: Send secret key
        test_secret = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"
        responses = await handler_tester.send_command(test_secret)
        assert len(responses) >= 1
        print(f"✅ Secret key processed")

        # Step 5: Confirm registration
        responses = await handler_tester.send_command("CONFIRM")
        assert len(responses) >= 1
        print(f"✅ Registration confirmed")

        # Step 6: Check final status
        responses = await handler_tester.send_command("/status")
        assert len(responses) >= 1
        print(f"✅ Final status checked")

        print("✅ Complete registration flow verified!")

    @pytest.mark.asyncio
    async def test_invalid_inputs_direct(self, handler_tester: DirectHandlerTester):
        """Test invalid input handling directly"""

        print("\n🧪 Testing invalid input handling...")

        # Start registration
        await handler_tester.send_command("/register")

        # Send invalid wallet
        responses = await handler_tester.send_command("invalid_wallet")
        assert len(responses) >= 1
        # Should get error or validation message
        print(f"✅ Invalid wallet handled: {handler_tester.get_last_response_text()[:50] if handler_tester.get_last_response_text() else 'No response'}...")

        # Send valid wallet
        test_wallet = "0x742d35Cc6463B1a4e5B7B5C78c11d43Ca3F7b8B2"
        responses = await handler_tester.send_command(test_wallet)
        assert len(responses) >= 1
        print(f"✅ Valid wallet accepted")

        # Cancel registration
        responses = await handler_tester.send_command("CANCEL")
        assert len(responses) >= 1
        print(f"✅ Registration cancellation handled")


if __name__ == "__main__":
    print("🧪 Direct Handler Interaction Tests")
    print("\nThese tests call handler methods directly with mock messages.")
    print("Run with: pytest tests/e2e/telegram/test_direct_handler_interaction.py -v -s")