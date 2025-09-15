# Hyperliquid Copy Trading Bot - One Day Implementation

## 🚨 CRITICAL RULES
- Use Python 3.10 ONLY (hyperliquid-python-sdk compatibility)
- Start with Hyperliquid TESTNET (api.hyperliquid-testnet.xyz)
- Begin ALL components with dummy data/placeholders
- Test each component in isolation before integration
- NEVER hardcode API keys - use environment variables
- Implement proper error handling with exponential backoff
- Use asyncio for all real-time operations
- Do not use fallbacks in errors, just raise errors is expected methods didn't work
- Do not use mockups in the completed code

## 📁 FILE ORGANIZATION RULES
- **NO files in project root** except: main.py, pyproject.toml, Makefile, CLAUDE.md, .env files, .gitignore, README.md
- **Tests**: All test files must go in `tests/` directory
- **Scripts**: Utility scripts go in `scripts/` directory
- **Documentation**: Additional docs go in `docs/` directory
- **Source code**: All application code stays in `src/` directory structure
- **Configuration**: Config files in `config/` or as part of existing structure
- **NEVER create files in root** without explicit user request and clear justification

## 📝 COMMIT CONVENTIONS
Follow **Conventional Commits** specification for all commits:

### Format
```
<type>(<scope>): <description>

[optional body]

[optional footer(s)]
```

### Required Types
- **feat**: New feature or functionality
- **fix**: Bug fix or error correction
- **docs**: Documentation changes only
- **style**: Code style changes (formatting, semicolons, etc.)
- **refactor**: Code restructuring without changing functionality
- **perf**: Performance improvements
- **test**: Adding or modifying tests
- **chore**: Maintenance tasks, dependency updates
- **ci**: Changes to CI/CD configuration
- **build**: Changes to build system or dependencies

### Optional Scopes
- **api**: Hyperliquid API integration
- **trading**: Trading engine and execution
- **telegram**: Telegram bot interface
- **database**: Database operations and models
- **monitoring**: Health checks and metrics
- **risk**: Risk management system
- **config**: Configuration management
- **security**: Security-related changes

### Examples
```
feat(api): add WebSocket reconnection with exponential backoff
fix(trading): handle order execution timeout correctly
docs(readme): update installation instructions
refactor(database): extract encryption logic to separate module
perf(api): implement connection pooling for better throughput
test(integration): add end-to-end copy trading workflow tests
chore(deps): update hyperliquid-python-sdk to v0.18.0
ci: add security scanning to GitHub Actions workflow
```

### Rules
- Use **lowercase** for type and scope
- Keep description under **72 characters**
- Use **imperative mood** ("add" not "added" or "adds")
- No period at the end of description
- Reference issue numbers in footer when applicable
- Breaking changes must include `BREAKING CHANGE:` in footer

## 🎯 PROJECT OVERVIEW
**Goal**: Functional Hyperliquid copy trading bot with Telegram interface
**Language**: Python 3.10
**Architecture**: Event-driven with WebSocket streaming
**Timeline**: 8-hour single day implementation

## 🔧 KEY COMPONENTS

### 1. API Layer (`src/api/`)
- **HyperliquidClient**: Wrapper for official Python SDK with testnet support
- **HyperliquidClientDummy**: Mock client for testing and development

### 2. Core Engine (`src/core/`)
- **CopyTradingEngine**: Main orchestrator of all components
- **PerformanceOptimizer**: System optimization and caching
- **CacheManager**: Redis-based caching for performance
- **BatchProcessor**: Efficient batch processing of trades

### 3. Trading Engine (`src/trading/`)
- **WebSocketManager**: Handles leader account monitoring and reconnection
- **OrderExecutor**: Processes copy trades with risk validation
- **PositionTracker**: Maintains follower position state
- **RateLimiter**: API rate limiting and request management

### 4. Telegram Bot Interface (`src/telegram/`)
- **TelegramBot**: Main bot using aiogram 3.x
- **CommandHandlers**: User commands for setup and monitoring
- **InlineKeyboards**: Interactive menus for settings

### 5. Database Layer (`src/database/`)
- **DatabaseManager**: PostgreSQL with connection pooling
- **Models**: User, Leader, Trade, Settings tables with UUIDs
- **Migrations**: Schema creation and updates
- **EncryptionManager**: Secure API key encryption

### 6. Risk Management (`src/risk/`)
- **RiskEngine**: Position size validation and limits
- **PortfolioManager**: Account balance and exposure tracking

