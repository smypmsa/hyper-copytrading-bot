"""
Reusable UI components for consistent Telegram bot interface.

This module provides standardized UI components to eliminate duplication
and ensure consistent user experience across all bot features.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union

import structlog

from .keyboards import ButtonStyle

logger = structlog.get_logger()


class UIComponents:
    """Reusable UI components with consistent styling"""

    @staticmethod
    def user_status_display(
        user_data: Dict[str, Any],
        subscriptions: Optional[List[Dict[str, Any]]] = None,
        include_balance: bool = False,
    ) -> str:
        """Standardized user status display format"""
        if not user_data:
            return f"{ButtonStyle.STATUS_INACTIVE.value} <b>Not Registered</b>\n\nPlease register to access features."

        status_lines = []

        # Registration status
        status_lines.append(f"{ButtonStyle.STATUS_ACTIVE.value} <b>Account Active</b>")

        # API keys status
        has_api_keys = bool(user_data.get("encrypted_api_key"))
        if has_api_keys:
            status_lines.append(f"{ButtonStyle.SUCCESS.value} API Keys Configured")
        else:
            status_lines.append(f"{ButtonStyle.WARNING.value} API Keys Required")

        # Subscription status
        if subscriptions is not None:
            active_subs = [s for s in subscriptions if s.get("is_active")]
            total_subs = len(subscriptions)
            active_count = len(active_subs)

            if total_subs > 0:
                status_lines.append(
                    f"{ButtonStyle.LEADERS.value} Leaders: {active_count}/{total_subs} active"
                )
            else:
                status_lines.append(f"{ButtonStyle.INFO.value} No Leaders Added")

        # Account details
        created_at = user_data.get("created_at")
        if created_at:
            # Format registration date
            if isinstance(created_at, str):
                try:
                    created_date = datetime.fromisoformat(
                        created_at.replace("Z", "+00:00")
                    )
                    days_ago = (datetime.now() - created_date.replace(tzinfo=None)).days
                    status_lines.append(
                        f"{ButtonStyle.INFO.value} Registered {days_ago} days ago"
                    )
                except Exception:
                    pass

        return "\n".join(status_lines)

    @staticmethod
    def leader_list_item(
        leader_data: Dict[str, Any],
        subscription_data: Optional[Dict[str, Any]] = None,
        include_performance: bool = False,
    ) -> str:
        """Standardized leader list item formatting"""
        address = leader_data.get("address", "Unknown")
        name = leader_data.get("name") or f"Trader {address[:8]}..."

        # Status indicator
        is_active = False
        copy_ratio = 0
        if subscription_data:
            is_active = subscription_data.get("is_active", False)
            copy_ratio = subscription_data.get("copy_ratio", 0)

        status_icon = (
            ButtonStyle.STATUS_ACTIVE.value
            if is_active
            else ButtonStyle.STATUS_INACTIVE.value
        )

        # Basic info
        lines = [f"{status_icon} <b>{name}</b>"]
        lines.append(f"Address: <code>{address[:6]}...{address[-4:]}</code>")

        if subscription_data:
            lines.append(f"Copy Ratio: <code>{copy_ratio:.1%}</code>")

        # Performance data if available
        if include_performance and leader_data.get("performance_score"):
            score = leader_data.get("performance_score", 0)
            lines.append(f"Performance: <code>{score:.1f}%</code>")

        followers = leader_data.get("followers_count", 0)
        if followers > 0:
            lines.append(f"Followers: <code>{followers}</code>")

        return "\n".join(lines)

    @staticmethod
    def trade_summary_display(
        trade_data: Dict[str, Any], include_details: bool = False
    ) -> str:
        """Standardized trade summary formatting"""
        symbol = trade_data.get("symbol", "Unknown")
        side = trade_data.get("side", "").upper()
        size = trade_data.get("size", 0)
        price = trade_data.get("price", 0)

        # Side indicator
        side_icon = "🟢" if side == "BUY" else "🔴"

        lines = [f"{side_icon} <b>{symbol}</b> {side}"]
        lines.append(f"Size: <code>{size}</code>")
        lines.append(f"Price: <code>${price:.4f}</code>")

        if include_details:
            # Add timestamp
            created_at = trade_data.get("created_at")
            if created_at:
                try:
                    trade_time = datetime.fromisoformat(
                        created_at.replace("Z", "+00:00")
                    )
                    lines.append(
                        f"Time: <code>{trade_time.strftime('%H:%M:%S')}</code>"
                    )
                except Exception:
                    pass

            # Add status
            status = trade_data.get("status", "unknown")
            status_icons = {
                "filled": "✅",
                "pending": "⏳",
                "cancelled": "❌",
                "failed": "⚠️",
            }
            status_icon = status_icons.get(status.lower(), "❓")
            lines.append(f"Status: {status_icon} {status.title()}")

        return "\n".join(lines)

    @staticmethod
    def position_summary_display(
        position_data: Dict[str, Any], include_pnl: bool = True
    ) -> str:
        """Standardized position summary formatting"""
        symbol = position_data.get("symbol", "Unknown")
        size = position_data.get("size", 0)
        entry_price = position_data.get("entry_price", 0)

        # Position direction
        direction_icon = "📈" if size > 0 else "📉"
        direction = "LONG" if size > 0 else "SHORT"

        lines = [f"{direction_icon} <b>{symbol}</b> {direction}"]
        lines.append(f"Size: <code>{abs(size)}</code>")
        lines.append(f"Entry: <code>${entry_price:.4f}</code>")

        if include_pnl:
            unrealized_pnl = position_data.get("unrealized_pnl", 0)
            mark_price = position_data.get("mark_price", entry_price)

            if mark_price and mark_price != entry_price:
                lines.append(f"Mark: <code>${mark_price:.4f}</code>")

            if unrealized_pnl:
                pnl_icon = "💚" if unrealized_pnl > 0 else "❤️"
                lines.append(f"P&L: {pnl_icon} <code>${unrealized_pnl:.2f}</code>")

        return "\n".join(lines)

    @staticmethod
    def settings_display(settings_data: Dict[str, Any], category: str = "all") -> str:
        """Standardized settings display formatting"""
        lines = []

        if category in ["all", "risk"]:
            lines.append("⚖️ <b>Risk Settings</b>")
            max_position = settings_data.get("max_position_size", 1000)
            max_loss = settings_data.get("max_daily_loss", 100)
            max_leverage = settings_data.get("max_leverage", 5)

            lines.append(f"Max Position: <code>${max_position}</code>")
            lines.append(f"Daily Loss Limit: <code>${max_loss}</code>")
            lines.append(f"Max Leverage: <code>{max_leverage}x</code>")

        if category in ["all", "trading"]:
            if lines:  # Add separator if not first section
                lines.append("")

            lines.append("📈 <b>Trading Settings</b>")
            take_profit = settings_data.get("take_profit", 0.05)
            stop_loss = settings_data.get("stop_loss", 0.02)

            lines.append(f"Take Profit: <code>{take_profit:.1%}</code>")
            lines.append(f"Stop Loss: <code>{stop_loss:.1%}</code>")

        if category in ["all", "notifications"]:
            if lines:  # Add separator if not first section
                lines.append("")

            lines.append("🔔 <b>Notifications</b>")
            notifications_enabled = settings_data.get("notifications_enabled", True)
            status = "Enabled" if notifications_enabled else "Disabled"
            icon = (
                ButtonStyle.STATUS_ACTIVE.value
                if notifications_enabled
                else ButtonStyle.STATUS_INACTIVE.value
            )
            lines.append(f"Status: {icon} {status}")

        return "\n".join(lines)

    @staticmethod
    def analytics_summary_display(
        analytics_data: Dict[str, Any], period_days: int = 30
    ) -> str:
        """Standardized analytics summary formatting"""
        lines = [f"📊 <b>Analytics Summary</b> ({period_days} days)"]

        # P&L Summary
        total_pnl = analytics_data.get("total_pnl", 0)
        unrealized_pnl = analytics_data.get("unrealized_pnl", 0)
        realized_pnl = analytics_data.get("realized_pnl", 0)

        pnl_icon = "💚" if total_pnl >= 0 else "❤️"
        lines.append(f"Total P&L: {pnl_icon} <code>${total_pnl:.2f}</code>")
        lines.append(f"Unrealized: <code>${unrealized_pnl:.2f}</code>")
        lines.append(f"Realized: <code>${realized_pnl:.2f}</code>")

        # Trading Stats
        total_trades = analytics_data.get("total_trades", 0)
        win_rate = analytics_data.get("win_rate", 0)
        active_positions = analytics_data.get("active_positions", 0)

        lines.append("")
        lines.append("📈 <b>Trading Stats</b>")
        lines.append(f"Total Trades: <code>{total_trades}</code>")
        lines.append(f"Win Rate: <code>{win_rate:.1%}</code>")
        lines.append(f"Active Positions: <code>{active_positions}</code>")

        return "\n".join(lines)

    @staticmethod
    def create_progress_bar(
        current: Union[int, float],
        maximum: Union[int, float],
        width: int = 10,
        filled_char: str = "█",
        empty_char: str = "░",
    ) -> str:
        """Create a visual progress bar"""
        if maximum <= 0:
            return empty_char * width

        percentage = min(current / maximum, 1.0)
        filled_length = int(width * percentage)
        bar = filled_char * filled_length + empty_char * (width - filled_length)

        return f"{bar} {percentage:.1%}"

    @staticmethod
    def format_time_ago(timestamp: Union[str, datetime]) -> str:
        """Format timestamp as 'time ago' string"""
        try:
            if isinstance(timestamp, str):
                dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                dt = dt.replace(tzinfo=None)
            else:
                dt = timestamp

            now = datetime.now()
            diff = now - dt

            if diff.days > 0:
                return f"{diff.days} days ago"
            elif diff.seconds > 3600:
                hours = diff.seconds // 3600
                return f"{hours} hours ago"
            elif diff.seconds > 60:
                minutes = diff.seconds // 60
                return f"{minutes} minutes ago"
            else:
                return "Just now"

        except Exception as e:
            logger.warning(
                "Failed to format timestamp", timestamp=timestamp, error=str(e)
            )
            return "Unknown"

    @staticmethod
    def format_currency(
        amount: Union[int, float, Decimal], currency: str = "USD", decimals: int = 2
    ) -> str:
        """Format currency amount consistently"""
        try:
            if isinstance(amount, str):
                amount = float(amount)

            if currency.upper() == "USD":
                return f"${amount:.{decimals}f}"
            else:
                return f"{amount:.{decimals}f} {currency.upper()}"

        except Exception as e:
            logger.warning("Failed to format currency", amount=amount, error=str(e))
            return f"N/A {currency.upper()}"

    @staticmethod
    def format_percentage(
        value: Union[int, float, Decimal], decimals: int = 1, include_sign: bool = True
    ) -> str:
        """Format percentage consistently"""
        try:
            if isinstance(value, str):
                value = float(value)

            percentage = value * 100 if abs(value) <= 1 else value
            sign = "+" if percentage > 0 and include_sign else ""

            return f"{sign}{percentage:.{decimals}f}%"

        except Exception as e:
            logger.warning("Failed to format percentage", value=value, error=str(e))
            return "N/A%"

    @staticmethod
    def create_status_line(
        label: str, value: Any, icon: Optional[str] = None, format_type: str = "text"
    ) -> str:
        """Create a standardized status line"""
        if icon:
            label_text = f"{icon} {label}"
        else:
            label_text = label

        if format_type == "currency":
            value_text = UIComponents.format_currency(value)
        elif format_type == "percentage":
            value_text = UIComponents.format_percentage(value)
        elif format_type == "bool":
            value_text = "✅ Yes" if value else "❌ No"
        else:
            value_text = str(value)

        return f"{label_text}: <code>{value_text}</code>"


class NavigationContext:
    """Manage navigation context and breadcrumbs consistently"""

    def __init__(self, current_section: str, parent_section: Optional[str] = None) -> None:
        self.current = current_section
        self.parent = parent_section
        self.breadcrumb_map = {
            "main": "Main Menu",
            "wallet": "Wallet",
            "settings": "Settings",
            "copytrade": "Manage Leaders",
            "copycontrol": "Control Room",
            "monitor": "Monitor",
            "status": "Status",
            "help": "Help",
            "register": "Register",
            "analytics": "Analytics",
        }

    def get_breadcrumb(self) -> str:
        """Generate breadcrumb for current context"""
        if self.parent and self.parent in self.breadcrumb_map:
            parent_name = self.breadcrumb_map[self.parent]
            current_name = self.breadcrumb_map.get(self.current, self.current.title())
            return f"{parent_name} › {current_name}"
        else:
            return self.breadcrumb_map.get(self.current, self.current.title())

    def get_back_callback(self) -> str:
        """Get appropriate back navigation callback"""
        if self.parent:
            return f"hub_{self.parent}"
        else:
            return "hub_main"

    def create_breadcrumb_text(self, include_emoji: bool = True) -> str:
        """Create formatted breadcrumb text"""
        breadcrumb = self.get_breadcrumb()
        if include_emoji:
            return f"🧭 {breadcrumb}"
        return breadcrumb
