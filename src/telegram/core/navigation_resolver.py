"""
Navigation resolver for complex flows and hierarchical navigation.

This module centralizes navigation logic to eliminate scattered navigation
decisions and provide consistent user experience across the bot.
"""

from typing import Dict, List, Optional

import structlog
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ..ui.keyboards import NavigationButtons
from ..ui.text_constants import UIText

logger = structlog.get_logger()


class NavigationContext:
    """Navigation context information for resolving appropriate navigation"""

    def __init__(
        self,
        current_section: str,
        parent_section: Optional[str] = None,
        user_state: Optional[Dict] = None,
        feature_level: int = 2,  # 1=main, 2=top-level, 3+=deep
    ) -> None:
        self.current = current_section
        self.parent = parent_section
        self.user_state = user_state or {}
        self.feature_level = feature_level

    def is_deep_navigation(self) -> bool:
        """Check if this is deep navigation (level 3+)"""
        return self.feature_level >= 3

    def has_parent(self) -> bool:
        """Check if this context has a parent section"""
        return self.parent is not None and self.parent != "main"

    def get_parent_callback(self) -> str:
        """Get callback for parent section"""
        if self.parent:
            return f"hub_{self.parent}"
        return "hub_main"

    def get_current_callback(self) -> str:
        """Get callback for current section"""
        return f"hub_{self.current}"


