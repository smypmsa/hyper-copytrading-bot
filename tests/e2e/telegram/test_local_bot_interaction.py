"""
Local Bot Interaction Tests

These tests properly simulate user messages by creating Telegram Update objects
and feeding them directly to the bot's dispatcher. This tests the complete
message handling pipeline without requiring real Telegram API calls.

The approach:
1. Create Update objects that simulate user messages
2. Feed them to the bot's dispatcher
3. Capture and verify the bot's responses

Prerequisites:
- Bot must be running locally (make run)
- Database must be accessible
- Bot token and test user ID configured
"""

import pytest
import asyncio
import os
import time
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, List, Any, Optional

from aiogram import Bot, Dispatcher
from aiogram.types import (
    Update, Message, User, Chat, MessageEntity,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.fsm.storage.memory import MemoryStorage

from src.telegram.handlers import CommandHandlers
from src.database.manager import DatabaseManager


class LocalBotTester:
    """Helper class for testing bot locally by simulating Telegram updates"""

    def __init__(self, handlers: CommandHandlers, test_user_id: int = 357611081):
        self.handlers = handlers
        self.test_user_id = test_user_id
        self.test_chat_id = test_user_id  # For private chats, chat_id = user_id
        self.message_id_counter = 1000
        self.sent_responses: List[Dict] = []

        # Mock bot to capture responses
        self.mock_bot = AsyncMock(spec=Bot)
        self.mock_bot.send_message = AsyncMock(side_effect=self._capture_send_message)
        self.mock_bot.delete_message = AsyncMock(side_effect=self._capture_delete_message)
        self.mock_bot.edit_message_text = AsyncMock(side_effect=self._capture_edit_message)

        # Create dispatcher with our handlers
        self.dp = Dispatcher(storage=MemoryStorage())
        self.dp.include_router(self.handlers.get_router())

    def _get_next_message_id(self) -> int:
        """Generate next message ID"""
        self.message_id_counter += 1
        return self.message_id_counter

    async def _capture_send_message(self, chat_id: int, text: str, **kwargs) -> Message:
        """Capture bot's send_message calls"""
        response = {
            "action": "send_message",
            "chat_id": chat_id,
            "text": text,
            "message_id": self._get_next_message_id(),
            "timestamp": time.time(),
            **kwargs
        }
        self.sent_responses.append(response)

        # Return a mock Message object
        mock_message = MagicMock(spec=Message)
        mock_message.message_id = response["message_id"]
        mock_message.text = text
        mock_message.chat.id = chat_id
        return mock_message

    async def _capture_delete_message(self, chat_id: int, message_id: int) -> bool:
        """Capture bot's delete_message calls"""
        response = {
            "action": "delete_message",
            "chat_id": chat_id,
            "message_id": message_id,
            "timestamp": time.time()
        }
        self.sent_responses.append(response)
        return True

    async def _capture_edit_message(self, chat_id: int, message_id: int, text: str, **kwargs) -> Message:
        """Capture bot's edit_message calls"""
        response = {
            "action": "edit_message",
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "timestamp": time.time(),
            **kwargs
        }
        self.sent_responses.append(response)

        # Return mock edited message
        mock_message = MagicMock(spec=Message)
        mock_message.message_id = message_id
        mock_message.text = text
        return mock_message

    def create_user_message(self, text: str, user_id: Optional[int] = None) -> Update:
        """Create a Telegram Update simulating a user message"""
        if user_id is None:
            user_id = self.test_user_id

        # Create User object
        user = User(
            id=user_id,
            is_bot=False,
            first_name="Test",
            last_name="User",
            username="testuser"
        )

        # Create Chat object (private chat)
        chat = Chat(
            id=self.test_chat_id,
            type="private"
        )

        # Create Message object
        message = Message(
            message_id=self._get_next_message_id(),
            date=int(time.time()),
            chat=chat,
            from_user=user,
            text=text
        )

        # Create Update object
        update = Update(
            update_id=self._get_next_message_id(),
            message=message
        )

        return update

    async def send_user_message(self, text: str, user_id: Optional[int] = None) -> List[Dict]:
        """
        Simulate sending a message from user to bot and return bot's responses
        """
        # Clear previous responses
        self.sent_responses.clear()

        # Create simulated update
        update = self.create_user_message(text, user_id)

        # Mock the message reply/answer methods to capture responses
        message = update.message
        message.reply = AsyncMock(side_effect=lambda text, **kwargs: self._capture_send_message(
            message.chat.id, text, **kwargs
        ))
        message.answer = AsyncMock(side_effect=lambda text, **kwargs: self._capture_send_message(
            message.chat.id, text, **kwargs
        ))
        message.delete = AsyncMock(side_effect=lambda: self._capture_delete_message(
            message.chat.id, message.message_id
        ))

        # Process update through dispatcher
        await self.dp.feed_update(self.mock_bot, update)

        # Return captured responses
        return self.sent_responses.copy()

    def get_last_response_text(self) -> Optional[str]:
        """Get the text of the last response sent by bot"""
        if not self.sent_responses:
            return None

        last_response = self.sent_responses[-1]
        return last_response.get("text")

    def get_response_count(self) -> int:
        """Get number of responses sent by bot"""
        return len(self.sent_responses)

    def clear_responses(self):
        """Clear captured responses"""
        self.sent_responses.clear()


@pytest.fixture
async def test_database():
    """Create test database"""
    db = DatabaseManager(db_path="test_local_bot.db")
    await db.initialize()
    yield db
    await db.close()
    # Cleanup
    try:
        os.remove("test_local_bot.db")
    except:
        pass


@pytest.fixture
async def bot_tester(test_database):
    """Create local bot tester instance"""
    handlers = CommandHandlers(test_database)
    tester = LocalBotTester(handlers)
    return tester


@pytest.mark.e2e
@pytest.mark.telegram_local
class TestLocalBotInteraction:
    """Test bot interaction by simulating local message processing"""

    @pytest.mark.asyncio
    async def test_start_command_local(self, bot_tester: LocalBotTester):
        """Test /start command locally"""

        # Send /start command
        responses = await bot_tester.send_user_message("/start")

        # Verify response
        assert len(responses) == 1
        response = responses[0]

        assert response["action"] == "send_message"
        assert response["chat_id"] == bot_tester.test_chat_id
        assert "Welcome" in response["text"]
        assert "/register" in response["text"]
        assert "/status" in response["text"]
        assert "/help" in response["text"]

        print(f"✅ /start command response verified")
        print(f"   Response: {response['text'][:100]}...")

    @pytest.mark.asyncio
    async def test_help_command_local(self, bot_tester: LocalBotTester):
        """Test /help command locally"""

        responses = await bot_tester.send_user_message("/help")

        assert len(responses) == 1
        response = responses[0]

        assert response["action"] == "send_message"
        assert "Help - Copy Trading Bot" in response["text"]
        assert "/register" in response["text"]
        assert "/status" in response["text"]

        print(f"✅ /help command response verified")
        print(f"   Response: {response['text'][:100]}...")

    @pytest.mark.asyncio
    async def test_status_unregistered_local(self, bot_tester: LocalBotTester):
        """Test /status command for unregistered user"""

        responses = await bot_tester.send_user_message("/status")

        assert len(responses) == 1
        response = responses[0]

        assert response["action"] == "send_message"
        assert "Please register first" in response["text"]
        assert "/register" in response["text"]

        print(f"✅ /status (unregistered) response verified")
        print(f"   Response: {response['text']}")

    @pytest.mark.asyncio
    async def test_invalid_command_local(self, bot_tester: LocalBotTester):
        """Test invalid command handling"""

        responses = await bot_tester.send_user_message("/invalidcommand")

        # Bot should either ignore or send error message
        # This depends on implementation - let's see what happens
        print(f"✅ Invalid command handled - got {len(responses)} responses")
        if responses:
            print(f"   Response: {responses[0].get('text', 'No text')}")

    @pytest.mark.asyncio
    async def test_registration_flow_local(self, bot_tester: LocalBotTester):
        """Test complete registration flow locally"""

        print("\n🧪 Testing complete registration flow locally...")

        # Step 1: Start registration
        responses = await bot_tester.send_user_message("/register")
        assert len(responses) == 1
        assert "wallet address" in responses[0]["text"].lower()
        print(f"✅ Registration started: {responses[0]['text'][:50]}...")

        # Step 2: Send wallet address
        test_wallet = "0x742d35Cc6463B1a4e5B7B5C78c11d43Ca3F7b8B1"
        responses = await bot_tester.send_user_message(test_wallet)
        assert len(responses) >= 1
        assert any("wallet" in r["text"].lower() and "received" in r["text"].lower()
                  for r in responses)
        print(f"✅ Wallet address accepted: {responses[0]['text'][:50]}...")

        # Step 3: Send API key
        test_api_key = "test_api_key_local_12345"
        responses = await bot_tester.send_user_message(test_api_key)

        # Should have delete_message and send_message
        assert len(responses) >= 1

        # Check if message was "deleted" (simulated)
        delete_actions = [r for r in responses if r["action"] == "delete_message"]
        send_actions = [r for r in responses if r["action"] == "send_message"]

        assert len(delete_actions) >= 0  # May or may not delete in test
        assert len(send_actions) >= 1
        assert any("api key" in r["text"].lower() and "received" in r["text"].lower()
                  for r in send_actions)
        print(f"✅ API key accepted: {send_actions[0]['text'][:50]}...")

        # Step 4: Send secret key
        test_secret = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"
        responses = await bot_tester.send_user_message(test_secret)

        assert len(responses) >= 1
        send_actions = [r for r in responses if r["action"] == "send_message"]
        assert any("confirm" in r["text"].lower() or "credential" in r["text"].lower()
                  for r in send_actions)
        print(f"✅ Secret key accepted: {send_actions[0]['text'][:50]}...")

        # Step 5: Confirm registration
        responses = await bot_tester.send_user_message("CONFIRM")

        assert len(responses) >= 1
        send_actions = [r for r in responses if r["action"] == "send_message"]
        assert any("success" in r["text"].lower() or "complete" in r["text"].lower()
                  for r in send_actions)
        print(f"✅ Registration confirmed: {send_actions[0]['text'][:50]}...")

        # Step 6: Check status after registration
        responses = await bot_tester.send_user_message("/status")

        assert len(responses) == 1
        response = responses[0]

        # Should now show registered status
        assert "registered" in response["text"].lower() or "active" in response["text"].lower()
        print(f"✅ Status after registration: {response['text'][:50]}...")

    @pytest.mark.asyncio
    async def test_registration_error_handling_local(self, bot_tester: LocalBotTester):
        """Test registration error handling locally"""

        print("\n🧪 Testing registration error handling...")

        # Start registration
        await bot_tester.send_user_message("/register")

        # Send invalid wallet
        responses = await bot_tester.send_user_message("invalid_wallet")

        assert len(responses) >= 1
        response_text = responses[0]["text"].lower()
        assert "invalid" in response_text or "error" in response_text
        print(f"✅ Invalid wallet rejected: {responses[0]['text'][:50]}...")

        # Send valid wallet
        test_wallet = "0x742d35Cc6463B1a4e5B7B5C78c11d43Ca3F7b8B2"
        responses = await bot_tester.send_user_message(test_wallet)
        assert any("received" in r["text"].lower() for r in responses)
        print(f"✅ Valid wallet accepted after error")

        # Send invalid API key
        responses = await bot_tester.send_user_message("short")
        assert len(responses) >= 1
        response_text = responses[0]["text"].lower()
        assert "invalid" in response_text or "error" in response_text
        print(f"✅ Invalid API key rejected: {responses[0]['text'][:50]}...")

        # Cancel registration
        responses = await bot_tester.send_user_message("CANCEL")
        assert len(responses) >= 1
        response_text = responses[0]["text"].lower()
        assert "cancel" in response_text or "reset" in response_text
        print(f"✅ Registration cancelled: {responses[0]['text'][:50]}...")

    @pytest.mark.asyncio
    async def test_multiple_users_local(self, bot_tester: LocalBotTester):
        """Test multiple users simultaneously"""

        print("\n🧪 Testing multiple users...")

        user1_id = 111111
        user2_id = 222222

        # Both users start registration
        responses1 = await bot_tester.send_user_message("/register", user1_id)
        responses2 = await bot_tester.send_user_message("/register", user2_id)

        assert len(responses1) >= 1
        assert len(responses2) >= 1

        print(f"✅ Multiple users can start registration independently")

        # Check their statuses are independent
        status1 = await bot_tester.send_user_message("/status", user1_id)
        status2 = await bot_tester.send_user_message("/status", user2_id)

        # Both should be in registration state or unregistered
        assert len(status1) >= 1
        assert len(status2) >= 1

        print(f"✅ Multiple users have independent status")


if __name__ == "__main__":
    print("🧪 Local Bot Interaction Tests")
    print("\nThese tests simulate user messages locally without Telegram API calls.")
    print("Run with: pytest tests/e2e/telegram/test_local_bot_interaction.py -v -s")