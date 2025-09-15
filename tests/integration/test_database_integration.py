"""
Tests for database manager functionality.
"""

import pytest
import tempfile
import os
from unittest.mock import AsyncMock

import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from database.manager import DatabaseManager, ConstraintViolationError
from database.models import DatabaseSchema


class TestDatabaseManager:
    """Test DatabaseManager functionality"""

    @pytest.fixture
    async def db_manager(self):
        """Create DatabaseManager with temporary database"""
        with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tf:
            db_path = tf.name

        # Mock encryption manager
        from unittest.mock import MagicMock
        db = DatabaseManager(db_path)
        db.encryption_manager = MagicMock()
        db.encryption_manager.encrypt_api_key.return_value = {
            "encrypted_key": "test_encrypted",
            "salt": "test_salt",
        }
        db.encryption_manager.encrypt_api_key_with_salt.return_value = {
            "encrypted_key": "test_encrypted",
            "salt": "test_salt",
        }

        await db.initialize()
        yield db

        try:
            await db.close()
        except:
            pass
        try:
            os.unlink(db_path)
        except:
            pass

    @pytest.mark.asyncio
    async def test_database_initialization(self, db_manager):
        """Test database initialization"""
        # Database should be initialized and ready
        result = await db_manager.execute_query(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        table_names = [row["name"] for row in result]

        # Check that all required tables exist
        expected_tables = [
            "users",
            "leaders",
            "subscriptions",
            "trades",
            "user_settings",
            "daily_stats",
        ]
        for table in expected_tables:
            assert table in table_names

    @pytest.mark.asyncio
    async def test_create_user(self, db_manager):
        """Test creating a user"""
        user_data = {
            "telegram_id": 12345,
            "username": "test_user",
            "wallet_address": "0x123456789abcdef",
            "api_key": "test_api_key",
            "secret_key": "test_secret_key",
        }

        result = await db_manager.create_user(**user_data)
        assert result is True

        # Verify user was created
        users = await db_manager.execute_query(
            "SELECT * FROM users WHERE telegram_id = ?", (12345,)
        )
        assert len(users) == 1
        assert users[0]["username"] == "test_user"

    @pytest.mark.asyncio
    async def test_create_leader(self, db_manager):
        """Test creating a leader"""
        leader_data = {"address": "0x987654321fedcba", "name": "Test Leader"}

        result = await db_manager.create_leader(**leader_data)
        assert result is True

        # Verify leader was created
        leaders = await db_manager.execute_query(
            "SELECT * FROM leaders WHERE address = ?", ("0x987654321fedcba",)
        )
        assert len(leaders) == 1
        assert leaders[0]["name"] == "Test Leader"

    @pytest.mark.asyncio
    async def test_create_subscription(self, db_manager):
        """Test creating a subscription"""
        # First create user and leader
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (12345, "test_user", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )

        result = await db_manager.create_subscription(12345, "0x456", 0.5)
        assert result is True

        # Verify subscription was created
        subscriptions = await db_manager.execute_query(
            "SELECT * FROM subscriptions WHERE telegram_id = ? AND leader_address = ?",
            (12345, "0x456"),
        )
        assert len(subscriptions) == 1
        assert float(subscriptions[0]["copy_ratio"]) == 0.5

    @pytest.mark.asyncio
    async def test_record_trade(self, db_manager):
        """Test recording a trade"""
        # Setup user and leader
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (12345, "test_user", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )

        trade_id = await db_manager.record_trade(
            telegram_id=12345,
            leader_address="0x456",
            symbol="BTC",
            side="B",
            size="1.0",
            price="50000",
        )

        assert trade_id > 0

        # Verify trade was recorded
        trades = await db_manager.execute_query(
            "SELECT * FROM trades WHERE id = ?", (trade_id,)
        )
        assert len(trades) == 1
        assert trades[0]["symbol"] == "BTC"
        assert trades[0]["side"] == "B"

    @pytest.mark.asyncio
    async def test_update_trade_status(self, db_manager):
        """Test updating trade status"""
        # Setup and create a trade
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (12345, "test_user", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )

        trade_id = await db_manager.record_trade(
            12345, "0x456", "BTC", "B", "1.0", "50000"
        )

        # Update status
        result = await db_manager.update_trade_status(trade_id, "filled")
        assert result is True

        # Verify status was updated
        trades = await db_manager.execute_query(
            "SELECT * FROM trades WHERE id = ?", (trade_id,)
        )
        assert trades[0]["status"] == "filled"

    @pytest.mark.asyncio
    async def test_get_user_subscriptions(self, db_manager):
        """Test getting user subscriptions"""
        # Setup data
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (12345, "test_user", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )
        await db_manager.create_subscription(12345, "0x456", 0.5)

        subscriptions = await db_manager.get_user_subscriptions(12345)
        assert len(subscriptions) == 1
        assert subscriptions[0]["leader_address"] == "0x456"

    @pytest.mark.asyncio
    async def test_constraint_violation_handling(self, db_manager):
        """Test constraint violation error handling"""
        # Setup user and leader
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (12345, "test_user", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )

        # Try to create subscription with invalid copy ratio
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.create_subscription(12345, "0x456", 1.5)

        assert exc_info.value.constraint_type == "CHECK_CONSTRAINT"
        assert exc_info.value.field == "copy_ratio"

    @pytest.mark.asyncio
    async def test_update_user_settings(self, db_manager):
        """Test updating user settings"""
        # Setup user
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (12345, "test_user", "0x123"),
        )

        # Insert initial settings
        await db_manager.execute_query(
            "INSERT INTO user_settings (telegram_id) VALUES (?)", (12345,)
        )

        # Update settings
        settings = {"max_position_size": "500", "risk_level": "high"}
        result = await db_manager.update_user_settings(12345, settings)
        assert result is True

        # Verify settings were updated
        user_settings = await db_manager.execute_query(
            "SELECT * FROM user_settings WHERE telegram_id = ?", (12345,)
        )
        assert len(user_settings) == 1
        assert float(user_settings[0]["max_position_size"]) == 500.0
        assert user_settings[0]["risk_level"] == "high"

    @pytest.mark.asyncio
    async def test_get_trade_history(self, db_manager):
        """Test getting trade history"""
        # Setup data
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (12345, "test_user", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )

        # Create multiple trades
        for i in range(3):
            await db_manager.record_trade(12345, "0x456", "BTC", "B", "1.0", "50000")

        trades = await db_manager.get_trade_history(12345, limit=10)
        assert len(trades) == 3

    @pytest.mark.asyncio
    async def test_database_schema_creation(self):
        """Test database schema SQL generation"""
        create_statements = DatabaseSchema.get_create_tables_sql()
        assert len(create_statements) == 6  # Should have 6 tables

        # Check that all statements are valid SQL
        for statement in create_statements:
            assert "CREATE TABLE" in statement
            assert "IF NOT EXISTS" in statement

    @pytest.mark.asyncio
    async def test_transaction_handling(self, db_manager):
        """Test transaction handling"""
        # This is a simplified test since we're using execute_query
        # In a real implementation, we'd test actual transaction rollback
        try:
            # Setup user
            await db_manager.execute_query(
                "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
                (12345, "test_user", "0x123"),
            )

            # This should work
            await db_manager.execute_query(
                "UPDATE users SET username = ? WHERE telegram_id = ?",
                ("updated_user", 12345),
            )

            # Verify update
            users = await db_manager.execute_query(
                "SELECT * FROM users WHERE telegram_id = ?", (12345,)
            )
            assert users[0]["username"] == "updated_user"

        except Exception as e:
            pytest.fail(f"Transaction handling test failed: {e}")

    @pytest.mark.asyncio
    async def test_foreign_key_constraints(self, db_manager):
        """Test foreign key constraint enforcement"""
        # Try to create subscription without user or leader
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.create_subscription(99999, "0x999", 0.5)

        assert exc_info.value.constraint_type == "FOREIGN_KEY_CONSTRAINT"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