### 7. Monitoring (`src/monitoring/`)
- **PerformanceMonitor**: Trade execution metrics
- **HealthChecker**: System status monitoring
- **AlertManager**: Error notifications and logging
- **MetricsCollector**: Prometheus metrics collection

### 8. Utilities (`src/utils/`)
- **Configuration**: Comprehensive config management
- **Logging**: Structured logging with correlation IDs

## 📋 ONE DAY IMPLEMENTATION ROADMAP

### HOUR 1: Environment Setup + Dummy Components
**Objective**: Create project structure with placeholder implementations

**Tasks**:
1. Create Python project with proper structure
2. Install dependencies: `hyperliquid-python-sdk==0.18.0`, `aiogram==3.14.0`, `asyncio`, `aiohttp`
3. Create all 5 core components with dummy data:
   - HyperliquidClient returns mock trade data
   - WebSocketManager simulates leader events
   - TelegramBot responds with placeholder messages
   - DatabaseManager uses in-memory SQLite
   - RiskEngine validates with dummy limits
4. Basic environment configuration (.env template)
5. Simple test runner to verify all components load

**Completion Criteria**: All components instantiate without errors, mock data flows through system

### HOUR 2-3: Database & User Management
**Objective**: Real database with user API key storage

**Tasks**:
1. Implement SQLite database with full schema
2. Create secure API key encryption/decryption
3. User registration flow in Telegram bot
4. Basic CRUD operations for users and settings
5. Database migrations system

**Components to Complete**:
- `DatabaseManager`: Full implementation
- `UserManager`: API key handling
- `TelegramBot`: `/start`, `/wallet`, `/settings` commands

**Completion Criteria**: Users can register, store encrypted API keys, view settings

### HOUR 4-5: Hyperliquid Integration
**Objective**: Real testnet connectivity and WebSocket monitoring

**Tasks**:
1. Replace dummy HyperliquidClient with real SDK
2. Implement WebSocket connection with auto-reconnect
3. Leader account monitoring with real events
4. Basic order execution on testnet
5. Error handling and rate limit management

**Components to Complete**:
- `HyperliquidClient`: Real API integration
- `WebSocketManager`: Live leader monitoring
- `OrderExecutor`: Testnet order placement

**Completion Criteria**: Bot connects to testnet, monitors leader accounts, places test orders

### HOUR 6: Telegram Bot Commands
**Objective**: Complete user interface for copy trading setup

**Tasks**:
1. Implement all Telegram commands from requirements
2. Leader selection and validation
3. Copy ratio configuration
4. Start/stop copy trading functionality
5. Status reporting and position display

**Commands to Implement**:
- `/copytrade` - Leader setup
- `/copy_start` - Begin copying
- `/copy_stop` - Stop copying
- `/status` - Current positions
- Settings menu with inline keyboards

**Completion Criteria**: Full Telegram interface works, users can configure copy trading

### HOUR 7: Integration & Risk Management
**Objective**: Connect all components with proper risk controls

**Tasks**:
1. Event flow: WebSocket → Risk Engine → Order Executor → Position Tracker
2. Implement risk validation (position limits, balance checks)
3. Real-time position synchronization
4. Copy ratio calculations and size scaling
5. Error propagation and user notifications

**Components to Complete**:
- `RiskEngine`: Full validation logic
- `PositionTracker`: Real-time updates
- Event routing between all components

**Completion Criteria**: End-to-end copy trading works with risk management

### HOUR 8: Testing, Monitoring & Polish
**Objective**: Production-ready system with monitoring

**Tasks**:
1. Comprehensive error handling and logging
2. Performance monitoring and metrics
3. Admin panel commands for monitoring
4. Builder code integration for monetization
5. Final testing with multiple scenarios
6. Documentation and deployment preparation

**Components to Complete**:
- `PerformanceMonitor`: Metrics collection
- `HealthChecker`: System monitoring
- `AlertManager`: Error notifications
- Admin commands integration

**Completion Criteria**: Stable system ready for manual Telegram setup and testing

## 🛠 TECHNICAL SPECIFICATIONS

### Dependencies & Environment
- **Python**: 3.10 ONLY (hyperliquid-python-sdk compatibility)
- **Package Manager**: UV for dependency management
- **Dependencies**: See `pyproject.toml` for complete list
- **Configuration**: See `.env.template` for all environment variables
- **Database Schema**: See `deployment/init.sql` for production schema

