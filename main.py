#!/usr/bin/env python3
"""
Main entry point for the Hyperliquid Copy Trading Bot.
"""
import asyncio
import os
import sys
import signal
from typing import Dict, Any
import structlog
from dotenv import load_dotenv

from src.core.copy_trading_engine import CopyTradingEngine
from src.database.encryption import EncryptionManager

# Load environment variables
load_dotenv()

# Configure structured logging
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="ISO"),
        structlog.dev.ConsoleRenderer()
    ],
    wrapper_class=structlog.make_filtering_bound_logger(20),  # INFO level
    logger_factory=structlog.PrintLoggerFactory(),
    context_class=dict,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


def load_config() -> Dict[str, Any]:
    """Load configuration from environment variables"""
    config = {
        # Core settings
        'testnet': os.getenv('TESTNET', 'true').lower() == 'true',
        'database_url': os.getenv('DATABASE_URL', 'sqlite:///hyperliquid_bot.db'),

        # Hyperliquid API settings
        'hyperliquid_api_key': os.getenv('HYPERLIQUID_API_KEY'),
        'hyperliquid_secret_key': os.getenv('HYPERLIQUID_SECRET_KEY'),

        # WebSocket settings
        'websocket_url': os.getenv('HYPERLIQUID_WS_URL'),

        # Telegram bot settings
        'telegram_bot_token': os.getenv('TELEGRAM_BOT_TOKEN'),

        # Performance settings
        'rate_limit_rps': float(os.getenv('API_RATE_LIMIT_PER_SECOND', '10')),
        'max_concurrent_trades': int(os.getenv('MAX_CONCURRENT_TRADES', '5')),

        # Security
        'encryption_key': os.getenv('ENCRYPTION_KEY'),
    }

    # Set appropriate WebSocket URL based on testnet setting
    if not config['websocket_url']:
        if config['testnet']:
            config['websocket_url'] = 'wss://api.hyperliquid-testnet.xyz/ws'
        else:
            config['websocket_url'] = 'wss://api.hyperliquid.xyz/ws'

    return config


def validate_config(config: Dict[str, Any]) -> bool:
    """Validate required configuration"""
    required_keys = ['encryption_key']
    optional_keys = ['hyperliquid_api_key', 'hyperliquid_secret_key', 'telegram_bot_token']

    # Check required keys
    missing_required = [key for key in required_keys if not config.get(key)]
    if missing_required:
        logger.error("Missing required environment variables", missing=missing_required)
        return False

    # Warn about missing optional keys
    missing_optional = [key for key in optional_keys if not config.get(key)]
    if missing_optional:
        logger.warning("Missing optional environment variables - some features may be limited",
                      missing=missing_optional)

    # Validate encryption key
    if len(config['encryption_key']) < 32:
        logger.error("ENCRYPTION_KEY must be at least 32 characters long")
        return False

    # Trading keys validation
    if config.get('hyperliquid_api_key') and not config.get('hyperliquid_secret_key'):
        logger.error("HYPERLIQUID_SECRET_KEY is required when HYPERLIQUID_API_KEY is set")
        return False

    return True


async def main():
    """Main application entry point"""
    logger.info("Starting Hyperliquid Copy Trading Bot", component="main")

    # Load and validate configuration
    config = load_config()

    if not validate_config(config):
        logger.error("Configuration validation failed")
        sys.exit(1)

    # Display configuration summary
    logger.info("Configuration loaded",
               testnet=config['testnet'],
               rate_limit=config['rate_limit_rps'],
               max_concurrent=config['max_concurrent_trades'],
               has_trading_keys=bool(config.get('hyperliquid_api_key')),
               has_telegram=bool(config.get('telegram_bot_token')))

    # Initialize copy trading engine
    engine = CopyTradingEngine(config)
    shutdown_event = asyncio.Event()

    # Setup proper async signal handlers for graceful shutdown
    def signal_handler(sig, frame):
        logger.info("Shutdown signal received", signal=sig)
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        # Initialize and start the engine
        await engine.initialize()

        # Start engine in background task
        engine_task = asyncio.create_task(engine.start())

        # Wait for either engine completion or shutdown signal
        shutdown_task = asyncio.create_task(shutdown_event.wait())

        done, pending = await asyncio.wait(
            [engine_task, shutdown_task],
            return_when=asyncio.FIRST_COMPLETED
        )

        # Cancel pending tasks
        for task in pending:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        # If shutdown was requested, stop the engine gracefully
        if shutdown_event.is_set():
            logger.info("Shutting down gracefully...")
            await engine.stop()

    except KeyboardInterrupt:
        logger.info("Shutdown requested by user")
        await engine.stop()
    except Exception as e:
        logger.error("Fatal error", error=str(e))
        await engine.stop()
        sys.exit(1)
    finally:
        logger.info("Copy trading bot shutdown complete")


def create_sample_env():
    """Create a sample .env file if it doesn't exist"""
    env_file = '.env'

    if os.path.exists(env_file):
        return

    sample_content = """# Hyperliquid Copy Trading Bot Configuration

# Environment Settings
ENVIRONMENT=development
DEBUG=true
TESTNET=true

# Hyperliquid API Configuration
HYPERLIQUID_API_URL=https://api.hyperliquid-testnet.xyz
HYPERLIQUID_WS_URL=wss://api.hyperliquid-testnet.xyz/ws
API_RATE_LIMIT_PER_SECOND=10
ORDER_TIMEOUT_SECONDS=30

# Database Configuration
DATABASE_URL=sqlite:///hyperliquid_bot.db

# Security (REQUIRED)
# Generate with: python -c "import secrets; print(secrets.token_hex(32))"
ENCRYPTION_KEY=your_64_character_encryption_key_here

# Hyperliquid API Keys (Required for trading)
# Get from: https://app.hyperliquid-testnet.xyz (for testnet)
# HYPERLIQUID_API_KEY=your_api_key_here
# HYPERLIQUID_SECRET_KEY=your_secret_key_here

# Telegram Bot (Optional but recommended)
# Get from: @BotFather on Telegram
# TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here

# Admin Configuration (comma-separated chat IDs)
# ADMIN_CHAT_IDS=123456789,987654321

# Risk Management Limits
MAX_POSITION_SIZE=1000
MAX_DAILY_LOSS=100
MAX_LEVERAGE=5

# Performance Settings (Optional)
MAX_CONCURRENT_TRADES=5

# Monitoring Configuration
LOG_LEVEL=INFO
ENABLE_METRICS=true
"""

    try:
        with open(env_file, 'w') as f:
            f.write(sample_content)
        logger.info("Sample .env file created", file_path=env_file)
        logger.info("Please edit .env file with your actual configuration values")
    except Exception as e:
        logger.error("Failed to create .env file", error=str(e))


if __name__ == "__main__":
    # Create sample .env file if needed
    if not os.path.exists('.env'):
        create_sample_env()
        logger.warning("Please configure .env file before running the bot")
        sys.exit(0)

    # Run the main application
    try:
        # Use asyncio.run with proper signal handling on Unix systems
        if sys.platform != 'win32':
            # For Unix systems, let asyncio handle signals properly
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(main())
            finally:
                loop.close()
        else:
            # For Windows, use standard asyncio.run
            asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Application shutdown requested by user")
    except Exception as e:
        logger.error("Fatal application error", error=str(e))
        sys.exit(1)