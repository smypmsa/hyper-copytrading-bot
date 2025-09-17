"""
Manual Telegram Bot E2E Testing Framework

This provides guided manual testing that walks the user through real bot interaction
scenarios and provides verification checklists. This is the proper way to test
Telegram bots end-to-end since we need to send messages FROM user TO bot.

Prerequisites:
- Bot must be running locally (make run)
- You have access to the Telegram bot via your phone/desktop app
- You can send messages to @your_bot_username

Usage:
    pytest tests/e2e/telegram/test_manual_interaction.py -v -s
    (The -s flag is important to see the interactive prompts)
"""

import pytest
import os
import time
from typing import Dict, List


@pytest.mark.e2e
@pytest.mark.manual
class TestManualTelegramInteraction:
    """Manual testing framework for real Telegram bot interaction"""

    def setup_method(self):
        """Setup for each test"""
        bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
        if not bot_token:
            pytest.skip("TELEGRAM_BOT_TOKEN not set")

        # Extract bot username from token if possible
        self.bot_username = "@cptrad_bot"  # Default, should be configured
        print(f"\n🤖 Testing bot: {self.bot_username}")
        print("📱 Open Telegram on your phone/desktop")
        print(f"🔍 Find your bot: {self.bot_username}")
        print("=" * 60)

    def _wait_for_user_action(self, action: str, expected_response: str) -> None:
        """Wait for user to perform action and verify response"""
        print(f"\n👤 ACTION REQUIRED:")
        print(f"   Send: {action}")
        print(f"\n🤖 EXPECTED RESPONSE:")
        print(f"   {expected_response}")
        print(f"\n⏰ Take your time to verify the response matches exactly")

        response = input("\n✅ Did the bot respond correctly? (y/n): ").lower().strip()

        if response != 'y':
            error_msg = input("❌ What was wrong? Describe the issue: ")
            pytest.fail(f"Bot response failed verification: {error_msg}")

        print("✅ Response verified successfully!")

    def _multiple_choice_verification(self, action: str, options: List[str]) -> None:
        """Wait for user action with multiple choice verification"""
        print(f"\n👤 ACTION REQUIRED:")
        print(f"   Send: {action}")
        print(f"\n🤖 CHOOSE THE RESPONSE YOU RECEIVED:")

        for i, option in enumerate(options, 1):
            print(f"   {i}. {option}")

        print(f"   {len(options) + 1}. None of the above / Error occurred")

        while True:
            try:
                choice = int(input(f"\nEnter your choice (1-{len(options) + 1}): "))
                if 1 <= choice <= len(options):
                    print(f"✅ Response verified: {options[choice - 1]}")
                    break
                elif choice == len(options) + 1:
                    error_msg = input("❌ Describe what actually happened: ")
                    pytest.fail(f"Unexpected bot response: {error_msg}")
                else:
                    print("❌ Invalid choice, please try again")
            except ValueError:
                print("❌ Please enter a valid number")

    def test_basic_commands_manual(self):
        """Manual test of basic bot commands"""
        print("\n" + "=" * 60)
        print("🧪 MANUAL TEST: Basic Commands")
        print("=" * 60)

        # Test /start command
        self._wait_for_user_action(
            "/start",
            "Welcome message with your username and available commands (/register, /status, /help)"
        )

        # Test /help command
        self._wait_for_user_action(
            "/help",
            "Help message with command descriptions and usage instructions"
        )

        # Test /status command (should show unregistered)
        self._multiple_choice_verification(
            "/status",
            [
                "❌ Please register first using /register",
                "✅ Account Status: [some registration details]",
                "❌ Error message about database/system issues"
            ]
        )

        # Test invalid command
        self._multiple_choice_verification(
            "/invalidcommand",
            [
                "Bot ignores the message (no response)",
                "❌ Unknown command message with help suggestions",
                "Bot responds with an error message"
            ]
        )

    def test_registration_flow_manual(self):
        """Manual test of complete registration flow"""
        print("\n" + "=" * 60)
        print("🧪 MANUAL TEST: Registration Flow")
        print("=" * 60)

        print("\n⚠️  WARNING: This test will create a real registration!")
        print("   Only proceed if you want to register with test data")
        proceed = input("   Continue? (y/n): ").lower().strip()

        if proceed != 'y':
            pytest.skip("User chose to skip registration test")

        # Start registration
        self._wait_for_user_action(
            "/register",
            "Registration start message asking for wallet address"
        )

        # Send test wallet address
        test_wallet = "0x742d35Cc6463B1a4e5B7B5C78c11d43Ca3F7b8B1"
        self._wait_for_user_action(
            test_wallet,
            "✅ Wallet Address Received + request for API key"
        )

        # Send test API key
        test_api_key = "test_api_key_manual_12345"
        print(f"\n👤 ACTION REQUIRED:")
        print(f"   Send: {test_api_key}")
        print(f"\n🤖 EXPECTED RESPONSE:")
        print(f"   1. Your message should be DELETED immediately")
        print(f"   2. Bot should send: '✅ API Key Received' + request for secret key")

        input("\n⏰ Send the message and observe the deletion...")
        response = input("✅ Was your message deleted and did bot confirm receipt? (y/n): ").lower().strip()

        if response != 'y':
            pytest.fail("API key message was not deleted or bot didn't confirm receipt")

        # Send test secret key
        test_secret = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"
        print(f"\n👤 ACTION REQUIRED:")
        print(f"   Send: {test_secret}")
        print(f"\n🤖 EXPECTED RESPONSE:")
        print(f"   1. Your message should be DELETED immediately")
        print(f"   2. Bot should send: '✅ All Credentials Received' + CONFIRM/CANCEL options")

        input("\n⏰ Send the message and observe the deletion...")
        response = input("✅ Was your message deleted and did bot ask for confirmation? (y/n): ").lower().strip()

        if response != 'y':
            pytest.fail("Secret key message was not deleted or bot didn't ask for confirmation")

        # Confirm registration
        self._wait_for_user_action(
            "CONFIRM",
            "✅ Registration Successful message"
        )

        # Check final status
        self._wait_for_user_action(
            "/status",
            "✅ Account Status showing your registered wallet and active status"
        )

    def test_registration_error_handling_manual(self):
        """Manual test of registration error handling"""
        print("\n" + "=" * 60)
        print("🧪 MANUAL TEST: Registration Error Handling")
        print("=" * 60)

        # Start registration
        self._wait_for_user_action(
            "/register",
            "Registration start message (or 'already registered' if you completed previous test)"
        )

        # If already registered, skip this test
        already_registered = input("\nDid the bot say you're already registered? (y/n): ").lower().strip()
        if already_registered == 'y':
            pytest.skip("User already registered - cannot test registration errors")

        # Test invalid wallet address
        self._wait_for_user_action(
            "invalid_wallet_address",
            "❌ Error message about invalid wallet address format"
        )

        # Test valid wallet address
        test_wallet = "0x742d35Cc6463B1a4e5B7B5C78c11d43Ca3F7b8B2"  # Different from previous test
        self._wait_for_user_action(
            test_wallet,
            "✅ Wallet Address Received + request for API key"
        )

        # Test invalid API key (too short)
        self._wait_for_user_action(
            "short",
            "❌ Error message about invalid API key format"
        )

        # Test valid API key
        test_api_key = "test_api_key_error_test_67890"
        print(f"\n👤 ACTION REQUIRED:")
        print(f"   Send: {test_api_key}")
        print(f"\n🤖 EXPECTED: Message deleted + '✅ API Key Received'")

        input("\n⏰ Send the message and observe...")
        response = input("✅ Was the message deleted and confirmed? (y/n): ").lower().strip()

        if response != 'y':
            pytest.fail("API key handling failed")

        # Cancel registration
        self._wait_for_user_action(
            "CANCEL",
            "❌ Registration cancelled / reset message"
        )

    def test_concurrent_user_simulation_manual(self):
        """Manual test simulating multiple users"""
        print("\n" + "=" * 60)
        print("🧪 MANUAL TEST: Multi-User Simulation")
        print("=" * 60)

        print("\n📝 This test requires you to simulate multiple users.")
        print("   If you have multiple Telegram accounts, you can test with those.")
        print("   Otherwise, this is primarily a design verification test.")

        proceed = input("\nDo you have multiple accounts to test with? (y/n): ").lower().strip()

        if proceed != 'y':
            print("\n✅ Multi-user test skipped - single account sufficient for now")
            print("   In production, test with multiple real users")
            pytest.skip("No multiple accounts available for testing")

        print("\n👥 Multi-Account Testing Instructions:")
        print("   1. Use Account A to start registration")
        print("   2. Use Account B to start registration simultaneously")
        print("   3. Verify both registrations work independently")
        print("   4. Check that /status shows different data for each account")

        result = input("\n✅ Did multi-user testing work correctly? (y/n): ").lower().strip()

        if result != 'y':
            error_msg = input("❌ What issues occurred? ")
            pytest.fail(f"Multi-user testing failed: {error_msg}")

    def teardown_method(self):
        """Cleanup after each test"""
        print("\n" + "=" * 60)
        print("🧹 TEST CLEANUP")
        print("=" * 60)
        print("   If you registered test data, you may want to:")
        print("   1. Check your bot's database for test entries")
        print("   2. Clean up test registrations if needed")
        print("   3. Verify the bot is still responsive")
        print("=" * 60)


if __name__ == "__main__":
    print("🧪 Manual Telegram Bot E2E Testing")
    print("\nThis test framework guides you through manual verification")
    print("of real Telegram bot interactions.")
    print("\nTo run:")
    print("pytest tests/e2e/telegram/test_manual_interaction.py -v -s")
    print("\nThe -s flag is important to see interactive prompts!")