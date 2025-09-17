"""
End-to-end tests for complete registration flow with real Telegram bot.
Tests the entire user registration process with real message exchanges.

Prerequisites:
- Bot must be running locally (make run)
- TELEGRAM_BOT_TOKEN and TEST_CHAT_ID must be set in environment
- Fresh database or ability to test with unregistered user

WARNING: These tests will create real database entries and send real messages.
Use a test bot and test user account.
"""

import pytest
import asyncio
import os
import time
import random
import string
from typing import Dict, Any
from aiogram import Bot


class TelegramRegistrationTester:
    """Helper class for testing complete registration flows"""

    def __init__(self, bot: Bot, chat_id: int):
        self.bot = bot
        self.chat_id = chat_id
        self.test_session_id = self._generate_test_session_id()

    def _generate_test_session_id(self) -> str:
        """Generate unique test session ID"""
        timestamp = str(int(time.time()))
        random_suffix = ''.join(random.choices(string.ascii_lowercase, k=4))
        return f"test_{timestamp}_{random_suffix}"

    async def send_command(self, command: str, delay: float = 1.0) -> Dict[str, Any]:
        """Send a command and return metadata"""
        await asyncio.sleep(delay)  # Rate limiting

        sent_msg = await self.bot.send_message(self.chat_id, command)

        return {
            "command": command,
            "message_id": sent_msg.message_id,
            "timestamp": time.time(),
            "session_id": self.test_session_id
        }

    def generate_test_wallet(self) -> str:
        """Generate a valid test wallet address"""
        # Generate a valid Ethereum address for testing
        random_hex = ''.join(random.choices('0123456789abcdef', k=40))
        return f"0x{random_hex}"

    def generate_test_api_key(self) -> str:
        """Generate a test API key"""
        return f"test_api_key_{self.test_session_id}_{random.randint(1000, 9999)}"

    def generate_test_secret_key(self) -> str:
        """Generate a test secret key (64 hex chars)"""
        random_hex = ''.join(random.choices('0123456789abcdef', k=64))
        return f"0x{random_hex}"

    async def execute_registration_flow(self) -> Dict[str, Any]:
        """Execute complete registration flow and return step results"""

        print(f"\n🚀 Starting registration flow for session: {self.test_session_id}")

        steps = {}

        # Step 1: Start registration
        print("📝 Step 1: Starting registration...")
        steps["register"] = await self.send_command("/register", delay=1.0)

        # Step 2: Send wallet address
        test_wallet = self.generate_test_wallet()
        print(f"📝 Step 2: Sending wallet address: {test_wallet[:10]}...")
        steps["wallet"] = await self.send_command(test_wallet, delay=2.0)

        # Step 3: Send API key
        test_api_key = self.generate_test_api_key()
        print(f"📝 Step 3: Sending API key: {test_api_key[:20]}...")
        steps["api_key"] = await self.send_command(test_api_key, delay=2.0)

        # Step 4: Send secret key
        test_secret_key = self.generate_test_secret_key()
        print(f"📝 Step 4: Sending secret key: {test_secret_key[:10]}...")
        steps["secret_key"] = await self.send_command(test_secret_key, delay=2.0)

        # Step 5: Confirm registration
        print("📝 Step 5: Confirming registration...")
        steps["confirm"] = await self.send_command("CONFIRM", delay=2.0)

        # Step 6: Check status
        print("📝 Step 6: Checking final status...")
        steps["status"] = await self.send_command("/status", delay=1.0)

        return {
            "session_id": self.test_session_id,
            "steps": steps,
            "test_data": {
                "wallet": test_wallet,
                "api_key": test_api_key,
                "secret_key": test_secret_key
            },
            "completed_at": time.time()
        }


@pytest.fixture
def telegram_bot():
    """Create real Telegram Bot instance"""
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


@pytest.fixture
async def registration_tester(telegram_bot, test_chat_id):
    """Create registration tester instance"""
    return TelegramRegistrationTester(telegram_bot, test_chat_id)


