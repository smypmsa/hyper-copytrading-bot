"""
Database migrations system for schema updates.
"""

import aiosqlite
import asyncio
from typing import List
from datetime import datetime
import structlog

logger = structlog.get_logger()


class Migration:
    """Base migration class"""

    def __init__(self, version: str, description: str):
        self.version = version
        self.description = description

    async def up(self, connection: aiosqlite.Connection):
        """Apply migration"""
        raise NotImplementedError

    async def down(self, connection: aiosqlite.Connection):
        """Rollback migration"""
        raise NotImplementedError


class MigrationManager:
    """
    Database migration manager for schema updates.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.migrations = []

    def add_migration(self, migration: Migration):
        """Add migration to the list"""
        self.migrations.append(migration)

    async def initialize_migration_table(self, connection: aiosqlite.Connection):
        """Create migration tracking table"""
        await connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version VARCHAR(50) PRIMARY KEY,
                description TEXT,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        await connection.commit()

    async def get_applied_migrations(
        self, connection: aiosqlite.Connection
    ) -> List[str]:
        """Get list of applied migration versions"""
        cursor = await connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        )
        rows = await cursor.fetchall()
        return [row[0] for row in rows]

    async def apply_migration(
        self, connection: aiosqlite.Connection, migration: Migration
    ):
        """Apply a single migration"""
        try:
            # Apply migration
            await migration.up(connection)

            # Record migration as applied
            await connection.execute(
                "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
                (migration.version, migration.description, datetime.utcnow()),
            )

            await connection.commit()
            logger.info(
                "Migration applied",
                version=migration.version,
                description=migration.description,
            )

        except Exception as e:
            await connection.rollback()
            logger.error("Migration failed", version=migration.version, error=str(e))
            raise

    async def run_migrations(self):
        """Run all pending migrations"""
        connection = await aiosqlite.connect(self.db_path)

        try:
            # Initialize migration tracking
            await self.initialize_migration_table(connection)

            # Get applied migrations
            applied_versions = await self.get_applied_migrations(connection)

            # Apply pending migrations
            for migration in sorted(self.migrations, key=lambda m: m.version):
                if migration.version not in applied_versions:
                    logger.info("Running migration", version=migration.version)
                    await self.apply_migration(connection, migration)

            logger.info("All migrations completed")

        finally:
            await connection.close()


# Initial migrations
class InitialSchemaMigration(Migration):
    """Initial database schema migration"""

    def __init__(self):
        super().__init__("001_initial_schema", "Create initial database schema")

    async def up(self, connection: aiosqlite.Connection):
        """Create initial tables"""
        from .models import DatabaseSchema

        # Create all initial tables
        for table_sql in DatabaseSchema.CREATE_TABLES.values():
            await connection.execute(table_sql)

    async def down(self, connection: aiosqlite.Connection):
        """Drop all tables"""
        tables = ["trades", "subscriptions", "user_settings", "leaders", "users"]
        for table in tables:
            await connection.execute(f"DROP TABLE IF EXISTS {table}")


class AddEncryptionSaltMigration(Migration):
    """Add encryption salt column to users table"""

    def __init__(self):
        super().__init__(
            "002_add_encryption_salt",
            "Add encryption salt column for enhanced security",
        )

    async def up(self, connection: aiosqlite.Connection):
        """Add salt column"""
        try:
            await connection.execute(
                "ALTER TABLE users ADD COLUMN encryption_salt TEXT"
            )
        except Exception:
            # Column might already exist
            pass

    async def down(self, connection: aiosqlite.Connection):
        """Remove salt column (not supported in SQLite)"""
        pass


class AddOrdersTableMigration(Migration):
    """Add orders table for order tracking"""

    def __init__(self):
        super().__init__(
            "003_add_orders_table",
            "Add orders table for comprehensive order tracking",
        )

    async def up(self, connection: aiosqlite.Connection):
        """Create orders table"""
        await connection.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id BIGINT NOT NULL,
                symbol VARCHAR(20) NOT NULL,
                side VARCHAR(1) NOT NULL CHECK (side IN ('B', 'A')),
                size DECIMAL(20,8) NOT NULL,
                price DECIMAL(20,8) NOT NULL,
                order_type VARCHAR(10) DEFAULT 'market' CHECK (order_type IN ('market', 'limit')),
                status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'filled', 'cancelled', 'failed')),
                leader_address VARCHAR(66),
                leader_order_id INTEGER,
                exchange_order_id VARCHAR(50),
                filled_size DECIMAL(20,8) DEFAULT 0,
                avg_fill_price DECIMAL(20,8) DEFAULT 0,
                fees DECIMAL(20,8) DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id),
                FOREIGN KEY (leader_address) REFERENCES leaders(address)
            )
        """)

    async def down(self, connection: aiosqlite.Connection):
        """Drop orders table"""
        await connection.execute("DROP TABLE IF EXISTS orders")


