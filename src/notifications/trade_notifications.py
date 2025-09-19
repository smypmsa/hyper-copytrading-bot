"""
Trade-specific notification service for order execution, position changes, and performance milestones.
"""

from typing import Dict, Any, Optional
from decimal import Decimal
from datetime import datetime
import structlog

from .notification_manager import (
    NotificationManager,
    NotificationType,
    NotificationPriority,
    NotificationChannel
)

logger = structlog.get_logger()


class TradeNotificationService:
    """
    Service for sending trade-related notifications to users.

    Handles notifications for:
    - Order execution (success/failure)
    - Position changes (open/close/update)
    - Performance milestones
    - Copy trading events
    """

    def __init__(self, notification_manager: NotificationManager):
        self.notification_manager = notification_manager

    async def notify_order_executed(
        self,
        user_id: int,
        order_id: str,
        symbol: str,
        side: str,
        size: str,
        price: str,
        fees: str = "0",
        leader_address: Optional[str] = None
    ) -> str:
        """
        Notify user of successful order execution.

        Args:
            user_id: User's telegram ID
            order_id: Order ID
            symbol: Trading symbol
            side: Order side ('B' for buy, 'A' for sell)
            size: Order size
            price: Execution price
            fees: Trading fees
            leader_address: Leader being copied (if copy trade)

        Returns:
            Notification ID
        """
        try:
            side_text = "Bought" if side == "B" else "Sold"
            title = f"✅ Order Executed"

            if leader_address:
                message = (f"{side_text} {size} {symbol} at ${price}\n"
                          f"📋 Copy trade from leader {leader_address[:6]}...{leader_address[-4:]}")
            else:
                message = f"{side_text} {size} {symbol} at ${price}"

            if Decimal(fees) > 0:
                message += f"\n💰 Fees: ${fees}"

            metadata = {
                "order_id": order_id,
                "symbol": symbol,
                "side": side,
                "size": size,
                "price": price,
                "fees": fees,
                "leader_address": leader_address,
                "execution_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.TRADE_EXECUTED,
                title=title,
                message=message,
                priority=NotificationPriority.MEDIUM,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Trade execution notification failed",
                        user_id=user_id,
                        order_id=order_id,
                        error=str(e))
            return ""

    async def notify_order_failed(
        self,
        user_id: int,
        order_id: str,
        symbol: str,
        side: str,
        size: str,
        price: str,
        error_reason: str,
        leader_address: Optional[str] = None
    ) -> str:
        """
        Notify user of failed order execution.

        Args:
            user_id: User's telegram ID
            order_id: Order ID
            symbol: Trading symbol
            side: Order side
            size: Order size
            price: Attempted price
            error_reason: Failure reason
            leader_address: Leader being copied (if copy trade)

        Returns:
            Notification ID
        """
        try:
            side_text = "Buy" if side == "B" else "Sell"
            title = f"❌ Order Failed"

            if leader_address:
                message = (f"Failed to {side_text.lower()} {size} {symbol} at ${price}\n"
                          f"📋 Copy trade from leader {leader_address[:6]}...{leader_address[-4:]}\n"
                          f"❌ Reason: {error_reason}")
            else:
                message = (f"Failed to {side_text.lower()} {size} {symbol} at ${price}\n"
                          f"❌ Reason: {error_reason}")

            metadata = {
                "order_id": order_id,
                "symbol": symbol,
                "side": side,
                "size": size,
                "price": price,
                "error_reason": error_reason,
                "leader_address": leader_address,
                "failure_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.TRADE_FAILED,
                title=title,
                message=message,
                priority=NotificationPriority.HIGH,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Trade failure notification failed",
                        user_id=user_id,
                        order_id=order_id,
                        error=str(e))
            return ""

    async def notify_position_opened(
        self,
        user_id: int,
        symbol: str,
        side: str,
        size: str,
        entry_price: str,
        leader_address: Optional[str] = None
    ) -> str:
        """
        Notify user of new position opened.

        Args:
            user_id: User's telegram ID
            symbol: Trading symbol
            side: Position side (long/short)
            size: Position size
            entry_price: Entry price
            leader_address: Leader being copied (if copy trade)

        Returns:
            Notification ID
        """
        try:
            side_text = "Long" if side.upper() in ["B", "BUY", "LONG"] else "Short"
            title = f"📈 Position Opened"

            message = f"Opened {side_text.lower()} position in {symbol}\n"
            message += f"📊 Size: {size}\n"
            message += f"💲 Entry Price: ${entry_price}"

            if leader_address:
                message += f"\n📋 Following leader {leader_address[:6]}...{leader_address[-4:]}"

            metadata = {
                "symbol": symbol,
                "side": side,
                "size": size,
                "entry_price": entry_price,
                "leader_address": leader_address,
                "open_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.POSITION_OPENED,
                title=title,
                message=message,
                priority=NotificationPriority.MEDIUM,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Position opened notification failed",
                        user_id=user_id,
                        symbol=symbol,
                        error=str(e))
            return ""

    async def notify_position_closed(
        self,
        user_id: int,
        symbol: str,
        side: str,
        size: str,
        entry_price: str,
        exit_price: str,
        pnl: str,
        duration_minutes: int,
        leader_address: Optional[str] = None
    ) -> str:
        """
        Notify user of position closed.

        Args:
            user_id: User's telegram ID
            symbol: Trading symbol
            side: Position side
            size: Position size
            entry_price: Entry price
            exit_price: Exit price
            pnl: Realized P&L
            duration_minutes: Position duration in minutes
            leader_address: Leader being copied (if copy trade)

        Returns:
            Notification ID
        """
        try:
            side_text = "Long" if side.upper() in ["B", "BUY", "LONG"] else "Short"
            pnl_decimal = Decimal(pnl)
            pnl_emoji = "📈" if pnl_decimal >= 0 else "📉"
            pnl_sign = "+" if pnl_decimal >= 0 else ""

            title = f"📉 Position Closed"

            message = f"Closed {side_text.lower()} position in {symbol}\n"
            message += f"📊 Size: {size}\n"
            message += f"💲 Entry: ${entry_price} → Exit: ${exit_price}\n"
            message += f"{pnl_emoji} P&L: {pnl_sign}${pnl}\n"
            message += f"⏰ Duration: {duration_minutes} minutes"

            if leader_address:
                message += f"\n📋 Following leader {leader_address[:6]}...{leader_address[-4:]}"

            # Determine priority based on P&L
            if abs(pnl_decimal) > Decimal("100"):  # Significant P&L
                priority = NotificationPriority.HIGH
            else:
                priority = NotificationPriority.MEDIUM

            metadata = {
                "symbol": symbol,
                "side": side,
                "size": size,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "pnl": pnl,
                "duration_minutes": duration_minutes,
                "leader_address": leader_address,
                "close_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.POSITION_CLOSED,
                title=title,
                message=message,
                priority=priority,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Position closed notification failed",
                        user_id=user_id,
                        symbol=symbol,
                        error=str(e))
            return ""

    async def notify_position_updated(
        self,
        user_id: int,
        symbol: str,
        size_change: str,
        new_size: str,
        current_price: str,
        unrealized_pnl: str,
        leader_address: Optional[str] = None
    ) -> str:
        """
        Notify user of position size update.

        Args:
            user_id: User's telegram ID
            symbol: Trading symbol
            size_change: Size change amount
            new_size: New total position size
            current_price: Current market price
            unrealized_pnl: Current unrealized P&L
            leader_address: Leader being copied (if copy trade)

        Returns:
            Notification ID
        """
        try:
            size_change_decimal = Decimal(size_change)
            pnl_decimal = Decimal(unrealized_pnl)
            pnl_emoji = "📈" if pnl_decimal >= 0 else "📉"
            pnl_sign = "+" if pnl_decimal >= 0 else ""

            if size_change_decimal > 0:
                action = "Increased"
                change_text = f"+{size_change}"
            else:
                action = "Decreased"
                change_text = str(size_change)

            title = f"📊 Position Updated"

            message = f"{action} position in {symbol}\n"
            message += f"📊 Change: {change_text} → Total: {new_size}\n"
            message += f"💲 Current Price: ${current_price}\n"
            message += f"{pnl_emoji} Unrealized P&L: {pnl_sign}${unrealized_pnl}"

            if leader_address:
                message += f"\n📋 Following leader {leader_address[:6]}...{leader_address[-4:]}"

            metadata = {
                "symbol": symbol,
                "size_change": size_change,
                "new_size": new_size,
                "current_price": current_price,
                "unrealized_pnl": unrealized_pnl,
                "leader_address": leader_address,
                "update_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.POSITION_UPDATED,
                title=title,
                message=message,
                priority=NotificationPriority.LOW,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Position updated notification failed",
                        user_id=user_id,
                        symbol=symbol,
                        error=str(e))
            return ""

    async def notify_performance_milestone(
        self,
        user_id: int,
        milestone_type: str,
        value: str,
        period: str = "daily",
        comparison_value: str = None
    ) -> str:
        """
        Notify user of performance milestone achievement.

        Args:
            user_id: User's telegram ID
            milestone_type: Type of milestone (profit_target, win_streak, etc.)
            value: Milestone value
            period: Time period (daily, weekly, monthly)
            comparison_value: Previous value for comparison

        Returns:
            Notification ID
        """
        try:
            milestone_emojis = {
                "profit_target": "🎯",
                "win_streak": "🔥",
                "daily_profit": "📊",
                "weekly_profit": "📈",
                "monthly_profit": "🏆",
                "new_high": "🚀",
                "recovery": "💪"
            }

            emoji = milestone_emojis.get(milestone_type, "🎯")
            title = f"{emoji} Performance Milestone"

            if milestone_type == "profit_target":
                message = f"🎯 Profit target reached!\n💰 Target: ${value}"
            elif milestone_type == "win_streak":
                message = f"🔥 Win streak of {value} trades!"
            elif milestone_type in ["daily_profit", "weekly_profit", "monthly_profit"]:
                period_text = milestone_type.replace("_profit", "").title()
                message = f"📊 {period_text} profit: ${value}"
                if comparison_value:
                    change = Decimal(value) - Decimal(comparison_value)
                    change_sign = "+" if change >= 0 else ""
                    message += f"\n📈 Change: {change_sign}${change}"
            elif milestone_type == "new_high":
                message = f"🚀 New portfolio high!\n💰 Value: ${value}"
            elif milestone_type == "recovery":
                message = f"💪 Portfolio recovery complete!\n📈 Back to: ${value}"
            else:
                message = f"{emoji} Milestone achieved: {value}"

            metadata = {
                "milestone_type": milestone_type,
                "value": value,
                "period": period,
                "comparison_value": comparison_value,
                "achievement_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.PERFORMANCE_MILESTONE,
                title=title,
                message=message,
                priority=NotificationPriority.MEDIUM,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Performance milestone notification failed",
                        user_id=user_id,
                        milestone_type=milestone_type,
                        error=str(e))
            return ""

    async def notify_leader_status_change(
        self,
        user_id: int,
        leader_address: str,
        status: str,
        reason: str = None
    ) -> str:
        """
        Notify user of leader connection status change.

        Args:
            user_id: User's telegram ID
            leader_address: Leader wallet address
            status: New status (connected/disconnected)
            reason: Reason for status change

        Returns:
            Notification ID
        """
        try:
            leader_short = f"{leader_address[:6]}...{leader_address[-4:]}"

            if status == "connected":
                title = "🔗 Leader Reconnected"
                message = f"Leader {leader_short} is now connected\n✅ Copy trading resumed"
                notification_type = NotificationType.LEADER_RECONNECTED
                priority = NotificationPriority.MEDIUM
            else:
                title = "⚡ Leader Disconnected"
                message = f"Leader {leader_short} has disconnected\n⏸️ Copy trading paused"
                notification_type = NotificationType.LEADER_DISCONNECTED
                priority = NotificationPriority.HIGH

            if reason:
                message += f"\n📝 Reason: {reason}"

            metadata = {
                "leader_address": leader_address,
                "status": status,
                "reason": reason,
                "status_change_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=notification_type,
                title=title,
                message=message,
                priority=priority,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Leader status notification failed",
                        user_id=user_id,
                        leader_address=leader_address,
                        error=str(e))
            return ""