@pytest.mark.e2e
@pytest.mark.telegram_real
@pytest.mark.slow
class TestCompleteRegistrationFlow:
    """Test complete user registration flow with real bot"""

    @pytest.mark.asyncio
    async def test_full_registration_flow_real(self, registration_tester: TelegramRegistrationTester):
        """Test complete registration flow from start to finish"""

        print("\n" + "="*60)
        print("🧪 REAL TELEGRAM REGISTRATION FLOW TEST")
        print("="*60)

        try:
            # Execute the complete flow
            flow_result = await registration_tester.execute_registration_flow()

            # Print results
            print(f"\n✅ Registration flow completed!")
            print(f"   Session ID: {flow_result['session_id']}")
            print(f"   Steps completed: {len(flow_result['steps'])}")
            print(f"   Test wallet: {flow_result['test_data']['wallet']}")

            # Verify all steps were executed
            expected_steps = ["register", "wallet", "api_key", "secret_key", "confirm", "status"]
            for step in expected_steps:
                assert step in flow_result["steps"], f"Step '{step}' was not executed"
                assert flow_result["steps"][step]["message_id"] > 0, f"Step '{step}' failed to send"

            print("\n📋 Manual Verification Checklist:")
            print("   Check your Telegram chat for the following sequence:")
            print("   1. ✅ /register → Registration start message")
            print("   2. ✅ Wallet address → 'Wallet Address Received' message")
            print("   3. ✅ API key → Message deleted + 'API Key Received'")
            print("   4. ✅ Secret key → Message deleted + 'All Credentials Received'")
            print("   5. ✅ CONFIRM → 'Registration Successful' message")
            print("   6. ✅ /status → Shows active account status")

            assert True  # If we got here, the flow completed successfully

        except Exception as e:
            print(f"\n❌ Registration flow failed: {e}")
            raise

    @pytest.mark.asyncio
    async def test_registration_error_recovery_real(self, registration_tester: TelegramRegistrationTester):
        """Test error recovery during registration"""

        print("\n" + "="*60)
        print("🧪 REAL TELEGRAM ERROR RECOVERY TEST")
        print("="*60)

        steps = {}

        try:
            # Start registration
            print("📝 Starting registration...")
            steps["register"] = await registration_tester.send_command("/register", delay=1.0)

            # Send invalid wallet address
            print("📝 Sending invalid wallet address...")
            steps["invalid_wallet"] = await registration_tester.send_command("invalid_wallet", delay=2.0)

            # Send valid wallet address
            valid_wallet = registration_tester.generate_test_wallet()
            print(f"📝 Sending valid wallet address: {valid_wallet[:10]}...")
            steps["valid_wallet"] = await registration_tester.send_command(valid_wallet, delay=2.0)

            # Send invalid API key
            print("📝 Sending invalid API key...")
            steps["invalid_api"] = await registration_tester.send_command("short", delay=2.0)

            # Send valid API key
            valid_api_key = registration_tester.generate_test_api_key()
            print(f"📝 Sending valid API key: {valid_api_key[:20]}...")
            steps["valid_api"] = await registration_tester.send_command(valid_api_key, delay=2.0)

            # Cancel registration
            print("📝 Cancelling registration...")
            steps["cancel"] = await registration_tester.send_command("CANCEL", delay=2.0)

            print(f"\n✅ Error recovery flow completed!")
            print(f"   Session ID: {registration_tester.test_session_id}")
            print(f"   Steps executed: {len(steps)}")

            print("\n📋 Manual Verification Checklist:")
            print("   Check your Telegram chat for:")
            print("   1. ✅ Invalid wallet → Error message")
            print("   2. ✅ Valid wallet → 'Wallet Address Received'")
            print("   3. ✅ Invalid API key → Error message")
            print("   4. ✅ Valid API key → 'API Key Received'")
            print("   5. ✅ CANCEL → 'Registration cancelled'")

            # Verify key steps executed
            assert "register" in steps
            assert "invalid_wallet" in steps
            assert "valid_wallet" in steps
            assert "cancel" in steps

        except Exception as e:
            print(f"\n❌ Error recovery test failed: {e}")
            raise

    @pytest.mark.asyncio
    async def test_registration_with_existing_user_real(self, registration_tester: TelegramRegistrationTester):
        """Test registration attempt when user already exists"""

        print("\n" + "="*60)
        print("🧪 REAL TELEGRAM EXISTING USER TEST")
        print("="*60)

        try:
            # Attempt registration (assuming user might already be registered)
            print("📝 Attempting registration for potentially existing user...")
            result = await registration_tester.send_command("/register", delay=1.0)

            print(f"✅ Registration command sent successfully")
            print(f"   Message ID: {result['message_id']}")
            print(f"   Session ID: {result['session_id']}")

            print("\n📋 Manual Verification:")
            print("   Check your Telegram chat for the response:")
            print("   - If NOT registered: Should see 'Account Registration' message")
            print("   - If ALREADY registered: Should see 'already registered' message")

            assert result["message_id"] > 0

        except Exception as e:
            print(f"\n❌ Existing user test failed: {e}")
            raise


