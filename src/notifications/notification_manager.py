"""
Central notification management system for copy trading bot.
"""

from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass
import structlog

logger = structlog.get_logger()


class NotificationChannel(Enum):
    """Available notification channels."""
    TELEGRAM = "telegram"
    EMAIL = "email"
    IN_APP = "in_app"
    WEBHOOK = "webhook"


class NotificationPriority(Enum):
    """Notification priority levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class NotificationType(Enum):
    """Types of notifications."""
    TRADE_EXECUTED = "trade_executed"
    TRADE_FAILED = "trade_failed"
    POSITION_OPENED = "position_opened"
    POSITION_CLOSED = "position_closed"
    POSITION_UPDATED = "position_updated"
    RISK_WARNING = "risk_warning"
    RISK_VIOLATION = "risk_violation"
    SYSTEM_ERROR = "system_error"
    SYSTEM_RECOVERY = "system_recovery"
    PERFORMANCE_MILESTONE = "performance_milestone"
    LEADER_DISCONNECTED = "leader_disconnected"
    LEADER_RECONNECTED = "leader_reconnected"


@dataclass
class NotificationMessage:
    """Notification message data structure."""
    id: str
    user_id: int
    notification_type: NotificationType
    title: str
    message: str
    priority: NotificationPriority
    channels: List[NotificationChannel]
    metadata: Dict[str, Any]
    created_at: datetime
    sent_at: Optional[datetime] = None
    read_at: Optional[datetime] = None
    retry_count: int = 0
    max_retries: int = 3


class NotificationManager:
    """
    Central notification management system.

    Handles routing, queuing, rate limiting, and delivery of notifications
    across multiple channels with appropriate fallbacks and retry logic.
    """

    def __init__(self, db_manager, telegram_bot=None):
        self.db = db_manager
        self.telegram_bot = telegram_bot
        self.pending_notifications: Dict[str, NotificationMessage] = {}
        self.user_preferences: Dict[int, Dict[str, Any]] = {}
        self.rate_limits: Dict[int, List[datetime]] = {}
        self.notification_counter = 0

    async def send_notification(
        self,
        user_id: int,
        notification_type: NotificationType,
        title: str,
        message: str,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        metadata: Dict[str, Any] = None,
        force_channels: List[NotificationChannel] = None
    ) -> str:
        """
        Send notification to user through appropriate channels.

        Args:
            user_id: Target user ID
            notification_type: Type of notification
            title: Notification title
            message: Notification message
            priority: Priority level
            metadata: Additional data
            force_channels: Override user preferences for channels

        Returns:
            Notification ID
        """
        try:
            # Generate notification ID
            self.notification_counter += 1
            notification_id = f"notif_{self.notification_counter}_{int(datetime.utcnow().timestamp())}"

            # Determine channels based on user preferences or force override
            if force_channels:
                channels = force_channels
            else:
                channels = await self._get_user_notification_channels(user_id, notification_type, priority)

            # Check rate limits
            if not await self._check_rate_limit(user_id, priority):
                logger.warning("Rate limit exceeded for user",
                             user_id=user_id,
                             notification_type=notification_type.value)
                return notification_id

            # Create notification message
            notification = NotificationMessage(
                id=notification_id,
                user_id=user_id,
                notification_type=notification_type,
                title=title,
                message=message,
                priority=priority,
                channels=channels,
                metadata=metadata or {},
                created_at=datetime.utcnow()
            )

            # Store in pending notifications
            self.pending_notifications[notification_id] = notification

            # Send through each channel
            success_count = 0
            for channel in channels:
                try:
                    success = await self._send_to_channel(notification, channel)
                    if success:
                        success_count += 1
                except Exception as e:
                    logger.error("Channel delivery failed",
                               notification_id=notification_id,
                               channel=channel.value,
                               error=str(e))

            # Mark as sent if at least one channel succeeded
            if success_count > 0:
                notification.sent_at = datetime.utcnow()
                await self._store_notification(notification)
                logger.info("Notification sent",
                           notification_id=notification_id,
                           user_id=user_id,
                           channels_success=success_count,
                           channels_total=len(channels))
            else:
                logger.error("All notification channels failed",
                           notification_id=notification_id,
                           user_id=user_id)

            return notification_id

        except Exception as e:
            logger.error("Notification sending failed",
                        user_id=user_id,
                        notification_type=notification_type.value,
                        error=str(e))
            return notification_id

    async def _get_user_notification_channels(
        self,
        user_id: int,
        notification_type: NotificationType,
        priority: NotificationPriority
    ) -> List[NotificationChannel]:
        """Get preferred notification channels for user."""
        try:
            # Get user preferences from database
            preferences = await self.db.get_user_notification_preferences(user_id)

            if not preferences:
                # Default preferences based on priority
                if priority in [NotificationPriority.HIGH, NotificationPriority.URGENT]:
                    return [NotificationChannel.TELEGRAM, NotificationChannel.IN_APP]
                else:
                    return [NotificationChannel.IN_APP]

            # Parse preferences based on notification type and priority
            channels = []

            # High/urgent priority notifications always go to Telegram if enabled
            if (priority in [NotificationPriority.HIGH, NotificationPriority.URGENT] and
                preferences.get("telegram_enabled", True)):
                channels.append(NotificationChannel.TELEGRAM)

            # Check specific type preferences
            type_preferences = preferences.get("notification_types", {})
            type_setting = type_preferences.get(notification_type.value, {})

            if type_setting.get("telegram", True) and NotificationChannel.TELEGRAM not in channels:
                channels.append(NotificationChannel.TELEGRAM)

            if type_setting.get("email", False):
                channels.append(NotificationChannel.EMAIL)

            # Always include in-app for record keeping
            channels.append(NotificationChannel.IN_APP)

            return channels

        except Exception as e:
            logger.error("Error getting user notification channels",
                        user_id=user_id,
                        error=str(e))
            # Fallback to default channels
            return [NotificationChannel.TELEGRAM, NotificationChannel.IN_APP]

    async def _check_rate_limit(self, user_id: int, priority: NotificationPriority) -> bool:
        """Check if user is within rate limits."""
        try:
            now = datetime.utcnow()
            window = timedelta(minutes=5)  # 5-minute window

            # Rate limits by priority (notifications per 5 minutes)
            limits = {
                NotificationPriority.LOW: 5,
                NotificationPriority.MEDIUM: 10,
                NotificationPriority.HIGH: 15,
                NotificationPriority.URGENT: 20
            }

            limit = limits.get(priority, 10)

            # Clean old timestamps
            if user_id not in self.rate_limits:
                self.rate_limits[user_id] = []

            self.rate_limits[user_id] = [
                ts for ts in self.rate_limits[user_id]
                if now - ts < window
            ]

            # Check limit
            if len(self.rate_limits[user_id]) >= limit:
                return False

            # Add current timestamp
            self.rate_limits[user_id].append(now)
            return True

        except Exception as e:
            logger.error("Rate limit check failed", user_id=user_id, error=str(e))
            return True  # Allow on error

    async def _send_to_channel(
        self,
        notification: NotificationMessage,
        channel: NotificationChannel
    ) -> bool:
        """Send notification to specific channel."""
        try:
            if channel == NotificationChannel.TELEGRAM:
                return await self._send_telegram(notification)
            elif channel == NotificationChannel.EMAIL:
                return await self._send_email(notification)
            elif channel == NotificationChannel.IN_APP:
                return await self._send_in_app(notification)
            elif channel == NotificationChannel.WEBHOOK:
                return await self._send_webhook(notification)
            else:
                logger.warning("Unknown notification channel", channel=channel.value)
                return False

        except Exception as e:
            logger.error("Channel send failed",
                        notification_id=notification.id,
                        channel=channel.value,
                        error=str(e))
            return False

    async def _send_telegram(self, notification: NotificationMessage) -> bool:
        """Send notification via Telegram."""
        try:
            if not self.telegram_bot:
                logger.warning("Telegram bot not configured")
                return False

            # Format message based on notification type
            message = await self._format_telegram_message(notification)

            # Send message
            await self.telegram_bot.send_message(
                chat_id=notification.user_id,
                text=message,
                parse_mode="HTML"
            )

            return True

        except Exception as e:
            logger.error("Telegram send failed",
                        notification_id=notification.id,
                        error=str(e))
            return False

    async def _send_email(self, notification: NotificationMessage) -> bool:
        """Send notification via email."""
        try:
            # Get user email
            user_email = await self.db.get_user_email(notification.user_id)
            if not user_email:
                logger.warning("No email address for user", user_id=notification.user_id)
                return False

            # Email sending would be implemented here
            # For now, just log the intention
            logger.info("Email notification would be sent",
                       notification_id=notification.id,
                       user_email=user_email,
                       subject=notification.title)

            return True

        except Exception as e:
            logger.error("Email send failed",
                        notification_id=notification.id,
                        error=str(e))
            return False

    async def _send_in_app(self, notification: NotificationMessage) -> bool:
        """Store notification for in-app display."""
        try:
            # Store in database for in-app notifications
            success = await self.db.store_in_app_notification(
                user_id=notification.user_id,
                notification_type=notification.notification_type.value,
                title=notification.title,
                message=notification.message,
                priority=notification.priority.value,
                metadata=notification.metadata,
                created_at=notification.created_at
            )

            return success

        except Exception as e:
            logger.error("In-app store failed",
                        notification_id=notification.id,
                        error=str(e))
            return False

    async def _send_webhook(self, notification: NotificationMessage) -> bool:
        """Send notification via webhook."""
        try:
            # Webhook sending would be implemented here
            logger.info("Webhook notification would be sent",
                       notification_id=notification.id)
            return True

        except Exception as e:
            logger.error("Webhook send failed",
                        notification_id=notification.id,
                        error=str(e))
            return False

    async def _format_telegram_message(self, notification: NotificationMessage) -> str:
        """Format notification for Telegram display."""
        # Priority emoji mapping
        priority_emojis = {
            NotificationPriority.LOW: "ℹ️",
            NotificationPriority.MEDIUM: "📊",
            NotificationPriority.HIGH: "⚠️",
            NotificationPriority.URGENT: "🚨"
        }

        # Type-specific emojis
        type_emojis = {
            NotificationType.TRADE_EXECUTED: "✅",
            NotificationType.TRADE_FAILED: "❌",
            NotificationType.POSITION_OPENED: "📈",
            NotificationType.POSITION_CLOSED: "📉",
            NotificationType.POSITION_UPDATED: "📊",
            NotificationType.RISK_WARNING: "⚠️",
            NotificationType.RISK_VIOLATION: "🚨",
            NotificationType.SYSTEM_ERROR: "❌",
            NotificationType.SYSTEM_RECOVERY: "✅",
            NotificationType.PERFORMANCE_MILESTONE: "🎯",
            NotificationType.LEADER_DISCONNECTED: "⚡",
            NotificationType.LEADER_RECONNECTED: "🔗"
        }

        priority_emoji = priority_emojis.get(notification.priority, "📊")
        type_emoji = type_emojis.get(notification.notification_type, "📊")

        message = f"{priority_emoji} {type_emoji} <b>{notification.title}</b>\n\n"
        message += f"{notification.message}\n"

        # Add metadata if present
        if notification.metadata:
            if "symbol" in notification.metadata:
                message += f"\n💰 <b>Symbol:</b> {notification.metadata['symbol']}"
            if "amount" in notification.metadata:
                message += f"\n💵 <b>Amount:</b> {notification.metadata['amount']}"
            if "price" in notification.metadata:
                message += f"\n💲 <b>Price:</b> {notification.metadata['price']}"
            if "pnl" in notification.metadata:
                pnl = float(notification.metadata['pnl'])
                pnl_emoji = "📈" if pnl >= 0 else "📉"
                message += f"\n{pnl_emoji} <b>P&L:</b> {pnl:+.2f}"

        message += f"\n\n🕐 <i>{notification.created_at.strftime('%Y-%m-%d %H:%M:%S UTC')}</i>"

        return message

    async def _store_notification(self, notification: NotificationMessage) -> bool:
        """Store notification in database for history and tracking."""
        try:
            return await self.db.store_notification(
                notification_id=notification.id,
                user_id=notification.user_id,
                notification_type=notification.notification_type.value,
                title=notification.title,
                message=notification.message,
                priority=notification.priority.value,
                channels=[c.value for c in notification.channels],
                metadata=notification.metadata,
                created_at=notification.created_at,
                sent_at=notification.sent_at
            )

        except Exception as e:
            logger.error("Notification storage failed",
                        notification_id=notification.id,
                        error=str(e))
            return False

    async def mark_as_read(self, notification_id: str, user_id: int) -> bool:
        """Mark notification as read by user."""
        try:
            if notification_id in self.pending_notifications:
                self.pending_notifications[notification_id].read_at = datetime.utcnow()

            return await self.db.mark_notification_read(notification_id, user_id, datetime.utcnow())

        except Exception as e:
            logger.error("Mark notification read failed",
                        notification_id=notification_id,
                        user_id=user_id,
                        error=str(e))
            return False

    async def get_user_notifications(
        self,
        user_id: int,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Get notifications for user."""
        try:
            return await self.db.get_user_notifications(user_id, unread_only, limit, offset)

        except Exception as e:
            logger.error("Get user notifications failed",
                        user_id=user_id,
                        error=str(e))
            return []

    async def update_user_preferences(
        self,
        user_id: int,
        preferences: Dict[str, Any]
    ) -> bool:
        """Update user notification preferences."""
        try:
            success = await self.db.update_user_notification_preferences(user_id, preferences)
            if success:
                self.user_preferences[user_id] = preferences
            return success

        except Exception as e:
            logger.error("Update user preferences failed",
                        user_id=user_id,
                        error=str(e))
            return False