## 🔄 COMPONENT INTERACTION FLOW

### Event-Driven Copy Trading Architecture
```
WebSocket Event → Event Validator → Risk Engine → Order Calculator
     ↓                                                    ↓
Position Tracker ← Order Executor ← Batch Processor ← Size Validator
     ↓                    ↓                              
User Notification ← Performance Monitor ← Audit Logger
```

### Error Handling Strategy
```python
# Comprehensive error handling patterns
class TradingError(Exception):
    """Base trading error with correlation ID"""
    def __init__(self, message: str, correlation_id: str = None):
        self.correlation_id = correlation_id or str(uuid.uuid4())
        super().__init__(f"{message} [ID: {self.correlation_id}]")

# Retry strategy with exponential backoff
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=10),
    retry=retry_if_exception_type((ConnectionError, TimeoutError))
)
async def execute_order_with_retry(order_data):
    # Order execution with automatic retry
    pass

# Circuit breaker for API failures
class CircuitBreaker:
    def __init__(self, failure_threshold=5, recovery_timeout=60):
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
```

### Security Implementation Patterns
```python
# API key encryption with envelope encryption
class EncryptionManager:
    def __init__(self, master_key: str):
        self.cipher = Fernet(master_key.encode())
    
    def encrypt_api_key(self, api_key: str, user_id: int) -> dict:
        # Generate user-specific salt
        salt = bcrypt.gensalt()
        # Encrypt with user-specific derived key
        user_key = derive_key(self.master_key, str(user_id), salt)
        encrypted_key = Fernet(user_key).encrypt(api_key.encode())
        return {
            "encrypted_key": encrypted_key,
            "salt": salt,
            "created_at": datetime.utcnow(),
            "expires_at": datetime.utcnow() + timedelta(days=60)
        }

# Global rate limiting for API protection (IMPLEMENTED)
from src.utils.global_rate_limiter import get_global_rate_limiter, RateLimitTier

# Use global rate limiter for all API calls
global_limiter = get_global_rate_limiter()

# Apply proper tier-based rate limiting
await global_limiter.execute_with_rate_limit(
    api_call_function,
    tier=RateLimitTier.CRITICAL  # or MONITORING or DISCOVERY
)

# Telegram spam protection (separate from API rate limiting)
class TelegramRateLimiter:
    def __init__(self, redis_client):
        self.redis = redis_client

    async def check_rate_limit(self, user_id: int, action: str,
                              limit: int = 10, window: int = 60) -> bool:
        key = f"telegram_limit:{user_id}:{action}"
        current = await self.redis.incr(key)
        if current == 1:
            await self.redis.expire(key, window)
        return current <= limit
```

### Testing Strategy Implementation
```python
# Comprehensive testing approach

# Unit tests with async fixtures
@pytest.fixture
async def mock_hyperliquid_client():
    client = MagicMock()
    client.get_user_state.return_value = {
        "assetPositions": [],
        "crossMarginSummary": {"accountValue": "10000"}
    }
    return client

@pytest.mark.asyncio
async def test_order_execution_with_risk_validation():
    # Test complete order flow with risk checks
    pass

# Integration tests with testnet
@pytest.mark.integration
async def test_real_websocket_connection():
    # Test against actual Hyperliquid testnet
    pass

# Performance benchmarks
@pytest.mark.benchmark
def test_order_execution_latency(benchmark):
    # Benchmark order processing speed
    result = benchmark(execute_order_pipeline, sample_trade_data)
    assert result.execution_time < 100  # milliseconds
```

### Monitoring and Observability
```python
# Structured logging with correlation
import structlog

logger = structlog.get_logger()

# Prometheus metrics
from prometheus_client import Counter, Histogram, Gauge

TRADES_TOTAL = Counter('trades_total', 'Total trades executed', ['status', 'symbol'])
ORDER_LATENCY = Histogram('order_execution_seconds', 'Order execution latency')
ACTIVE_POSITIONS = Gauge('active_positions_total', 'Currently active positions')

# Health check system
class HealthChecker:
    async def check_database(self) -> dict:
        try:
            await self.db.execute("SELECT 1")
            return {"status": "healthy", "latency_ms": 5}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
    
    async def check_hyperliquid_api(self) -> dict:
        # Test API connectivity and latency
        pass
    
    async def check_redis(self) -> dict:
        # Test cache connectivity
        pass
```

## 🚀 DEVELOPMENT WORKFLOW

All development commands are available through the **Makefile**:

