.PHONY: help install install-dev install-test install-lint install-security install-prod test test-unit test-integration test-all test-coverage test-quick test-api-only test-e2e test-aggressive test-benchmark test-help validate lint format clean build run deploy validate-deployment deploy-production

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

test: ## Run unit tests only (no API calls)
	uv run pytest tests/unit/ -v -m "unit and not api_call"
	@echo "✅ Unit tests completed. Use 'make test-integration' for API tests."

test-unit: ## Run unit tests only (no API calls)
	uv run pytest tests/unit/ -v -m "unit and not api_call"

test-integration: ## Run integration tests with rate limit protection
	@echo "🌐 Running integration tests with rate limiting protection..."
	uv run pytest tests/integration/ -v -m "integration and not rate_limit_aggressive" --maxfail=3 -x

test-aggressive: ## Run aggressive concurrent API tests (USE SPARINGLY)
	@echo "🚨 WARNING: This will make many concurrent API calls and likely hit rate limits!"
	@echo "   Only use for testing rate limit handling itself."
	@read -p "Continue? [y/N]: " confirm && [ "$$confirm" = "y" ]
	uv run pytest tests/ -v -m "rate_limit_aggressive" --run-aggressive --maxfail=1

test-all: ## Run all tests except aggressive ones (hits real APIs)
	@echo "🧪 Running all tests except aggressive ones - this hits real APIs"
	uv run pytest tests/ -v -m "not rate_limit_aggressive" --maxfail=5 -x

test-coverage: ## Run unit and integration tests with coverage
	uv run pytest tests/ -m "not rate_limit_aggressive" --cov=src --cov-report=html --cov-report=term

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

# Production deployment operations
validate-deployment: ## Validate deployment readiness
	uv run python scripts/validate_deployment.py --environment production --verbose

validate-staging: ## Validate staging deployment
	uv run python scripts/validate_deployment.py --environment staging --verbose

deploy-production: ## Deploy to production with full validation
	./scripts/deploy_production.sh --environment production

deploy-staging: ## Deploy to staging environment
	./scripts/deploy_production.sh --environment staging

deploy-dry-run: ## Preview production deployment steps
	./scripts/deploy_production.sh --environment production --dry-run

deploy-force: ## Force deploy to production (skip validation)
	./scripts/deploy_production.sh --environment production --force --skip-validation

deploy-build: ## Build and deploy with Docker Compose
	docker-compose up -d --build

logs: ## Show application logs
	docker-compose logs -f bot

stop: ## Stop all services
	docker-compose down

restart: ## Restart all services
	docker-compose restart

# Monitoring and health checks
health-check: ## Check application health
	curl -f http://localhost:8080/health || echo "Health check failed"

metrics: ## View Prometheus metrics
	curl -s http://localhost:8080/metrics

monitoring-dashboard: ## Open monitoring dashboards
	@echo "🖥️  Opening monitoring dashboards..."
	@echo "Prometheus: http://localhost:9090"
	@echo "Grafana: http://localhost:3000 (admin/admin)"

# Database operations
db-migrate: ## Run database migrations
	uv run python -m src.database.migrations

db-reset: ## Reset database (development only)
	rm -f hyperliquid_bot.db
	uv run python -m src.database.migrations

test-benchmark: ## Run performance benchmarks
	uv run pytest tests/performance/ -v -m benchmark

test-workflows: ## Run trading workflow integration tests
	uv run pytest tests/integration/test_trading_workflows.py -v

test-user-journeys: ## Run end-to-end user journey tests
	uv run pytest tests/integration/test_end_to_end_user_journeys.py -v

test-monitoring: ## Run monitoring and metrics tests
	uv run pytest tests/unit/ -v -k "monitoring or metrics or dashboard"

test-e2e: ## Run end-to-end tests
	uv run pytest tests/e2e/ -v -m "e2e and not rate_limit_aggressive" --maxfail=2 -x

test-quick: ## Run quick unit tests only (fastest)
	uv run pytest tests/unit/ -v -m "unit and not slow and not api_call" -x

