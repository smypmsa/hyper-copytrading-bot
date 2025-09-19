"""
Enhanced Order Management System for comprehensive order lifecycle tracking.
"""

from decimal import Decimal
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from enum import Enum
import structlog

logger = structlog.get_logger()


class OrderStatus(Enum):
    """Order status enumeration."""
    PENDING = "pending"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    FAILED = "failed"
    REJECTED = "rejected"


class OrderType(Enum):
    """Order type enumeration."""
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderManager:
    """
    Enhanced order management system for comprehensive order lifecycle tracking.

    Provides:
    - Order lifecycle tracking from creation to completion
    - Real-time status updates and execution tracking
    - Order cancellation handling and logging
    - Comprehensive order history management
    - Performance metrics for order execution
    """

    def __init__(self, db_manager):
        self.db = db_manager

    async def create_order(
        self,
        telegram_id: int,
        symbol: str,
        side: str,
        size: str,
        price: str,
        order_type: str = "market",
        leader_address: Optional[str] = None,
        leader_order_id: Optional[int] = None,
        time_in_force: str = "GTC",
        notes: str = None
    ) -> Optional[Dict[str, Any]]:
        """
        Create new order with full lifecycle tracking.

        Args:
            telegram_id: User's telegram ID
            symbol: Trading symbol
            side: Order side ('B' for buy, 'A' for sell)
            size: Order size
            price: Order price
            order_type: Type of order
            leader_address: Leader being copied (if copy trade)
            leader_order_id: Original leader order ID
            time_in_force: Order time in force
            notes: Additional notes

        Returns:
            Dictionary with order details or None if failed
        """
        try:
            # Validate order parameters
            if not self._validate_order_params(symbol, side, size, price, order_type):
                logger.error("Invalid order parameters",
                           telegram_id=telegram_id,
                           symbol=symbol,
                           side=side,
                           size=size)
                return None

            # Create order in database
            order_id = await self.db.create_order(
                telegram_id=telegram_id,
                symbol=symbol,
                side=side,
                size=size,
                price=price,
                order_type=order_type,
                leader_address=leader_address,
                leader_order_id=leader_order_id
            )

            if not order_id:
                logger.error("Failed to create order in database", telegram_id=telegram_id)
                return None

            # Log order creation event
            await self._log_order_event(
                order_id=order_id,
                event_type="created",
                details={
                    "symbol": symbol,
                    "side": side,
                    "size": size,
                    "price": price,
                    "order_type": order_type,
                    "notes": notes
                }
            )

            # Return order details
            return {
                "order_id": order_id,
                "telegram_id": telegram_id,
                "symbol": symbol,
                "side": side,
                "size": size,
                "price": price,
                "order_type": order_type,
                "status": OrderStatus.PENDING.value,
                "created_at": datetime.utcnow().isoformat(),
                "leader_address": leader_address,
                "leader_order_id": leader_order_id
            }

        except Exception as e:
            logger.error("Order creation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return None

    async def update_order_status(
        self,
        order_id: int,
        new_status: str,
        filled_size: str = None,
        avg_fill_price: str = None,
        fees: str = None,
        exchange_order_id: str = None,
        error_message: str = None
    ) -> bool:
        """
        Update order status with comprehensive tracking.

        Args:
            order_id: Order ID to update
            new_status: New order status
            filled_size: Amount filled (for partial fills)
            avg_fill_price: Average fill price
            fees: Trading fees
            exchange_order_id: Exchange-specific order ID
            error_message: Error message if failed

        Returns:
            True if update successful, False otherwise
        """
        try:
            # Validate status transition
            if not self._validate_status_transition(order_id, new_status):
                logger.warning("Invalid status transition", order_id=order_id, new_status=new_status)
                return False

            # Update order in database
            success = await self.db.update_order_status(
                order_id=order_id,
                status=new_status,
                filled_size=filled_size,
                avg_fill_price=avg_fill_price,
                fees=fees,
                exchange_order_id=exchange_order_id
            )

            if not success:
                logger.error("Database order update failed", order_id=order_id)
                return False

            # Log status change event
            await self._log_order_event(
                order_id=order_id,
                event_type="status_change",
                details={
                    "new_status": new_status,
                    "filled_size": filled_size,
                    "avg_fill_price": avg_fill_price,
                    "fees": fees,
                    "exchange_order_id": exchange_order_id,
                    "error_message": error_message
                }
            )

            # Handle completed orders (filled/cancelled/failed)
            if new_status in [OrderStatus.FILLED.value, OrderStatus.CANCELLED.value, OrderStatus.FAILED.value]:
                await self._handle_order_completion(order_id, new_status, filled_size, avg_fill_price, fees)

            logger.info("Order status updated",
                       order_id=order_id,
                       new_status=new_status,
                       filled_size=filled_size)

            return True

        except Exception as e:
            logger.error("Order status update failed",
                        order_id=order_id,
                        error=str(e))
            return False

    async def cancel_order(
        self,
        order_id: int,
        reason: str = "user_request",
        partial_fill_handling: str = "keep"
    ) -> Dict[str, Any]:
        """
        Cancel order with comprehensive tracking.

        Args:
            order_id: Order ID to cancel
            reason: Cancellation reason
            partial_fill_handling: How to handle partial fills ("keep" or "reverse")

        Returns:
            Dictionary with cancellation result
        """
        try:
            # Get current order details
            order_details = await self._get_order_details(order_id)
            if not order_details:
                return {"success": False, "error": "Order not found"}

            current_status = order_details.get("status")

            # Check if order can be cancelled
            if current_status in [OrderStatus.FILLED.value, OrderStatus.CANCELLED.value, OrderStatus.FAILED.value]:
                return {"success": False, "error": f"Cannot cancel order with status: {current_status}"}

            # Handle partial fills if any
            filled_size = order_details.get("filled_size", "0")
            if Decimal(filled_size) > 0:
                await self._handle_partial_fill_cancellation(
                    order_id, filled_size, partial_fill_handling
                )

            # Update order status to cancelled
            success = await self.update_order_status(
                order_id=order_id,
                new_status=OrderStatus.CANCELLED.value
            )

            if not success:
                return {"success": False, "error": "Failed to update order status"}

            # Log cancellation event
            await self._log_order_event(
                order_id=order_id,
                event_type="cancelled",
                details={
                    "reason": reason,
                    "partial_fill_handling": partial_fill_handling,
                    "filled_size": filled_size
                }
            )

            return {
                "success": True,
                "order_id": order_id,
                "cancelled_at": datetime.utcnow().isoformat(),
                "reason": reason,
                "partial_fill_size": filled_size
            }

        except Exception as e:
            logger.error("Order cancellation failed",
                        order_id=order_id,
                        error=str(e))
            return {"success": False, "error": str(e)}

    async def get_order_history(
        self,
        telegram_id: int,
        symbol: str = None,
        status: str = None,
        start_date: datetime = None,
        end_date: datetime = None,
        limit: int = 100,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get comprehensive order history with filtering and pagination.

        Args:
            telegram_id: User's telegram ID
            symbol: Filter by symbol (optional)
            status: Filter by status (optional)
            start_date: Start date filter (optional)
            end_date: End date filter (optional)
            limit: Maximum results to return
            offset: Offset for pagination

        Returns:
            Dictionary with order history and metadata
        """
        try:
            # Get orders from database (this would need enhancement to support all filters)
            orders = await self.db.get_open_orders(telegram_id)

            # For now, return basic order data
            # In full implementation, would add comprehensive filtering
            filtered_orders = orders

            # Apply basic filtering
            if symbol:
                filtered_orders = [o for o in filtered_orders if o.get('symbol') == symbol]

            if status:
                filtered_orders = [o for o in filtered_orders if o.get('status') == status]

            # Apply pagination
            total_count = len(filtered_orders)
            paginated_orders = filtered_orders[offset:offset + limit]

            # Calculate summary statistics
            summary = await self._calculate_order_summary(filtered_orders)

            return {
                "orders": paginated_orders,
                "total_count": total_count,
                "limit": limit,
                "offset": offset,
                "has_more": offset + limit < total_count,
                "summary": summary,
                "filters": {
                    "symbol": symbol,
                    "status": status,
                    "start_date": start_date.isoformat() if start_date else None,
                    "end_date": end_date.isoformat() if end_date else None
                }
            }

        except Exception as e:
            logger.error("Order history retrieval failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return {
                "orders": [],
                "total_count": 0,
                "error": str(e)
            }

    async def get_order_execution_metrics(
        self,
        telegram_id: int,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get order execution performance metrics.

        Args:
            telegram_id: User's telegram ID
            days: Number of days to analyze

        Returns:
            Dictionary with execution metrics
        """
        try:
            # Get recent orders
            orders = await self.db.get_open_orders(telegram_id)

            # Calculate basic metrics
            total_orders = len(orders)
            filled_orders = [o for o in orders if o.get('status') == 'filled']
            cancelled_orders = [o for o in orders if o.get('status') == 'cancelled']
            failed_orders = [o for o in orders if o.get('status') == 'failed']

            fill_rate = (len(filled_orders) / total_orders * 100) if total_orders > 0 else 0
            cancellation_rate = (len(cancelled_orders) / total_orders * 100) if total_orders > 0 else 0
            failure_rate = (len(failed_orders) / total_orders * 100) if total_orders > 0 else 0

            # Calculate average execution time (placeholder - would need execution timestamps)
            avg_execution_time = 0  # Would calculate from actual execution timestamps

            return {
                "period_days": days,
                "total_orders": total_orders,
                "filled_orders": len(filled_orders),
                "cancelled_orders": len(cancelled_orders),
                "failed_orders": len(failed_orders),
                "fill_rate": round(fill_rate, 2),
                "cancellation_rate": round(cancellation_rate, 2),
                "failure_rate": round(failure_rate, 2),
                "avg_execution_time_ms": avg_execution_time
            }

        except Exception as e:
            logger.error("Order execution metrics failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return {
                "period_days": days,
                "total_orders": 0,
                "error": str(e)
            }

    def _validate_order_params(
        self,
        symbol: str,
        side: str,
        size: str,
        price: str,
        order_type: str
    ) -> bool:
        """Validate order parameters."""
        try:
            # Validate side
            if side not in ['B', 'A']:
                return False

            # Validate size and price
            size_decimal = Decimal(size)
            price_decimal = Decimal(price)

            if size_decimal <= 0 or price_decimal <= 0:
                return False

            # Validate order type
            valid_types = [ot.value for ot in OrderType]
            if order_type not in valid_types:
                return False

            return True

        except Exception:
            return False

    async def _validate_status_transition(self, order_id: int, new_status: str) -> bool:
        """Validate order status transition."""
        # Valid transitions logic would go here
        # For now, allow all transitions (simplified)
        return True

    async def _get_order_details(self, order_id: int) -> Optional[Dict[str, Any]]:
        """Get order details by ID."""
        return await self.db.get_order_by_id(order_id)

    async def _handle_order_completion(
        self,
        order_id: int,
        final_status: str,
        filled_size: str = None,
        avg_fill_price: str = None,
        fees: str = None
    ):
        """Handle order completion logic."""
        try:
            # Update trade records if filled
            if final_status == OrderStatus.FILLED.value and filled_size and avg_fill_price:
                # Calculate realized P&L and update trade record
                # This would integrate with the analytics P&L calculator
                pass

            logger.info("Order completion handled",
                       order_id=order_id,
                       final_status=final_status)

        except Exception as e:
            logger.error("Order completion handling failed",
                        order_id=order_id,
                        error=str(e))

    async def _handle_partial_fill_cancellation(
        self,
        order_id: int,
        filled_size: str,
        handling: str
    ):
        """Handle partial fill when cancelling order."""
        logger.info("Handling partial fill cancellation",
                   order_id=order_id,
                   filled_size=filled_size,
                   handling=handling)

    async def _log_order_event(
        self,
        order_id: int,
        event_type: str,
        details: Dict[str, Any]
    ):
        """Log order lifecycle events for audit trail."""
        try:
            # This would log to a separate order_events table
            # For now, just log to application logs
            logger.info("Order event",
                       order_id=order_id,
                       event_type=event_type,
                       details=details,
                       timestamp=datetime.utcnow().isoformat())
        except Exception as e:
            logger.error("Order event logging failed",
                        order_id=order_id,
                        error=str(e))

    async def _calculate_order_summary(self, orders: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate summary statistics for order list."""
        if not orders:
            return {"total_orders": 0}

        total_volume = sum(
            Decimal(str(o.get('size', '0'))) * Decimal(str(o.get('price', '0')))
            for o in orders
        )

        status_counts = {}
        for order in orders:
            status = order.get('status', 'unknown')
            status_counts[status] = status_counts.get(status, 0) + 1

        return {
            "total_orders": len(orders),
            "total_volume": str(total_volume),
            "status_breakdown": status_counts,
            "avg_order_size": str(sum(Decimal(str(o.get('size', '0'))) for o in orders) / len(orders))
        }