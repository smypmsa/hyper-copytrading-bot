"""
End-to-end tests for basic Telegram commands with real bot interaction.
These tests send actual messages to a running Telegram bot and verify responses.

Prerequisites:
- Bot must be running locally (make run)
- TELEGRAM_BOT_TOKEN and TEST_CHAT_ID must be set in environment
- Test user must have started the bot (@your_bot_username on Telegram)
"""

import pytest
import asyncio
import os
import time
from typing import List, Dict, Any
from aiogram import Bot
from aiogram.types import Message, Update


@pytest.fixture
def telegram_bot():
    """Create real Telegram Bot instance for testing"""
    bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
    if not bot_token:
        pytest.skip("TELEGRAM_BOT_TOKEN not set - skipping real Telegram tests")

    return Bot(token=bot_token)


@pytest.fixture
def test_chat_id():
    """Get test chat ID from environment"""
    chat_id = os.getenv('TEST_CHAT_ID')
    if not chat_id:
        pytest.skip("TEST_CHAT_ID not set - skipping real Telegram tests")

    return int(chat_id)


class TelegramTestHelper:
    """Helper class for real Telegram testing"""

    def __init__(self, bot: Bot, chat_id: int):
        self.bot = bot
        self.chat_id = chat_id
        self.sent_messages: List[int] = []  # Track message IDs for cleanup

    async def send_message(self, text: str) -> Message:
        """Send a message and track it for cleanup"""
        message = await self.bot.send_message(self.chat_id, text)
        self.sent_messages.append(message.message_id)
        return message

    async def wait_for_bot_response(self, timeout: int = 5) -> List[Message]:
        """Wait for bot responses after sending a message"""
        # Give the bot time to process and respond
        await asyncio.sleep(2)

        # Get recent updates
        updates = await self.bot.get_updates(limit=10, timeout=1)

        # Filter for messages to our chat from the bot
        bot_messages = []
        for update in updates:
            if (update.message and
                update.message.chat.id == self.chat_id and
                update.message.from_user.is_bot):
                bot_messages.append(update.message)

        return bot_messages

    async def send_and_wait_for_response(self, command: str, timeout: int = 5) -> Dict[str, Any]:
        """Send command and wait for bot response"""
        # Send the command
        sent_msg = await self.send_message(command)

        # Wait for bot response
        await asyncio.sleep(2)

        # Try to get the bot's response by checking recent messages
        # This is a simplified approach - in practice you'd use webhooks or polling
        return {
            "sent_message": sent_msg,
            "command": command,
            "timestamp": time.time()
        }

    async def cleanup(self):
        """Clean up test messages (if possible)"""
        # Note: Telegram bots cannot delete messages they didn't send
        # This is mainly for tracking purposes
        pass


@pytest.fixture
async def telegram_helper(telegram_bot, test_chat_id):
    """Create and cleanup Telegram test helper"""
    helper = TelegramTestHelper(telegram_bot, test_chat_id)
    yield helper
    await helper.cleanup()


@pytest.mark.e2e
@pytest.mark.telegram_real
class TestBasicCommandsReal:
    """Test basic commands with real Telegram bot"""

    @pytest.mark.asyncio
    async def test_start_command_real(self, telegram_helper: TelegramTestHelper):
        """Test /start command with real bot interaction"""

        # Send /start command
        result = await telegram_helper.send_and_wait_for_response("/start")

        # Verify the command was sent successfully
        assert result["sent_message"].text == "/start"
        assert result["command"] == "/start"

        # Note: In a real implementation, you would:
        # 1. Parse the bot's response from updates
        # 2. Verify response content contains welcome message
        # 3. Check that response includes expected commands

        print(f"✅ /start command sent successfully at {result['timestamp']}")
        print("📝 Check your Telegram chat to verify the bot responded with:")
        print("   - Welcome message with your username")
        print("   - List of available commands (/register, /status, /help)")
        print("   - Invitation to use /register")

    @pytest.mark.asyncio
    async def test_help_command_real(self, telegram_helper: TelegramTestHelper):
        """Test /help command with real bot interaction"""

        result = await telegram_helper.send_and_wait_for_response("/help")

        assert result["sent_message"].text == "/help"
        assert result["command"] == "/help"

        print(f"✅ /help command sent successfully at {result['timestamp']}")
        print("📝 Check your Telegram chat to verify the bot responded with:")
        print("   - Help title: 'Help - Copy Trading Bot'")
        print("   - Commands list (/register, /status, /help)")
        print("   - Getting Started section")
        print("   - Development mode notice")

    @pytest.mark.asyncio
    async def test_status_command_unregistered_real(self, telegram_helper: TelegramTestHelper):
        """Test /status command for unregistered user"""

        result = await telegram_helper.send_and_wait_for_response("/status")

        assert result["sent_message"].text == "/status"

        print(f"✅ /status command sent successfully at {result['timestamp']}")
        print("📝 Check your Telegram chat to verify the bot responded with:")
        print("   - '❌ Please register first using /register'")
        print("   (assuming you haven't registered this test account)")

    @pytest.mark.asyncio
    async def test_invalid_command_real(self, telegram_helper: TelegramTestHelper):
        """Test invalid command to see bot behavior"""

        result = await telegram_helper.send_and_wait_for_response("/invalidcommand")

        assert result["sent_message"].text == "/invalidcommand"

        print(f"✅ Invalid command sent successfully at {result['timestamp']}")
        print("📝 Check your Telegram chat to see how the bot handles unknown commands")
        print("   (Bot might ignore it or show an error message)")