class AddPositionsTableMigration(Migration):
    """Add positions table for position tracking"""

    def __init__(self):
        super().__init__(
            "004_add_positions_table",
            "Add positions table for real-time position tracking",
        )

    async def up(self, connection: aiosqlite.Connection):
        """Create positions table"""
        await connection.execute("""
            CREATE TABLE IF NOT EXISTS positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id BIGINT NOT NULL,
                symbol VARCHAR(20) NOT NULL,
                size DECIMAL(20,8) NOT NULL,
                entry_price DECIMAL(20,8) NOT NULL,
                current_price DECIMAL(20,8) DEFAULT 0,
                unrealized_pnl DECIMAL(20,8) DEFAULT 0,
                realized_pnl DECIMAL(20,8) DEFAULT 0,
                mark_price DECIMAL(20,8) DEFAULT 0,
                leader_address VARCHAR(66),
                leverage DECIMAL(5,2) DEFAULT 1.0,
                margin_used DECIMAL(20,8) DEFAULT 0,
                liquidation_price DECIMAL(20,8) DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id),
                FOREIGN KEY (leader_address) REFERENCES leaders(address),
                UNIQUE(telegram_id, symbol)
            )
        """)

    async def down(self, connection: aiosqlite.Connection):
        """Drop positions table"""
        await connection.execute("DROP TABLE IF EXISTS positions")


class AddTakeProfitStopLossMigration(Migration):
    """Add take_profit and stop_loss columns to user_settings"""

    def __init__(self):
        super().__init__(
            "005_add_take_profit_stop_loss",
            "Add take_profit and stop_loss settings to user preferences",
        )

    async def up(self, connection: aiosqlite.Connection):
        """Add take_profit and stop_loss columns"""
        try:
            await connection.execute(
                "ALTER TABLE user_settings ADD COLUMN take_profit DECIMAL(5,2) DEFAULT 0.05"
            )
        except Exception:
            # Column might already exist
            pass

        try:
            await connection.execute(
                "ALTER TABLE user_settings ADD COLUMN stop_loss DECIMAL(5,2) DEFAULT 0.02"
            )
        except Exception:
            # Column might already exist
            pass

    async def down(self, connection: aiosqlite.Connection):
        """Remove columns (not supported in SQLite)"""
        pass


class AddGlobalTradingPauseMigration(Migration):
    """Add global trading pause state to user_settings"""

    def __init__(self):
        super().__init__(
            "006_add_global_trading_pause",
            "Add global trading pause state for controlling all copy trading",
        )

    async def up(self, connection: aiosqlite.Connection):
        """Add global_trading_paused column"""
        try:
            await connection.execute(
                "ALTER TABLE user_settings ADD COLUMN global_trading_paused BOOLEAN DEFAULT FALSE"
            )
        except Exception:
            # Column might already exist
            pass

    async def down(self, connection: aiosqlite.Connection):
        """Remove column (not supported in SQLite)"""
        pass


