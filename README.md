# Hyperliquid Copy Trading Bot

A Python-based copy trading bot for Hyperliquid with Telegram interface.

## Features

- Real-time copy trading from leader accounts
- Telegram bot interface for user management
- Risk management and position tracking
- Testnet support for safe testing
- Comprehensive monitoring and alerting

## Setup

1. Install dependencies:
   ```bash
   uv sync
   ```

2. Configure environment variables in `.env` file

3. Run the bot:
   ```bash
   uv run python main.py
   ```

## Development

Run tests:
```bash
uv run pytest
```

## Architecture

- `src/trading/` - Core trading engine
- `src/telegram/` - Telegram bot interface
- `src/database/` - Database layer
- `src/risk/` - Risk management
- `src/monitoring/` - System monitoring