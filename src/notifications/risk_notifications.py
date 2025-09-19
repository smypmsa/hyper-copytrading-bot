"""
Risk management notification service for position limits, account balance alerts, and risk threshold warnings.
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


class RiskNotificationService:
    """
    Service for sending risk management notifications to users.

    Handles notifications for:
    - Position size limit warnings
    - Account balance alerts
    - Risk threshold notifications
    - Margin and leverage warnings
    - Drawdown alerts
    """

    def __init__(self, notification_manager: NotificationManager):
        self.notification_manager = notification_manager

    async def notify_position_limit_warning(
        self,
        user_id: int,
        symbol: str,
        requested_size: str,
        max_allowed_size: str,
        current_position: str = "0",
        limit_type: str = "position_size"
    ) -> str:
        """
        Notify user of position size limit warning.

        Args:
            user_id: User's telegram ID
            symbol: Trading symbol
            requested_size: Requested position size
            max_allowed_size: Maximum allowed size
            current_position: Current position size
            limit_type: Type of limit (position_size, portfolio_exposure, etc.)

        Returns:
            Notification ID
        """
        try:
            title = "⚠️ Position Limit Warning"

            message = f"Position size limit exceeded for {symbol}\n"
            message += f"📊 Requested: {requested_size}\n"
            message += f"🚫 Max Allowed: {max_allowed_size}\n"

            if Decimal(current_position) != 0:
                message += f"📈 Current Position: {current_position}\n"

            message += f"\n💡 Please adjust your position size or risk settings."

            # Add specific guidance based on limit type
            if limit_type == "position_size":
                message += f"\n\n🔧 You can increase position limits in Settings → Risk Management"
            elif limit_type == "portfolio_exposure":
                message += f"\n\n🔧 Consider reducing exposure in other positions first"
            elif limit_type == "leverage":
                message += f"\n\n🔧 Current trade would exceed maximum leverage limits"

            metadata = {
                "symbol": symbol,
                "requested_size": requested_size,
                "max_allowed_size": max_allowed_size,
                "current_position": current_position,
                "limit_type": limit_type,
                "warning_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.RISK_WARNING,
                title=title,
                message=message,
                priority=NotificationPriority.HIGH,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Position limit warning notification failed",
                        user_id=user_id,
                        symbol=symbol,
                        error=str(e))
            return ""

    async def notify_account_balance_alert(
        self,
        user_id: int,
        current_balance: str,
        threshold_balance: str,
        threshold_percentage: float,
        alert_type: str = "low_balance"
    ) -> str:
        """
        Notify user of account balance alert.

        Args:
            user_id: User's telegram ID
            current_balance: Current account balance
            threshold_balance: Threshold balance that triggered alert
            threshold_percentage: Threshold percentage
            alert_type: Type of alert (low_balance, margin_call, etc.)

        Returns:
            Notification ID
        """
        try:
            alert_emojis = {
                "low_balance": "💰",
                "margin_call": "🚨",
                "critical_balance": "🔴",
                "balance_recovery": "💚"
            }

            emoji = alert_emojis.get(alert_type, "💰")

            if alert_type == "low_balance":
                title = f"{emoji} Low Balance Warning"
                message = f"Account balance is running low\n"
                message += f"💰 Current Balance: ${current_balance}\n"
                message += f"⚠️ Warning Threshold: ${threshold_balance} ({threshold_percentage}%)\n"
                message += f"\n💡 Consider adding funds to continue trading safely."
                priority = NotificationPriority.HIGH

            elif alert_type == "margin_call":
                title = f"{emoji} Margin Call Alert"
                message = f"URGENT: Margin call triggered!\n"
                message += f"💰 Current Balance: ${current_balance}\n"
                message += f"🚨 Margin Threshold: ${threshold_balance}\n"
                message += f"\n⚡ Immediate action required to avoid liquidation!"
                priority = NotificationPriority.URGENT

            elif alert_type == "critical_balance":
                title = f"{emoji} Critical Balance Alert"
                message = f"CRITICAL: Account balance critically low!\n"
                message += f"💰 Current Balance: ${current_balance}\n"
                message += f"🔴 Critical Level: ${threshold_balance}\n"
                message += f"\n🚨 Risk of account liquidation!"
                priority = NotificationPriority.URGENT

            elif alert_type == "balance_recovery":
                title = f"{emoji} Balance Recovery"
                message = f"Account balance has recovered\n"
                message += f"💰 Current Balance: ${current_balance}\n"
                message += f"✅ Above Threshold: ${threshold_balance}\n"
                message += f"\n🎉 Normal trading can resume."
                priority = NotificationPriority.MEDIUM

            else:
                title = f"{emoji} Balance Alert"
                message = f"Balance alert triggered\n"
                message += f"💰 Current: ${current_balance}\n"
                message += f"⚠️ Threshold: ${threshold_balance}"
                priority = NotificationPriority.HIGH

            metadata = {
                "current_balance": current_balance,
                "threshold_balance": threshold_balance,
                "threshold_percentage": threshold_percentage,
                "alert_type": alert_type,
                "alert_time": datetime.utcnow().isoformat()
            }

            # Force Telegram for urgent alerts
            force_channels = None
            if priority == NotificationPriority.URGENT:
                force_channels = [NotificationChannel.TELEGRAM, NotificationChannel.IN_APP]

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.RISK_WARNING,
                title=title,
                message=message,
                priority=priority,
                metadata=metadata,
                force_channels=force_channels
            )

        except Exception as e:
            logger.error("Account balance alert notification failed",
                        user_id=user_id,
                        alert_type=alert_type,
                        error=str(e))
            return ""

    async def notify_risk_threshold_exceeded(
        self,
        user_id: int,
        risk_metric: str,
        current_value: str,
        threshold_value: str,
        action_taken: str = None
    ) -> str:
        """
        Notify user of risk threshold violation.

        Args:
            user_id: User's telegram ID
            risk_metric: Risk metric that was exceeded
            current_value: Current value of the metric
            threshold_value: Threshold that was exceeded
            action_taken: Automatic action taken (if any)

        Returns:
            Notification ID
        """
        try:
            risk_emojis = {
                "max_drawdown": "📉",
                "daily_loss": "📊",
                "portfolio_risk": "⚖️",
                "leverage_ratio": "📈",
                "correlation_risk": "🔗",
                "volatility": "📊"
            }

            emoji = risk_emojis.get(risk_metric, "⚠️")
            title = f"🚨 Risk Threshold Exceeded"

            # Format message based on risk metric
            if risk_metric == "max_drawdown":
                message = f"Maximum drawdown limit exceeded!\n"
                message += f"📉 Current Drawdown: {current_value}%\n"
                message += f"🚫 Max Allowed: {threshold_value}%"

            elif risk_metric == "daily_loss":
                message = f"Daily loss limit exceeded!\n"
                message += f"📊 Today's Loss: ${current_value}\n"
                message += f"🚫 Daily Limit: ${threshold_value}"

            elif risk_metric == "portfolio_risk":
                message = f"Portfolio risk limit exceeded!\n"
                message += f"⚖️ Current Risk: {current_value}%\n"
                message += f"🚫 Max Risk: {threshold_value}%"

            elif risk_metric == "leverage_ratio":
                message = f"Leverage ratio limit exceeded!\n"
                message += f"📈 Current Leverage: {current_value}x\n"
                message += f"🚫 Max Leverage: {threshold_value}x"

            elif risk_metric == "correlation_risk":
                message = f"Position correlation risk too high!\n"
                message += f"🔗 Correlation Level: {current_value}%\n"
                message += f"🚫 Max Correlation: {threshold_value}%"

            elif risk_metric == "volatility":
                message = f"Portfolio volatility too high!\n"
                message += f"📊 Current Volatility: {current_value}%\n"
                message += f"🚫 Max Volatility: {threshold_value}%"

            else:
                message = f"Risk metric '{risk_metric}' exceeded threshold!\n"
                message += f"⚠️ Current: {current_value}\n"
                message += f"🚫 Threshold: {threshold_value}"

            if action_taken:
                message += f"\n\n⚡ Action Taken: {action_taken}"
            else:
                message += f"\n\n💡 Please review your positions and risk settings."

            metadata = {
                "risk_metric": risk_metric,
                "current_value": current_value,
                "threshold_value": threshold_value,
                "action_taken": action_taken,
                "violation_time": datetime.utcnow().isoformat()
            }

            # Risk violations are high priority
            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.RISK_VIOLATION,
                title=title,
                message=message,
                priority=NotificationPriority.HIGH,
                metadata=metadata,
                force_channels=[NotificationChannel.TELEGRAM, NotificationChannel.IN_APP]
            )

        except Exception as e:
            logger.error("Risk threshold notification failed",
                        user_id=user_id,
                        risk_metric=risk_metric,
                        error=str(e))
            return ""

    async def notify_leverage_warning(
        self,
        user_id: int,
        symbol: str,
        requested_leverage: str,
        max_leverage: str,
        current_leverage: str
    ) -> str:
        """
        Notify user of leverage limit warning.

        Args:
            user_id: User's telegram ID
            symbol: Trading symbol
            requested_leverage: Requested leverage
            max_leverage: Maximum allowed leverage
            current_leverage: Current account leverage

        Returns:
            Notification ID
        """
        try:
            title = "📈 Leverage Limit Warning"

            message = f"Leverage limit exceeded for {symbol}\n"
            message += f"📈 Requested: {requested_leverage}x\n"
            message += f"🚫 Max Allowed: {max_leverage}x\n"
            message += f"📊 Current Portfolio: {current_leverage}x\n"
            message += f"\n💡 Reduce position size or close other positions to proceed."

            metadata = {
                "symbol": symbol,
                "requested_leverage": requested_leverage,
                "max_leverage": max_leverage,
                "current_leverage": current_leverage,
                "warning_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.RISK_WARNING,
                title=title,
                message=message,
                priority=NotificationPriority.HIGH,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Leverage warning notification failed",
                        user_id=user_id,
                        symbol=symbol,
                        error=str(e))
            return ""

    async def notify_drawdown_alert(
        self,
        user_id: int,
        current_drawdown: str,
        max_drawdown: str,
        severity: str = "warning"
    ) -> str:
        """
        Notify user of portfolio drawdown alert.

        Args:
            user_id: User's telegram ID
            current_drawdown: Current drawdown percentage
            max_drawdown: Maximum allowed drawdown
            severity: Alert severity (warning, critical)

        Returns:
            Notification ID
        """
        try:
            if severity == "critical":
                title = "🚨 Critical Drawdown Alert"
                emoji = "🔴"
                priority = NotificationPriority.URGENT
                force_channels = [NotificationChannel.TELEGRAM, NotificationChannel.IN_APP]
            else:
                title = "⚠️ Drawdown Warning"
                emoji = "📉"
                priority = NotificationPriority.HIGH
                force_channels = None

            message = f"{emoji} Portfolio drawdown alert\n"
            message += f"📉 Current Drawdown: {current_drawdown}%\n"
            message += f"🚫 Alert Threshold: {max_drawdown}%\n"

            if severity == "critical":
                message += f"\n🚨 CRITICAL: Consider closing positions to limit losses!"
            else:
                message += f"\n💡 Monitor positions closely and consider risk management."

            metadata = {
                "current_drawdown": current_drawdown,
                "max_drawdown": max_drawdown,
                "severity": severity,
                "alert_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.RISK_WARNING,
                title=title,
                message=message,
                priority=priority,
                metadata=metadata,
                force_channels=force_channels
            )

        except Exception as e:
            logger.error("Drawdown alert notification failed",
                        user_id=user_id,
                        severity=severity,
                        error=str(e))
            return ""

    async def notify_correlation_warning(
        self,
        user_id: int,
        symbols: list,
        correlation_percentage: str,
        max_correlation: str
    ) -> str:
        """
        Notify user of high correlation between positions.

        Args:
            user_id: User's telegram ID
            symbols: List of correlated symbols
            correlation_percentage: Correlation percentage
            max_correlation: Maximum allowed correlation

        Returns:
            Notification ID
        """
        try:
            title = "🔗 Position Correlation Warning"

            symbols_text = ", ".join(symbols)
            message = f"High correlation detected between positions\n"
            message += f"🔗 Symbols: {symbols_text}\n"
            message += f"📊 Correlation: {correlation_percentage}%\n"
            message += f"🚫 Max Allowed: {max_correlation}%\n"
            message += f"\n💡 Consider reducing exposure to correlated assets."

            metadata = {
                "symbols": symbols,
                "correlation_percentage": correlation_percentage,
                "max_correlation": max_correlation,
                "warning_time": datetime.utcnow().isoformat()
            }

            return await self.notification_manager.send_notification(
                user_id=user_id,
                notification_type=NotificationType.RISK_WARNING,
                title=title,
                message=message,
                priority=NotificationPriority.MEDIUM,
                metadata=metadata
            )

        except Exception as e:
            logger.error("Correlation warning notification failed",
                        user_id=user_id,
                        symbols=symbols,
                        error=str(e))
            return ""