# API Test Rate Limiting Utilities

This package provides intelligent rate limiting and retry logic for API tests to handle 429 (Too Many Requests) errors gracefully.

## Features

- **Exponential Backoff**: Automatically retries with increasing delays
- **Jitter**: Randomizes retry delays to avoid thundering herd effects
- **Session Management**: Coordinates multiple API calls with global rate limiting
- **Statistics**: Tracks retry attempts and success rates
- **Configurable**: Flexible retry policies for different test scenarios

## Usage

### 1. Simple Decorator Approach

Use the `@with_api_rate_limiting` decorator for individual test methods:

```python
from tests.utils.api_test_helpers import with_api_rate_limiting

class TestAPI:
    @pytest.mark.asyncio
    @with_api_rate_limiting
    async def test_get_meta_info(self, client):
        # This will automatically retry on 429 errors
        result = await client.get_meta_info()
        assert result is not None
```

### 2. Custom Retry Configuration

For more control over retry behavior:

```python
from tests.utils.api_test_helpers import with_rate_limit_retry

@with_rate_limit_retry(max_retries=5, base_delay=2.0, max_delay=60.0)
async def test_aggressive_retry():
    return await client.get_meta_info()
```

### 3. Session-Based Rate Limiting

For tests making multiple API calls, use `APITestSession`:

```python
from tests.utils.api_test_helpers import APITestSession

async def test_multiple_calls():
    async with APITestSession(global_delay=1.0) as session:
        # Calls are automatically spaced 1 second apart
        result1 = await session.call_api(
            client.get_meta_info,
            test_name="get_meta_info"
        )

        result2 = await session.call_api(
            client.get_user_state,
            "0x123...",
            test_name="get_user_state"
        )
```

### 4. Batch Operations

For coordinated batch testing:

```python
async def test_batch_calls():
    async with APITestSession(global_delay=0.5) as session:
        tasks = []
        for i, address in enumerate(test_addresses):
            task = session.call_api(
                client.get_user_state,
                address,
                test_name=f"batch_call_{i}"
            )
            tasks.append(task)

        results = await asyncio.gather(*tasks, return_exceptions=True)
```

## Configuration Options

### RateLimitHandler Parameters

- `max_retries`: Maximum number of retry attempts (default: 3)
- `base_delay`: Base delay in seconds for exponential backoff (default: 1.0)
- `max_delay`: Maximum delay between retries (default: 30.0)
- `jitter`: Whether to add random jitter to delays (default: True)

### APITestSession Parameters

- `global_delay`: Minimum time between API calls in seconds (default: 0.5)

## How It Works

### Exponential Backoff

The retry delay follows this formula:
```
delay = min(base_delay * (2 ^ attempt), max_delay)
```

With jitter, the actual delay is:
```
actual_delay = delay ± (delay * 0.25)
```

### Error Handling

- **429 Errors**: Automatically retried with exponential backoff
- **Other ClientErrors**: Raised immediately (no retry)
- **Other Exceptions**: Raised immediately (no retry)

### Statistics Collection

The system tracks:
- Total tests that required retries
- Retry counts per test
- Total retry attempts across all tests

## Best Practices

### 1. Choose Appropriate Retry Policies

```python
# For critical tests that must succeed
@with_rate_limit_retry(max_retries=5, base_delay=2.0)

# For exploratory tests where failure is acceptable
@with_rate_limit_retry(max_retries=2, base_delay=1.0)

# For integration tests
@with_rate_limit_retry(max_retries=3, base_delay=1.5, max_delay=45.0)
```

### 2. Use Sessions for Multiple Calls

```python
# Good - coordinated rate limiting
async with APITestSession(global_delay=1.0) as session:
    for i in range(10):
        await session.call_api(client.some_method, test_name=f"call_{i}")

# Bad - might overwhelm API
for i in range(10):
    await client.some_method()  # No rate limiting
```

### 3. Meaningful Test Names

```python
# Good - helps with debugging
await session.call_api(
    client.get_user_state,
    user_address,
    test_name="test_active_user_portfolio"
)

# Less helpful
await session.call_api(client.get_user_state, user_address)
```

### 4. Handle Expected Failures

```python
async def test_api_with_potential_limits():
    try:
        async with APITestSession() as session:
            result = await session.call_api(client.get_data)
            assert result is not None
    except ClientError as e:
        if "429" in str(e):
            pytest.skip("Rate limited - expected for high-volume tests")
        raise
```

## Integration with Existing Tests

To migrate existing tests:

### Before
```python
async def test_api_call(self, client):
    result = await client.get_meta_info()
    assert result is not None
```

### After
```python
@with_api_rate_limiting
async def test_api_call(self, client):
    result = await client.get_meta_info()
    assert result is not None
```

## Running Rate-Limited Tests

```bash
# Run with verbose output to see retry behavior
pytest tests/unit/api/ -v -s

# Run integration tests that expect rate limiting
pytest tests/integration/ -m "integration" -v -s

# Skip tests that commonly hit rate limits
pytest tests/unit/api/ -m "not rate_limited"
```

## Monitoring and Debugging

The system provides detailed logging:

```
2025-09-15 09:43:06 [debug] API call attempt - attempt=1 max_attempts=4 test_name=get_meta_info
2025-09-15 09:43:06 [warning] Rate limit hit, retrying - attempt=1 delay_seconds=1.2 test_name=get_meta_info
2025-09-15 09:43:08 [debug] API call succeeded - attempt=2 test_name=get_meta_info
```

Session statistics are reported at the end:
```
2025-09-15 09:43:10 [info] API test session completed - total_tests_retried=3 total_retries=5
```