class AddPerformanceIndexesMigration(Migration):
    """Add performance indexes for position lookups, order history, and subscriptions"""

    def __init__(self):
        super().__init__(
            "007_add_performance_indexes",
            "Add performance indexes for position lookups, order history, and trading sessions",
        )

    async def up(self, connection: aiosqlite.Connection):
        """Create performance indexes"""
        indexes = [
            # Position lookup indexes (user_id, symbol)
            "CREATE INDEX IF NOT EXISTS idx_positions_user_symbol ON positions(telegram_id, symbol)",
            "CREATE INDEX IF NOT EXISTS idx_positions_user ON positions(telegram_id)",
            "CREATE INDEX IF NOT EXISTS idx_positions_symbol ON positions(symbol)",

            # Order history indexes (user_id, created_at)
            "CREATE INDEX IF NOT EXISTS idx_orders_user_created ON orders(telegram_id, created_at)",
            "CREATE INDEX IF NOT EXISTS idx_orders_user_status ON orders(telegram_id, status)",
            "CREATE INDEX IF NOT EXISTS idx_orders_exchange_id ON orders(exchange_order_id)",

            # Trading session indexes (user_id, status) - using subscriptions as sessions
            "CREATE INDEX IF NOT EXISTS idx_subscriptions_user_active ON subscriptions(telegram_id, is_active)",
            "CREATE INDEX IF NOT EXISTS idx_subscriptions_leader_active ON subscriptions(leader_address, is_active)",
            "CREATE INDEX IF NOT EXISTS idx_subscriptions_created ON subscriptions(created_at)",

            # Trade history indexes
            "CREATE INDEX IF NOT EXISTS idx_trades_user_timestamp ON trades(telegram_id, timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_trades_user_symbol ON trades(telegram_id, symbol)",
            "CREATE INDEX IF NOT EXISTS idx_trades_leader ON trades(leader_address)",

            # User lookup indexes
            "CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active)",
            "CREATE INDEX IF NOT EXISTS idx_users_wallet ON users(wallet_address)",

            # Leader lookup indexes
            "CREATE INDEX IF NOT EXISTS idx_leaders_verified ON leaders(is_verified)",

            # Daily stats indexes
            "CREATE INDEX IF NOT EXISTS idx_daily_stats_user_date ON daily_stats(telegram_id, date)",
        ]

        for index_sql in indexes:
            try:
                await connection.execute(index_sql)
            except Exception as e:
                logger.warning(f"Index creation failed (might already exist): {str(e)}")

    async def down(self, connection: aiosqlite.Connection):
        """Drop performance indexes"""
        indexes_to_drop = [
            "idx_positions_user_symbol",
            "idx_positions_user",
            "idx_positions_symbol",
            "idx_orders_user_created",
            "idx_orders_user_status",
            "idx_orders_exchange_id",
            "idx_subscriptions_user_active",
            "idx_subscriptions_leader_active",
            "idx_subscriptions_created",
            "idx_trades_user_timestamp",
            "idx_trades_user_symbol",
            "idx_trades_leader",
            "idx_users_active",
            "idx_users_wallet",
            "idx_leaders_verified",
            "idx_daily_stats_user_date",
        ]

        for index_name in indexes_to_drop:
            try:
                await connection.execute(f"DROP INDEX IF EXISTS {index_name}")
            except Exception:
                pass


