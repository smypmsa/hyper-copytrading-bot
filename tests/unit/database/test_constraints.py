"""
Tests for database constraint validation and error handling.
"""

import pytest
import tempfile
import os
from unittest.mock import AsyncMock

import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from database.manager import DatabaseManager, ConstraintViolationError


class TestDatabaseConstraints:
    """Test database constraint validation"""

    @pytest.fixture
    async def db_manager(self):
        """Create test database manager"""
        with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tf:
            db_path = tf.name

        # Mock encryption manager to avoid key requirements
        db = DatabaseManager(db_path)
        db.encryption_manager = AsyncMock()
        db.encryption_manager.encrypt_api_key.return_value = {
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
    async def test_copy_ratio_validation(self, db_manager):
        """Test copy ratio constraint validation"""
        # Valid copy ratio should work
        result = await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (1, "test", "0x123"),
        )
        assert result[0]["affected_rows"] == 1

        result = await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )
        assert result[0]["affected_rows"] == 1

        # Valid copy ratio
        try:
            valid_result = await db_manager.create_subscription(1, "0x456", 0.5)
            assert valid_result is True
        except Exception as e:
            pytest.fail(f"Valid copy ratio should not fail: {e}")

        # Invalid copy ratio - too high
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.create_subscription(1, "0x456", 1.5)

        assert exc_info.value.constraint_type == "CHECK_CONSTRAINT"
        assert exc_info.value.field == "copy_ratio"
        assert "between 0 and 1" in str(exc_info.value)

        # Invalid copy ratio - zero
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.create_subscription(1, "0x456", 0)

        assert exc_info.value.constraint_type == "CHECK_CONSTRAINT"
        assert exc_info.value.field == "copy_ratio"

        # Invalid copy ratio - negative
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.create_subscription(1, "0x456", -0.1)

        assert exc_info.value.constraint_type == "CHECK_CONSTRAINT"
        assert exc_info.value.field == "copy_ratio"

    @pytest.mark.asyncio
    async def test_trade_side_validation(self, db_manager):
        """Test trade side constraint validation"""
        # Setup user and leader
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (1, "test", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )

        # Valid trade sides
        try:
            trade_id = await db_manager.record_trade(
                1, "0x456", "BTC", "B", "1.0", "50000"
            )
            assert trade_id > 0
        except Exception as e:
            pytest.fail(f"Valid trade side 'B' should not fail: {e}")

        try:
            trade_id = await db_manager.record_trade(
                1, "0x456", "ETH", "A", "1.0", "3000"
            )
            assert trade_id > 0
        except Exception as e:
            pytest.fail(f"Valid trade side 'A' should not fail: {e}")

        # Invalid trade side
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.record_trade(1, "0x456", "BTC", "X", "1.0", "50000")

        assert exc_info.value.constraint_type == "CHECK_CONSTRAINT"
        assert exc_info.value.field == "side"
        assert "'B' (buy) or 'A' (sell)" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_trade_status_validation(self, db_manager):
        """Test trade status constraint validation"""
        # Setup user and leader
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (1, "test", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )

        # Create a trade first
        trade_id = await db_manager.record_trade(1, "0x456", "BTC", "B", "1.0", "50000")

        # Valid statuses
        valid_statuses = ["pending", "filled", "cancelled", "failed"]
        for status in valid_statuses:
            try:
                result = await db_manager.update_trade_status(trade_id, status)
                assert result is True
            except Exception as e:
                pytest.fail(f"Valid status '{status}' should not fail: {e}")

        # Invalid status
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.update_trade_status(trade_id, "invalid_status")

        assert exc_info.value.constraint_type == "CHECK_CONSTRAINT"
        assert exc_info.value.field == "status"

    @pytest.mark.asyncio
    async def test_risk_level_validation(self, db_manager):
        """Test risk level constraint validation"""
        # Setup user
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (1, "test", "0x123"),
        )

        # Insert user settings first
        await db_manager.execute_query(
            "INSERT INTO user_settings (telegram_id) VALUES (?)", (1,)
        )

        # Valid risk levels
        valid_levels = ["low", "medium", "high"]
        for level in valid_levels:
            try:
                result = await db_manager.update_user_settings(1, {"risk_level": level})
                assert result is True
            except Exception as e:
                pytest.fail(f"Valid risk level '{level}' should not fail: {e}")

        # Invalid risk level
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.update_user_settings(1, {"risk_level": "extreme"})

        assert exc_info.value.constraint_type == "CHECK_CONSTRAINT"
        assert exc_info.value.field == "risk_level"

    @pytest.mark.asyncio
    async def test_type_validation(self, db_manager):
        """Test type validation before constraints"""
        # Test invalid copy ratio type
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.create_subscription(1, "0x456", "not_a_number")

        assert exc_info.value.constraint_type == "TYPE_ERROR"
        assert exc_info.value.field == "copy_ratio"

        # Test invalid trade side type
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.record_trade(1, "0x456", "BTC", 123, "1.0", "50000")

        assert exc_info.value.constraint_type == "TYPE_ERROR"
        assert exc_info.value.field == "side"

    @pytest.mark.asyncio
    async def test_direct_sql_constraint_handling(self, db_manager):
        """Test constraint handling for direct SQL operations"""
        # Setup basic data
        await db_manager.execute_query(
            "INSERT INTO users (telegram_id, username, wallet_address) VALUES (?, ?, ?)",
            (1, "test", "0x123"),
        )
        await db_manager.execute_query(
            "INSERT INTO leaders (address, name) VALUES (?, ?)",
            ("0x456", "test_leader"),
        )

        # Test direct constraint violation in SQL
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.execute_query(
                "INSERT INTO subscriptions (telegram_id, leader_address, copy_ratio) VALUES (?, ?, ?)",
                (1, "0x456", 2.0),  # Invalid copy ratio
            )

        assert exc_info.value.constraint_type == "CHECK_CONSTRAINT"

        # Test unique constraint violation
        await db_manager.execute_query(
            "INSERT INTO subscriptions (telegram_id, leader_address, copy_ratio) VALUES (?, ?, ?)",
            (1, "0x456", 0.5),
        )

        # Try to insert duplicate
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.execute_query(
                "INSERT INTO subscriptions (telegram_id, leader_address, copy_ratio) VALUES (?, ?, ?)",
                (1, "0x456", 0.3),  # Same user-leader combination
            )

        assert exc_info.value.constraint_type == "UNIQUE_CONSTRAINT"

    @pytest.mark.asyncio
    async def test_foreign_key_constraint_handling(self, db_manager):
        """Test foreign key constraint handling"""
        # Try to create subscription for non-existent user
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.execute_query(
                "INSERT INTO subscriptions (telegram_id, leader_address, copy_ratio) VALUES (?, ?, ?)",
                (999, "0x456", 0.5),  # Non-existent user
            )

        assert exc_info.value.constraint_type == "FOREIGN_KEY_CONSTRAINT"

    @pytest.mark.asyncio
    async def test_error_message_quality(self, db_manager):
        """Test that error messages are helpful"""
        # Test copy ratio error message
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.create_subscription(1, "0x456", 1.5)

        error_msg = str(exc_info.value)
        assert "0 and 1" in error_msg
        assert "1.5" in error_msg

        # Test trade side error message
        with pytest.raises(ConstraintViolationError) as exc_info:
            await db_manager.record_trade(1, "0x456", "BTC", "INVALID", "1.0", "50000")

        error_msg = str(exc_info.value)
        assert "'B'" in error_msg or "'A'" in error_msg
        assert "INVALID" in error_msg


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