```bash
# Setup and installation
make install         # Install dependencies with uv
make clean          # Clean build artifacts and cache

# Development
make run            # Run the bot locally
make run-dev        # Run in development mode
make test           # Run test suite
make test-coverage  # Run tests with coverage report
make lint           # Run code linting
make format         # Format code

# Production
make build          # Build Docker image
make deploy         # Deploy with Docker Compose
make logs           # Show application logs
make restart        # Restart all services

# Database
make db-migrate     # Run database migrations
make db-reset       # Reset database (dev only)

# Quality assurance
make benchmark      # Run performance benchmarks
make security       # Run security checks
```

For detailed commands, see the `Makefile` in the project root.

## 🎯 SUCCESS METRICS & VALIDATION

### Hourly Checkpoints
- **Hour 1**: All components load, dummy data flows, `uv run` works
- **Hour 2**: Database operational, encrypted API storage working
- **Hour 3**: Full Telegram interface, all commands respond
- **Hour 4**: Live testnet connection, real WebSocket data streaming
- **Hour 5**: Risk management prevents invalid trades, position tracking accurate
- **Hour 6**: End-to-end copy trading functional with proper event flow
- **Hour 7**: Metrics collection active, health checks operational
- **Hour 8**: Full test suite passes, production deployment ready

### Performance Targets
- **Order Execution**: <200ms from signal to order placement (p95)
- **WebSocket Processing**: <10ms message handling latency
- **Database Queries**: <5ms for position lookups, <50ms for complex reports
- **Memory Usage**: <512MB steady state, <1GB under load
- **Uptime**: >99.9% with automatic recovery from failures

### Security Validation
- [ ] API keys encrypted with AES-256-GCM + envelope encryption
- [ ] Key rotation working (60-day expiry)
- [ ] Rate limiting active (10 commands/minute per user)
- [ ] Input validation prevents injection attacks
- [ ] Audit logging captures all financial operations
- [ ] No secrets in logs or error messages

### Financial Accuracy
- [ ] Copy ratios calculate correctly within 0.01% tolerance
- [ ] Position synchronization accuracy >99.9%
- [ ] Risk limits enforce properly (no violations in testing)
- [ ] Slippage tracking accurate to 4 decimal places
- [ ] P&L calculations match exchange data

### Final Acceptance Criteria
- [ ] Telegram bot responds to all commands within 2 seconds
- [ ] WebSocket maintains stable connection for >24 hours
- [ ] Copy trading works with multiple leaders simultaneously
- [ ] Risk management prevents account violations
- [ ] Database handles 1000+ trades without performance degradation
- [ ] Error handling prevents system crashes
- [ ] Monitoring dashboards show real-time system health
- [ ] Admin panel provides comprehensive system oversight
- [ ] Builder code integration generates revenue correctly
- [ ] All tests pass including integration and performance benchmarks

## 🚨 RATE LIMITING BEST PRACTICES

### **CRITICAL UNDERSTANDING**

Rate limits are **hard constraints**, not problems to solve. When you hit them:
- **Your code is making too many requests**
- **The exchange is protecting itself** (and you)
- **You need to slow down, not retry faster**
- **User experience suffers if not handled properly**

### **What This Means for Developers**

When rate limits are hit:
1. **Order placement may be delayed** → Users see "processing" longer
2. **Position updates become stale** → Dashboard shows outdated info
3. **WebSocket reconnections slow down** → Real-time data gaps
4. **System health checks fail** → False alarms in monitoring

**Developer Response:**
- **Accept the delay** - Don't try to "work around" rate limits
- **Design for graceful degradation** - Show "Loading..." instead of errors
- **Batch operations when possible** - 1 request for 10 positions vs 10 requests
- **Cache aggressively** - Don't re-fetch data you already have
- **Prioritize critical operations** - Orders > monitoring > discovery

### **Global Rate Limiter Implementation**

Use the implemented global rate limiter with proper tier prioritization:

```python
from src.utils.global_rate_limiter import get_global_rate_limiter, RateLimitTier

global_limiter = get_global_rate_limiter()

# Critical operations (orders, cancellations) - highest priority
await global_limiter.execute_with_rate_limit(
    place_order_func,
    tier=RateLimitTier.CRITICAL
)

# Monitoring operations (position updates, fills) - medium priority
await global_limiter.execute_with_rate_limit(
    get_positions_func,
    tier=RateLimitTier.MONITORING
)

# Discovery operations (market data, meta info) - lowest priority
await global_limiter.execute_with_rate_limit(
    get_market_data_func,
    tier=RateLimitTier.DISCOVERY
)
```