class AddNotificationTablesMigration(Migration):
    """Add notification tables for comprehensive notification system"""

    def __init__(self):
        super().__init__(
            "008_add_notification_tables",
            "Add notification and in-app notification tables for notification system",
        )

    async def up(self, connection: aiosqlite.Connection):
        """Create notification tables"""
        # Main notifications table for all notification history
        await connection.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                notification_id VARCHAR(100) UNIQUE NOT NULL,
                user_id BIGINT NOT NULL,
                notification_type VARCHAR(50) NOT NULL,
                title VARCHAR(200) NOT NULL,
                message TEXT NOT NULL,
                priority VARCHAR(20) NOT NULL,
                channels TEXT NOT NULL,
                metadata TEXT,
                created_at TIMESTAMP NOT NULL,
                sent_at TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(telegram_id)
            )
        """)

        # In-app notifications table for UI display
        await connection.execute("""
            CREATE TABLE IF NOT EXISTS in_app_notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                notification_id VARCHAR(100),
                user_id BIGINT NOT NULL,
                notification_type VARCHAR(50) NOT NULL,
                title VARCHAR(200) NOT NULL,
                message TEXT NOT NULL,
                priority VARCHAR(20) NOT NULL,
                metadata TEXT,
                created_at TIMESTAMP NOT NULL,
                is_read BOOLEAN DEFAULT FALSE,
                read_at TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(telegram_id)
            )
        """)

        # Add notification_preferences column to users table
        try:
            await connection.execute("""
                ALTER TABLE users ADD COLUMN notification_preferences TEXT
            """)
        except Exception:
            # Column might already exist
            pass

        # Add email column to users table for email notifications
        try:
            await connection.execute("""
                ALTER TABLE users ADD COLUMN email VARCHAR(255)
            """)
        except Exception:
            # Column might already exist
            pass

        # Create indexes for notifications
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_notifications_user_id ON notifications(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_notifications_user_created ON notifications(user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS idx_notifications_type ON notifications(notification_type)",
            "CREATE INDEX IF NOT EXISTS idx_in_app_notifications_user_id ON in_app_notifications(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_in_app_notifications_unread ON in_app_notifications(user_id, is_read)",
            "CREATE INDEX IF NOT EXISTS idx_in_app_notifications_user_created ON in_app_notifications(user_id, created_at)",
        ]

        for index_sql in indexes:
            try:
                await connection.execute(index_sql)
            except Exception as e:
                logger.warning(f"Notification index creation failed: {str(e)}")

    async def down(self, connection: aiosqlite.Connection):
        """Drop notification tables"""
        await connection.execute("DROP TABLE IF EXISTS in_app_notifications")
        await connection.execute("DROP TABLE IF EXISTS notifications")

        # Note: We don't drop the added columns from users table in down migration
        # to avoid data loss


class AddTakeProfitStopLossMigration(Migration):
    """Add take_profit and stop_loss columns for user settings"""

    def __init__(self):
        super().__init__(
            "005_add_take_profit_stop_loss",
            "Add take_profit and stop_loss columns to user_settings table"
        )

    async def up(self, connection: aiosqlite.Connection):
        """Create user_settings table with take_profit and stop_loss"""
        await connection.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id BIGINT NOT NULL UNIQUE,
                max_position_size DECIMAL(20,8) DEFAULT 1000,
                max_daily_loss DECIMAL(20,8) DEFAULT 100,
                max_leverage INTEGER DEFAULT 5,
                risk_level VARCHAR(20) DEFAULT 'medium',
                notifications_enabled BOOLEAN DEFAULT TRUE,
                take_profit DECIMAL(5,4) DEFAULT 0.05,
                stop_loss DECIMAL(5,4) DEFAULT 0.02,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id)
            )
        """)

        # Insert default settings for existing users
        await connection.execute("""
            INSERT OR IGNORE INTO user_settings
            (telegram_id, max_position_size, max_daily_loss, max_leverage, risk_level, notifications_enabled, take_profit, stop_loss)
            SELECT telegram_id, 1000, 100, 5, 'medium', TRUE, 0.05, 0.02
            FROM users
        """)

    async def down(self, connection: aiosqlite.Connection):
        """Drop user_settings table"""
        await connection.execute("DROP TABLE IF EXISTS user_settings")


