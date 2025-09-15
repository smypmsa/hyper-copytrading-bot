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


# Migration registry
def get_all_migrations() -> List[Migration]:
    """Get all available migrations"""
    return [
        InitialSchemaMigration(),
        AddEncryptionSaltMigration(),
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
