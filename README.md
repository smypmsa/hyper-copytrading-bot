> [!WARNING]
> **WORK IN PROGRESS:** Code contains a lot of artifacts and is actively updated.

> [!WARNING]
> **NOT FOR PRODUCTION:** Code is for educational purposes only. The author holds no responsibility for usage.


# Hyperliquid Copy Trading Bot

A Python-based copy trading bot for Hyperliquid with Telegram interface.

## Features

- Real-time copy trading from leader accounts
- Telegram bot interface for user management
- Risk management and position tracking
- Testnet support for safe testing
- Comprehensive monitoring and alerting

## Quick Start

### 1. Install Dependencies
```bash
make install
```

### 2. Configure Environment
Create `.env` file from template:
```bash
cp .env.template .env
```

**Required values to set in `.env`:**
- `TELEGRAM_BOT_TOKEN`: Get from @BotFather on Telegram
- `ENCRYPTION_KEY`: Generate with `openssl rand -hex 32`
- `ADMIN_CHAT_IDS`: Your Telegram chat ID (get from @userinfobot)

### 3. Run the Bot
```bash
# Run locally (no Docker)
make run

# Or in development mode with extra debugging
make run-dev
```

### 4. Telegram Setup
1. Find your bot by username
2. Send `/start` to begin registration
3. Use `/wallet` to add your Hyperliquid API credentials

## Development

### Testing
```bash
make test           # Unit tests only (fast, no API calls)
make test-coverage  # All tests with coverage
make test-help      # Show all testing options
```

### Code Quality
```bash
make lint    # Run linting
make format  # Format code
```

### Other Commands
```bash
make help    # Show all available commands
```

## Deployment Options

### Local Development (Recommended)
```bash
make run     # Runs directly with Python, uses local SQLite
```

### Docker Production
```bash
make build   # Build Docker image
make deploy  # Deploy with Docker Compose
make logs    # View container logs
```

## Architecture

- `src/api/` - Hyperliquid API integration
- `src/core/` - Core trading engine
- `src/trading/` - WebSocket monitoring and order execution
- `src/telegram/` - Telegram bot interface
- `src/database/` - Database layer with encryption
- `src/risk/` - Risk management system
- `src/monitoring/` - Performance monitoring and health checks
- `src/utils/` - Configuration and utilities