**Capacity Allocation:**
- **Critical**: 40% of rate limit capacity reserved
- **Monitoring**: 30% of rate limit capacity reserved
- **Discovery**: 30% of rate limit capacity (lowest priority)

### **Testing Strategy for Rate Limits**

**Test Categories & Commands:**
```bash
# ✅ Safe - no API calls
make test-unit

# ✅ Safe - rate limit protected
make test-integration-safe

# ⚠️ Careful - hits APIs, may trigger limits
make test-all

# 🚨 WARNING - will hit rate limits! (use sparingly)
make test-integration-aggressive
```

**Test Markers:**
```python
@pytest.mark.unit                    # No API calls
@pytest.mark.integration             # Limited API calls
@pytest.mark.rate_limit_aggressive   # Many API calls - run separately
@pytest.mark.mock_only              # Never hit real APIs
```

**Daily Development Workflow:**
1. **Write unit tests first** - validate logic without API calls
2. **Use integration tests sparingly** - only when needed
3. **Mock API responses** in development
4. **Test against real API once** before committing

### **Smart Retry Strategy**

```python
# ✅ CORRECT: Exponential backoff with jitter
delays = [2, 4, 8, 16, 32]  # seconds
await asyncio.sleep(delays[attempt] + random.uniform(-0.5, 0.5))

# ❌ WRONG: Fixed delays or aggressive retries
await asyncio.sleep(1)    # Too aggressive
await asyncio.sleep(0.1)  # Way too aggressive
```

### **Monitoring Rate Limits**

```python
# Get rate limiter statistics
stats = global_limiter.get_stats()

# Monitor:
# - tokens_available: Remaining capacity
# - pending_requests: Queued operations
# - tier_rejected: Operations blocked by rate limiting
# - capacity_utilization: How much of limit we're using
```

**Key Alerts:**
- Rate limit tier rejection rate > 5%
- Capacity utilization > 80%
- Circuit breaker opening repeatedly
- API 429 errors despite global limiting

### **Production Best Practices**

**Error Handling:**
```python
try:
    result = await global_limiter.execute_with_rate_limit(api_call)
except TimeoutError:
    # Rate limit capacity exhausted
    logger.warning("Rate limit timeout - showing cached data")
    return cached_result
except RateLimitError:
    # 429 from exchange despite our limiting
    logger.error("Exchange rate limit hit - backing off")
    await asyncio.sleep(10)
    raise
```

**DON'T:**
- Ignore rate limits and "hope for the best"
- Use multiple rate limiters that don't coordinate
- Retry 429 errors aggressively (makes it worse)
- Run parallel tests that hit real APIs

**DO:**
- Respect rate limits as hard constraints
- Use global coordination across all components
- Implement exponential backoff with jitter
- Mark aggressive tests and run separately
- Share rate limiting context in tests

## 📝 CLAUDE CODE EXECUTION WORKFLOW

### Phase 1: Project Setup
```bash
# Initial setup commands
make install           # Install dependencies
make test             # Validate current implementation
make run-dev          # Test integration in development mode
```

### Phase 2: Development & Testing
```bash
# Development cycle commands
make test-coverage    # Run tests with coverage
make lint            # Code quality checks
make format          # Code formatting
make run             # Test the complete system
```

### Phase 3: Production Deployment
```bash
# Production readiness commands
make build           # Build Docker image
make deploy          # Deploy with Docker Compose
make logs            # Monitor application logs
```

### Development Guidelines for Claude Code
1. **Always use `make` commands** - Never run raw uv/python commands
2. **Use `make test-unit` for daily development** - Avoid hitting real APIs
3. **Apply global rate limiting** to all API calls with proper tier selection
4. **Test each component in isolation** before integration
5. **Use structured logging** with correlation IDs for debugging
6. **Implement error handling** as you build, not as afterthought
7. **Write tests first** for critical trading logic - use mocks for API calls
8. **Use type hints** throughout for better code reliability
9. **Follow async/await patterns** for all I/O operations
10. **Implement proper database transactions** for consistency
11. **Use connection pooling** for database and Redis
12. **Monitor performance metrics** from the start
13. **Mark aggressive tests** with `@pytest.mark.rate_limit_aggressive`
14. **Cache API responses** to reduce request frequency

### Ready for Claude Code Implementation! 🚀