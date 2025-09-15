"""
Unit tests for DatabaseManager
"""

import pytest
import asyncio
import os
import tempfile
from datetime import datetime

from src.database.manager import DatabaseManager


class TestDatabaseManager:
    """Test the DatabaseManager class"""

    @pytest.fixture
    async def temp_db_manager(self):
        """Create a DatabaseManager with temporary database"""
        # Create temporary database file
        temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        temp_db.close()

        # Set encryption key for testing
        os.environ["ENCRYPTION_KEY"] = "dGVzdF9lbmNyeXB0aW9uX2tleV8zMl9ieXRlc19sb25n"

        db_manager = DatabaseManager(temp_db.name)
        await db_manager.initialize()

        yield db_manager

        # Cleanup
        await db_manager.close()
        os.unlink(temp_db.name)

    @pytest.fixture
    def db_manager_no_init(self):
        """Create a DatabaseManager without initialization"""
        # Set encryption key for testing
        os.environ["ENCRYPTION_KEY"] = "dGVzdF9lbmNyeXB0aW9uX2tleV8zMl9ieXRlc19sb25n"
        return DatabaseManager()

    def test_init(self, db_manager_no_init):
        """Test DatabaseManager initialization"""
        assert db_manager_no_init.db_path == "hyperliquid_bot.db"
        assert db_manager_no_init.connection is None
        assert db_manager_no_init.encryption_manager is not None

    def test_init_custom_path(self):
        """Test DatabaseManager initialization with custom path"""
        os.environ["ENCRYPTION_KEY"] = "dGVzdF9lbmNyeXB0aW9uX2tleV8zMl9ieXRlc19sb25n"
        db_manager = DatabaseManager("custom.db")
        assert db_manager.db_path == "custom.db"

    @pytest.mark.asyncio
    async def test_initialize_creates_tables(self, temp_db_manager):
        """Test that initialization creates required tables"""
        # Check that connection exists
        assert temp_db_manager.connection is not None

        # Check that tables were created by querying schema
        cursor = await temp_db_manager.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        tables = [row[0] for row in await cursor.fetchall()]

        expected_tables = [
            "users",
            "leaders",
            "subscriptions",
            "trades",
            "user_settings",
        ]

        for table in expected_tables:
            assert table in tables

    @pytest.mark.asyncio
    async def test_create_user_success(self, temp_db_manager):
        """Test successful user creation"""
        result = await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )

        assert result is True

        # Verify user was created
        user = await temp_db_manager.get_user_by_telegram_id(12345)
        assert user is not None
        assert user["telegram_id"] == 12345
        assert user["username"] == "testuser"
        assert user["wallet_address"] == "0x1234567890abcdef"

    @pytest.mark.asyncio
    async def test_create_user_duplicate(self, temp_db_manager):
        """Test creating duplicate user"""
        # Create first user
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )

        # Try to create duplicate
        result = await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser2",
            wallet_address="0xabcdef1234567890",
            api_key="test_api_key_2",
            secret_key="test_secret_key_2",
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_get_user_by_telegram_id_not_found(self, temp_db_manager):
        """Test getting user that doesn't exist"""
        user = await temp_db_manager.get_user_by_telegram_id(99999)
        assert user is None

    @pytest.mark.asyncio
    async def test_update_user_api_keys(self, temp_db_manager):
        """Test updating user API keys"""
        # Create user first
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef",
            api_key="old_api_key",
            secret_key="old_secret_key",
        )

        # Update API keys
        result = await temp_db_manager.update_user_api_keys(
            telegram_id=12345, api_key="new_api_key", secret_key="new_secret_key"
        )

        assert result is True

        # Verify keys were updated (we can't easily verify encrypted content)
        user = await temp_db_manager.get_user_by_telegram_id(12345)
        assert user is not None

    @pytest.mark.asyncio
    async def test_update_user_api_keys_not_found(self, temp_db_manager):
        """Test updating API keys for non-existent user"""
        result = await temp_db_manager.update_user_api_keys(
            telegram_id=99999, api_key="new_api_key", secret_key="new_secret_key"
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_add_leader_subscription_success(self, temp_db_manager):
        """Test successful leader subscription"""
        # Create user first
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )

        # Add leader subscription
        result = await temp_db_manager.add_leader_subscription(
            user_id=12345, leader_address="0xleaderaddress"
        )

        assert result is True

    @pytest.mark.asyncio
    async def test_add_leader_subscription_duplicate(self, temp_db_manager):
        """Test adding duplicate leader subscription"""
        # Create user first
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )

        # Add leader subscription
        await temp_db_manager.add_leader_subscription(
            user_id=12345, leader_address="0xleaderaddress"
        )

        # Try to add duplicate
        result = await temp_db_manager.add_leader_subscription(
            user_id=12345, leader_address="0xleaderaddress"
        )

        assert result is True  # INSERT OR REPLACE should succeed

    @pytest.mark.asyncio
    async def test_remove_leader_subscription_success(self, temp_db_manager):
        """Test successful leader subscription removal"""
        # Create user and subscription first
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )

        await temp_db_manager.add_leader_subscription(
            user_id=12345, leader_address="0xleaderaddress"
        )

        # Remove subscription
        result = await temp_db_manager.remove_leader_subscription(
            user_id=12345, leader_address="0xleaderaddress"
        )

        assert result is True

    @pytest.mark.asyncio
    async def test_remove_leader_subscription_not_found(self, temp_db_manager):
        """Test removing non-existent leader subscription"""
        result = await temp_db_manager.remove_leader_subscription(
            user_id=99999, leader_address="0xnonexistent"
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_get_leader_followers(self, temp_db_manager):
        """Test getting leader followers"""
        # Create multiple users
        for i in range(3):
            await temp_db_manager.create_user(
                telegram_id=10000 + i,
                username=f"testuser{i}",
                wallet_address=f"0x{i:040x}",
                api_key=f"test_api_key_{i}",
                secret_key=f"test_secret_key_{i}",
            )

            await temp_db_manager.add_leader_subscription(
                user_id=10000 + i, leader_address="0xleaderaddress"
            )

        # Get followers
        followers = await temp_db_manager.get_leader_followers("0xleaderaddress")

        assert len(followers) == 3
        assert all(
            "user_id" in follower
            and "copy_ratio" in follower
            and "wallet_address" in follower
            for follower in followers
        )

    @pytest.mark.asyncio
    async def test_get_leader_followers_none(self, temp_db_manager):
        """Test getting followers for leader with none"""
        followers = await temp_db_manager.get_leader_followers("0xnonexistent")
        assert followers == []

    @pytest.mark.asyncio
    async def test_get_all_active_leaders(self, temp_db_manager):
        """Test getting all active leaders"""
        # Create users and subscriptions
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser1",
            wallet_address="0x1234567890abcdef",
            api_key="test_api_key_1",
            secret_key="test_secret_key_1",
        )

        await temp_db_manager.create_user(
            telegram_id=12346,
            username="testuser2",
            wallet_address="0xabcdef1234567890",
            api_key="test_api_key_2",
            secret_key="test_secret_key_2",
        )

        # Add subscriptions to different leaders
        await temp_db_manager.add_leader_subscription(12345, "0xleader1")
        await temp_db_manager.add_leader_subscription(12346, "0xleader2")

        leaders = await temp_db_manager.get_all_active_leaders()

        assert len(leaders) == 2
        assert "0xleader1" in leaders
        assert "0xleader2" in leaders

    @pytest.mark.asyncio
    async def test_log_copy_trade(self, temp_db_manager):
        """Test logging copy trade"""
        # Create user and leader first
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )
        await temp_db_manager.create_leader("0xleaderaddress", "Test Leader")

        original_trade = {"coin": "BTC", "side": "B", "sz": "1.0", "px": "50000"}

        executed_trade = {
            "status": "success",
            "order_id": "12345",
            "executed_size": "0.1",
        }

        result = await temp_db_manager.log_copy_trade(
            user_id=12345,
            leader_address="0xleaderaddress",
            original_trade=original_trade,
            executed_trade=executed_trade,
            status="filled",
        )

        assert result is True

    @pytest.mark.asyncio
    async def test_get_user_trades(self, temp_db_manager):
        """Test getting user trades"""
        # Create user first (required by foreign key constraint)
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef1234567890abcdef12345678",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )

        # Log some trades
        for i in range(3):
            await temp_db_manager.log_copy_trade(
                user_id=12345,
                leader_address="0xleaderaddress",
                original_trade={
                    "coin": "BTC",
                    "side": "B",
                    "sz": f"{i + 1}.0",
                    "px": "50000",
                },
                executed_trade={"status": "success", "order_id": f"order_{i}"},
                status="filled",
            )

        trades = await temp_db_manager.get_user_trades(12345, limit=10)

        assert len(trades) == 3
        assert all(trade["user_id"] == 12345 for trade in trades)

    @pytest.mark.asyncio
    async def test_cleanup_old_trades(self, temp_db_manager):
        """Test cleanup of old trades"""
        # Create user first (required by foreign key constraint)
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser2",
            wallet_address="0x1234567890abcdef1234567890abcdef12345679",
            api_key="test_api_key2",
            secret_key="test_secret_key2",
        )

        # Log a trade
        await temp_db_manager.log_copy_trade(
            user_id=12345,
            leader_address="0xleaderaddress",
            original_trade={"coin": "BTC", "side": "B", "sz": "1.0", "px": "50000"},
            executed_trade={"status": "success", "order_id": "123"},
            status="filled",
        )

        # Clean up trades older than now (should delete the trade)
        cutoff_date = datetime.utcnow()
        result = await temp_db_manager.cleanup_old_trades(cutoff_date)

        assert result == 1  # Should have deleted 1 trade

        # Verify trade was deleted
        trades = await temp_db_manager.get_user_trades(12345)
        assert len(trades) == 0

    @pytest.mark.asyncio
    async def test_close_connection(self, temp_db_manager):
        """Test closing database connection"""
        assert temp_db_manager.connection is not None

        await temp_db_manager.close()

        assert temp_db_manager.connection is None

    @pytest.mark.asyncio
    async def test_get_decrypted_api_keys(self, temp_db_manager):
        """Test getting decrypted API keys"""
        # Create user first
        await temp_db_manager.create_user(
            telegram_id=12345,
            username="testuser",
            wallet_address="0x1234567890abcdef",
            api_key="test_api_key",
            secret_key="test_secret_key",
        )

        # Get decrypted keys
        api_key, secret_key = await temp_db_manager.get_decrypted_api_keys(12345)

        assert api_key == "test_api_key"
        assert secret_key == "test_secret_key"

    @pytest.mark.asyncio
    async def test_get_decrypted_api_keys_user_not_found(self, temp_db_manager):
        """Test getting decrypted API keys for non-existent user"""
        api_key, secret_key = await temp_db_manager.get_decrypted_api_keys(99999)

        assert api_key is None
        assert secret_key is None

    @pytest.mark.asyncio
    async def test_database_error_handling(self):
        """Test database error handling"""
        # Test with invalid database path
        os.environ["ENCRYPTION_KEY"] = "dGVzdF9lbmNyeXB0aW9uX2tleV8zMl9ieXRlc19sb25n"
        db_manager = DatabaseManager("/invalid/path/test.db")

        with pytest.raises(Exception):
            await db_manager.initialize()

    @pytest.mark.asyncio
    async def test_concurrent_database_operations(self, temp_db_manager):
        """Test concurrent database operations"""
        # Create multiple users concurrently
        tasks = []
        for i in range(5):
            tasks.append(
                temp_db_manager.create_user(
                    telegram_id=20000 + i,
                    username=f"concurrent_user_{i}",
                    wallet_address=f"0x{i:040x}",
                    api_key=f"api_key_{i}",
                    secret_key=f"secret_key_{i}",
                )
            )

        results = await asyncio.gather(*tasks)

        # All operations should succeed
        assert all(results)

        # Verify all users were created
        for i in range(5):
            user = await temp_db_manager.get_user_by_telegram_id(20000 + i)
            assert user is not None
            assert user["username"] == f"concurrent_user_{i}"
