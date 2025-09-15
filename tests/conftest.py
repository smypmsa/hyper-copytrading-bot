"""
Shared pytest fixtures and configuration for all tests.
"""

import pytest
import asyncio
import os
import sys
import tempfile
from dotenv import load_dotenv
from tests.utils.api_test_helpers import APITestSession

# Add project root to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.api import HyperliquidClient
from src.trading.order_executor import OrderExecutor
from src.trading.websocket_manager import WebSocketManager
from src.trading.position_tracker import PositionTracker
from src.database.manager import DatabaseManager
from src.risk.engine import RiskEngine
from src.monitoring.health import HealthChecker

# Load environment variables
load_dotenv()


# Test configuration fixtures
@pytest.fixture
def encryption_key():
    """Provide test encryption key"""
    key = "dGVzdF9lbmNyeXB0aW9uX2tleV8zMl9ieXRlc19sb25n"
    os.environ["ENCRYPTION_KEY"] = key
    return key


@pytest.fixture
def temp_database():
    """Create temporary database for testing"""
    temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    temp_db.close()
    yield temp_db.name
    os.unlink(temp_db.name)


@pytest.fixture
def test_config(encryption_key, temp_database):
    """Standard test configuration"""
    return {
        "testnet": True,
        "database_path": temp_database,
        "hyperliquid_api_key": "test_api_key",
        "hyperliquid_secret_key": "test_secret_key",
        "websocket_url": "wss://api.hyperliquid-testnet.xyz/ws",
        "rate_limit_rps": 8,
        "max_concurrent_trades": 5,
        "telegram_bot_token": None,
        "encryption_key": encryption_key,
    }


# Component fixtures - Real components only
@pytest.fixture
def hyperliquid_client():
    """Real HyperliquidClient for testing"""
    return HyperliquidClient(testnet=True)

@pytest.fixture
def hyperliquid_client_with_keys():
    """Real HyperliquidClient with test keys"""
    from eth_account import Account
    test_account = Account.create()
    return HyperliquidClient(
        api_key="test_key",
        private_key=test_account.key.hex(),
        testnet=True,
    )

@pytest.fixture
async def api_test_session():
    """API test session with rate limiting for integration tests"""
    async with APITestSession() as session:
        yield session

@pytest.fixture
def order_executor(hyperliquid_client):
    """OrderExecutor with real client"""
    return OrderExecutor(hyperliquid_client, rate_limit_rps=5)

@pytest.fixture
def websocket_manager():
    """WebSocketManager for testing"""
    return WebSocketManager("wss://api.hyperliquid-testnet.xyz/ws")

@pytest.fixture
def test_websocket_manager():
    """WebSocketManager for unit testing (non-connecting)"""
    return WebSocketManager("wss://test-websocket.example.com")

@pytest.fixture
def position_tracker(hyperliquid_client):
    """PositionTracker with real client"""
    return PositionTracker(hyperliquid_client)


@pytest.fixture
async def database_manager(encryption_key, temp_database):
    """DatabaseManager with temporary database"""
    db = DatabaseManager(db_path=temp_database)
    await db.initialize()
    yield db
    await db.close()


@pytest.fixture
def risk_engine():
    """RiskEngine with test configuration"""
    return RiskEngine()


@pytest.fixture
def health_checker():
    """HealthChecker for testing"""
    return HealthChecker()


# Test data fixtures
@pytest.fixture
def sample_trade_data():
    """Sample trade data for testing"""
    return {
        "coin": "BTC",
        "side": "B",  # Buy
        "sz": "0.1",
        "px": "50000",
        "timestamp": "2025-09-15T10:00:00Z",
    }


@pytest.fixture
def sample_leader_trade():
    """Sample leader trade event"""
    return {
        "user": "0xleader1234567890abcdef1234567890abcdef12",
        "data": {
            "fills": [
                {
                    "coin": "BTC",
                    "dir": "B",
                    "sz": "1.0",
                    "px": "45000.0",
                    "time": "2025-09-15T10:00:00Z",
                }
            ]
        },
    }


@pytest.fixture
def sample_users():
    """Sample user data for testing"""
    return [
        {
            "telegram_id": 12345,
            "username": "test_user_1",
            "wallet_address": "0x1234567890abcdef1234567890abcdef12345678",
            "api_key": "test_api_key_1",
            "secret_key": "test_secret_key_1",
        },
        {
            "telegram_id": 12346,
            "username": "test_user_2",
            "wallet_address": "0x2234567890abcdef1234567890abcdef12345678",
            "api_key": "test_api_key_2",
            "secret_key": "test_secret_key_2",
        },
    ]


# Test utilities
class AsyncContextManager:
    """Helper for async context manager testing"""

    def __init__(self, async_func):
        self.async_func = async_func

    async def __aenter__(self):
        return await self.async_func()

    async def __aexcept__(self, exc_type, exc_val, exc_tb):
        pass


# Pytest configuration
def pytest_configure(config):
    """Configure pytest markers"""
    config.addinivalue_line("markers", "unit: mark test as a unit test")
    config.addinivalue_line("markers", "integration: mark test as an integration test")
    config.addinivalue_line("markers", "e2e: mark test as an end-to-end test")
    config.addinivalue_line("markers", "slow: mark test as slow running")
    config.addinivalue_line("markers", "api_call: mark test as making real API calls")
    config.addinivalue_line("markers", "rate_limit_aggressive: mark test as making many API calls")


def pytest_collection_modifyitems(config, items):
    """Automatically mark tests based on their location and patterns"""
    for item in items:
        # Mark tests based on directory
        if "unit" in str(item.fspath):
            item.add_marker(pytest.mark.unit)
        elif "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)
        elif "e2e" in str(item.fspath):
            item.add_marker(pytest.mark.e2e)

        # Mark async tests
        if asyncio.iscoroutinefunction(item.function):
            item.add_marker(pytest.mark.asyncio)

        # Mark API-calling tests
        if "with_api_rate_limiting" in str(item.function) or "api_call" in item.name:
            item.add_marker(pytest.mark.api_call)

        # Mark aggressive rate limit tests
        if "aggressive" in item.name or "concurrent" in item.name:
            item.add_marker(pytest.mark.rate_limit_aggressive)


def pytest_addoption(parser):
    """Add custom command line options"""
    parser.addoption(
        "--run-aggressive",
        action="store_true",
        default=False,
        help="Run aggressive rate limit tests (not recommended for CI)"
    )


# Skip conditions
def pytest_runtest_setup(item):
    """Setup conditions for test execution"""
    # Skip aggressive rate limit tests by default unless explicitly run
    if "rate_limit_aggressive" in item.keywords:
        if not item.config.getoption("--run-aggressive", default=False):
            pytest.skip("Aggressive rate limit tests skipped (use --run-aggressive to enable)")

    # Skip integration tests if no network connectivity test passes
    if "integration" in item.keywords and "api_call" in item.keywords:
        # Allow integration tests to run against testnet by default
        pass

    # Skip E2E tests if specifically marked as requiring credentials
    if "e2e" in item.keywords and "real_credentials" in item.keywords:
        api_key = os.getenv("HYPERLIQUID_API_KEY")
        if not api_key or api_key == "test_key":
            pytest.skip("E2E test requires real API credentials")