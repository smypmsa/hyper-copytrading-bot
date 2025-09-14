"""
Configuration management utilities.
"""

import os
import json
from typing import Any, Dict, Optional, Type, TypeVar
from pathlib import Path
from dataclasses import dataclass, field
from pydantic import BaseSettings, Field
import structlog

logger = structlog.get_logger(__name__)

T = TypeVar('T', bound='BaseConfig')


class BaseConfig(BaseSettings):
    """Base configuration class with common settings."""

    class Config:
        env_file = '.env'
        case_sensitive = False
        validate_assignment = True


@dataclass
class TradingConfig:
    """Trading-specific configuration."""
    max_position_size: float = 1000.0
    max_daily_loss: float = 100.0
    max_leverage: int = 5
    stop_loss_percentage: Optional[float] = None
    take_profit_percentage: Optional[float] = None
    slippage_tolerance: float = 0.01


@dataclass
class APIConfig:
    """API configuration settings."""
    hyperliquid_api_url: str = "https://api.hyperliquid-testnet.xyz"
    hyperliquid_ws_url: str = "wss://api.hyperliquid-testnet.xyz/ws"
    rate_limit_per_second: int = 10
    request_timeout: int = 30
    max_retries: int = 3


@dataclass
class DatabaseConfig:
    """Database configuration."""
    url: str = "sqlite:///hyperliquid_bot.db"
    pool_size: int = 5
    max_overflow: int = 10
    pool_timeout: int = 30


@dataclass
class TelegramConfig:
    """Telegram bot configuration."""
    bot_token: Optional[str] = None
    admin_chat_ids: list = field(default_factory=list)
    webhook_url: Optional[str] = None
    webhook_port: int = 8443


@dataclass
class MonitoringConfig:
    """Monitoring and alerting configuration."""
    prometheus_port: int = 8000
    health_check_port: int = 8001
    log_level: str = "INFO"
    enable_metrics: bool = True
    alert_channels: list = field(default_factory=list)


@dataclass
class SecurityConfig:
    """Security-related configuration."""
    encryption_key: str
    jwt_secret_key: Optional[str] = None
    api_key_expiry_days: int = 60
    session_timeout_hours: int = 24