class AddGlobalTradingPauseMigration(Migration):
    """Add global_trading_paused column to user_settings"""

    def __init__(self):
        super().__init__(
            "006_add_global_trading_pause",
            "Add global_trading_paused column for global pause functionality"
        )

    async def up(self, connection: aiosqlite.Connection):
        """Add global_trading_paused column"""
        try:
            await connection.execute(
                "ALTER TABLE user_settings ADD COLUMN global_trading_paused BOOLEAN DEFAULT FALSE"
            )
        except Exception:
            # Column might already exist
            pass

    async def down(self, connection: aiosqlite.Connection):
        """Remove global_trading_paused column (not supported in SQLite)"""
        pass


class AddPerformanceIndexesMigration(Migration):
    """Add performance indexes for faster queries"""

    def __init__(self):
        super().__init__(
            "007_add_performance_indexes",
            "Add indexes for improved query performance"
        )

    async def up(self, connection: aiosqlite.Connection):
        """Create performance indexes"""
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_user_settings_telegram_id ON user_settings(telegram_id)",
            "CREATE INDEX IF NOT EXISTS idx_trades_telegram_id_created ON trades(telegram_id, created_at)",
            "CREATE INDEX IF NOT EXISTS idx_orders_telegram_id_created ON orders(telegram_id, created_at)",
            "CREATE INDEX IF NOT EXISTS idx_positions_telegram_id_symbol ON positions(telegram_id, symbol)",
        ]

        for index_sql in indexes:
            try:
                await connection.execute(index_sql)
            except Exception as e:
                logger.warning(f"Index creation failed: {str(e)}")

    async def down(self, connection: aiosqlite.Connection):
        """Drop performance indexes"""
        indexes = [
            "DROP INDEX IF EXISTS idx_user_settings_telegram_id",
            "DROP INDEX IF EXISTS idx_trades_telegram_id_created",
            "DROP INDEX IF EXISTS idx_orders_telegram_id_created",
            "DROP INDEX IF EXISTS idx_positions_telegram_id_symbol",
        ]

        for index_sql in indexes:
            try:
                await connection.execute(index_sql)
            except Exception:
                pass


class AddAdminUserSupportMigration(Migration):
    """Add admin user support for monitoring access"""

    def __init__(self):
        super().__init__(
            "009_add_admin_user_support",
            "Add admin user support for monitoring dashboard access"
        )

    async def up(self, connection: aiosqlite.Connection):
        """Add is_admin column to users table"""
        try:
            await connection.execute(
                "ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT FALSE"
            )
        except Exception:
            # Column might already exist
            pass

        try:
            await connection.execute(
                "ALTER TABLE users ADD COLUMN admin_granted_at TIMESTAMP"
            )
        except Exception:
            # Column might already exist
            pass

        try:
            await connection.execute(
                "ALTER TABLE users ADD COLUMN admin_granted_by BIGINT"
            )
        except Exception:
            # Column might already exist
            pass

    async def down(self, connection: aiosqlite.Connection):
        """Remove admin columns (not supported in SQLite)"""
        pass


# Migration registry
def get_all_migrations() -> List[Migration]:
    """Get all available migrations"""
    return [
        InitialSchemaMigration(),
        AddEncryptionSaltMigration(),
        AddOrdersTableMigration(),
        AddPositionsTableMigration(),
        AddTakeProfitStopLossMigration(),
        AddGlobalTradingPauseMigration(),
        AddPerformanceIndexesMigration(),
        AddNotificationTablesMigration(),
        AddAdminUserSupportMigration(),
    ]


async def run_database_migrations(db_path: str = "hyperliquid_bot.db"):
    """Run all database migrations"""
    migration_manager = MigrationManager(db_path)

    # Add all migrations
    for migration in get_all_migrations():
        migration_manager.add_migration(migration)

    # Run migrations
    await migration_manager.run_migrations()


if __name__ == "__main__":
    # Run migrations directly
    asyncio.run(run_database_migrations())