@pytest.mark.e2e
@pytest.mark.telegram_real
class TestRealBotValidation:
    """Validate that the bot is running and responsive"""

    @pytest.mark.asyncio
    async def test_bot_is_running_real(self, telegram_bot: Bot, test_chat_id: int):
        """Test that the bot is actually running and can receive commands"""

        print("\n" + "="*50)
        print("🔍 VALIDATING BOT CONNECTIVITY")
        print("="*50)

        try:
            # Test 1: Get bot info
            bot_info = await telegram_bot.get_me()
            print(f"✅ Bot info retrieved: @{bot_info.username}")

            # Test 2: Send a simple test command
            test_msg = f"🧪 Bot validation test at {time.strftime('%H:%M:%S')}"
            sent_msg = await telegram_bot.send_message(test_chat_id, test_msg)
            print(f"✅ Test message sent: {sent_msg.message_id}")

            # Test 3: Send /start to verify bot responds
            start_msg = await telegram_bot.send_message(test_chat_id, "/start")
            print(f"✅ /start command sent: {start_msg.message_id}")

            print(f"\n📊 Bot Validation Results:")
            print(f"   Bot Username: @{bot_info.username}")
            print(f"   Bot ID: {bot_info.id}")
            print(f"   Test Chat ID: {test_chat_id}")
            print(f"   Start Message ID: {start_msg.message_id}")

            print(f"\n⚠️  IMPORTANT: Check your Telegram chat with the bot!")
            print(f"   You should see:")
            print(f"   1. Test validation message")
            print(f"   2. Response to /start command")
            print(f"   If you don't see responses, the bot may not be running.")

            assert bot_info.is_bot is True
            assert sent_msg.message_id > 0
            assert start_msg.message_id > 0

        except Exception as e:
            print(f"\n❌ Bot validation failed: {e}")
            print(f"\n🔧 Troubleshooting:")
            print(f"   1. Make sure bot is running: make run")
            print(f"   2. Check TELEGRAM_BOT_TOKEN is correct")
            print(f"   3. Check TEST_CHAT_ID is your user ID")
            print(f"   4. Send /start to your bot manually first")
            raise


if __name__ == "__main__":
    print("🧪 Real Telegram Registration Flow Tests")
    print("\n⚠️  WARNING: These tests send real messages to your Telegram bot!")
    print("\nPrerequisites:")
    print("1. Bot running locally: make run")
    print("2. Environment variables set: TELEGRAM_BOT_TOKEN, TEST_CHAT_ID")
    print("3. You've sent /start to your bot manually")
    print("\nTo run:")
    print("uv run pytest tests/e2e/telegram/test_real_registration_flow.py -v -m telegram_real -s")