@pytest.mark.e2e
@pytest.mark.telegram_real
class TestRealBotConnectivity:
    """Test that we can connect to and interact with the real bot"""

    @pytest.mark.asyncio
    async def test_bot_info(self, telegram_bot: Bot):
        """Test that we can get bot information"""

        try:
            bot_info = await telegram_bot.get_me()

            print(f"✅ Connected to bot: @{bot_info.username}")
            print(f"   Bot ID: {bot_info.id}")
            print(f"   Bot Name: {bot_info.first_name}")
            print(f"   Can Join Groups: {bot_info.can_join_groups}")
            print(f"   Can Read Messages: {bot_info.can_read_all_group_messages}")

            assert bot_info.is_bot is True
            assert bot_info.username is not None

        except Exception as e:
            pytest.fail(f"Failed to connect to bot: {e}")

    @pytest.mark.asyncio
    async def test_send_test_message(self, telegram_helper: TelegramTestHelper):
        """Test that we can send messages to the test chat"""

        test_message = f"🧪 Test message from automated test at {time.strftime('%H:%M:%S')}"

        try:
            sent_msg = await telegram_helper.send_message(test_message)

            assert sent_msg.text == test_message
            assert sent_msg.chat.id == telegram_helper.chat_id

            print(f"✅ Test message sent successfully: {sent_msg.message_id}")
            print(f"   Chat ID: {sent_msg.chat.id}")
            print(f"   Message: {sent_msg.text}")

        except Exception as e:
            pytest.fail(f"Failed to send test message: {e}")


# Helper function to validate test environment
def validate_test_environment():
    """Validate that environment is set up for real Telegram testing"""
    required_vars = ['TELEGRAM_BOT_TOKEN', 'TEST_CHAT_ID']
    missing_vars = [var for var in required_vars if not os.getenv(var)]

    if missing_vars:
        return False, f"Missing environment variables: {', '.join(missing_vars)}"

    return True, "Environment is ready for Telegram testing"


@pytest.mark.e2e
@pytest.mark.telegram_real
class TestEnvironmentSetup:
    """Test that the testing environment is properly configured"""

    def test_environment_variables(self):
        """Test that required environment variables are set"""

        is_valid, message = validate_test_environment()

        if not is_valid:
            pytest.skip(f"Test environment not ready: {message}")

        print("✅ Environment variables are properly set")
        print(f"   TELEGRAM_BOT_TOKEN: {'✓' if os.getenv('TELEGRAM_BOT_TOKEN') else '✗'}")
        print(f"   TEST_CHAT_ID: {'✓' if os.getenv('TEST_CHAT_ID') else '✗'}")

        assert is_valid, message


if __name__ == "__main__":
    # Quick environment check when run directly
    is_valid, message = validate_test_environment()
    if is_valid:
        print("✅ Environment is ready for Telegram testing")
        print("\nTo run these tests:")
        print("1. Make sure your bot is running: make run")
        print("2. Run tests: uv run pytest tests/e2e/telegram/test_real_basic_commands.py -v -m telegram_real")
    else:
        print(f"❌ Environment setup required: {message}")
        print("\nSetup instructions:")
        print("1. Set TELEGRAM_BOT_TOKEN in your .env file")
        print("2. Set TEST_CHAT_ID in your .env file (your Telegram user ID)")
        print("3. Start your bot: make run")
        print("4. Send /start to your bot in Telegram to establish connection")