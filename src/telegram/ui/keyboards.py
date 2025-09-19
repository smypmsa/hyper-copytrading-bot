"""
Centralized keyboard management for Telegram bot UI.

This module provides a unified system for creating and managing inline keyboards
with consistent styling, button labels, and callback patterns.
"""

from typing import List, Dict, Any, Optional, Tuple
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from enum import Enum


class ButtonStyle(Enum):
    """Standard button styles with consistent emoji usage."""

    PRIMARY = "🔵"
    SECONDARY = "⚪"
    SUCCESS = "✅"
    WARNING = "⚠️"
    DANGER = "❌"
    INFO = "ℹ️"
    BACK = "←"
    HOME = "🏠"
    SETTINGS = "⚙️"
    STATS = "📊"
    TRADING = "📈"
    WALLET = "💰"
    LEADERS = "👥"
    ANALYTICS = "📊"
    STATUS_ACTIVE = "🟢"
    STATUS_INACTIVE = "🔴"
    STATUS_PAUSED = "⏸️"
    PLAY = "▶️"
    PAUSE = "⏸️"
    STOP = "⏹️"
    EDIT = "✏️"
    DELETE = "🗑️"
    ADD = "➕"
    REMOVE = "➖"


class CallbackPattern:
    """Standard callback data patterns for consistent handling."""

    # Main navigation patterns
    MAIN_MENU = "hub_main"
    NAVIGATION = "nav"

    # Feature-specific patterns
    WALLET = "wallet"
    LEADERS = "leaders"
    COPYTRADING = "copy"
    SETTINGS = "settings"
    ANALYTICS = "analytics"

    # Action patterns
    VIEW = "view"
    EDIT = "edit"
    ADD = "add"
    REMOVE = "remove"
    START = "start"
    STOP = "stop"
    PAUSE = "pause"
    RESUME = "resume"
    CONFIRM = "confirm"
    CANCEL = "cancel"

    @staticmethod
    def build(category: str, action: str, item_id: Optional[str] = None) -> str:
        """Build standardized callback data."""
        if item_id:
            return f"{category}_{action}_{item_id}"
        return f"{category}_{action}"


class StandardButtons:
    """Pre-defined standard buttons with consistent labels and callbacks."""

    @staticmethod
    def back_to_main() -> InlineKeyboardButton:
        """Standard back to main menu button."""
        return InlineKeyboardButton(
            text=f"{ButtonStyle.BACK.value} Main Menu",
            callback_data=CallbackPattern.MAIN_MENU,
        )

    @staticmethod
    def cancel() -> InlineKeyboardButton:
        """Standard cancel operation button."""
        return InlineKeyboardButton(
            text=f"{ButtonStyle.DANGER.value} Cancel",
            callback_data=CallbackPattern.build("action", CallbackPattern.CANCEL),
        )

    @staticmethod
    def confirm(action: str, item_id: Optional[str] = None) -> InlineKeyboardButton:
        """Standard confirmation button."""
        return InlineKeyboardButton(
            text=f"{ButtonStyle.SUCCESS.value} Confirm",
            callback_data=CallbackPattern.build("confirm", action, item_id),
        )

    @staticmethod
    def edit(category: str, item_id: str) -> InlineKeyboardButton:
        """Standard edit button."""
        return InlineKeyboardButton(
            text=f"{ButtonStyle.EDIT.value} Edit",
            callback_data=CallbackPattern.build(
                category, CallbackPattern.EDIT, item_id
            ),
        )

    @staticmethod
    def delete(category: str, item_id: str) -> InlineKeyboardButton:
        """Standard delete button."""
        return InlineKeyboardButton(
            text=f"{ButtonStyle.DELETE.value} Remove",
            callback_data=CallbackPattern.build(
                category, CallbackPattern.REMOVE, item_id
            ),
        )

    @staticmethod
    def add(category: str) -> InlineKeyboardButton:
        """Standard add button."""
        return InlineKeyboardButton(
            text=f"{ButtonStyle.ADD.value} Add",
            callback_data=CallbackPattern.build(category, CallbackPattern.ADD),
        )


