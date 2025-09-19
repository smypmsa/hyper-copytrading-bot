"""
Real database manager with full SQLite implementation.
"""

import aiosqlite
from typing import Dict, List, Any, Optional
from datetime import datetime
import structlog
from .models import DatabaseSchema
from .encryption import EncryptionManager, EncryptionError

logger = structlog.get_logger()


class DatabaseError(Exception):
    """Database operation error"""

    pass


class ConstraintViolationError(DatabaseError):
    """Database constraint violation error"""

    def __init__(self, message: str, constraint_type: str = None, field: str = None):
        super().__init__(message)
        self.constraint_type = constraint_type
        self.field = field


class DatabaseManager:
    """
    Real SQLite database manager with full CRUD operations and encryption support.
    """

    def __init__(self, db_path: str = "hyperliquid_bot.db"):
        self.db_path = db_path
        self.connection = None
        self.encryption_manager = EncryptionManager()

    async def initialize(self):
        """Initialize database with tables and enable foreign keys"""
        try:
            self.connection = await aiosqlite.connect(self.db_path)

            # Enable foreign key support
            await self.connection.execute("PRAGMA foreign_keys = ON")

            # Create all tables
            for table_sql in DatabaseSchema.CREATE_TABLES.values():
                await self.connection.execute(table_sql)

            await self.connection.commit()
            logger.info("Real database initialized", path=self.db_path)

        except Exception as e:
            logger.error("Database initialization failed", error=str(e))
            raise DatabaseError(f"Failed to initialize database: {str(e)}")

    def _validate_copy_ratio(self, copy_ratio: float) -> None:
        """Validate copy ratio constraint"""
        if not isinstance(copy_ratio, (int, float)):
            raise ConstraintViolationError(
                f"Copy ratio must be a number, got {type(copy_ratio).__name__}",
                constraint_type="TYPE_ERROR",
                field="copy_ratio",
            )

        if copy_ratio <= 0 or copy_ratio > 1:
            raise ConstraintViolationError(
                f"Copy ratio must be between 0 and 1, got {copy_ratio}",
                constraint_type="CHECK_CONSTRAINT",
                field="copy_ratio",
            )

    def _validate_trade_side(self, side: str) -> None:
        """Validate trade side constraint"""
        if not isinstance(side, str):
            raise ConstraintViolationError(
                f"Trade side must be a string, got {type(side).__name__}",
                constraint_type="TYPE_ERROR",
                field="side",
            )

        if side not in ("B", "A"):
            raise ConstraintViolationError(
                f"Trade side must be 'B' (buy) or 'A' (sell), got '{side}'",
                constraint_type="CHECK_CONSTRAINT",
                field="side",
            )

    def _validate_trade_status(self, status: str) -> None:
        """Validate trade status constraint"""
        valid_statuses = ("pending", "filled", "cancelled", "failed")

        if not isinstance(status, str):
            raise ConstraintViolationError(
                f"Trade status must be a string, got {type(status).__name__}",
                constraint_type="TYPE_ERROR",
                field="status",
            )

        if status not in valid_statuses:
            raise ConstraintViolationError(
                f"Trade status must be one of {valid_statuses}, got '{status}'",
                constraint_type="CHECK_CONSTRAINT",
                field="status",
            )

    def _normalize_trade_status(self, status: str) -> str:
        """Convert execution status to database-compatible status"""
        status_mapping = {
            "success": "filled",
            "failed": "failed",
            "cancelled": "cancelled",
            "pending": "pending",
            "filled": "filled",
            "risk_rejected": "failed",
            "api_error": "failed",
            "skipped": "cancelled",
        }

        # If status is already valid, return it
        if status in ("pending", "filled", "cancelled", "failed"):
            return status

        # If status is in mapping, return mapped value
        if status in status_mapping:
            return status_mapping[status]

        # Raise error for truly invalid statuses
        raise ConstraintViolationError(
            f"Invalid trade status: '{status}'. Must be one of: {list(status_mapping.keys())} or {list(status_mapping.values())}",
            constraint_type="CHECK_CONSTRAINT",
            field="status",
        )

    def _validate_risk_level(self, risk_level: str) -> None:
        """Validate risk level constraint"""
        valid_levels = ("low", "medium", "high")

        if not isinstance(risk_level, str):
            raise ConstraintViolationError(
                f"Risk level must be a string, got {type(risk_level).__name__}",
                constraint_type="TYPE_ERROR",
                field="risk_level",
            )

        if risk_level not in valid_levels:
            raise ConstraintViolationError(
                f"Risk level must be one of {valid_levels}, got '{risk_level}'",
                constraint_type="CHECK_CONSTRAINT",
                field="risk_level",
            )

    async def _handle_constraint_error(self, error: Exception, operation: str) -> None:
        """Handle constraint violation errors with better error messages"""
        error_str = str(error).lower()

        # Check for specific constraint violations
        if "check constraint failed" in error_str:
            if "copy_ratio" in error_str:
                raise ConstraintViolationError(
                    "Copy ratio must be between 0 and 1 (exclusive of 0, inclusive of 1)",
                    constraint_type="CHECK_CONSTRAINT",
                    field="copy_ratio",
                )
            elif "side" in error_str:
                raise ConstraintViolationError(
                    "Trade side must be 'B' for buy or 'A' for sell",
                    constraint_type="CHECK_CONSTRAINT",
                    field="side",
                )
            elif "status" in error_str:
                raise ConstraintViolationError(
                    "Trade status must be 'pending', 'filled', 'cancelled', or 'failed'",
                    constraint_type="CHECK_CONSTRAINT",
                    field="status",
                )
            elif "risk_level" in error_str:
                raise ConstraintViolationError(
                    "Risk level must be 'low', 'medium', or 'high'",
                    constraint_type="CHECK_CONSTRAINT",
                    field="risk_level",
                )
            else:
                raise ConstraintViolationError(
                    f"Database constraint violation during {operation}: {str(error)}",
                    constraint_type="CHECK_CONSTRAINT",
                )
        elif "unique constraint failed" in error_str:
            raise ConstraintViolationError(
                "Duplicate entry: this combination already exists",
                constraint_type="UNIQUE_CONSTRAINT",
            )
        elif "foreign key constraint failed" in error_str:
            raise ConstraintViolationError(
                "Referenced record does not exist",
                constraint_type="FOREIGN_KEY_CONSTRAINT",
            )
        else:
            # Re-raise as generic database error
            raise DatabaseError(f"Database error during {operation}: {str(error)}")

    async def execute_query(
        self, query: str, params: tuple = None
    ) -> List[Dict[str, Any]]:
        """Execute query with constraint error handling"""
        try:
            if not self.connection:
                raise DatabaseError("Database not initialized")

            cursor = await self.connection.execute(query, params or ())

            # For SELECT queries, fetch and return results
            if query.strip().upper().startswith("SELECT"):
                rows = await cursor.fetchall()
                # Convert to list of dictionaries
                if rows:
                    columns = [description[0] for description in cursor.description]
                    return [dict(zip(columns, row)) for row in rows]
                return []

            # For other queries, commit and return affected rows info
            await self.connection.commit()
            return [{"affected_rows": cursor.rowcount}]

        except Exception as e:
            await self._handle_constraint_error(e, "query execution")
            raise

    async def create_user(
        self,
        telegram_id: int,
        username: str,
        wallet_address: str,
        api_key: str,
        secret_key: str,
    ) -> bool:
        """Create new user with encrypted API key and secret key"""
        try:
            # Check if user already exists
            existing_user = await self.get_user(telegram_id)
            if existing_user:
                logger.warning("User already exists", telegram_id=telegram_id)
                return False

            # Generate a single salt for this user to be used for both keys
            import secrets

            user_salt = secrets.token_bytes(16)

            # Encrypt API key and secret key with the same salt
            encrypted_api_data = self.encryption_manager.encrypt_api_key_with_salt(
                api_key, telegram_id, user_salt
            )
            encrypted_secret_data = self.encryption_manager.encrypt_api_key_with_salt(
                secret_key, telegram_id, user_salt
            )

            # Insert user
            await self.connection.execute(
                """
                INSERT INTO users (telegram_id, username, wallet_address, encrypted_api_key,
                                  encrypted_secret_key, encryption_salt, created_at, last_login)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    username,
                    wallet_address,
                    encrypted_api_data["encrypted_key"],
                    encrypted_secret_data["encrypted_key"],
                    encrypted_api_data["salt"],  # Using same salt for both
                    datetime.utcnow(),
                    datetime.utcnow(),
                ),
            )

            # Create default user settings
            await self.connection.execute(
                """
                INSERT INTO user_settings (telegram_id, created_at, updated_at)
                VALUES (?, ?, ?)
                """,
                (telegram_id, datetime.utcnow(), datetime.utcnow()),
            )

            await self.connection.commit()
            logger.info(
                "User created successfully", telegram_id=telegram_id, username=username
            )
            return True

        except Exception as e:
            await self.connection.rollback()
            logger.error("User creation failed", telegram_id=telegram_id, error=str(e))
            raise DatabaseError(f"Failed to create user: {str(e)}")

    async def get_user(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        """Get user by telegram ID"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT telegram_id, username, wallet_address, encrypted_api_key,
                       encrypted_secret_key, encryption_salt, created_at, is_active, last_login
                FROM users
                WHERE telegram_id = ?
                """,
                (telegram_id,),
            )

            row = await cursor.fetchone()
            if not row:
                return None

            return {
                "telegram_id": row[0],
                "username": row[1],
                "wallet_address": row[2],
                "encrypted_api_key": row[3],
                "encrypted_secret_key": row[4],
                "encryption_salt": row[5],
                "created_at": row[6],
                "is_active": bool(row[7]),
                "last_login": row[8],
            }

        except Exception as e:
            logger.error("Get user failed", telegram_id=telegram_id, error=str(e))
            raise DatabaseError(f"Failed to get user: {str(e)}")

    async def get_user_api_key(self, telegram_id: int) -> Optional[str]:
        """Get decrypted API key for user"""
        try:
            user_data = await self.get_user(telegram_id)
            if not user_data:
                return None

            encrypted_data = {
                "encrypted_key": user_data["encrypted_api_key"],
                "salt": user_data["encryption_salt"],
            }

            return self.encryption_manager.decrypt_api_key(encrypted_data, telegram_id)

        except EncryptionError as e:
            logger.error(
                "API key decryption failed", telegram_id=telegram_id, error=str(e)
            )
            return None
        except Exception as e:
            logger.error("Get API key failed", telegram_id=telegram_id, error=str(e))
            raise DatabaseError(f"Failed to get API key: {str(e)}")

    async def get_user_secret_key(self, telegram_id: int) -> Optional[str]:
        """Get decrypted secret key for user"""
        try:
            user_data = await self.get_user(telegram_id)
            if not user_data:
                return None

            encrypted_data = {
                "encrypted_key": user_data["encrypted_secret_key"],
                "salt": user_data["encryption_salt"],
            }

            return self.encryption_manager.decrypt_api_key(encrypted_data, telegram_id)

        except EncryptionError as e:
            logger.error(
                "Secret key decryption failed", telegram_id=telegram_id, error=str(e)
            )
            return None
        except Exception as e:
            logger.error("Get secret key failed", telegram_id=telegram_id, error=str(e))
            raise DatabaseError(f"Failed to get secret key: {str(e)}")

    async def update_user_login(self, telegram_id: int) -> bool:
        """Update user's last login timestamp"""
        try:
            await self.connection.execute(
                "UPDATE users SET last_login = ? WHERE telegram_id = ?",
                (datetime.utcnow(), telegram_id),
            )
            await self.connection.commit()
            return True

        except Exception as e:
            logger.error(
                "Update user login failed", telegram_id=telegram_id, error=str(e)
            )
            return False

    async def update_user_api_keys(
        self, telegram_id: int, api_key: str, secret_key: str
    ) -> bool:
        """Update user's API key and secret key"""
        try:
            # Check if user exists
            user = await self.get_user(telegram_id)
            if not user:
                logger.warning(
                    "User not found for API key update", telegram_id=telegram_id
                )
                return False

            # Generate a single salt for this user to be used for both keys
            import secrets

            user_salt = secrets.token_bytes(16)

            # Encrypt new keys with the same salt
            encrypted_api_data = self.encryption_manager.encrypt_api_key_with_salt(
                api_key, telegram_id, user_salt
            )
            encrypted_secret_data = self.encryption_manager.encrypt_api_key_with_salt(
                secret_key, telegram_id, user_salt
            )

            # Update user API keys
            await self.connection.execute(
                """
                UPDATE users
                SET encrypted_api_key = ?, encrypted_secret_key = ?, encryption_salt = ?
                WHERE telegram_id = ?
                """,
                (
                    encrypted_api_data["encrypted_key"],
                    encrypted_secret_data["encrypted_key"],
                    encrypted_api_data["salt"],  # Using same salt for both
                    telegram_id,
                ),
            )
            await self.connection.commit()
            logger.info("User API keys updated", telegram_id=telegram_id)
            return True

        except Exception as e:
            await self.connection.rollback()
            logger.error(
                "Update user API keys failed", telegram_id=telegram_id, error=str(e)
            )
            return False

    async def create_leader(self, address: str, name: str) -> bool:
        """Create or update leader"""
        try:
            await self.connection.execute(
                """
                INSERT OR REPLACE INTO leaders (address, name, created_at)
                VALUES (?, ?, ?)
                """,
                (address, name, datetime.utcnow()),
            )
            await self.connection.commit()
            logger.info("Leader created/updated", address=address, name=name)
            return True

        except Exception as e:
            logger.error("Leader creation failed", address=address, error=str(e))
            raise DatabaseError(f"Failed to create leader: {str(e)}")

    async def get_leader(self, address: str) -> Optional[Dict[str, Any]]:
        """Get leader by address"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT address, name, followers_count, total_pnl, created_at, is_verified
                FROM leaders
                WHERE address = ?
                """,
                (address,),
            )

            row = await cursor.fetchone()
            if not row:
                return None

            return {
                "address": row[0],
                "name": row[1],
                "followers_count": row[2],
                "total_pnl": str(row[3]) if row[3] else "0",
                "created_at": row[4],
                "is_verified": bool(row[5]),
            }

        except Exception as e:
            logger.error("Get leader failed", address=address, error=str(e))
            raise DatabaseError(f"Failed to get leader: {str(e)}")

    async def create_subscription(
        self, telegram_id: int, leader_address: str, copy_ratio: float, is_active: bool = False
    ) -> bool:
        """Create subscription to leader - defaults to inactive"""
        try:
            # Validate copy ratio before database insertion
            self._validate_copy_ratio(copy_ratio)

            await self.connection.execute(
                """
                INSERT OR REPLACE INTO subscriptions
                (telegram_id, leader_address, copy_ratio, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    leader_address,
                    copy_ratio,
                    is_active,
                    datetime.utcnow(),
                    datetime.utcnow(),
                ),
            )
            await self.connection.commit()
            logger.info(
                "Subscription created",
                telegram_id=telegram_id,
                leader=leader_address,
                ratio=copy_ratio,
            )
            return True

        except (ConstraintViolationError, DatabaseError):
            # Re-raise validation and database errors as-is
            raise
        except Exception as e:
            logger.error(
                "Subscription creation failed", telegram_id=telegram_id, error=str(e)
            )
            await self._handle_constraint_error(e, "subscription creation")

    async def get_user_subscriptions(self, telegram_id: int) -> List[Dict[str, Any]]:
        """Get all subscriptions for a user"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT s.id, s.leader_address, s.copy_ratio, s.is_active, s.created_at,
                       l.name as leader_name, l.is_verified
                FROM subscriptions s
                LEFT JOIN leaders l ON s.leader_address = l.address
                WHERE s.telegram_id = ?
                ORDER BY s.created_at DESC
                """,
                (telegram_id,),
            )

            rows = await cursor.fetchall()
            return [
                {
                    "id": row[0],
                    "leader_address": row[1],
                    "copy_ratio": float(row[2]),
                    "is_active": bool(row[3]),
                    "created_at": row[4],
                    "leader_name": row[5] or "Unknown",
                    "leader_verified": bool(row[6]) if row[6] is not None else False,
                }
                for row in rows
            ]

        except Exception as e:
            logger.error(
                "Get subscriptions failed", telegram_id=telegram_id, error=str(e)
            )
            raise DatabaseError(f"Failed to get subscriptions: {str(e)}")

    async def toggle_subscription_status(
        self, subscription_id: int, is_active: bool
    ) -> bool:
        """Activate or deactivate subscription"""
        try:
            await self.connection.execute(
                "UPDATE subscriptions SET is_active = ?, updated_at = ? WHERE id = ?",
                (is_active, datetime.utcnow(), subscription_id),
            )
            await self.connection.commit()
            logger.info(
                "Subscription status updated", id=subscription_id, active=is_active
            )
            return True

        except Exception as e:
            logger.error("Toggle subscription failed", id=subscription_id, error=str(e))
            raise DatabaseError(f"Failed to toggle subscription: {str(e)}")

    async def update_subscription_ratio(
        self, telegram_id: int, leader_address: str, copy_ratio: float
    ) -> bool:
        """Update copy ratio for a subscription"""
        try:
            self._validate_copy_ratio(copy_ratio)

            await self.connection.execute(
                "UPDATE subscriptions SET copy_ratio = ?, updated_at = ? WHERE telegram_id = ? AND leader_address = ?",
                (copy_ratio, datetime.utcnow(), telegram_id, leader_address),
            )
            await self.connection.commit()
            logger.info(
                "Subscription ratio updated", telegram_id=telegram_id, leader=leader_address, ratio=copy_ratio
            )
            return True

        except Exception as e:
            logger.error("Update subscription ratio failed", telegram_id=telegram_id, leader=leader_address, error=str(e))
            raise DatabaseError(f"Failed to update subscription ratio: {str(e)}")

    async def record_trade(
        self,
        telegram_id: int,
        leader_address: str,
        symbol: str,
        side: str,
        size: str,
        price: str,
        order_id: int = None,
    ) -> int:
        """Record a trade execution"""
        try:
            # Validate trade side before database insertion
            self._validate_trade_side(side)

            cursor = await self.connection.execute(
                """
                INSERT INTO trades (telegram_id, leader_address, symbol, side, size, price, order_id, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    leader_address,
                    symbol,
                    side,
                    size,
                    price,
                    order_id,
                    datetime.utcnow(),
                ),
            )
            await self.connection.commit()

            trade_id = cursor.lastrowid
            logger.info(
                "Trade recorded", trade_id=trade_id, symbol=symbol, side=side, size=size
            )
            return trade_id

        except (ConstraintViolationError, DatabaseError):
            # Re-raise validation and database errors as-is
            raise
        except Exception as e:
            logger.error(
                "Trade recording failed", telegram_id=telegram_id, error=str(e)
            )
            await self._handle_constraint_error(e, "trade recording")

    async def update_trade_status(
        self,
        trade_id: int,
        status: str,
        execution_time_ms: int = None,
        fees: str = None,
    ) -> bool:
        """Update trade status and execution details"""
        try:
            # Normalize and validate trade status before database update
            normalized_status = self._normalize_trade_status(status)
            self._validate_trade_status(normalized_status)

            await self.connection.execute(
                """
                UPDATE trades
                SET status = ?, execution_time_ms = ?, fees = ?
                WHERE id = ?
                """,
                (normalized_status, execution_time_ms, fees, trade_id),
            )
            await self.connection.commit()
            logger.info(
                "Trade status updated", trade_id=trade_id, status=normalized_status
            )
            return True

        except (ConstraintViolationError, DatabaseError):
            # Re-raise validation and database errors as-is
            raise
        except Exception as e:
            logger.error("Trade status update failed", trade_id=trade_id, error=str(e))
            await self._handle_constraint_error(e, "trade status update")

    async def get_user_settings(self, telegram_id: int) -> Dict[str, Any]:
        """Get user settings"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT max_position_size, max_daily_loss, max_leverage, risk_level,
                       notifications_enabled, take_profit, stop_loss, global_trading_paused
                FROM user_settings
                WHERE telegram_id = ?
                """,
                (telegram_id,),
            )

            row = await cursor.fetchone()
            if not row:
                # Return default settings
                return {
                    "max_position_size": "1000",
                    "max_daily_loss": "100",
                    "max_leverage": 5,
                    "risk_level": "medium",
                    "notifications_enabled": True,
                    "take_profit": 0.05,
                    "stop_loss": 0.02,
                    "global_trading_paused": False,
                }

            return {
                "max_position_size": str(row[0]),
                "max_daily_loss": str(row[1]),
                "max_leverage": row[2],
                "risk_level": row[3] or "medium",  # Default to medium if None
                "notifications_enabled": bool(row[4]),
                "take_profit": float(row[5]) if row[5] is not None else 0.05,
                "stop_loss": float(row[6]) if row[6] is not None else 0.02,
                "global_trading_paused": bool(row[7]) if row[7] is not None else False,
            }

        except Exception as e:
            logger.error(
                "Get user settings failed", telegram_id=telegram_id, error=str(e)
            )
            raise DatabaseError(f"Failed to get user settings: {str(e)}")

    async def get_risk_settings_dict(self, telegram_id: int) -> Dict[str, Any]:
        """Get user risk settings with proper type conversion"""
        try:
            from decimal import Decimal

            cursor = await self.connection.execute(
                """
                SELECT max_position_size, max_daily_loss, max_leverage
                FROM user_settings
                WHERE telegram_id = ?
                """,
                (telegram_id,),
            )

            row = await cursor.fetchone()
            if not row:
                # Return default settings with proper types
                return {
                    "max_position_size": Decimal("1000"),
                    "max_daily_loss": Decimal("100"),
                    "max_leverage": 5,
                    "max_daily_trades": 50,
                    "max_portfolio_exposure": Decimal("0.8"),
                    "max_single_position_exposure": Decimal("5.1"),
                }

            return {
                "max_position_size": Decimal(str(row[0])) if row[0] is not None else Decimal("1000"),
                "max_daily_loss": Decimal(str(row[1])) if row[1] is not None else Decimal("100"),
                "max_leverage": int(row[2]) if row[2] is not None else 5,
                "max_daily_trades": 50,  # Default since not in DB schema yet
                "max_portfolio_exposure": Decimal("0.8"),  # Default since not in DB schema yet
                "max_single_position_exposure": Decimal("5.1"),  # Default since not in DB schema yet
            }

        except Exception as e:
            logger.error("Get risk settings failed", telegram_id=telegram_id, error=str(e))
            raise DatabaseError(f"Failed to get risk settings: {str(e)}")

    async def update_user_settings(
        self, telegram_id: int, settings: Dict[str, Any]
    ) -> bool:
        """Update user settings"""
        try:
            # Validate risk level if provided
            risk_level = settings.get("risk_level")
            if risk_level is not None:
                self._validate_risk_level(risk_level)

            # Build dynamic UPDATE query for only provided fields
            update_fields = []
            params = []

            for field_name, value in settings.items():
                if value is not None:
                    update_fields.append(f"{field_name} = ?")
                    params.append(value)

            if not update_fields:
                # No fields to update
                return True

            # Add updated_at timestamp
            update_fields.append("updated_at = ?")
            params.append(datetime.utcnow())

            # Add telegram_id for WHERE clause
            params.append(telegram_id)

            query = f"""
                UPDATE user_settings
                SET {', '.join(update_fields)}
                WHERE telegram_id = ?
            """

            await self.connection.execute(query, tuple(params))
            await self.connection.commit()
            logger.info("User settings updated", telegram_id=telegram_id)
            return True

        except (ConstraintViolationError, DatabaseError):
            # Re-raise validation and database errors as-is
            raise
        except Exception as e:
            logger.error(
                "Update user settings failed", telegram_id=telegram_id, error=str(e)
            )
            await self._handle_constraint_error(e, "user settings update")

    async def get_database_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        try:
            stats = {}

            # Count tables
            for table in ["users", "leaders", "subscriptions", "trades"]:
                cursor = await self.connection.execute(f"SELECT COUNT(*) FROM {table}")
                count = await cursor.fetchone()
                stats[f"{table}_count"] = count[0]

            # Active subscriptions
            cursor = await self.connection.execute(
                "SELECT COUNT(*) FROM subscriptions WHERE is_active = 1"
            )
            count = await cursor.fetchone()
            stats["active_subscriptions"] = count[0]

            return stats

        except Exception as e:
            logger.error("Get database stats failed", error=str(e))
            return {}

    async def get_user_by_telegram_id(
        self, telegram_id: int
    ) -> Optional[Dict[str, Any]]:
        """Get user by telegram ID"""
        return await self.get_user(telegram_id)

    async def add_leader_subscription(
        self, user_id: int, leader_address: str, copy_ratio: float = 0.1, is_active: bool = False
    ) -> bool:
        """Add a leader subscription for a user - defaults to inactive"""
        try:
            # First create/get the leader
            await self.create_leader(leader_address, f"Leader_{leader_address[:8]}")

            # Then create the subscription with specified or default copy ratio (inactive by default)
            return await self.create_subscription(user_id, leader_address, copy_ratio, is_active)

        except Exception as e:
            logger.error("Failed to add leader subscription", error=str(e))
            return False

    async def remove_leader_subscription(
        self, user_id: int, leader_address: str
    ) -> bool:
        """Remove a leader subscription for a user - actually deletes the record"""
        try:
            # Delete the subscription record from database
            cursor = await self.connection.execute(
                "DELETE FROM subscriptions WHERE telegram_id = ? AND leader_address = ?",
                (user_id, leader_address),
            )
            await self.connection.commit()

            # Check if any rows were deleted
            if cursor.rowcount > 0:
                logger.info("Leader subscription removed", user_id=user_id, leader=leader_address)
                return True
            else:
                logger.warning("Subscription not found for removal", user_id=user_id, leader=leader_address)
                return False

        except Exception as e:
            logger.error("Failed to remove leader subscription", user_id=user_id, leader=leader_address, error=str(e))
            return False

    async def get_leader_followers(self, leader_address: str) -> List[Dict[str, Any]]:
        """Get all active followers of a leader"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT s.telegram_id as user_id, s.copy_ratio, u.wallet_address
                FROM subscriptions s
                JOIN users u ON s.telegram_id = u.telegram_id
                WHERE s.leader_address = ? AND s.is_active = 1
                """,
                (leader_address,),
            )

            rows = await cursor.fetchall()
            return [
                {
                    "user_id": row[0],
                    "copy_ratio": float(row[1]),
                    "wallet_address": row[2],
                }
                for row in rows
            ]

        except Exception as e:
            logger.error("Failed to get leader followers", error=str(e))
            return []

    async def get_user_leaders(self, user_id: int) -> List[str]:
        """Get all active leader addresses for a user"""
        try:
            cursor = await self.connection.execute(
                "SELECT leader_address FROM subscriptions WHERE telegram_id = ? AND is_active = 1",
                (user_id,),
            )

            rows = await cursor.fetchall()
            return [row[0] for row in rows]

        except Exception as e:
            logger.error("Failed to get user leaders", error=str(e))
            return []

    async def get_all_active_leaders(self) -> List[str]:
        """Get all leader addresses that have active followers"""
        try:
            cursor = await self.connection.execute(
                "SELECT DISTINCT leader_address FROM subscriptions WHERE is_active = 1"
            )

            rows = await cursor.fetchall()
            return [row[0] for row in rows]

        except Exception as e:
            logger.error("Failed to get active leaders", error=str(e))
            return []

    async def log_copy_trade(
        self,
        user_id: int,
        leader_address: str,
        original_trade: Dict[str, Any],
        executed_trade: Dict[str, Any],
        status: str,
    ) -> bool:
        """Log a copy trade execution"""
        try:
            # Use the existing record_trade method with adapted parameters
            symbol = original_trade.get("coin", "UNKNOWN")
            side = original_trade.get("side", "B")  # Keep original format (B/A)
            amount = original_trade.get("sz", "0")
            price = original_trade.get("px", "0")
            order_id = executed_trade.get("order_id")

            trade_id = await self.record_trade(
                user_id, leader_address, symbol, side, amount, price, order_id
            )

            # Update trade status with normalization
            if trade_id and status:
                execution_time = executed_trade.get("execution_time_ms")
                normalized_status = self._normalize_trade_status(status)
                await self.update_trade_status(
                    trade_id, normalized_status, execution_time
                )

            return bool(trade_id)

        except Exception as e:
            logger.error("Failed to log copy trade", error=str(e))
            return False

    async def get_user_trades(
        self, user_id: int, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get trades for a specific user"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT id, telegram_id, leader_address, symbol, side, size, price,
                       order_id, status, execution_time_ms, fees, timestamp
                FROM trades
                WHERE telegram_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (user_id, limit),
            )

            rows = await cursor.fetchall()
            return [
                {
                    "id": row[0],
                    "user_id": row[1],
                    "leader_address": row[2],
                    "symbol": row[3],
                    "side": row[4],
                    "size": row[5],
                    "price": row[6],
                    "order_id": row[7],
                    "status": row[8],
                    "execution_time_ms": row[9],
                    "fees": row[10],
                    "timestamp": row[11],
                }
                for row in rows
            ]

        except Exception as e:
            logger.error("Failed to get user trades", user_id=user_id, error=str(e))
            return []

    async def cleanup_old_trades(self, cutoff_date: datetime) -> int:
        """Clean up old trade records"""
        try:
            cursor = await self.connection.execute(
                "DELETE FROM trades WHERE timestamp < ?", (cutoff_date.isoformat(),)
            )
            await self.connection.commit()

            deleted_count = cursor.rowcount
            logger.info("Old trades cleaned up", deleted_count=deleted_count)
            return deleted_count

        except Exception as e:
            logger.error("Failed to cleanup old trades", error=str(e))
            return 0

    async def get_decrypted_api_keys(
        self, telegram_id: int
    ) -> tuple[Optional[str], Optional[str]]:
        """Get both decrypted API key and secret key for user"""
        try:
            api_key = await self.get_user_api_key(telegram_id)
            secret_key = await self.get_user_secret_key(telegram_id)
            return api_key, secret_key
        except Exception as e:
            logger.error(
                "Failed to get decrypted API keys",
                telegram_id=telegram_id,
                error=str(e),
            )
            return None, None

    async def create_order(
        self,
        telegram_id: int,
        symbol: str,
        side: str,
        size: str,
        price: str,
        order_type: str = "market",
        leader_address: Optional[str] = None,
        leader_order_id: Optional[int] = None,
        exchange_order_id: Optional[str] = None,
    ) -> Optional[int]:
        """Create new order record"""
        try:
            self._validate_trade_side(side)

            cursor = await self.connection.execute(
                """
                INSERT INTO orders (telegram_id, symbol, side, size, price, order_type,
                                  leader_address, leader_order_id, exchange_order_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    symbol,
                    side,
                    size,
                    price,
                    order_type,
                    leader_address,
                    leader_order_id,
                    exchange_order_id,
                    datetime.utcnow(),
                    datetime.utcnow(),
                ),
            )
            await self.connection.commit()

            order_id = cursor.lastrowid
            logger.info("Order created", order_id=order_id, symbol=symbol, side=side, size=size)
            return order_id

        except Exception as e:
            logger.error("Order creation failed", telegram_id=telegram_id, error=str(e))
            await self._handle_constraint_error(e, "order creation")

    async def update_order_status(
        self,
        order_id: int,
        status: str,
        filled_size: str = None,
        avg_fill_price: str = None,
        fees: str = None,
        exchange_order_id: str = None,
    ) -> bool:
        """Update order status and execution details"""
        try:
            update_fields = ["status = ?", "updated_at = ?"]
            params = [status, datetime.utcnow()]

            if filled_size is not None:
                update_fields.append("filled_size = ?")
                params.append(filled_size)

            if avg_fill_price is not None:
                update_fields.append("avg_fill_price = ?")
                params.append(avg_fill_price)

            if fees is not None:
                update_fields.append("fees = ?")
                params.append(fees)

            if exchange_order_id is not None:
                update_fields.append("exchange_order_id = ?")
                params.append(exchange_order_id)

            params.append(order_id)

            query = f"""
                UPDATE orders
                SET {', '.join(update_fields)}
                WHERE id = ?
            """

            await self.connection.execute(query, tuple(params))
            await self.connection.commit()
            logger.info("Order status updated", order_id=order_id, status=status)
            return True

        except Exception as e:
            logger.error("Order status update failed", order_id=order_id, error=str(e))
            await self._handle_constraint_error(e, "order status update")

    async def get_open_orders(self, telegram_id: int) -> List[Dict[str, Any]]:
        """Get open orders for a user"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT id, telegram_id, symbol, side, size, price, order_type, status,
                       leader_address, leader_order_id, exchange_order_id, filled_size,
                       avg_fill_price, fees, created_at, updated_at
                FROM orders
                WHERE telegram_id = ? AND status IN ('pending', 'partially_filled')
                ORDER BY created_at DESC
                """,
                (telegram_id,),
            )

            rows = await cursor.fetchall()
            return [
                {
                    "id": row[0],
                    "telegram_id": row[1],
                    "symbol": row[2],
                    "side": row[3],
                    "size": row[4],
                    "price": row[5],
                    "order_type": row[6],
                    "status": row[7],
                    "leader_address": row[8],
                    "leader_order_id": row[9],
                    "exchange_order_id": row[10],
                    "filled_size": row[11],
                    "avg_fill_price": row[12],
                    "fees": row[13],
                    "created_at": row[14],
                    "updated_at": row[15],
                }
                for row in rows
            ]

        except Exception as e:
            logger.error("Get open orders failed", telegram_id=telegram_id, error=str(e))
            return []

    async def get_order_by_id(self, order_id: int) -> Optional[Dict[str, Any]]:
        """Get order details by ID"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT id, telegram_id, symbol, side, size, price, order_type, status,
                       leader_address, leader_order_id, exchange_order_id, filled_size,
                       avg_fill_price, fees, created_at, updated_at
                FROM orders
                WHERE id = ?
                """,
                (order_id,),
            )

            row = await cursor.fetchone()
            if not row:
                return None

            return {
                "id": row[0],
                "telegram_id": row[1],
                "symbol": row[2],
                "side": row[3],
                "size": row[4],
                "price": row[5],
                "order_type": row[6],
                "status": row[7],
                "leader_address": row[8],
                "leader_order_id": row[9],
                "exchange_order_id": row[10],
                "filled_size": row[11],
                "avg_fill_price": row[12],
                "fees": row[13],
                "created_at": row[14],
                "updated_at": row[15],
            }

        except Exception as e:
            logger.error("Get order by ID failed", order_id=order_id, error=str(e))
            return None

    async def get_all_orders(
        self,
        telegram_id: int,
        symbol: str = None,
        status: str = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Get all orders for a user with filtering"""
        try:
            # Build query with optional filters
            base_query = """
                SELECT id, telegram_id, symbol, side, size, price, order_type, status,
                       leader_address, leader_order_id, exchange_order_id, filled_size,
                       avg_fill_price, fees, created_at, updated_at
                FROM orders
                WHERE telegram_id = ?
            """
            params = [telegram_id]

            if symbol:
                base_query += " AND symbol = ?"
                params.append(symbol)

            if status:
                base_query += " AND status = ?"
                params.append(status)

            base_query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])

            cursor = await self.connection.execute(base_query, tuple(params))

            rows = await cursor.fetchall()
            return [
                {
                    "id": row[0],
                    "telegram_id": row[1],
                    "symbol": row[2],
                    "side": row[3],
                    "size": row[4],
                    "price": row[5],
                    "order_type": row[6],
                    "status": row[7],
                    "leader_address": row[8],
                    "leader_order_id": row[9],
                    "exchange_order_id": row[10],
                    "filled_size": row[11],
                    "avg_fill_price": row[12],
                    "fees": row[13],
                    "created_at": row[14],
                    "updated_at": row[15],
                }
                for row in rows
            ]

        except Exception as e:
            logger.error("Get all orders failed", telegram_id=telegram_id, error=str(e))
            return []

    async def count_orders(
        self,
        telegram_id: int,
        symbol: str = None,
        status: str = None
    ) -> int:
        """Count orders for a user with filtering"""
        try:
            base_query = "SELECT COUNT(*) FROM orders WHERE telegram_id = ?"
            params = [telegram_id]

            if symbol:
                base_query += " AND symbol = ?"
                params.append(symbol)

            if status:
                base_query += " AND status = ?"
                params.append(status)

            cursor = await self.connection.execute(base_query, tuple(params))
            row = await cursor.fetchone()
            return row[0] if row else 0

        except Exception as e:
            logger.error("Count orders failed", telegram_id=telegram_id, error=str(e))
            return 0

    async def get_order_execution_stats(self, telegram_id: int, days: int = 30) -> Dict[str, Any]:
        """Get order execution statistics for a user"""
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            cursor = await self.connection.execute(
                """
                SELECT status, COUNT(*) as count,
                       AVG(CASE WHEN status = 'filled' THEN
                           julianday(updated_at) - julianday(created_at)
                           ELSE NULL END) * 24 * 60 * 60 * 1000 as avg_execution_time_ms
                FROM orders
                WHERE telegram_id = ? AND created_at >= ?
                GROUP BY status
                """,
                (telegram_id, cutoff_date.isoformat()),
            )

            rows = await cursor.fetchall()

            stats = {
                'total_orders': 0,
                'filled_orders': 0,
                'cancelled_orders': 0,
                'failed_orders': 0,
                'pending_orders': 0,
                'avg_execution_time_ms': 0
            }

            for row in rows:
                status = row[0]
                count = row[1]
                exec_time = row[2] or 0

                stats['total_orders'] += count

                if status == 'filled':
                    stats['filled_orders'] = count
                    stats['avg_execution_time_ms'] = exec_time
                elif status == 'cancelled':
                    stats['cancelled_orders'] = count
                elif status == 'failed':
                    stats['failed_orders'] = count
                elif status == 'pending':
                    stats['pending_orders'] = count

            # Calculate rates
            total = stats['total_orders']
            if total > 0:
                stats['fill_rate'] = round(stats['filled_orders'] / total * 100, 2)
                stats['cancellation_rate'] = round(stats['cancelled_orders'] / total * 100, 2)
                stats['failure_rate'] = round(stats['failed_orders'] / total * 100, 2)
            else:
                stats['fill_rate'] = 0
                stats['cancellation_rate'] = 0
                stats['failure_rate'] = 0

            return stats

        except Exception as e:
            logger.error("Get order execution stats failed", telegram_id=telegram_id, error=str(e))
            return {
                'total_orders': 0,
                'fill_rate': 0,
                'cancellation_rate': 0,
                'failure_rate': 0,
                'avg_execution_time_ms': 0
            }

    async def create_or_update_position(
        self,
        telegram_id: int,
        symbol: str,
        size: str,
        entry_price: str,
        leader_address: Optional[str] = None,
        leverage: float = 1.0,
    ) -> bool:
        """Create or update position"""
        try:
            # Check if position exists
            cursor = await self.connection.execute(
                "SELECT id, size FROM positions WHERE telegram_id = ? AND symbol = ?",
                (telegram_id, symbol),
            )
            existing = await cursor.fetchone()

            if existing:
                # Update existing position
                await self.connection.execute(
                    """
                    UPDATE positions
                    SET size = ?, entry_price = ?, leader_address = ?, leverage = ?, updated_at = ?
                    WHERE telegram_id = ? AND symbol = ?
                    """,
                    (size, entry_price, leader_address, leverage, datetime.utcnow(), telegram_id, symbol),
                )
            else:
                # Create new position
                await self.connection.execute(
                    """
                    INSERT INTO positions (telegram_id, symbol, size, entry_price, leader_address,
                                         leverage, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        telegram_id,
                        symbol,
                        size,
                        entry_price,
                        leader_address,
                        leverage,
                        datetime.utcnow(),
                        datetime.utcnow(),
                    ),
                )

            await self.connection.commit()
            logger.info("Position updated", telegram_id=telegram_id, symbol=symbol, size=size)
            return True

        except Exception as e:
            logger.error("Position update failed", telegram_id=telegram_id, symbol=symbol, error=str(e))
            await self._handle_constraint_error(e, "position update")

    async def get_open_positions(self, telegram_id: int) -> List[Dict[str, Any]]:
        """Get open positions for a user"""
        try:
            cursor = await self.connection.execute(
                """
                SELECT id, telegram_id, symbol, size, entry_price, current_price,
                       unrealized_pnl, realized_pnl, mark_price, leader_address,
                       leverage, margin_used, liquidation_price, created_at, updated_at
                FROM positions
                WHERE telegram_id = ? AND ABS(CAST(size AS REAL)) > 0.000001
                ORDER BY created_at DESC
                """,
                (telegram_id,),
            )

            rows = await cursor.fetchall()
            return [
                {
                    "id": row[0],
                    "telegram_id": row[1],
                    "symbol": row[2],
                    "size": row[3],
                    "entry_price": row[4],
                    "current_price": row[5],
                    "unrealized_pnl": row[6],
                    "realized_pnl": row[7],
                    "mark_price": row[8],
                    "leader_address": row[9],
                    "leverage": row[10],
                    "margin_used": row[11],
                    "liquidation_price": row[12],
                    "created_at": row[13],
                    "updated_at": row[14],
                }
                for row in rows
            ]

        except Exception as e:
            logger.error("Get open positions failed", telegram_id=telegram_id, error=str(e))
            return []

    async def update_position_pnl(
        self,
        telegram_id: int,
        symbol: str,
        current_price: str,
        unrealized_pnl: str,
        mark_price: str = None,
    ) -> bool:
        """Update position PnL and market data"""
        try:
            update_fields = ["current_price = ?", "unrealized_pnl = ?", "updated_at = ?"]
            params = [current_price, unrealized_pnl, datetime.utcnow()]

            if mark_price is not None:
                update_fields.append("mark_price = ?")
                params.append(mark_price)

            params.extend([telegram_id, symbol])

            query = f"""
                UPDATE positions
                SET {', '.join(update_fields)}
                WHERE telegram_id = ? AND symbol = ?
            """

            await self.connection.execute(query, tuple(params))
            await self.connection.commit()
            return True

        except Exception as e:
            logger.error("Position PnL update failed", telegram_id=telegram_id, symbol=symbol, error=str(e))
            return False

    async def close_position(self, telegram_id: int, symbol: str, realized_pnl: str = "0") -> bool:
        """Close position by setting size to 0 and recording realized PnL"""
        try:
            await self.connection.execute(
                """
                UPDATE positions
                SET size = '0', realized_pnl = ?, updated_at = ?
                WHERE telegram_id = ? AND symbol = ?
                """,
                (realized_pnl, datetime.utcnow(), telegram_id, symbol),
            )
            await self.connection.commit()
            logger.info("Position closed", telegram_id=telegram_id, symbol=symbol, realized_pnl=realized_pnl)
            return True

        except Exception as e:
            logger.error("Position close failed", telegram_id=telegram_id, symbol=symbol, error=str(e))
            return False

    async def get_trade_history(
        self, telegram_id: int, limit: int = 50, symbol: str = None
    ) -> List[Dict[str, Any]]:
        """Get trade history with optional symbol filter"""
        try:
            base_query = """
                SELECT id, telegram_id, leader_address, symbol, side, size, price,
                       order_id, status, execution_time_ms, fees, timestamp, pnl
                FROM trades
                WHERE telegram_id = ?
            """
            params = [telegram_id]

            if symbol:
                base_query += " AND symbol = ?"
                params.append(symbol)

            base_query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)

            cursor = await self.connection.execute(base_query, tuple(params))

            rows = await cursor.fetchall()
            return [
                {
                    "id": row[0],
                    "telegram_id": row[1],
                    "leader_address": row[2],
                    "symbol": row[3],
                    "side": row[4],
                    "size": row[5],
                    "price": row[6],
                    "order_id": row[7],
                    "status": row[8],
                    "execution_time_ms": row[9],
                    "fees": row[10],
                    "timestamp": row[11],
                    "pnl": row[12],
                }
                for row in rows
            ]

        except Exception as e:
            logger.error("Get trade history failed", telegram_id=telegram_id, error=str(e))
            return []

    async def get_global_trading_status(self, telegram_id: int) -> bool:
        """Get global trading pause status for user"""
        try:
            cursor = await self.connection.execute(
                "SELECT global_trading_paused FROM user_settings WHERE telegram_id = ?",
                (telegram_id,),
            )
            row = await cursor.fetchone()
            return bool(row[0]) if row and row[0] is not None else False

        except Exception as e:
            logger.error("Get global trading status failed", telegram_id=telegram_id, error=str(e))
            return False

    async def set_global_trading_pause(self, telegram_id: int, is_paused: bool) -> bool:
        """Set global trading pause state for user"""
        try:
            await self.connection.execute(
                "UPDATE user_settings SET global_trading_paused = ?, updated_at = ? WHERE telegram_id = ?",
                (is_paused, datetime.utcnow(), telegram_id),
            )
            await self.connection.commit()
            logger.info("Global trading pause updated", telegram_id=telegram_id, paused=is_paused)
            return True

        except Exception as e:
            logger.error("Set global trading pause failed", telegram_id=telegram_id, error=str(e))
            return False

    # Analytics integration methods
    async def get_analytics_summary(self, telegram_id: int, days: int = 30) -> Dict[str, Any]:
        """Get comprehensive analytics summary for user"""
        try:
            from ..analytics import PnLCalculator, TradeAggregator, PerformanceAnalyzer

            # Initialize analytics modules
            pnl_calc = PnLCalculator(self)
            trade_agg = TradeAggregator(self)
            perf_analyzer = PerformanceAnalyzer(self)

            # Get all analytics data
            portfolio_pnl = await pnl_calc.calculate_portfolio_pnl(telegram_id)
            trade_summary = await trade_agg.get_trade_summary(telegram_id, days)
            win_rate_metrics = await perf_analyzer.calculate_win_rate(telegram_id, days)
            risk_metrics = await perf_analyzer.calculate_risk_adjusted_returns(telegram_id, days)
            consistency_metrics = await perf_analyzer.calculate_consistency_metrics(telegram_id, days)

            return {
                'user_id': telegram_id,
                'analysis_period_days': days,
                'portfolio_pnl': portfolio_pnl,
                'trade_summary': trade_summary,
                'win_rate_metrics': win_rate_metrics,
                'risk_metrics': risk_metrics,
                'consistency_metrics': consistency_metrics,
                'generated_at': datetime.utcnow().isoformat()
            }

        except Exception as e:
            logger.error("Analytics summary failed", telegram_id=telegram_id, error=str(e))
            return {
                'user_id': telegram_id,
                'analysis_period_days': days,
                'error': str(e),
                'generated_at': datetime.utcnow().isoformat()
            }

    async def update_trade_pnl(self, trade_id: int, realized_pnl: str) -> bool:
        """Update realized P&L for a completed trade"""
        try:
            await self.connection.execute(
                "UPDATE trades SET pnl = ? WHERE id = ?",
                (realized_pnl, trade_id),
            )
            await self.connection.commit()
            logger.info("Trade P&L updated", trade_id=trade_id, pnl=realized_pnl)
            return True

        except Exception as e:
            logger.error("Trade P&L update failed", trade_id=trade_id, error=str(e))
            return False

    async def get_performance_dashboard_data(self, telegram_id: int) -> Dict[str, Any]:
        """Get performance data optimized for dashboard display"""
        try:
            from ..analytics import PnLCalculator, TradeAggregator

            pnl_calc = PnLCalculator(self)
            trade_agg = TradeAggregator(self)

            # Get current portfolio status
            portfolio_pnl = await pnl_calc.calculate_portfolio_pnl(telegram_id)

            # Get recent performance (7 days)
            recent_summary = await trade_agg.get_trade_summary(telegram_id, days=7)

            # Get monthly performance (30 days)
            monthly_summary = await trade_agg.get_trade_summary(telegram_id, days=30)

            # Get daily performance for charts
            daily_performance = await trade_agg.get_daily_performance(telegram_id, days=30)

            return {
                'current_portfolio': portfolio_pnl,
                'recent_performance': recent_summary,
                'monthly_performance': monthly_summary,
                'daily_chart_data': daily_performance,
                'last_updated': datetime.utcnow().isoformat()
            }

        except Exception as e:
            logger.error("Performance dashboard data failed", telegram_id=telegram_id, error=str(e))
            return {
                'current_portfolio': {
                    'total_unrealized': '0',
                    'total_realized': '0',
                    'total_pnl': '0',
                    'position_count': 0
                },
                'error': str(e)
            }

    # Notification system methods
    async def get_user_notification_preferences(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        """Get user notification preferences."""
        try:
            query = """
                SELECT notification_preferences FROM users
                WHERE telegram_id = ?
            """
            result = await self.execute_query(query, (telegram_id,))

            if result:
                prefs_json = result[0][0]
                if prefs_json:
                    import json
                    return json.loads(prefs_json)

            return None

        except Exception as e:
            logger.error("Failed to get user notification preferences",
                        telegram_id=telegram_id, error=str(e))
            return None

    async def update_user_notification_preferences(self, telegram_id: int, preferences: Dict[str, Any]) -> bool:
        """Update user notification preferences."""
        try:
            import json
            prefs_json = json.dumps(preferences)

            query = """
                UPDATE users
                SET notification_preferences = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE telegram_id = ?
            """

            await self.execute_query(query, (prefs_json, telegram_id))
            return True

        except Exception as e:
            logger.error("Failed to update user notification preferences",
                        telegram_id=telegram_id, error=str(e))
            return False

    async def store_notification(
        self,
        notification_id: str,
        user_id: int,
        notification_type: str,
        title: str,
        message: str,
        priority: str,
        channels: List[str],
        metadata: Dict[str, Any],
        created_at: datetime,
        sent_at: Optional[datetime] = None
    ) -> bool:
        """Store notification in database."""
        try:
            import json

            query = """
                INSERT INTO notifications (
                    notification_id, user_id, notification_type, title, message,
                    priority, channels, metadata, created_at, sent_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """

            await self.execute_query(query, (
                notification_id,
                user_id,
                notification_type,
                title,
                message,
                priority,
                json.dumps(channels),
                json.dumps(metadata),
                created_at.isoformat(),
                sent_at.isoformat() if sent_at else None
            ))

            return True

        except Exception as e:
            logger.error("Failed to store notification",
                        notification_id=notification_id, error=str(e))
            return False

    async def store_in_app_notification(
        self,
        user_id: int,
        notification_type: str,
        title: str,
        message: str,
        priority: str,
        metadata: Dict[str, Any],
        created_at: datetime
    ) -> bool:
        """Store in-app notification."""
        try:
            import json

            query = """
                INSERT INTO in_app_notifications (
                    user_id, notification_type, title, message, priority,
                    metadata, created_at, is_read
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """

            await self.execute_query(query, (
                user_id,
                notification_type,
                title,
                message,
                priority,
                json.dumps(metadata),
                created_at.isoformat(),
                False
            ))

            return True

        except Exception as e:
            logger.error("Failed to store in-app notification",
                        user_id=user_id, error=str(e))
            return False

    async def get_user_notifications(
        self,
        user_id: int,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Get user notifications."""
        try:
            where_clause = "WHERE user_id = ?"
            params = [user_id]

            if unread_only:
                where_clause += " AND is_read = ?"
                params.append(False)

            query = f"""
                SELECT notification_id, notification_type, title, message, priority,
                       metadata, created_at, is_read, read_at
                FROM in_app_notifications
                {where_clause}
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            """

            params.extend([limit, offset])

            results = await self.execute_query(query, params)

            notifications = []
            for row in results:
                import json
                notifications.append({
                    'notification_id': row[0],
                    'notification_type': row[1],
                    'title': row[2],
                    'message': row[3],
                    'priority': row[4],
                    'metadata': json.loads(row[5]) if row[5] else {},
                    'created_at': row[6],
                    'is_read': row[7],
                    'read_at': row[8]
                })

            return notifications

        except Exception as e:
            logger.error("Failed to get user notifications",
                        user_id=user_id, error=str(e))
            return []

    async def mark_notification_read(self, notification_id: str, user_id: int, read_at: datetime) -> bool:
        """Mark notification as read."""
        try:
            query = """
                UPDATE in_app_notifications
                SET is_read = ?, read_at = ?
                WHERE notification_id = ? AND user_id = ?
            """

            await self.execute_query(query, (True, read_at.isoformat(), notification_id, user_id))
            return True

        except Exception as e:
            logger.error("Failed to mark notification as read",
                        notification_id=notification_id, user_id=user_id, error=str(e))
            return False

    async def get_user_email(self, user_id: int) -> Optional[str]:
        """Get user email address."""
        try:
            query = "SELECT email FROM users WHERE telegram_id = ?"
            result = await self.execute_query(query, (user_id,))

            if result and result[0][0]:
                return result[0][0]

            return None

        except Exception as e:
            logger.error("Failed to get user email", user_id=user_id, error=str(e))
            return None

    async def close(self):
        """Close database connection"""
        try:
            if self.connection:
                await self.connection.close()
                self.connection = None
                logger.info("Database connection closed")
        except Exception as e:
            logger.error("Error closing database", error=str(e))
