"""
Enhanced order executor with real Hyperliquid integration and rate limiting.
"""

import asyncio
from typing import Dict, List, Any, Optional, Tuple
from decimal import Decimal, ROUND_DOWN
import structlog
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)
from .rate_limiter import RateLimiter
from src.api import TradingError, RateLimitError

logger = structlog.get_logger()


class OrderExecutionError(Exception):
    """Order execution specific error"""

    pass


class OrderExecutor:
    """
    Enhanced order executor with real Hyperliquid integration and rate limiting.
    """

    def __init__(self, hyperliquid_client, rate_limit_rps: float = 8):
        self.client = hyperliquid_client
        self.rate_limiter = RateLimiter(
            requests_per_second=rate_limit_rps, burst_size=16
        )
        self.pending_orders = {}
        self.execution_stats = {
            "total_orders": 0,
            "successful_orders": 0,
            "failed_orders": 0,
            "average_latency_ms": 0,
            "rate_limited_requests": 0,
            "api_errors": 0,
        }

    async def execute_copy_trade(
        self,
        original_trade: Dict[str, Any],
        copy_ratio: float,
        follower_address: str,
        risk_limits: Dict[str, Any] = None,
    ) -> Dict[str, Any]:
        """Execute a copy trade with optimized performance for <200ms target"""
        start_time = asyncio.get_event_loop().time()

        try:
            # Fast validation - fail fast approach
            if not 0.001 <= copy_ratio <= 1.0:
                raise OrderExecutionError(f"Invalid copy ratio: {copy_ratio}")

            # Pre-compute values to avoid repeated calculations
            original_size = Decimal(str(original_trade["sz"]))
            copy_size = (original_size * Decimal(str(copy_ratio))).quantize(
                Decimal("0.00001"), rounding=ROUND_DOWN
            )

            # Early exit for small sizes
            if copy_size < Decimal("0.001"):
                execution_time_ms = (
                    asyncio.get_event_loop().time() - start_time
                ) * 1000
                return {
                    "status": "skipped",
                    "reason": "Order size too small after copy ratio application",
                    "calculated_size": str(copy_size),
                    "execution_time_ms": execution_time_ms,
                    "original_trade": original_trade,
                }

            # Concurrent risk checking and order preparation
            risk_check_task = None
            if risk_limits:
                risk_check_task = asyncio.create_task(
                    self._async_check_risk_limits(
                        copy_size, original_trade, risk_limits
                    )
                )

            # Pre-build order request while risk check runs
            order_request = {
                "coin": original_trade["coin"],
                "is_buy": original_trade["side"] == "B",
                "sz": str(copy_size),
                "limit_px": original_trade.get("px", original_trade.get("limitPx")),
                "order_type": {"limit": {"tif": "Gtc"}},
                "reduce_only": False,
            }

            # Wait for risk check if it was started
            if risk_check_task:
                risk_check = await risk_check_task
                if not risk_check["allowed"]:
                    execution_time_ms = (
                        asyncio.get_event_loop().time() - start_time
                    ) * 1000
                    return {
                        "status": "risk_rejected",
                        "reason": risk_check["reason"],
                        "calculated_size": str(copy_size),
                        "execution_time_ms": execution_time_ms,
                        "original_trade": original_trade,
                    }

            # Optimized logging - defer to avoid blocking
            asyncio.create_task(
                self._async_log_execution(
                    original_size, copy_size, copy_ratio, original_trade
                )
            )

            # Fast rate limiting check - non-blocking when possible
            rate_limit_start = asyncio.get_event_loop().time()
            if not await self.rate_limiter.acquire(1):
                # Only wait if we don't have tokens
                await self.rate_limiter.wait_for_tokens(1)
            rate_limit_time = (
                asyncio.get_event_loop().time() - rate_limit_start
            ) * 1000

            # Execute order with optimized retry logic
            order_start = asyncio.get_event_loop().time()
            result = await self._execute_order_with_fast_retry(order_request)
            order_time = (asyncio.get_event_loop().time() - order_start) * 1000

            # Check if we got an API error response
            if result.get("status") == "error":
                execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
                self._update_execution_stats(execution_time_ms, success=False)

                return {
                    "status": "failed",
                    "error": result.get("error_msg", "API error"),
                    "execution_time_ms": execution_time_ms,
                    "rate_limit_time_ms": rate_limit_time,
                    "order_time_ms": order_time,
                    "original_trade": original_trade,
                    "result": result,
                }

            # Async order tracking (don't wait for it)
            if result.get("status") == "ok":
                asyncio.create_task(
                    self._async_track_order(
                        result, original_trade, copy_size, follower_address, start_time
                    )
                )

            # Update stats
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=True)

            return {
                "status": "success",
                "order_id": self._extract_order_id(result),
                "executed_size": str(copy_size),
                "execution_time_ms": execution_time_ms,
                "rate_limit_time_ms": rate_limit_time,
                "order_time_ms": order_time,
                "original_trade": original_trade,
                "result": result,
            }

        except TradingError as e:
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=False)
            self.execution_stats["api_errors"] += 1

            logger.error(
                "Copy trade execution failed (API error)",
                error=str(e),
                correlation_id=getattr(e, "correlation_id", None),
                original_trade=original_trade,
                copy_ratio=copy_ratio,
            )

            return {
                "status": "api_error",
                "error": str(e),
                "error_type": "TradingError",
                "correlation_id": getattr(e, "correlation_id", None),
                "execution_time_ms": execution_time_ms,
                "original_trade": original_trade,
            }

        except Exception as e:
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=False)

            logger.error(
                "Copy trade execution failed (system error)",
                error=str(e),
                error_type=type(e).__name__,
                original_trade=original_trade,
                copy_ratio=copy_ratio,
            )

            return {
                "status": "system_error",
                "error": str(e),
                "error_type": type(e).__name__,
                "execution_time_ms": execution_time_ms,
                "original_trade": original_trade,
            }

    def _check_risk_limits(
        self,
        copy_size: Decimal,
        original_trade: Dict[str, Any],
        risk_limits: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Check if trade passes risk limits"""

        # Check maximum position size
        max_position_size = Decimal(str(risk_limits.get("max_position_size", "1000")))
        if copy_size > max_position_size:
            return {
                "allowed": False,
                "reason": f"Position size {copy_size} exceeds limit {max_position_size}",
            }

        # Check if asset is allowed (if whitelist provided)
        allowed_assets = risk_limits.get("allowed_assets")
        if allowed_assets and original_trade["coin"] not in allowed_assets:
            return {
                "allowed": False,
                "reason": f"Asset {original_trade['coin']} not in allowed list",
            }

        # Check blacklisted assets
        blacklisted_assets = risk_limits.get("blacklisted_assets", [])
        if original_trade["coin"] in blacklisted_assets:
            return {
                "allowed": False,
                "reason": f"Asset {original_trade['coin']} is blacklisted",
            }

        return {"allowed": True, "reason": "All risk checks passed"}

    def _extract_order_id(self, result: Dict[str, Any]) -> Optional[int]:
        """Extract order ID from API response"""
        try:
            if result.get("status") == "ok":
                data = result.get("response", {}).get("data", {})
                statuses = data.get("statuses", [])

                if statuses and "resting" in statuses[0]:
                    return statuses[0]["resting"].get("oid")
                elif statuses and "filled" in statuses[0]:
                    return statuses[0]["filled"].get("oid")

        except Exception as e:
            logger.warning("Failed to extract order ID", error=str(e))

        return None

    @retry(
        stop=stop_after_attempt(5),  # More retries for rate limit errors
        wait=wait_exponential(multiplier=1, min=2, max=30),  # Longer max wait
        retry=retry_if_exception_type((ConnectionError, TimeoutError, TradingError, RateLimitError)),
    )
    async def _execute_order_with_retry(
        self, order_request: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute order with automatic retry on transient failures"""

        # Additional rate limiting before each retry
        if hasattr(self, "_retry_attempt"):
            self._retry_attempt += 1
            await self.rate_limiter.wait_for_tokens(1)
        else:
            self._retry_attempt = 1

        try:
            result = await self.client.place_order(order_request)

            if result.get("status") == "ok":
                return result
            else:
                error_msg = self._extract_detailed_error(result) if result else "No response from trading API"
                raise TradingError(f"Order execution failed: {error_msg}")

        except RateLimitError as e:
            # Handle rate limit errors with specific backoff
            attempt = getattr(self, "_retry_attempt", 1)
            logger.warning(
                "Rate limit hit during order execution",
                attempt=attempt,
                retry_after=e.retry_after,
                error=str(e),
            )

            # If server provided retry_after, respect it
            if e.retry_after and attempt < 5:  # Max 5 retries
                await asyncio.sleep(min(e.retry_after, 60))  # Cap at 60 seconds

            raise
        except Exception as e:
            logger.warning(
                "Order execution attempt failed",
                attempt=getattr(self, "_retry_attempt", 1),
                error=str(e),
                error_type=type(e).__name__,
            )
            raise

        finally:
            # Reset attempt counter on success
            if hasattr(self, "_retry_attempt"):
                delattr(self, "_retry_attempt")

    async def _execute_order_with_fast_retry(
        self, order_request: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Optimized order execution with faster retry logic and 429 handling"""
        max_attempts = 3  # Increased for rate limit retries
        attempt = 0

        while attempt < max_attempts:
            try:
                result = await asyncio.wait_for(
                    self.client.place_order(order_request),
                    timeout=5.0,  # 5 second timeout per attempt
                )

                if result.get("status") == "ok":
                    return result
                else:
                    # Handle API error responses
                    if result.get("status") == "error":
                        # This is an API error response, not a system error
                        data = result.get("data", {})
                        statuses = data.get("statuses", [])
                        error_msg = "API error"
                        if statuses and "error" in statuses[0]:
                            error_msg = statuses[0]["error"]
                        elif statuses and statuses[0].get("status") == "failed":
                            error_msg = statuses[0].get("error", "Order failed")

                        # Return API error result that will be handled appropriately
                        return {
                            "status": "error",
                            "data": result.get("data", {}),
                            "error_msg": error_msg
                        }
                    else:
                        error_msg = self._extract_detailed_error(result) if result else "No response from trading API"
                        if attempt == max_attempts - 1:  # Last attempt
                            raise TradingError(f"Order execution failed after {max_attempts} attempts: {error_msg}")

            except RateLimitError as e:
                logger.warning(
                    "Rate limit hit during fast retry",
                    attempt=attempt + 1,
                    retry_after=e.retry_after,
                )
                if attempt == max_attempts - 1:
                    raise

                # Use server retry_after or exponential backoff
                if e.retry_after:
                    await asyncio.sleep(min(e.retry_after, 30))  # Cap at 30s for fast retry
                else:
                    await asyncio.sleep(1.0 * (2**attempt))  # Exponential backoff

            except asyncio.TimeoutError:
                if attempt == max_attempts - 1:
                    raise TradingError("Order execution timeout")
            except Exception:
                if attempt == max_attempts - 1:
                    raise

            attempt += 1
            # Fast exponential backoff for non-rate-limit errors
            if attempt < max_attempts:
                await asyncio.sleep(0.1 * (2**attempt))

        raise TradingError("Order execution failed after retries")

    async def _async_check_risk_limits(
        self,
        copy_size: Decimal,
        original_trade: Dict[str, Any],
        risk_limits: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Async version of risk limit checking"""
        # Run in executor to avoid blocking
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self._check_risk_limits, copy_size, original_trade, risk_limits
        )

    async def _async_log_execution(
        self,
        original_size: Decimal,
        copy_size: Decimal,
        copy_ratio: float,
        original_trade: Dict[str, Any],
    ):
        """Async logging to avoid blocking main execution"""
        logger.info(
            "Executing copy trade",
            original_size=str(original_size),
            copy_size=str(copy_size),
            copy_ratio=copy_ratio,
            coin=original_trade["coin"],
            side=original_trade["side"],
        )

    async def _async_track_order(
        self,
        result: Dict[str, Any],
        original_trade: Dict[str, Any],
        copy_size: Decimal,
        follower_address: str,
        start_time: float,
    ):
        """Async order tracking"""
        try:
            order_data = result.get("response", {}).get("data", {})
            statuses = order_data.get("statuses", [])

            if statuses and "resting" in statuses[0]:
                order_id = statuses[0]["resting"].get("oid")
                if order_id:
                    self.pending_orders[order_id] = {
                        "order_id": order_id,
                        "coin": original_trade["coin"],
                        "size": str(copy_size),
                        "side": original_trade["side"],
                        "follower_address": follower_address,
                        "created_at": start_time,
                    }
        except Exception as e:
            logger.warning("Failed to track order", error=str(e))

    async def _async_update_stats(self, execution_time_ms: float, success: bool):
        """Async stats update"""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, self._update_execution_stats, execution_time_ms, success
        )

    async def cancel_order(self, order_id: int, coin: str) -> Dict[str, Any]:
        """Cancel an existing order with rate limiting"""
        try:
            # Wait for rate limit
            await self.rate_limiter.wait_for_tokens(1)

            result = await self.client.cancel_order(order_id, coin)

            if order_id in self.pending_orders:
                del self.pending_orders[order_id]

            logger.info("Order cancelled", order_id=order_id, coin=coin)
            return result

        except Exception as e:
            logger.error("Order cancellation failed", order_id=order_id, error=str(e))
            raise OrderExecutionError(f"Cancel failed: {str(e)}")

    async def cancel_all_orders(self, user_address: str) -> Dict[str, Any]:
        """Cancel all open orders for a user"""
        try:
            # Get open orders
            await self.rate_limiter.wait_for_tokens(1)
            open_orders = await self.client.get_open_orders(user_address)

            cancelled_count = 0
            errors = []

            for order in open_orders:
                try:
                    await self.cancel_order(order["oid"], order["coin"])
                    cancelled_count += 1
                except Exception as e:
                    errors.append(f"Failed to cancel order {order['oid']}: {str(e)}")

            return {
                "cancelled_count": cancelled_count,
                "total_orders": len(open_orders),
                "errors": errors,
            }

        except Exception as e:
            logger.error("Cancel all orders failed", user=user_address, error=str(e))
            raise OrderExecutionError(f"Cancel all failed: {str(e)}")

    async def get_pending_orders(self) -> Dict[str, Any]:
        """Get current pending orders"""
        return {
            "count": len(self.pending_orders),
            "orders": list(self.pending_orders.values()),
        }

    def _update_execution_stats(self, execution_time_ms: float, success: bool):
        """Update execution statistics"""
        self.execution_stats["total_orders"] += 1

        if success:
            self.execution_stats["successful_orders"] += 1
        else:
            self.execution_stats["failed_orders"] += 1

        # Update running average latency
        current_avg = self.execution_stats["average_latency_ms"]
        total_orders = self.execution_stats["total_orders"]

        self.execution_stats["average_latency_ms"] = (
            current_avg * (total_orders - 1) + execution_time_ms
        ) / total_orders

    def get_execution_stats(self) -> Dict[str, Any]:
        """Get execution performance statistics"""
        stats = self.execution_stats.copy()

        if stats["total_orders"] > 0:
            stats["success_rate"] = stats["successful_orders"] / stats["total_orders"]
            # Calculate average execution time from total if available
            if "total_execution_time_ms" in stats:
                stats["average_execution_time_ms"] = stats["total_execution_time_ms"] / stats["total_orders"]
            else:
                stats["average_execution_time_ms"] = stats.get("average_latency_ms", 0)
        else:
            stats["success_rate"] = 0.0
            stats["average_execution_time_ms"] = 0

        # Add rate limiter stats
        stats["rate_limiter"] = self.rate_limiter.get_status()

        return stats

    async def batch_execute_trades(
        self, trades: List[Dict[str, Any]], max_concurrent: int = 3
    ) -> List[Dict[str, Any]]:
        """Execute multiple copy trades with concurrency control and risk validation"""

        # Create semaphore to limit concurrent executions
        semaphore = asyncio.Semaphore(max_concurrent)

        async def execute_with_semaphore(trade_data):
            async with semaphore:
                # Pre-validate trade before execution
                risk_limits = trade_data.get("risk_limits", {})
                original_trade = trade_data["original_trade"]

                # Validate the trade first
                is_valid, error_msg = self._validate_trade(original_trade, risk_limits)
                if not is_valid:
                    return {
                        "status": "risk_rejected",
                        "error": error_msg,
                        "original_trade": original_trade,
                        "user_id": trade_data.get("user_id")
                    }

                # Execute if validation passes
                return await self.execute_copy_trade(
                    original_trade,
                    trade_data["copy_ratio"],
                    trade_data["follower_address"],
                    risk_limits,
                )

        # Create tasks
        tasks = []
        for trade_data in trades:
            task = asyncio.create_task(execute_with_semaphore(trade_data))
            tasks.append(task)

        # Wait for all tasks
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results and handle exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append(
                    {
                        "status": "system_error",
                        "error": str(result),
                        "error_type": type(result).__name__,
                        "trade_index": i,
                    }
                )
            else:
                processed_results.append(result)

        return processed_results

    async def execute_single_order(self, order_data: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a single order with comprehensive error handling"""
        start_time = asyncio.get_event_loop().time()

        try:
            # Wait for rate limit
            await self.rate_limiter.wait_for_tokens(1)

            # Execute the order
            result = await self.client.place_order(order_data)

            # Process result
            if result.get("status") == "ok":
                # Extract order ID from successful response
                order_id = None
                data = result.get("data", {})
                statuses = data.get("statuses", [])
                if statuses:
                    status_obj = statuses[0]
                    if "orderId" in status_obj:
                        order_id = status_obj["orderId"]
                    elif "status" in status_obj and status_obj["status"] == "success":
                        order_id = status_obj.get("orderId")

                execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
                self._update_execution_stats(execution_time_ms, success=True)

                return {
                    "status": "success",
                    "order_id": order_id,
                    "execution_time_ms": execution_time_ms,
                    "result": result
                }
            else:
                # Handle API failures
                error_msg = "Unknown API error"
                data = result.get("data", {})
                statuses = data.get("statuses", [])
                if statuses and "error" in statuses[0]:
                    error_msg = statuses[0]["error"]
                elif statuses and "status" in statuses[0] and statuses[0]["status"] == "failed":
                    error_msg = statuses[0].get("error", "Order failed")

                execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
                self._update_execution_stats(execution_time_ms, success=False)

                return {
                    "status": "failed",
                    "error": error_msg,
                    "execution_time_ms": execution_time_ms,
                    "result": result
                }

        except Exception as e:
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=False)

            logger.error(
                "Single order execution failed",
                error=str(e),
                error_type=type(e).__name__,
                order_data=order_data
            )

            return {
                "status": "system_error",
                "error": str(e),
                "error_type": type(e).__name__,
                "execution_time_ms": execution_time_ms
            }

    def _calculate_copy_size(self, original_size: str, copy_ratio: float) -> str:
        """Calculate copy size with proper precision handling"""
        try:
            original_decimal = Decimal(str(original_size))
            ratio_decimal = Decimal(str(copy_ratio))

            copy_size = original_decimal * ratio_decimal

            # Round to 5 decimal places (standard for crypto)
            copy_size = copy_size.quantize(Decimal("0.00001"), rounding=ROUND_DOWN)

            # Convert to string and normalize format
            result = str(copy_size)
            if '.' in result:
                # Remove trailing zeros but keep at least one decimal place if it was an integer result
                result = result.rstrip('0')
                if result.endswith('.'):
                    result += '0'  # Keep one decimal place for integers like "1.0"
            return result
        except Exception as e:
            logger.error("Error calculating copy size", error=str(e))
            return "0.0"

    def _prepare_copy_order(self, original_trade: Dict[str, Any], copy_ratio: float, follower_address: str) -> Dict[str, Any]:
        """Prepare a copy order from original trade data"""
        try:
            # Calculate copy size
            copy_size = self._calculate_copy_size(original_trade["sz"], copy_ratio)

            copy_order = {
                "coin": original_trade["coin"],
                "side": original_trade["side"],
                "sz": copy_size,
                "px": original_trade.get("px", original_trade.get("limitPx")),
                "user": follower_address
            }

            # Validate required fields
            if not copy_order["coin"] or not copy_order["px"] or not copy_order["sz"]:
                raise ValueError("Missing required order fields")

            return copy_order
        except Exception as e:
            logger.error("Error preparing copy order", error=str(e))
            raise OrderExecutionError(f"Failed to prepare copy order: {str(e)}")

    async def get_order_status(
        self, order_id: int, user_address: str
    ) -> Dict[str, Any]:
        """Get status of a specific order"""
        try:
            # Wait for rate limit
            await self.rate_limiter.wait_for_tokens(1)

            # Get user's open orders to check if order is still active
            open_orders = await self.client.get_open_orders(user_address)

            for order in open_orders:
                if order["oid"] == order_id:
                    return {"status": "open", "order": order}

            # If not in open orders, get fills to see if it was executed
            fills = await self.client.get_fills(user_address)

            for fill in fills:
                if fill.get("oid") == order_id:
                    return {"status": "filled", "fill": fill}

            return {
                "status": "unknown",
                "message": "Order not found in open orders or recent fills",
            }

        except Exception as e:
            logger.error("Failed to get order status", order_id=order_id, error=str(e))
            return {"status": "error", "error": str(e)}

    def _validate_trade(
        self, trade_data: Dict[str, Any], risk_limits: Dict[str, Any]
    ) -> Tuple[bool, Optional[str]]:
        """Validate trade against risk limits"""
        try:
            # Check required fields
            coin = trade_data.get("coin")
            if not coin:
                return False, "Missing required field: coin"

            side = trade_data.get("side")
            if not side:
                return False, "Missing required field: side"

            if side not in ["B", "A", "S"]:  # Buy, Ask (Sell), Sell
                return False, "Invalid side. Must be 'B' (buy) or 'S'/'A' (sell)"

            sz = trade_data.get("sz")
            if not sz:
                return False, "Missing required field: sz"

            px = trade_data.get("px")
            if not px:
                return False, "Missing required field: px"

            # Check blacklisted assets first
            blacklisted_assets = risk_limits.get("blacklisted_assets", [])
            if coin in blacklisted_assets:
                return False, f"Asset {coin} is blacklisted"

            # Check if asset is allowed
            allowed_assets = risk_limits.get("allowed_assets", [])
            if allowed_assets and coin not in allowed_assets:
                return False, f"Asset {coin} not allowed. Allowed assets: {allowed_assets}"

            # Check position size limit
            size = float(sz)
            max_position_size = float(
                risk_limits.get("max_position_size", float("inf"))
            )
            if size > max_position_size:
                return False, f"Position size {size} exceeds maximum allowed {max_position_size}"

            # Check minimum size
            if size <= 0:
                return False, f"Position size must be positive, got: {size}"

            # Check price validity
            price = float(px)
            if price <= 0:
                return False, f"Price must be positive, got: {price}"

            return True, None

        except (ValueError, TypeError) as e:
            return False, f"Validation error: {str(e)}"

    async def performance_benchmark(self, iterations: int = 100) -> Dict[str, Any]:
        """Run performance benchmark to test execution speed"""
        from unittest.mock import AsyncMock

        # Create mock trade for benchmarking
        mock_trade = {
            "coin": "BTC",
            "side": "B",
            "sz": "0.1",
            "px": "50000",
            "timestamp": "2025-09-15T10:00:00Z",
        }

        # Mock client for benchmarking
        original_client = self.client
        mock_client = AsyncMock()
        mock_client.place_order.return_value = {
            "status": "ok",
            "response": {"data": {"statuses": [{"resting": {"oid": 12345}}]}},
        }
        self.client = mock_client

        try:
            execution_times = []
            start_time = asyncio.get_event_loop().time()

            for i in range(iterations):
                iter_start = asyncio.get_event_loop().time()

                result = await self.execute_copy_trade(
                    original_trade=mock_trade,
                    copy_ratio=0.5,
                    follower_address="0x123456789abcdef",
                )

                iter_time = (asyncio.get_event_loop().time() - iter_start) * 1000
                execution_times.append(iter_time)

                if result.get("status") != "success":
                    logger.warning(
                        "Benchmark iteration failed", iteration=i, result=result
                    )

            total_time = (asyncio.get_event_loop().time() - start_time) * 1000

            # Calculate statistics
            avg_time = sum(execution_times) / len(execution_times)
            min_time = min(execution_times)
            max_time = max(execution_times)

            # Calculate percentiles
            sorted_times = sorted(execution_times)
            p50 = sorted_times[int(len(sorted_times) * 0.5)]
            p95 = sorted_times[int(len(sorted_times) * 0.95)]
            p99 = sorted_times[int(len(sorted_times) * 0.99)]

            under_200ms = sum(1 for t in execution_times if t < 200)
            success_rate = under_200ms / iterations

            return {
                "iterations": iterations,
                "total_time_ms": total_time,
                "average_time_ms": avg_time,
                "min_time_ms": min_time,
                "max_time_ms": max_time,
                "p50_ms": p50,
                "p95_ms": p95,
                "p99_ms": p99,
                "under_200ms_count": under_200ms,
                "under_200ms_rate": success_rate,
                "target_met": p95 < 200,  # 95% under 200ms target
                "execution_times": execution_times[:10],  # First 10 for inspection
            }

        finally:
            # Restore original client
            self.client = original_client

    def _extract_detailed_error(self, result: Dict[str, Any]) -> str:
        """Extract detailed error message from trading API response"""
        if not result:
            return "Empty response from trading API"

        # Check for specific Hyperliquid error patterns
        if "error" in result:
            return f"Trading error: {result['error']}"

        if "response" in result:
            response = result["response"]
            if isinstance(response, dict):
                if "error" in response:
                    return f"API error: {response['error']}"
                if "message" in response:
                    return f"API message: {response['message']}"
                if "statuses" in response:
                    # Check order statuses for specific error details
                    statuses = response["statuses"]
                    if isinstance(statuses, list) and statuses:
                        for status in statuses:
                            if "error" in status:
                                return f"Order status error: {status['error']}"
            else:
                return f"API response: {response}"

        # Check for status field
        if "status" in result and result["status"] != "ok":
            status = result["status"]
            return f"Request failed with status: {status}"

        # Fallback with full result for debugging
        return f"Trading API error: {str(result)}"
