"""
Database models for the copy trading bot.
"""

from typing import List, Optional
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
    pnl: str = "0"  # Profit/Loss for the trade
    execution_time_ms: Optional[int] = None
    fees: str = "0"

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


@dataclass
class Order:
    id: Optional[int]
    telegram_id: int
    symbol: str
    side: str  # 'B' for buy, 'A' for sell
    size: str
    price: str
    order_type: str = "market"  # market, limit
    status: str = "pending"  # pending, filled, cancelled, failed
    leader_address: Optional[str] = None
    leader_order_id: Optional[int] = None
    exchange_order_id: Optional[str] = None
    filled_size: str = "0"
    avg_fill_price: str = "0"
    fees: str = "0"
    created_at: datetime = None
    updated_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()


@dataclass
class Position:
    id: Optional[int]
    telegram_id: int
    symbol: str
    size: str  # Current position size (can be negative for short)
    entry_price: str
    current_price: str = "0"
    unrealized_pnl: str = "0"
    realized_pnl: str = "0"
    mark_price: str = "0"
    leader_address: Optional[str] = None
    leverage: float = 1.0
    margin_used: str = "0"
    liquidation_price: str = "0"
    created_at: datetime = None
    updated_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()


@dataclass
class DailyStats:
    id: Optional[int]
    telegram_id: int
    date: datetime
    total_trades: int = 0
    total_volume: str = "0"
    total_pnl: str = "0"
    max_loss: str = "0"
    current_exposure: str = "0"
    created_at: datetime = None
    updated_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()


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
                fees DECIMAL(20,8) DEFAULT 0,
                pnl DECIMAL(20,8) DEFAULT 0,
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
                take_profit DECIMAL(5,2) DEFAULT 0.05,
                stop_loss DECIMAL(5,2) DEFAULT 0.02,
                global_trading_paused BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id)
            )
        """,
        "orders": """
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
        """,
        "positions": """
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
        """,
        "daily_stats": """
            CREATE TABLE IF NOT EXISTS daily_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id BIGINT NOT NULL,
                date DATE NOT NULL,
                total_trades INTEGER DEFAULT 0,
                total_volume DECIMAL(20,8) DEFAULT 0,
                total_pnl DECIMAL(20,8) DEFAULT 0,
                max_loss DECIMAL(20,8) DEFAULT 0,
                current_exposure DECIMAL(20,8) DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id),
                UNIQUE(telegram_id, date)
            )
        """,
    }

    @classmethod
    def get_create_tables_sql(cls) -> List[str]:
        """Get list of CREATE TABLE statements"""
        return list(cls.CREATE_TABLES.values())