class KeyboardFactory:
    """Factory class for creating standardized keyboards."""

    @staticmethod
    def main_menu() -> InlineKeyboardMarkup:
        """Create the main menu keyboard."""
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.WALLET.value} Wallet",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.NAVIGATION, CallbackPattern.WALLET
                        ),
                    ),
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.LEADERS.value} Manage Leaders",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.NAVIGATION, CallbackPattern.LEADERS
                        ),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.TRADING.value} Copy Trading",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.NAVIGATION, CallbackPattern.COPYTRADING
                        ),
                    ),
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.ANALYTICS.value} Analytics",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.NAVIGATION, CallbackPattern.ANALYTICS
                        ),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.SETTINGS.value} Settings",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.NAVIGATION, CallbackPattern.SETTINGS
                        ),
                    )
                ],
            ]
        )

    @staticmethod
    def wallet_menu() -> InlineKeyboardMarkup:
        """Create wallet management keyboard."""
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.INFO.value} Check Balance",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.WALLET, CallbackPattern.VIEW, "balance"
                        ),
                    ),
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.EDIT.value} Update API Keys",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.WALLET, CallbackPattern.EDIT, "keys"
                        ),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.STATS.value} View Details",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.WALLET, CallbackPattern.VIEW, "details"
                        ),
                    )
                ],
                [StandardButtons.back_to_main()],
            ]
        )

    @staticmethod
    def leaders_menu() -> InlineKeyboardMarkup:
        """Create leaders management keyboard."""
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.ADD.value} Add Leader",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.LEADERS, CallbackPattern.ADD
                        ),
                    ),
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.EDIT.value} Edit Leaders",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.LEADERS, CallbackPattern.EDIT
                        ),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.INFO.value} View Leaders",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.LEADERS, CallbackPattern.VIEW
                        ),
                    )
                ],
                [StandardButtons.back_to_main()],
            ]
        )

    @staticmethod
    def copy_trading_menu() -> InlineKeyboardMarkup:
        """Create copy trading control keyboard."""
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.PLAY.value} Start Copying",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.COPYTRADING, CallbackPattern.START
                        ),
                    ),
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.PAUSE.value} Pause Copying",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.COPYTRADING, CallbackPattern.PAUSE
                        ),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.STOP.value} Stop Copying",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.COPYTRADING, CallbackPattern.STOP
                        ),
                    ),
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.INFO.value} View Status",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.COPYTRADING, CallbackPattern.VIEW, "status"
                        ),
                    ),
                ],
                [StandardButtons.back_to_main()],
            ]
        )

    @staticmethod
    def analytics_menu() -> InlineKeyboardMarkup:
        """Create analytics keyboard."""
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.STATS.value} Performance",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.ANALYTICS,
                            CallbackPattern.VIEW,
                            "performance",
                        ),
                    ),
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.TRADING.value} Trade History",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.ANALYTICS, CallbackPattern.VIEW, "history"
                        ),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=f"{ButtonStyle.INFO.value} Portfolio",
                        callback_data=CallbackPattern.build(
                            CallbackPattern.ANALYTICS, CallbackPattern.VIEW, "portfolio"
                        ),
                    )
                ],
                [StandardButtons.back_to_main()],
            ]
        )

    @staticmethod
    def settings_menu(settings_data: Optional[Dict[str, Any]] = None) -> InlineKeyboardMarkup:
        """Create settings keyboard with current values."""
        if not settings_data:
            settings_data = {
                "take_profit": 0.05,
                "stop_loss": 0.02,
                "max_position_size": 1000,
                "notifications_enabled": True,
            }

        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"Take Profit: {settings_data.get('take_profit', 0.05) * 100:.1f}%",
                        callback_data="settings_take_profit",
                    ),
                    InlineKeyboardButton(
                        text=f"Stop Loss: {settings_data.get('stop_loss', 0.02) * 100:.1f}%",
                        callback_data="settings_stop_loss",
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=f"Max Position: ${settings_data.get('max_position_size', 1000)}",
                        callback_data="settings_max_position",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"Notifications: {'ON' if settings_data.get('notifications_enabled', True) else 'OFF'}",
                        callback_data="settings_notifications",
                    )
                ],
                [StandardButtons.back_to_main()],
            ]
        )

    @staticmethod
    def leader_list(
        leaders: List[Dict[str, Any]], action: str = "view"
    ) -> InlineKeyboardMarkup:
        """Create dynamic leader list keyboard."""
        keyboard = []

        for leader in leaders:
            leader_id = str(leader.get("id", leader.get("address", "")))
            leader_name = leader.get("name", leader.get("address", "Unknown"))[:20]

            # Status indicator
            if leader.get("is_active", False):
                status_icon = ButtonStyle.STATUS_ACTIVE.value
            else:
                status_icon = ButtonStyle.STATUS_INACTIVE.value

            button_text = f"{status_icon} {leader_name}"
            callback_data = CallbackPattern.build(
                CallbackPattern.LEADERS, action, leader_id
            )

            keyboard.append(
                [InlineKeyboardButton(text=button_text, callback_data=callback_data)]
            )

        # Add control buttons
        keyboard.append(
            [
                StandardButtons.add(CallbackPattern.LEADERS),
                StandardButtons.back_to_main(),
            ]
        )

        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    @staticmethod
    def registration_required_keyboard(
        return_to: str = "hub_main",
    ) -> InlineKeyboardMarkup:
        """Standard keyboard for registration required scenarios"""
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔐 Register", callback_data="hub_register"
                    )
                ],
                [InlineKeyboardButton(text="← Main Menu", callback_data=return_to)],
            ]
        )

    @staticmethod
    def api_keys_required_keyboard(return_to: str = "hub_main") -> InlineKeyboardMarkup:
        """Standard keyboard for API keys required scenarios"""
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="💰 Setup Wallet", callback_data="hub_wallet"
                    )
                ],
                [InlineKeyboardButton(text="← Main Menu", callback_data=return_to)],
            ]
        )

    @staticmethod
    def error_keyboard(
        return_to: str = "hub_main",
        show_retry: bool = False,
        retry_callback: Optional[str] = None,
    ) -> InlineKeyboardMarkup:
        """Standard keyboard for error scenarios"""
        buttons = []

        if show_retry and retry_callback:
            buttons.append(
                [
                    InlineKeyboardButton(
                        text="🔄 Try Again", callback_data=retry_callback
                    )
                ]
            )

        buttons.append(
            [InlineKeyboardButton(text="← Main Menu", callback_data=return_to)]
        )

        return InlineKeyboardMarkup(inline_keyboard=buttons)

    @staticmethod
    def success_keyboard(
        return_to: str = "hub_main",
        continue_action: Optional[str] = None,
        continue_text: str = "➡️ Continue",
    ) -> InlineKeyboardMarkup:
        """Standard keyboard for success scenarios"""
        buttons = []

        if continue_action:
            buttons.append(
                [
                    InlineKeyboardButton(
                        text=continue_text, callback_data=continue_action
                    )
                ]
            )

        buttons.append(
            [InlineKeyboardButton(text="← Main Menu", callback_data=return_to)]
        )

        return InlineKeyboardMarkup(inline_keyboard=buttons)

    @staticmethod
    def back_navigation_keyboard(
        back_to: str, back_text: str = "← Back", include_main_menu: bool = True
    ) -> InlineKeyboardMarkup:
        """Context-aware back navigation keyboard"""
        buttons = [[InlineKeyboardButton(text=back_text, callback_data=back_to)]]

        if include_main_menu and back_to != "hub_main":
            buttons.append(
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
            )

        return InlineKeyboardMarkup(inline_keyboard=buttons)

    @staticmethod
    def context_keyboard(
        primary_action: Optional[Tuple[str, str]] = None,  # (text, callback)
        secondary_action: Optional[Tuple[str, str]] = None,  # (text, callback)
        back_to: str = "hub_main",
        include_main_menu: bool = True,
    ) -> InlineKeyboardMarkup:
        """Create contextual keyboard with primary/secondary actions"""
        buttons = []

        if primary_action and secondary_action:
            buttons.append(
                [
                    InlineKeyboardButton(
                        text=primary_action[0], callback_data=primary_action[1]
                    ),
                    InlineKeyboardButton(
                        text=secondary_action[0], callback_data=secondary_action[1]
                    ),
                ]
            )
        elif primary_action:
            buttons.append(
                [
                    InlineKeyboardButton(
                        text=primary_action[0], callback_data=primary_action[1]
                    )
                ]
            )

        # Add back navigation
        if back_to != "hub_main":
            buttons.append([InlineKeyboardButton(text="← Back", callback_data=back_to)])

        if include_main_menu:
            buttons.append(
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
            )

        return InlineKeyboardMarkup(inline_keyboard=buttons)

    @staticmethod
    def loading_keyboard() -> InlineKeyboardMarkup:
        """Empty keyboard for loading states"""
        return InlineKeyboardMarkup(inline_keyboard=[])

    @staticmethod
    def confirmation(
        action: str, item_id: Optional[str] = None, context: Optional[str] = None
    ) -> InlineKeyboardMarkup:
        """Create confirmation keyboard for destructive actions."""
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [StandardButtons.confirm(action, item_id), StandardButtons.cancel()],
                [StandardButtons.back_to_main()],
            ]
        )

    @staticmethod
    def pagination(
        current_page: int, total_pages: int, callback_prefix: str
    ) -> InlineKeyboardMarkup:
        """Create pagination keyboard."""
        keyboard = []

        if total_pages > 1:
            row = []

            if current_page > 1:
                row.append(
                    InlineKeyboardButton(
                        text="← Previous",
                        callback_data=f"{callback_prefix}_page_{current_page - 1}",
                    )
                )

            row.append(
                InlineKeyboardButton(
                    text=f"📄 {current_page}/{total_pages}", callback_data="noop"
                )
            )

            if current_page < total_pages:
                row.append(
                    InlineKeyboardButton(
                        text="Next →",
                        callback_data=f"{callback_prefix}_page_{current_page + 1}",
                    )
                )

            keyboard.append(row)

        keyboard.append([StandardButtons.back_to_main()])
        return InlineKeyboardMarkup(inline_keyboard=keyboard)