class NavigationResolver:
    """Centralized navigation logic resolver"""

    # Navigation hierarchy definition
    NAVIGATION_HIERARCHY = {
        "main": {"level": 1, "parent": None},
        "wallet": {"level": 2, "parent": "main"},
        "settings": {"level": 2, "parent": "main"},
        "copytrade": {"level": 2, "parent": "main"},
        "copycontrol": {"level": 2, "parent": "main"},
        "analytics": {"level": 2, "parent": "main"},
        "status": {"level": 2, "parent": "main"},
        "help": {"level": 2, "parent": "main"},
        "register": {"level": 2, "parent": "main"},
        # Settings subsections
        "settings_take_profit": {"level": 3, "parent": "settings"},
        "settings_stop_loss": {"level": 3, "parent": "settings"},
        "settings_max_position": {"level": 3, "parent": "settings"},
        # Copy trading subsections
        "copytrade_add_leader": {"level": 3, "parent": "copytrade"},
        "copytrade_view_leaders": {"level": 3, "parent": "copytrade"},
        "copytrade_edit_leaders": {"level": 3, "parent": "copytrade"},
        "copytrade_leader_detail": {"level": 4, "parent": "copytrade_edit_leaders"},
        # Analytics subsections
        "analytics_performance": {"level": 3, "parent": "analytics"},
        "analytics_history": {"level": 3, "parent": "analytics"},
        "analytics_portfolio": {"level": 3, "parent": "analytics"},
    }

    @classmethod
    def create_navigation_context(
        cls, current_section: str, user_state: Optional[Dict] = None
    ) -> NavigationContext:
        """Create navigation context from section name"""
        hierarchy_info = cls.NAVIGATION_HIERARCHY.get(
            current_section, {"level": 2, "parent": "main"}
        )

        return NavigationContext(
            current_section=current_section,
            parent_section=hierarchy_info["parent"],
            user_state=user_state,
            feature_level=hierarchy_info["level"],
        )

    @classmethod
    def resolve_navigation(
        cls, context: NavigationContext, include_main_menu: Optional[bool] = None
    ) -> List[List[InlineKeyboardButton]]:
        """
        Resolve appropriate navigation based on context

        Args:
            context: Navigation context
            include_main_menu: Override default main menu inclusion logic

        Returns:
            List of button rows for navigation
        """
        try:
            if context.is_deep_navigation() and context.has_parent():
                # Deep navigation (Level 3+) - hierarchical back only
                if include_main_menu is True:
                    # Force main menu inclusion
                    return NavigationButtons.create_standard_navigation()
                else:
                    # Default: only back to parent
                    parent_label = cls._get_section_display_name(context.parent)
                    return NavigationButtons.create_hierarchical_navigation(
                        context.get_parent_callback(), parent_label
                    )
            else:
                # Top-level navigation (Level 2) - show main menu
                return NavigationButtons.create_standard_navigation()

        except Exception as e:
            logger.error(
                "Navigation resolution error",
                current=context.current,
                parent=context.parent,
                error=str(e),
            )
            # Fallback to standard navigation
            return NavigationButtons.create_standard_navigation()

    @classmethod
    def create_contextual_keyboard(
        cls,
        context: NavigationContext,
        action_buttons: Optional[List[List[InlineKeyboardButton]]] = None,
        include_main_menu: Optional[bool] = None,
    ) -> InlineKeyboardMarkup:
        """
        Create complete keyboard with actions and appropriate navigation

        Args:
            context: Navigation context
            action_buttons: Action button rows to include
            include_main_menu: Override main menu inclusion

        Returns:
            Complete keyboard markup
        """
        try:
            keyboard_rows = []

            # Add action buttons if provided
            if action_buttons:
                keyboard_rows.extend(action_buttons)

            # Add resolved navigation
            navigation_rows = cls.resolve_navigation(context, include_main_menu)
            keyboard_rows.extend(navigation_rows)

            return InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

        except Exception as e:
            logger.error(
                "Contextual keyboard creation error",
                context=context.current,
                error=str(e),
            )
            # Fallback keyboard
            return InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                ]
            )

    @classmethod
    def create_breadcrumb(
        cls, context: NavigationContext, include_emoji: bool = True
    ) -> str:
        """
        Create breadcrumb navigation text

        Args:
            context: Navigation context
            include_emoji: Whether to include navigation emoji

        Returns:
            Formatted breadcrumb string
        """
        try:
            breadcrumb_parts = []

            # Build breadcrumb path
            if context.has_parent():
                parent_name = cls._get_section_display_name(context.parent)
                breadcrumb_parts.append(parent_name)

            current_name = cls._get_section_display_name(context.current)
            breadcrumb_parts.append(current_name)

            breadcrumb = " › ".join(breadcrumb_parts)

            if include_emoji:
                return f"🧭 {breadcrumb}"
            return breadcrumb

        except Exception as e:
            logger.error("Breadcrumb creation error", context=context.current, error=str(e))
            # Fallback breadcrumb
            return f"🧭 {context.current.title()}"

    @classmethod
    def _get_section_display_name(cls, section: str) -> str:
        """Get display name for a section"""
        display_names = {
            "main": UIText.BREADCRUMB_MAIN,
            "wallet": UIText.BREADCRUMB_WALLET,
            "settings": UIText.BREADCRUMB_SETTINGS,
            "copytrade": UIText.BREADCRUMB_COPYTRADE,
            "copycontrol": UIText.BREADCRUMB_COPYCONTROL,
            "monitor": UIText.BREADCRUMB_MONITOR,
            "status": UIText.BREADCRUMB_STATUS,
            "help": UIText.BREADCRUMB_HELP,
            "register": UIText.BREADCRUMB_REGISTER,
            "analytics": UIText.BREADCRUMB_ANALYTICS,
        }
        return display_names.get(section, section.replace("_", " ").title())

    @classmethod
    def create_confirmation_navigation(
        cls,
        confirm_action: str,
        cancel_context: NavigationContext,
        confirm_text: str = "✅ Confirm",
        cancel_text: str = "❌ Cancel",
    ) -> InlineKeyboardMarkup:
        """
        Create confirmation dialog navigation

        Args:
            confirm_action: Callback for confirm button
            cancel_context: Context to return to on cancel
            confirm_text: Text for confirm button
            cancel_text: Text for cancel button

        Returns:
            Confirmation keyboard markup
        """
        try:
            keyboard_rows = [
                [
                    InlineKeyboardButton(text=confirm_text, callback_data=confirm_action),
                    InlineKeyboardButton(
                        text=cancel_text, callback_data=cancel_context.get_parent_callback()
                    ),
                ]
            ]

            # Add main menu for deep navigation
            if cancel_context.is_deep_navigation():
                keyboard_rows.append([
                    InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")
                ])

            return InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

        except Exception as e:
            logger.error("Confirmation navigation error", error=str(e))
            # Fallback confirmation
            return InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Confirm", callback_data=confirm_action),
                        InlineKeyboardButton(text="❌ Cancel", callback_data="hub_main"),
                    ]
                ]
            )

    @classmethod
    def create_empty_state_navigation(
        cls,
        context: NavigationContext,
        add_action: Optional[str] = None,
        add_text: str = "➕ Add",
    ) -> InlineKeyboardMarkup:
        """
        Create navigation for empty state screens

        Args:
            context: Current navigation context
            add_action: Optional add action callback
            add_text: Text for add button

        Returns:
            Empty state keyboard markup
        """
        try:
            keyboard_rows = []

            # Add action button if provided
            if add_action:
                keyboard_rows.append([
                    InlineKeyboardButton(text=add_text, callback_data=add_action)
                ])

            # Add appropriate navigation
            navigation_rows = cls.resolve_navigation(context)
            keyboard_rows.extend(navigation_rows)

            return InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

        except Exception as e:
            logger.error("Empty state navigation error", error=str(e))
            # Fallback empty state navigation
            keyboard_rows = []
            if add_action:
                keyboard_rows.append([
                    InlineKeyboardButton(text=add_text, callback_data=add_action)
                ])
            keyboard_rows.append([
                InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")
            ])
            return InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    @classmethod
    def create_step_navigation(
        cls,
        current_step: int,
        total_steps: int,
        next_action: Optional[str] = None,
        previous_action: Optional[str] = None,
        cancel_context: Optional[NavigationContext] = None,
    ) -> InlineKeyboardMarkup:
        """
        Create navigation for multi-step processes

        Args:
            current_step: Current step number
            total_steps: Total number of steps
            next_action: Callback for next step
            previous_action: Callback for previous step
            cancel_context: Context for cancellation

        Returns:
            Step navigation keyboard
        """
        try:
            keyboard_rows = []

            # Step navigation row
            step_row = []
            if previous_action and current_step > 1:
                step_row.append(
                    InlineKeyboardButton(text="← Previous", callback_data=previous_action)
                )

            if next_action and current_step < total_steps:
                step_row.append(
                    InlineKeyboardButton(text="Next →", callback_data=next_action)
                )

            if step_row:
                keyboard_rows.append(step_row)

            # Cancel button
            if cancel_context:
                keyboard_rows.append([
                    InlineKeyboardButton(
                        text="❌ Cancel",
                        callback_data=cancel_context.get_parent_callback(),
                    )
                ])
            else:
                keyboard_rows.append([
                    InlineKeyboardButton(text="❌ Cancel", callback_data="hub_main")
                ])

            return InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

        except Exception as e:
            logger.error("Step navigation error", error=str(e))
            # Fallback step navigation
            return InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="❌ Cancel", callback_data="hub_main")]
                ]
            )


# Export main classes
__all__ = ["NavigationResolver", "NavigationContext"]