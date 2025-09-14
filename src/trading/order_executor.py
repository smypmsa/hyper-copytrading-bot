"""
Enhanced order executor with real Hyperliquid integration and rate limiting.
"""
import asyncio
from typing import Dict, List, Any, Optional
from decimal import Decimal, ROUND_DOWN
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from .rate_limiter import RateLimiter
from ..api.hyperliquid_client import TradingError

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
        self.rate_limiter = RateLimiter(requests_per_second=rate_limit_rps, burst_size=16)
        self.pending_orders = {}
        self.execution_stats = {
            "total_orders": 0,
            "successful_orders": 0,
            "failed_orders": 0,
            "average_latency_ms": 0,
            "rate_limited_requests": 0,
            "api_errors": 0
        }

    async def execute_copy_trade(self, original_trade: Dict[str, Any],
                               copy_ratio: float,
                               follower_address: str,
                               risk_limits: Dict[str, Any] = None) -> Dict[str, Any]:
        """Execute a copy trade with enhanced error handling and rate limiting"""
        start_time = asyncio.get_event_loop().time()

        try:
            # Validate copy ratio
            if not 0.001 <= copy_ratio <= 1.0:
                raise OrderExecutionError(f"Invalid copy ratio: {copy_ratio}")

            # Calculate position size based on copy ratio
            original_size = Decimal(str(original_trade["sz"]))
            copy_size = original_size * Decimal(str(copy_ratio))

            # Round down to avoid over-sizing
            copy_size = copy_size.quantize(Decimal('0.00001'), rounding=ROUND_DOWN)

            # Check minimum order size
            if copy_size < Decimal('0.001'):
                return {
                    "status": "skipped",
                    "reason": "Order size too small after copy ratio application",
                    "calculated_size": str(copy_size),
                    "original_trade": original_trade
                }

            # Apply risk limits if provided
            if risk_limits:
                risk_check = self._check_risk_limits(copy_size, original_trade, risk_limits)
                if not risk_check["allowed"]:
                    return {
                        "status": "risk_rejected",
                        "reason": risk_check["reason"],
                        "calculated_size": str(copy_size),
                        "original_trade": original_trade
                    }

            # Build order request
            order_request = {
                "coin": original_trade["coin"],
                "is_buy": original_trade["side"] == "B",
                "sz": str(copy_size),
                "limit_px": original_trade.get("px", original_trade.get("limitPx")),
                "order_type": {"limit": {"tif": "Gtc"}},
                "reduce_only": False
            }

            logger.info("Executing copy trade",
                       original_size=str(original_size),
                       copy_size=str(copy_size),
                       copy_ratio=copy_ratio,
                       coin=original_trade["coin"],
                       side=original_trade["side"])

            # Wait for rate limit before execution
            await self.rate_limiter.wait_for_tokens(1)

            # Execute order with retry logic
            result = await self._execute_order_with_retry(order_request)

            # Track as pending order
            if result.get("status") == "ok":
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
                            "created_at": start_time
                        }

            # Update stats
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=True)

            return {
                "status": "success",
                "order_id": self._extract_order_id(result),
                "executed_size": str(copy_size),
                "execution_time_ms": execution_time_ms,
                "original_trade": original_trade,
                "result": result
            }

        except TradingError as e:
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=False)
            self.execution_stats["api_errors"] += 1

            logger.error("Copy trade execution failed (API error)",
                        error=str(e),
                        correlation_id=getattr(e, 'correlation_id', None),
                        original_trade=original_trade,
                        copy_ratio=copy_ratio)

            return {
                "status": "api_error",
                "error": str(e),
                "error_type": "TradingError",
                "correlation_id": getattr(e, 'correlation_id', None),
                "execution_time_ms": execution_time_ms,
                "original_trade": original_trade
            }

        except Exception as e:
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=False)

            logger.error("Copy trade execution failed (system error)",
                        error=str(e),
                        error_type=type(e).__name__,
                        original_trade=original_trade,
                        copy_ratio=copy_ratio)

            return {
                "status": "system_error",
                "error": str(e),
                "error_type": type(e).__name__,
                "execution_time_ms": execution_time_ms,
                "original_trade": original_trade
            }

    def _check_risk_limits(self, copy_size: Decimal, original_trade: Dict[str, Any],
                          risk_limits: Dict[str, Any]) -> Dict[str, Any]:
        """Check if trade passes risk limits"""

        # Check maximum position size
        max_position_size = Decimal(str(risk_limits.get("max_position_size", "1000")))
        if copy_size > max_position_size:
            return {
                "allowed": False,
                "reason": f"Position size {copy_size} exceeds limit {max_position_size}"
            }

        # Check if asset is allowed (if whitelist provided)
        allowed_assets = risk_limits.get("allowed_assets")
        if allowed_assets and original_trade["coin"] not in allowed_assets:
            return {
                "allowed": False,
                "reason": f"Asset {original_trade['coin']} not in allowed list"
            }

        # Check blacklisted assets
        blacklisted_assets = risk_limits.get("blacklisted_assets", [])
        if original_trade["coin"] in blacklisted_assets:
            return {
                "allowed": False,
                "reason": f"Asset {original_trade['coin']} is blacklisted"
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
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        retry=retry_if_exception_type((ConnectionError, TimeoutError, TradingError))
    )
    async def _execute_order_with_retry(self, order_request: Dict[str, Any]) -> Dict[str, Any]:
        """Execute order with automatic retry on transient failures"""

        # Additional rate limiting before each retry
        if hasattr(self, '_retry_attempt'):
            self._retry_attempt += 1
            await self.rate_limiter.wait_for_tokens(1)
        else:
            self._retry_attempt = 1

        try:
            result = await self.client.place_order(order_request)

            if result.get("status") == "ok":
                return result
            else:
                error_msg = result.get("response", "Unknown error") if result else "No response"
                raise TradingError(f"Order failed: {error_msg}")

        except Exception as e:
            logger.warning("Order execution attempt failed",
                          attempt=getattr(self, '_retry_attempt', 1),
                          error=str(e))
            raise

        finally:
            # Reset attempt counter on success
            if hasattr(self, '_retry_attempt'):
                delattr(self, '_retry_attempt')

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
                "errors": errors
            }

        except Exception as e:
            logger.error("Cancel all orders failed", user=user_address, error=str(e))
            raise OrderExecutionError(f"Cancel all failed: {str(e)}")

    async def get_pending_orders(self) -> Dict[str, Any]:
        """Get current pending orders"""
        return {
            "count": len(self.pending_orders),
            "orders": list(self.pending_orders.values())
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
            (current_avg * (total_orders - 1) + execution_time_ms) / total_orders
        )

    def get_execution_stats(self) -> Dict[str, Any]:
        """Get execution performance statistics"""
        stats = self.execution_stats.copy()

        if stats["total_orders"] > 0:
            stats["success_rate"] = stats["successful_orders"] / stats["total_orders"]
        else:
            stats["success_rate"] = 0.0

        # Add rate limiter stats
        stats["rate_limiter"] = self.rate_limiter.get_status()

        return stats

    async def batch_execute_trades(self, trades: List[Dict[str, Any]],
                                  max_concurrent: int = 3) -> List[Dict[str, Any]]:
        """Execute multiple copy trades with concurrency control"""

        # Create semaphore to limit concurrent executions
        semaphore = asyncio.Semaphore(max_concurrent)

        async def execute_with_semaphore(trade_data):
            async with semaphore:
                return await self.execute_copy_trade(
                    trade_data["original_trade"],
                    trade_data["copy_ratio"],
                    trade_data["follower_address"],
                    trade_data.get("risk_limits")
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
                processed_results.append({
                    "status": "exception",
                    "error": str(result),
                    "error_type": type(result).__name__,
                    "trade_index": i
                })
            else:
                processed_results.append(result)

        return processed_results

    async def get_order_status(self, order_id: int, user_address: str) -> Dict[str, Any]:
        """Get status of a specific order"""
        try:
            # Wait for rate limit
            await self.rate_limiter.wait_for_tokens(1)

            # Get user's open orders to check if order is still active
            open_orders = await self.client.get_open_orders(user_address)

            for order in open_orders:
                if order["oid"] == order_id:
                    return {
                        "status": "open",
                        "order": order
                    }

            # If not in open orders, get fills to see if it was executed
            fills = await self.client.get_fills(user_address)

            for fill in fills:
                if fill.get("oid") == order_id:
                    return {
                        "status": "filled",
                        "fill": fill
                    }

            return {
                "status": "unknown",
                "message": "Order not found in open orders or recent fills"
            }

        except Exception as e:
            logger.error("Failed to get order status", order_id=order_id, error=str(e))
            return {
                "status": "error",
                "error": str(e)
            }