class MessageFormatter:
    """Utility class for consistent message formatting."""

    @staticmethod
    def title(text: str) -> str:
        """Format title text with consistent styling."""
        return f"<b>{text}</b>"

    @staticmethod
    def subtitle(text: str) -> str:
        """Format subtitle text."""
        return f"<i>{text}</i>"

    @staticmethod
    def code_block(text: str) -> str:
        """Format code block."""
        return f"<code>{text}</code>"

    @staticmethod
    def status(
        is_active: bool, active_text: str = "Active", inactive_text: str = "Inactive"
    ) -> str:
        """Format status with appropriate emoji."""
        if is_active:
            return f"{ButtonStyle.STATUS_ACTIVE.value} {active_text}"
        return f"{ButtonStyle.STATUS_INACTIVE.value} {inactive_text}"

    @staticmethod
    def breadcrumb(path: List[str]) -> str:
        """Format breadcrumb navigation."""
        return " › ".join(path)

    @staticmethod
    def error_message(message: str) -> str:
        """Format error message with consistent styling."""
        return f"{ButtonStyle.DANGER.value} {message}"

    @staticmethod
    def success_message(message: str) -> str:
        """Format success message with consistent styling."""
        return f"{ButtonStyle.SUCCESS.value} {message}"

    @staticmethod
    def warning_message(message: str) -> str:
        """Format warning message with consistent styling."""
        return f"{ButtonStyle.WARNING.value} {message}"

    @staticmethod
    def info_message(message: str) -> str:
        """Format info message with consistent styling."""
        return f"{ButtonStyle.INFO.value} {message}"

    @staticmethod
    def coming_soon_message(
        feature_name: str, description: str, details: Optional[str] = None
    ) -> str:
        """Format standardized 'coming soon' message for not-implemented features."""
        message = f"{feature_name}\n\n"
        message += f"{ButtonStyle.WARNING.value} <b>Feature coming soon!</b>\n\n"
        message += f"{description}\n"

        if details:
            message += f"\n<i>{details}</i>"

        return message


# Export main classes for easy importing
__all__ = [
    "ButtonStyle",
    "CallbackPattern",
    "StandardButtons",
    "KeyboardFactory",
    "MessageFormatter",
]
