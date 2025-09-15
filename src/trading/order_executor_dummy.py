"""
Order executor for copy trading.
"""

import asyncio
from typing import Dict, List, Any
from decimal import Decimal, ROUND_DOWN
import structlog
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

logger = structlog.get_logger()


class OrderExecutionError(Exception):
    """Order execution specific error"""

    pass


class OrderExecutor:
    """
    Processes copy trades with risk validation and execution.
    """

    def __init__(self, hyperliquid_client):
        self.client = hyperliquid_client
        self.pending_orders = {}
        self.execution_stats = {
            "total_orders": 0,
            "successful_orders": 0,
            "failed_orders": 0,
            "average_latency_ms": 0,
        }

    async def execute_copy_trade(
        self, original_trade: Dict[str, Any], copy_ratio: float, follower_address: str
    ) -> Dict[str, Any]:
        """Execute a copy trade based on leader's trade"""
        start_time = asyncio.get_event_loop().time()

        try:
            # Calculate position size based on copy ratio
            original_size = Decimal(str(original_trade["sz"]))
            copy_size = original_size * Decimal(str(copy_ratio))

            # Round down to avoid over-sizing
            copy_size = copy_size.quantize(Decimal("0.00001"), rounding=ROUND_DOWN)

            # Build order request
            order_request = {
                "coin": original_trade["coin"],
                "is_buy": original_trade["side"] == "B",
                "sz": str(copy_size),
                "limit_px": original_trade.get("px", original_trade.get("limitPx")),
                "order_type": {"limit": {"tif": "Gtc"}},
                "reduce_only": False,
            }

            logger.info(
                "Executing copy trade",
                original_size=str(original_size),
                copy_size=str(copy_size),
                copy_ratio=copy_ratio,
                coin=original_trade["coin"],
            )

            # Execute order with retry logic
            result = await self._execute_order_with_retry(order_request)

            # Update stats
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=True)

            return {
                "status": "success",
                "order_id": result.get("response", {})
                .get("data", {})
                .get("statuses", [{}])[0]
                .get("resting", {})
                .get("oid"),
                "executed_size": str(copy_size),
                "execution_time_ms": execution_time_ms,
                "original_trade": original_trade,
            }

        except Exception as e:
            execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_execution_stats(execution_time_ms, success=False)

            logger.error(
                "Copy trade execution failed",
                error=str(e),
                original_trade=original_trade,
                copy_ratio=copy_ratio,
            )

            return {
                "status": "error",
                "error": str(e),
                "execution_time_ms": execution_time_ms,
                "original_trade": original_trade,
            }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
    )
    async def _execute_order_with_retry(
        self, order_request: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute order with automatic retry on transient failures"""
        result = await self.client.place_order(order_request)

        if result.get("status") != "ok":
            raise OrderExecutionError(f"Order failed: {result}")

        return result

    async def cancel_order(self, order_id: int, coin: str) -> Dict[str, Any]:
        """Cancel an existing order"""
        try:
            result = await self.client.cancel_order(order_id, coin)

            if order_id in self.pending_orders:
                del self.pending_orders[order_id]

            logger.info("Order cancelled", order_id=order_id, coin=coin)
            return result

        except Exception as e:
            logger.error("Order cancellation failed", order_id=order_id, error=str(e))
            raise OrderExecutionError(f"Cancel failed: {str(e)}")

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
        else:
            stats["success_rate"] = 0.0

        return stats

    async def batch_execute_trades(
        self, trades: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Execute multiple copy trades in parallel"""
        tasks = []

        for trade_data in trades:
            task = asyncio.create_task(
                self.execute_copy_trade(
                    trade_data["original_trade"],
                    trade_data["copy_ratio"],
                    trade_data["follower_address"],
                )
            )
            tasks.append(task)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results and handle exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append(
                    {"status": "error", "error": str(result), "trade_index": i}
                )
            else:
                processed_results.append(result)

        return processed_results