test-api-only: ## Run only API-calling tests with rate limiting
	uv run pytest tests/ -v -m "api_call and not rate_limit_aggressive" --maxfail=3

test-telegram-commands: ## Run Telegram command handler unit tests
	uv run pytest tests/unit/telegram/ -v

test-telegram-handlers: ## Run new refactored Telegram handler tests
	uv run pytest tests/unit/telegram/test_settings_handler.py tests/unit/telegram/test_wallet_handler.py tests/unit/telegram/test_copytrade_handler.py tests/unit/telegram/test_copy_start_stop_handlers.py -v

test-telegram-handlers-stable: ## Run stable refactored Telegram handler tests (excludes copy control)
	uv run pytest tests/unit/telegram/test_settings_handler.py tests/unit/telegram/test_wallet_handler.py tests/unit/telegram/test_copytrade_handler.py -v

test-telegram-integration: ## Run Telegram integration tests with real database
	uv run pytest tests/integration/telegram/ -v -m "integration"

test-telegram-real: ## Run real Telegram bot tests (requires bot running + env vars)
	@echo "🤖 Running real Telegram bot tests..."
	@echo "⚠️  Make sure bot is running: make run"
	@echo "⚠️  Check TELEGRAM_BOT_TOKEN and TEST_CHAT_ID are set"
	uv run pytest tests/e2e/telegram/ -v -m "telegram_real" -s

test-telegram-local: ## Run local Telegram bot simulation tests (no API calls)
	@echo "🤖 Running local Telegram bot simulation tests..."
	@echo "✅ No external dependencies required"
	uv run pytest tests/e2e/telegram/test_direct_handler_interaction.py -v -s

test-telegram-manual: ## Run manual Telegram testing framework
	@echo "🧪 Running manual Telegram testing framework..."
	@echo "📱 Have your phone/Telegram app ready"
	uv run pytest tests/e2e/telegram/ -v -m "manual" -s

test-telegram-env: ## Validate Telegram testing environment setup
	uv run pytest tests/e2e/telegram/test_real_environment.py -v -s

security: ## Run security checks
	uv run bandit -r src/
	uv run safety check

validate: ## Validate all code quality (lint + test + security)
	@echo "🔍 Running complete validation pipeline..."
	make lint
	make test
	make test-integration
	make security
	@echo "✅ All validation checks passed!"

test-help: ## Show testing strategy and commands
	@echo "🧪 Testing Strategy:"
	@echo "  make test          - Unit tests only (fast, no API calls)"
	@echo "  make test-quick    - Fastest unit tests only"
	@echo "  make test-integration - Integration tests with rate limiting"
	@echo "  make test-all      - All non-aggressive tests"
	@echo "  make test-api-only - Only API-calling tests"
	@echo "  make test-e2e      - End-to-end workflow tests"
	@echo "  make test-coverage - All tests with coverage report"
	@echo "  make test-aggressive - Aggressive rate limit tests (USE SPARINGLY)"
	@echo "  make test-benchmark - Performance benchmarks"
	@echo "  make test-workflows - Trading workflow integration tests"
	@echo "  make test-user-journeys - End-to-end user journey tests"
	@echo "  make test-monitoring - Monitoring and metrics tests"
	@echo ""
	@echo "🏷️  Test Markers:"
	@echo "  unit             - Unit tests (no external dependencies)"
	@echo "  integration      - Integration tests (real APIs)"
	@echo "  e2e              - End-to-end tests"
	@echo "  api_call         - Tests that make real API calls"
	@echo "  rate_limit_aggressive - Tests that stress rate limits"
	@echo "  slow             - Tests that take longer to run"
	@echo "  benchmark        - Performance benchmark tests"
	@echo ""
	@echo "🚀 Production Commands:"
	@echo "  make validate-deployment - Validate production readiness"
	@echo "  make deploy-production - Deploy to production with validation"
	@echo "  make deploy-dry-run   - Preview deployment steps"
	@echo "  make health-check     - Check application health"
	@echo "  make monitoring-dashboard - Open monitoring dashboards"