"""
Error notification service for system errors, trading errors, and recovery status updates.
"""

from typing import Dict, Any, Optional
from datetime import datetime
import structlog

from .notification_manager import (
    NotificationManager,
    NotificationType,
    NotificationPriority,
    NotificationChannel
)

logger = structlog.get_logger()


class ErrorNotificationService:
    """
    Service for sending error and system status notifications to users.

    Handles notifications for:
    - System errors and failures
    - Trading engine errors
    - API connection issues
    - Recovery status updates
    - Maintenance notifications
    """

    def __init__(self, notification_manager: NotificationManager):
        self.notification_manager = notification_manager

    async def notify_system_error(
        self,
        user_id: int,
        error_component: str,
        error_message: str,
        error_code: str = None,
        severity: str = "high",
        recovery_action: str = None
    ) -> str:
        """
        Notify user of system error.

        Args:
            user_id: User's telegram ID
            error_component: Component where error occurred
            error_message: Error description
            error_code: Error code (if available)
            severity: Error severity (low, medium, high, critical)
            recovery_action: Automatic recovery action taken

        Returns:
            Notification ID
        """
        try:
            severity_emojis = {
                "low": "ℹ️",
                "medium": "⚠️",
                "high": "❌",
                "critical": "🚨"
            }

            emoji = severity_emojis.get(severity, "❌")

            if severity == "critical":
                title = f"🚨 Critical System Error"
                priority = NotificationPriority.URGENT
                force_channels = [NotificationChannel.TELEGRAM, NotificationChannel.IN_APP]
            elif severity == "high":
                title = f"❌ System Error"
                priority = NotificationPriority.HIGH
                force_channels = [NotificationChannel.TELEGRAM, NotificationChannel.IN_APP]
            else:
                title = f"{emoji} System Issue"
                priority = NotificationPriority.MEDIUM
                force_channels = None

            message = f"System error in {error_component}\n"
            message += f"❌ Error: {error_message}\n"

            if error_code:
                message += f"🔢 Code: {error_code}\n"

            if recovery_action:
                message += f"🔧 Action: {recovery_action}\n"

            if severity in ["high", "critical"]:
                message += f"\n💡 Our team has been notified and is investigating."
            else:
                message += f"\n💡 System will attempt automatic recovery."

            metadata = {
                "error_component": error_component,
                "error_message": error_message,
                "error_code": error_code,
                "severity": severity,
                "recovery_action": recovery_action,
                "error_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.SYSTEM_ERROR,
                title=title,
                message=message,
                priority=priority,
                metadata=metadata,
                force_channels=force_channels
            )

        except Exception as e:
            logger.error("System error notification failed",
                        user_id=user_id,
                        error_component=error_component,
                        error=str(e))
            return ""

    async def notify_trading_error(
        self,
        user_id: int,
        error_type: str,
        symbol: str = None,
        order_id: str = None,
        error_message: str = None,
        retry_count: int = 0,
        max_retries: int = 3
    ) -> str:
        """
        Notify user of trading-specific error.

        Args:
            user_id: User's telegram ID
            error_type: Type of trading error
            symbol: Trading symbol (if applicable)
            order_id: Order ID (if applicable)
            error_message: Error description
            retry_count: Current retry attempt
            max_retries: Maximum retry attempts

        Returns:
            Notification ID
        """
        try:
            error_emojis = {
                "order_failed": "❌",
                "connection_lost": "📡",
                "api_error": "🔌",
                "insufficient_balance": "💰",
                "market_closed": "⏰",
                "position_error": "📊",
                "websocket_error": "🌐"
            }

            emoji = error_emojis.get(error_type, "❌")
            title = f"{emoji} Trading Error"

            # Customize message based on error type
            if error_type == "order_failed":
                message = f"Order execution failed"
                if symbol:
                    message += f" for {symbol}"
                if order_id:
                    message += f"\n📋 Order: {order_id}"

            elif error_type == "connection_lost":
                title = "📡 Connection Lost"
                message = "Lost connection to trading exchange"
                if symbol:
                    message += f"\n📊 Affected: {symbol} monitoring"

            elif error_type == "api_error":
                title = "🔌 API Error"
                message = "Exchange API error occurred"

            elif error_type == "insufficient_balance":
                title = "💰 Insufficient Balance"
                message = "Insufficient balance for trade execution"
                if symbol:
                    message += f"\n📊 Symbol: {symbol}"

            elif error_type == "market_closed":
                title = "⏰ Market Closed"
                message = "Cannot execute trade - market is closed"
                if symbol:
                    message += f"\n📊 Symbol: {symbol}"

            elif error_type == "position_error":
                title = "📊 Position Error"
                message = "Error managing position"
                if symbol:
                    message += f" for {symbol}"

            elif error_type == "websocket_error":
                title = "🌐 WebSocket Error"
                message = "Real-time data connection error"

            else:
                message = f"Trading error: {error_type}"

            if error_message:
                message += f"\n❌ Details: {error_message}"

            # Add retry information
            if retry_count > 0:
                message += f"\n🔄 Retry {retry_count}/{max_retries}"
                if retry_count < max_retries:
                    message += f" - Retrying automatically..."
                else:
                    message += f" - Max retries reached"

            # Determine priority based on error type and retry status
            if error_type in ["connection_lost", "websocket_error"] or retry_count >= max_retries:
                priority = NotificationPriority.HIGH
            else:
                priority = NotificationPriority.MEDIUM

            metadata = {
                "error_type": error_type,
                "symbol": symbol,
                "order_id": order_id,
                "error_message": error_message,
                "retry_count": retry_count,
                "max_retries": max_retries,
                "error_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.SYSTEM_ERROR,
                title=title,
                message=message,
                priority=priority,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Trading error notification failed",
                        user_id=user_id,
                        error_type=error_type,
                        error=str(e))
            return ""

    async def notify_connection_status(
        self,
        user_id: int,
        service: str,
        status: str,
        details: str = None
    ) -> str:
        """
        Notify user of service connection status change.

        Args:
            user_id: User's telegram ID
            service: Service name (exchange, websocket, database, etc.)
            status: Connection status (connected, disconnected, reconnecting)
            details: Additional details

        Returns:
            Notification ID
        """
        try:
            status_emojis = {
                "connected": "✅",
                "disconnected": "❌",
                "reconnecting": "🔄",
                "unstable": "⚠️"
            }

            emoji = status_emojis.get(status, "📡")

            if status == "connected":
                title = f"✅ {service.title()} Connected"
                message = f"{service.title()} connection restored"
                priority = NotificationPriority.MEDIUM
                notification_type = NotificationType.SYSTEM_RECOVERY

            elif status == "disconnected":
                title = f"❌ {service.title()} Disconnected"
                message = f"Lost connection to {service}"
                priority = NotificationPriority.HIGH
                notification_type = NotificationType.SYSTEM_ERROR

            elif status == "reconnecting":
                title = f"🔄 {service.title()} Reconnecting"
                message = f"Attempting to reconnect to {service}"
                priority = NotificationPriority.MEDIUM
                notification_type = NotificationType.SYSTEM_ERROR

            elif status == "unstable":
                title = f"⚠️ {service.title()} Unstable"
                message = f"Connection to {service} is unstable"
                priority = NotificationPriority.MEDIUM
                notification_type = NotificationType.SYSTEM_ERROR

            else:
                title = f"📡 {service.title()} Status"
                message = f"{service.title()} status: {status}"
                priority = NotificationPriority.LOW
                notification_type = NotificationType.SYSTEM_ERROR

            if details:
                message += f"\n📝 Details: {details}"

            # Add service-specific guidance
            if service == "exchange" and status == "disconnected":
                message += f"\n💡 Copy trading is paused until connection is restored"
            elif service == "websocket" and status == "disconnected":
                message += f"\n💡 Real-time updates are unavailable"
            elif service == "database" and status == "disconnected":
                message += f"\n💡 Data may not be saved until connection is restored"

            metadata = {
                "service": service,
                "status": status,
                "details": details,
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
            logger.error("Connection status notification failed",
                        user_id=user_id,
                        service=service,
                        error=str(e))
            return ""

    async def notify_maintenance(
        self,
        user_id: int,
        maintenance_type: str,
        start_time: datetime,
        estimated_duration: int,
        affected_services: list = None
    ) -> str:
        """
        Notify user of scheduled maintenance.

        Args:
            user_id: User's telegram ID
            maintenance_type: Type of maintenance
            start_time: Maintenance start time
            estimated_duration: Estimated duration in minutes
            affected_services: List of affected services

        Returns:
            Notification ID
        """
        try:
            title = "🔧 Scheduled Maintenance"

            message = f"Scheduled maintenance: {maintenance_type}\n"
            message += f"🕐 Start: {start_time.strftime('%Y-%m-%d %H:%M UTC')}\n"
            message += f"⏱️ Duration: ~{estimated_duration} minutes\n"

            if affected_services:
                services_text = ", ".join(affected_services)
                message += f"🔧 Affected: {services_text}\n"

            message += f"\n💡 Copy trading will be temporarily paused during maintenance."

            metadata = {
                "maintenance_type": maintenance_type,
                "start_time": start_time.isoformat(),
                "estimated_duration": estimated_duration,
                "affected_services": affected_services,
                "notification_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.SYSTEM_ERROR,
                title=title,
                message=message,
                priority=NotificationPriority.MEDIUM,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Maintenance notification failed",
                        user_id=user_id,
                        maintenance_type=maintenance_type,
                        error=str(e))
            return ""

    async def notify_recovery_complete(
        self,
        user_id: int,
        component: str,
        downtime_minutes: int,
        recovery_action: str = None
    ) -> str:
        """
        Notify user that system recovery is complete.

        Args:
            user_id: User's telegram ID
            component: Component that was recovered
            downtime_minutes: Total downtime in minutes
            recovery_action: Recovery action taken

        Returns:
            Notification ID
        """
        try:
            title = "✅ System Recovery Complete"

            message = f"{component.title()} has been restored\n"
            message += f"✅ Status: Fully operational\n"
            message += f"⏱️ Downtime: {downtime_minutes} minutes\n"

            if recovery_action:
                message += f"🔧 Recovery: {recovery_action}\n"

            message += f"\n🎉 Copy trading has resumed normal operation."

            metadata = {
                "component": component,
                "downtime_minutes": downtime_minutes,
                "recovery_action": recovery_action,
                "recovery_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.SYSTEM_RECOVERY,
                title=title,
                message=message,
                priority=NotificationPriority.MEDIUM,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Recovery notification failed",
                        user_id=user_id,
                        component=component,
                        error=str(e))
            return ""