.PHONY: help install install-dev install-test install-lint install-security install-prod test lint format clean build run deploy

help: ## Show this help message
	@echo 'Usage: make [target]'
	@echo ''
	@echo 'Available targets:'
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  %-15s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install all dependencies (runtime + all dev groups)
	uv sync --group all

install-dev: ## Install development tools (lint + security)
	uv sync --group dev

install-test: ## Install test dependencies only
	uv sync --group test

install-lint: ## Install linting tools only
	uv sync --group lint

install-security: ## Install security scanning tools only
	uv sync --group security

install-prod: ## Install production dependencies only
	uv sync --no-dev

test: ## Run tests (safe for rate limits)
	uv run pytest tests/unit/ -v
	@echo "⚠️  Skipping integration tests to avoid rate limits. Use 'make test-integration-safe' for API tests."

test-unit: ## Run unit tests only (no API calls)
	uv run pytest tests/unit/ -v -m "not rate_limit_aggressive"

test-integration-safe: ## Run integration tests with rate limit protection
	@echo "🐌 Running integration tests with rate limiting protection..."
	uv run pytest tests/integration/ -v -m "integration and not rate_limit_aggressive" --maxfail=3 -x

test-integration-aggressive: ## Run aggressive concurrent API tests (USE SPARINGLY)
	@echo "🚨 WARNING: This will make many concurrent API calls and likely hit rate limits!"
	@echo "   Only use for testing rate limit handling itself."
	@read -p "Continue? [y/N]: " confirm && [ "$$confirm" = "y" ]
	uv run pytest tests/integration/ -v -m "rate_limit_aggressive" --maxfail=1

test-all: ## Run all tests including integration (CAREFUL: hits APIs)
	@echo "⚠️  Running all tests - this hits real APIs and may trigger rate limits"
	uv run pytest tests/ -v --maxfail=5 -x

test-coverage: ## Run tests with coverage
	uv run pytest tests/ --cov=src --cov-report=html --cov-report=term

lint: ## Run linting
	uv run ruff check src/ tests/
	uv run mypy src/ --ignore-missing-imports

format: ## Format code
	uv run ruff format src/ tests/
	uv run ruff check --fix src/ tests/

clean: ## Clean build artifacts
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache htmlcov .coverage
	rm -rf build/ dist/ *.egg-info/

build: ## Build Docker image
	docker build -t hyperliquid-copy-bot .

run: ## Run the bot locally
	uv run python main.py

run-dev: ## Run the bot in development mode
	uv run python main.py --dev

deploy: ## Deploy with Docker Compose
	docker-compose up -d

deploy-build: ## Build and deploy with Docker Compose
	docker-compose up -d --build

logs: ## Show application logs
	docker-compose logs -f bot

stop: ## Stop all services
	docker-compose down

restart: ## Restart all services
	docker-compose restart

db-migrate: ## Run database migrations
	uv run python -m src.database.migrations

db-reset: ## Reset database (development only)
	rm -f hyperliquid_bot.db
	uv run python -m src.database.migrations

benchmark: ## Run performance benchmarks
	uv run pytest tests/ -m benchmark --benchmark-only

security: ## Run security checks
	uv run bandit -r src/
	uv run safety check