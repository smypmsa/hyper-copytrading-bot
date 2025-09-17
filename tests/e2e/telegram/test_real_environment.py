"""
Environment validation tests for real Telegram testing.
These tests verify that the testing environment is properly set up.
"""

import pytest
import os
from aiogram import Bot


@pytest.mark.e2e
@pytest.mark.telegram_real
class TestTelegramEnvironment:
    """Test that environment is ready for real Telegram testing"""

    def test_environment_variables_present(self):
        """Test that required environment variables are set"""

        required_vars = {
            'TELEGRAM_BOT_TOKEN': 'Bot token from @BotFather',
            'TEST_CHAT_ID': 'Your Telegram user ID for testing'
        }

        missing_vars = []
        for var, description in required_vars.items():
            if not os.getenv(var):
                missing_vars.append(f"{var} ({description})")

        if missing_vars:
            pytest.fail(
                f"Missing required environment variables:\n" +
                "\n".join(f"  - {var}" for var in missing_vars) +
                f"\n\nSetup instructions:\n" +
                f"1. Add to your .env file:\n" +
                f"   TELEGRAM_BOT_TOKEN=your_bot_token_here\n" +
                f"   TEST_CHAT_ID=your_telegram_user_id\n" +
                f"2. Get bot token from @BotFather on Telegram\n" +
                f"3. Get your user ID from @userinfobot on Telegram"
            )

        print("✅ All required environment variables are set")

    @pytest.mark.asyncio
    async def test_bot_token_valid(self):
        """Test that the bot token is valid"""

        bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
        if not bot_token:
            pytest.skip("TELEGRAM_BOT_TOKEN not set")

        try:
            bot = Bot(token=bot_token)
            bot_info = await bot.get_me()

            print(f"✅ Bot token is valid")
            print(f"   Bot username: @{bot_info.username}")
            print(f"   Bot ID: {bot_info.id}")
            print(f"   Bot name: {bot_info.first_name}")

            assert bot_info.is_bot is True

        except Exception as e:
            pytest.fail(f"Invalid bot token: {e}")

    @pytest.mark.asyncio
    async def test_chat_id_accessible(self):
        """Test that we can send messages to the test chat"""

        bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
        chat_id = os.getenv('TEST_CHAT_ID')

        if not bot_token or not chat_id:
            pytest.skip("Bot token or chat ID not set")

        try:
            bot = Bot(token=bot_token)
            test_message = "🧪 Environment validation test - you can delete this message"

            sent_msg = await bot.send_message(int(chat_id), test_message)

            print(f"✅ Can send messages to test chat")
            print(f"   Chat ID: {chat_id}")
            print(f"   Test message ID: {sent_msg.message_id}")

            assert sent_msg.message_id > 0

        except Exception as e:
            pytest.fail(
                f"Cannot send messages to chat {chat_id}: {e}\n\n" +
                f"Possible solutions:\n" +
                f"1. Make sure TEST_CHAT_ID is your Telegram user ID (not username)\n" +
                f"2. Send /start to your bot first to establish connection\n" +
                f"3. Check that the bot token is correct"
            )

    def test_bot_running_instructions(self):
        """Display instructions for running the bot locally"""

        print("\n" + "="*60)
        print("📋 INSTRUCTIONS FOR REAL TELEGRAM TESTING")
        print("="*60)

        print("\n1. 🤖 Make sure your bot is running locally:")
        print("   make run")
        print("   (Bot should show 'Starting Hyperliquid Copy Trading Bot')")

        print("\n2. 📱 Test bot connection manually:")
        print("   - Go to Telegram")
        print("   - Find your bot (from the bot token)")
        print("   - Send /start")
        print("   - Verify you get a welcome message")

        print("\n3. 🧪 Run the tests:")
        print("   make test-telegram-real")

        print("\n4. 📊 Monitor test results:")
        print("   - Tests will send real messages to your bot")
        print("   - Check your Telegram chat to verify responses")
        print("   - Bot should respond to each command appropriately")

        print("\n⚠️  Important Notes:")
        print("   - These tests send REAL messages")
        print("   - Tests may create database entries")
        print("   - Use a test bot and test account")
        print("   - Some tests are interactive (check your phone)")

        # This test always passes - it's just for displaying info
        assert True


if __name__ == "__main__":
    print("🔍 Telegram Environment Validation")
    print("\nThis will test your environment setup for real Telegram testing.")
    print("\nRun with: uv run pytest tests/e2e/telegram/test_real_environment.py -v -s")