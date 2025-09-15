"""
Test script for user registration and API key storage.
"""

import asyncio
import os
import tempfile
import structlog
from src.database.manager import DatabaseManager
from src.database.encryption import EncryptionManager

# Configure basic logging
structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
)

logger = structlog.get_logger()


async def test_database_and_encryption():
    """Test database operations and API key encryption"""

    print("🧪 Testing Database and Encryption System")

    # Set up temporary database and encryption key
    temp_db = tempfile.mktemp(suffix=".db")
    test_encryption_key = EncryptionManager.generate_master_key()
    os.environ["ENCRYPTION_KEY"] = test_encryption_key

    print(f"📁 Temp database: {temp_db}")
    print(f"🔐 Test encryption key: {test_encryption_key[:10]}...")

    try:
        # Initialize database
        db = DatabaseManager(temp_db)
        await db.initialize()
        print("✅ Database initialized")

        # Test user creation
        test_user_id = 123456789
        test_username = "testuser"
        test_api_key = "test_hyperliquid_api_key_123456789abcdef"

        print("\n👤 Testing user registration:")
        print(f"   User ID: {test_user_id}")
        print(f"   Username: {test_username}")
        print(f"   API Key: {test_api_key[:10]}...{test_api_key[-4:]}")

        # Create user with test data
        test_wallet_address = "0x1234567890abcdef1234567890abcdef12345678"
        test_secret_key = (
            "0xabcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890"
        )
        success = await db.create_user(
            test_user_id,
            test_username,
            test_wallet_address,
            test_api_key,
            test_secret_key,
        )
        if success:
            print("✅ User created successfully")
        else:
            print("❌ User creation failed")
            return

        # Retrieve user
        user_data = await db.get_user(test_user_id)
        if user_data:
            print(f"✅ User retrieved: {user_data['username']}")
            print(
                f"   Encrypted key (preview): {user_data['encrypted_api_key'][:20]}..."
            )
            print(f"   Salt (preview): {user_data['encryption_salt'][:10]}...")
        else:
            print("❌ User retrieval failed")
            return

        # Test API key decryption
        decrypted_key = await db.get_user_api_key(test_user_id)
        if decrypted_key == test_api_key:
            print("✅ API key decryption successful")
            print(f"   Decrypted: {decrypted_key[:10]}...{decrypted_key[-4:]}")
        else:
            print("❌ API key decryption failed")
            print(f"   Expected: {test_api_key}")
            print(f"   Got: {decrypted_key}")
            return

        # Test user settings
        print("\n⚙️ Testing user settings:")
        settings = await db.get_user_settings(test_user_id)
        print(f"   Default settings: {settings}")

        # Update settings
        new_settings = {
            "max_position_size": "2000",
            "max_daily_loss": "150",
            "max_leverage": 3,
            "risk_level": "low",
            "notifications_enabled": False,
        }

        success = await db.update_user_settings(test_user_id, new_settings)
        if success:
            print("✅ Settings updated")

            # Verify update
            updated_settings = await db.get_user_settings(test_user_id)
            print(f"   Updated settings: {updated_settings}")
        else:
            print("❌ Settings update failed")

        # Test leader and subscription
        print("\n👥 Testing leader and subscription:")
        leader_address = "0x1234567890123456789012345678901234567890"
        leader_name = "Test Leader"

        await db.create_leader(leader_address, leader_name)
        print(f"✅ Leader created: {leader_name}")

        # Create subscription
        copy_ratio = 0.25
        success = await db.create_subscription(test_user_id, leader_address, copy_ratio)
        if success:
            print(f"✅ Subscription created with {copy_ratio * 100}% ratio")

            # Get subscriptions
            subscriptions = await db.get_user_subscriptions(test_user_id)
            print(f"   User subscriptions: {len(subscriptions)}")
            for sub in subscriptions:
                print(
                    f"   - {sub['leader_name']}: {sub['copy_ratio'] * 100}% ({'Active' if sub['is_active'] else 'Inactive'})"
                )

        # Test database stats
        print("\n📊 Database statistics:")
        stats = await db.get_database_stats()
        for key, value in stats.items():
            print(f"   {key}: {value}")

        print("\n🎉 All tests passed successfully!")

    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        logger.error("Test failed", error=str(e))

    finally:
        # Cleanup
        await db.close()
        try:
            os.remove(temp_db)
            print("🧹 Cleaned up temp database")
        except:
            pass


if __name__ == "__main__":
    asyncio.run(test_database_and_encryption())