class AppConfig:
    """Main application configuration."""

    def __init__(self, config_file: Optional[str] = None):
        self.config_file = config_file
        self._load_config()

    def _load_config(self):
        """Load configuration from environment and files."""
        # Load from environment
        self.environment = os.getenv('ENVIRONMENT', 'development')
        self.debug = os.getenv('DEBUG', 'false').lower() == 'true'
        self.testnet = os.getenv('TESTNET', 'true').lower() == 'true'

        # Initialize sub-configurations
        self.trading = self._load_trading_config()
        self.api = self._load_api_config()
        self.database = self._load_database_config()
        self.telegram = self._load_telegram_config()
        self.monitoring = self._load_monitoring_config()
        self.security = self._load_security_config()

        logger.info("Configuration loaded",
                   environment=self.environment,
                   testnet=self.testnet,
                   debug=self.debug)

    def _load_trading_config(self) -> TradingConfig:
        """Load trading configuration."""
        return TradingConfig(
            max_position_size=float(os.getenv('MAX_POSITION_SIZE', '1000')),
            max_daily_loss=float(os.getenv('MAX_DAILY_LOSS', '100')),
            max_leverage=int(os.getenv('MAX_LEVERAGE', '5')),
            stop_loss_percentage=self._get_optional_float('STOP_LOSS_PERCENTAGE'),
            take_profit_percentage=self._get_optional_float('TAKE_PROFIT_PERCENTAGE'),
            slippage_tolerance=float(os.getenv('SLIPPAGE_TOLERANCE', '0.01'))
        )

    def _load_api_config(self) -> APIConfig:
        """Load API configuration."""
        base_url = "https://api.hyperliquid-testnet.xyz" if self.testnet else "https://api.hyperliquid.xyz"
        ws_url = "wss://api.hyperliquid-testnet.xyz/ws" if self.testnet else "wss://api.hyperliquid.xyz/ws"

        return APIConfig(
            hyperliquid_api_url=os.getenv('HYPERLIQUID_API_URL', base_url),
            hyperliquid_ws_url=os.getenv('HYPERLIQUID_WS_URL', ws_url),
            rate_limit_per_second=int(os.getenv('API_RATE_LIMIT_PER_SECOND', '10')),
            request_timeout=int(os.getenv('ORDER_TIMEOUT_SECONDS', '30')),
            max_retries=int(os.getenv('API_MAX_RETRIES', '3'))
        )

    def _load_database_config(self) -> DatabaseConfig:
        """Load database configuration."""
        return DatabaseConfig(
            url=os.getenv('DATABASE_URL', 'sqlite:///hyperliquid_bot.db'),
            pool_size=int(os.getenv('DB_POOL_SIZE', '5')),
            max_overflow=int(os.getenv('DB_MAX_OVERFLOW', '10')),
            pool_timeout=int(os.getenv('DB_POOL_TIMEOUT', '30'))
        )

    def _load_telegram_config(self) -> TelegramConfig:
        """Load Telegram configuration."""
        admin_ids = []
        if admin_ids_str := os.getenv('ADMIN_CHAT_IDS'):
            admin_ids = [int(x.strip()) for x in admin_ids_str.split(',') if x.strip()]

        return TelegramConfig(
            bot_token=os.getenv('TELEGRAM_BOT_TOKEN'),
            admin_chat_ids=admin_ids,
            webhook_url=os.getenv('TELEGRAM_WEBHOOK_URL'),
            webhook_port=int(os.getenv('TELEGRAM_WEBHOOK_PORT', '8443'))
        )

    def _load_monitoring_config(self) -> MonitoringConfig:
        """Load monitoring configuration."""
        alert_channels = []
        if channels_str := os.getenv('ALERT_CHANNELS'):
            alert_channels = [x.strip() for x in channels_str.split(',') if x.strip()]

        return MonitoringConfig(
            prometheus_port=int(os.getenv('PROMETHEUS_PORT', '8000')),
            health_check_port=int(os.getenv('HEALTH_CHECK_PORT', '8001')),
            log_level=os.getenv('LOG_LEVEL', 'INFO'),
            enable_metrics=os.getenv('ENABLE_METRICS', 'true').lower() == 'true',
            alert_channels=alert_channels
        )

    def _load_security_config(self) -> SecurityConfig:
        """Load security configuration."""
        encryption_key = os.getenv('ENCRYPTION_KEY')
        if not encryption_key:
            raise ValueError("ENCRYPTION_KEY environment variable is required")

        if len(encryption_key) < 32:
            raise ValueError("ENCRYPTION_KEY must be at least 32 characters long")

        return SecurityConfig(
            encryption_key=encryption_key,
            jwt_secret_key=os.getenv('JWT_SECRET_KEY'),
            api_key_expiry_days=int(os.getenv('API_KEY_EXPIRY_DAYS', '60')),
            session_timeout_hours=int(os.getenv('SESSION_TIMEOUT_HOURS', '24'))
        )

    def _get_optional_float(self, key: str) -> Optional[float]:
        """Get optional float value from environment."""
        value = os.getenv(key)
        return float(value) if value is not None else None

    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment.lower() == 'production'

    def is_testnet(self) -> bool:
        """Check if using testnet."""
        return self.testnet

    def validate(self) -> bool:
        """Validate configuration."""
        try:
            # Required fields validation
            if not self.security.encryption_key:
                logger.error("ENCRYPTION_KEY is required")
                return False

            # Environment-specific validations
            if self.is_production():
                if not self.telegram.bot_token:
                    logger.warning("TELEGRAM_BOT_TOKEN not set in production")

                if self.debug:
                    logger.warning("DEBUG mode enabled in production")

            logger.info("Configuration validation passed")
            return True

        except Exception as e:
            logger.error("Configuration validation failed", error=str(e))
            return False

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary (excluding sensitive data)."""
        return {
            'environment': self.environment,
            'debug': self.debug,
            'testnet': self.testnet,
            'trading': {
                'max_position_size': self.trading.max_position_size,
                'max_daily_loss': self.trading.max_daily_loss,
                'max_leverage': self.trading.max_leverage,
            },
            'api': {
                'hyperliquid_api_url': self.api.hyperliquid_api_url,
                'rate_limit_per_second': self.api.rate_limit_per_second,
            },
            'monitoring': {
                'prometheus_port': self.monitoring.prometheus_port,
                'log_level': self.monitoring.log_level,
            }
        }


def load_config(config_file: Optional[str] = None) -> AppConfig:
    """Load application configuration."""
    return AppConfig(config_file)