#!/bin/bash
set -e

echo "Setting up Hyperliquid Copy Trading Bot..."

# Check if Python 3.10 is available
if ! command -v python3.10 &> /dev/null; then
    echo "Error: Python 3.10 is required but not installed."
    exit 1
fi

# Check if uv is installed
if ! command -v uv &> /dev/null; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    source $HOME/.cargo/env
fi

# Install dependencies
echo "Installing dependencies..."
uv sync

# Create .env file if it doesn't exist
if [ ! -f .env ]; then
    echo "Creating .env file from template..."
    cp .env.template .env
    echo "Please edit .env file with your configuration values."
fi

# Create necessary directories
echo "Creating directories..."
mkdir -p logs data

# Initialize database
echo "Setting up database..."
uv run python -m src.database.migrations

echo "Setup complete!"
echo ""
echo "Next steps:"
echo "1. Edit .env file with your configuration"
echo "2. Run 'make test' to verify everything works"
echo "3. Run 'make run' to start the bot"