"""
Database models for the copy trading bot.
"""
from typing import Dict, List, Any, Optional
from datetime import datetime
from dataclasses import dataclass


@dataclass
class User:
    telegram_id: int
    username: str
    wallet_address: str
    encrypted_api_key: str
    encrypted_secret_key: str
    created_at: datetime
    is_active: bool = True


@dataclass
class Leader:
    address: str
    name: str
    followers_count: int = 0
    created_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()


@dataclass
class Subscription:
    id: Optional[int]
    telegram_id: int
    leader_address: str
    copy_ratio: float
    is_active: bool = False
    created_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()


@dataclass
class Trade:
    id: Optional[int]
    telegram_id: int
    leader_address: str
    symbol: str
    side: str  # 'B' for buy, 'A' for sell
    size: str
    price: str
    order_id: Optional[int] = None
    status: str = "pending"
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


class DatabaseSchema:
    CREATE_TABLES = {
        "users": """
            CREATE TABLE IF NOT EXISTS users (
                telegram_id BIGINT PRIMARY KEY,
                username VARCHAR(50),
                wallet_address VARCHAR(66) NOT NULL,
                encrypted_api_key TEXT,
                encrypted_secret_key TEXT,
                encryption_salt TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT TRUE,
                last_login TIMESTAMP
            )
        """,
        "leaders": """
            CREATE TABLE IF NOT EXISTS leaders (
                address VARCHAR(66) PRIMARY KEY,
                name VARCHAR(100),
                followers_count INTEGER DEFAULT 0,
                total_pnl DECIMAL(20,8) DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_verified BOOLEAN DEFAULT FALSE
            )
        """,
        "subscriptions": """
            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id BIGINT NOT NULL,
                leader_address VARCHAR(66) NOT NULL,
                copy_ratio DECIMAL(5,2) NOT NULL CHECK (copy_ratio > 0 AND copy_ratio <= 1),
                is_active BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id),
                FOREIGN KEY (leader_address) REFERENCES leaders(address),
                UNIQUE(telegram_id, leader_address)
            )
        """,
        "trades": """
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id BIGINT NOT NULL,
                leader_address VARCHAR(66) NOT NULL,
                symbol VARCHAR(20) NOT NULL,
                side VARCHAR(1) NOT NULL CHECK (side IN ('B', 'A')),
                size DECIMAL(20,8) NOT NULL,
                price DECIMAL(20,8) NOT NULL,
                order_id INTEGER,
                status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'filled', 'cancelled', 'failed')),
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                execution_time_ms INTEGER,
                fees DECIMAL(20,8),
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id)
            )
        """,
        "user_settings": """
            CREATE TABLE IF NOT EXISTS user_settings (
                telegram_id BIGINT PRIMARY KEY,
                max_position_size DECIMAL(20,8) DEFAULT 1000,
                max_daily_loss DECIMAL(20,8) DEFAULT 100,
                max_leverage INTEGER DEFAULT 5,
                risk_level VARCHAR(10) DEFAULT 'medium' CHECK (risk_level IN ('low', 'medium', 'high')),
                notifications_enabled BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id)
            )
        """
    }

    @classmethod
    def get_create_tables_sql(cls) -> List[str]:
        """Get list of CREATE TABLE statements"""
        return list(cls.CREATE_TABLES.values())
