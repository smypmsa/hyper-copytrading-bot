"""
Centralized response management for Telegram bot UI.

This module provides standardized response patterns to eliminate code duplication
across handlers and ensure consistent user experience.
"""

from typing import Any, Callable, Dict, Optional

import structlog
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from ..ui.keyboards import MessageFormatter, NavigationButtons
from ..ui.text_constants import StatusText, UIText, ValidationText

logger = structlog.get_logger()


class ResponseManager:
    """Centralized response handling with consistent patterns"""

    @staticmethod
    async def registration_required(
        callback: CallbackQuery, context: str = "feature", return_to: str = "hub_main"
    ) -> None:
        """Standard registration required response"""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔐 Register", callback_data="hub_register"
                    )
                ],
                [InlineKeyboardButton(text="← Back to Main Menu", callback_data=return_to)],
            ]
        )

        await callback.message.edit_text(
            MessageFormatter.warning_message("Registration Required") + "\n\n"
            f"Please register your account to access {context}.\n\n"
            "Registration is quick and secure - just provide your Hyperliquid API keys.",
            parse_mode="HTML",
            reply_markup=keyboard,
        )

    @staticmethod
    async def api_keys_required(
        callback: CallbackQuery, context: str = "feature", return_to: str = "hub_main"
    ) -> None:
        """Standard API keys required response"""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="💰 Setup Wallet", callback_data="hub_wallet"
                    )
                ],
                [InlineKeyboardButton(text="← Back to Main Menu", callback_data=return_to)],
            ]
        )

        await callback.message.edit_text(
            MessageFormatter.warning_message("API Keys Required") + "\n\n"
            f"Please configure your API keys to access {context}.\n\n"
            "Your keys are encrypted and stored securely.",
            parse_mode="HTML",
            reply_markup=keyboard,
        )

    @staticmethod
    async def error_response(
        callback: CallbackQuery,
        error_type: str = "processing request",
        error_details: Optional[str] = None,
        return_to: str = "hub_main",
        show_retry: bool = False,
    ) -> None:
        """Standard error response with optional retry"""
        keyboard_buttons = []

        if show_retry:
            keyboard_buttons.append(
                [
                    InlineKeyboardButton(
                        text="🔄 Try Again",
                        callback_data=callback.data,  # Retry same action
                    )
                ]
            )

        keyboard_buttons.append(
            [InlineKeyboardButton(text="← Back to Main Menu", callback_data=return_to)]
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

        error_text = MessageFormatter.error_message(f"Error {error_type}")
        if error_details:
            error_text += f"\n\n{error_details}"
        error_text += "\n\nPlease try again or contact support if the issue persists."

        await callback.message.edit_text(
            error_text, parse_mode="HTML", reply_markup=keyboard
        )

    @staticmethod
    async def success_response(
        callback: CallbackQuery,
        success_message: str,
        details: Optional[str] = None,
        return_to: str = "hub_main",
        show_continue: bool = False,
        continue_action: Optional[str] = None,
    ) -> None:
        """Standard success response with optional continue action"""
        keyboard_buttons = []

        if show_continue and continue_action:
            keyboard_buttons.append(
                [InlineKeyboardButton(text="➡️ Continue", callback_data=continue_action)]
            )

        keyboard_buttons.append(
            [InlineKeyboardButton(text="← Back to Main Menu", callback_data=return_to)]
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

        success_text = MessageFormatter.success_message(success_message)
        if details:
            success_text += f"\n\n{details}"

        await callback.message.edit_text(
            success_text, parse_mode="HTML", reply_markup=keyboard
        )


    @staticmethod
    async def loading_response(
        callback: CallbackQuery, operation: str = "Processing"
    ) -> None:
        """Show loading state during operations"""
        await callback.message.edit_text(
            f"⏳ <b>{operation}...</b>\n\nPlease wait while we process your request.",
            parse_mode="HTML",
        )

    @staticmethod
    async def confirmation_required(
        callback: CallbackQuery,
        action_description: str,
        confirm_callback: str,
        cancel_callback: str = "hub_main",
        warning: Optional[str] = None,
    ) -> None:
        """Standard confirmation dialog"""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Confirm", callback_data=confirm_callback
                    ),
                    InlineKeyboardButton(
                        text="❌ Cancel", callback_data=cancel_callback
                    ),
                ],
                [InlineKeyboardButton(text="← Back to Main Menu", callback_data="hub_main")],
            ]
        )

        confirmation_text = f"🤔 <b>Confirm Action</b>\n\n{action_description}"
        if warning:
            confirmation_text += f"\n\n{MessageFormatter.warning_message(warning)}"

        await callback.message.edit_text(
            confirmation_text, parse_mode="HTML", reply_markup=keyboard
        )

    @staticmethod
    def create_back_keyboard(
        back_to: str, back_text: str = "← Back", include_main_menu: bool = True
    ) -> InlineKeyboardMarkup:
        """Create standardized back navigation keyboard"""
        buttons = [[InlineKeyboardButton(text=back_text, callback_data=back_to)]]

        if include_main_menu and back_to != "hub_main":
            buttons.append(
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
            )

        return InlineKeyboardMarkup(inline_keyboard=buttons)

    @staticmethod
    def create_context_keyboard(
        primary_action: Optional[tuple] = None,  # (text, callback)
        secondary_action: Optional[tuple] = None,  # (text, callback)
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
    async def registration_required_message(
        message: Message, context: str = "feature", return_to: str = "hub_main"
    ) -> None:
        """Standard registration required response for messages"""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔐 Register", callback_data="hub_register"
                    )
                ],
                [InlineKeyboardButton(text="← Back to Main Menu", callback_data=return_to)],
            ]
        )

        await message.reply(
            MessageFormatter.warning_message("Registration Required") + "\n\n"
            f"Please register your account to access {context}.\n\n"
            "Registration is quick and secure - just provide your Hyperliquid API keys.",
            parse_mode="HTML",
            reply_markup=keyboard,
        )

    # =================== NEW ENHANCED RESPONSE METHODS ===================

    @staticmethod
    async def setting_updated_response(
        message: Message,
        setting_name: str,
        value: str,
        menu_generator: Callable = None,
        return_to: str = "hub_main"
    ) -> None:
        """Standardized setting update response with consistent formatting"""
        try:
            success_text = UIText.format_text(
                UIText.SETTING_UPDATED_SUCCESS,
                setting=setting_name,
                value=value
            )

            if menu_generator:
                # Generate updated menu
                keyboard = await menu_generator() if callable(menu_generator) else menu_generator
                full_text = f"{success_text}\n\n{UIText.SETTINGS_HEADER}"
            else:
                # Simple navigation back
                keyboard = NavigationButtons.create_standard_navigation()
                full_text = success_text

            await message.reply(
                full_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except Exception as e:
            logger.error("Setting update response error", error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")

    @staticmethod
    async def operation_success_response(
        callback: CallbackQuery,
        operation: str,
        details: Dict[str, Any],
        next_actions: Optional[Dict[str, str]] = None,
        return_to: str = "hub_main"
    ) -> None:
        """Reusable success response with context-aware navigation and details"""
        try:
            # Format main success message
            success_text = MessageFormatter.success_message(f"{operation} Successful!")

            # Add details if provided
            if details:
                detail_lines = []
                for key, value in details.items():
                    formatted_key = key.replace('_', ' ').title()
                    detail_lines.append(f"<b>{formatted_key}:</b> <code>{value}</code>")

                if detail_lines:
                    success_text += "\n\n" + "\n".join(detail_lines)

            # Build action buttons
            keyboard_buttons = []

            if next_actions:
                for action_text, action_callback in next_actions.items():
                    keyboard_buttons.append([
                        InlineKeyboardButton(text=action_text, callback_data=action_callback)
                    ])

            # Add navigation
            keyboard_buttons.extend(NavigationButtons.create_standard_navigation())
            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

            await callback.message.edit_text(
                success_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except Exception as e:
            logger.error("Operation success response error", error=str(e))
            await ResponseManager.error_response(callback, "displaying success message")

    @staticmethod
    async def validation_error_response(
        message: Message,
        field: str,
        constraint: str = "format",
        custom_message: Optional[str] = None
    ) -> None:
        """Standardized validation error response"""
        try:
            if custom_message:
                error_text = custom_message
            else:
                error_text = ValidationText.get_validation_error(field, constraint)

            await message.reply(error_text, parse_mode="HTML")

        except Exception as e:
            logger.error("Validation error response error", error=str(e))
            await message.reply("❌ Please check your input and try again.")

    @staticmethod
    async def empty_state_response(
        callback: CallbackQuery,
        entity_type: str,  # "leaders", "trades", "positions"
        add_action: Optional[str] = None,
        add_text: str = "Add",
        return_to: str = "hub_main"
    ) -> None:
        """Standardized empty state response with optional add action"""
        try:
            empty_messages = {
                "leaders": (
                    "📋 <b>No Leaders Found</b>\n\n"
                    "You haven't added any leaders yet.\n"
                    "Use 'Add Leader' to start copy trading."
                ),
                "trades": (
                    "📊 <b>No Trades Yet</b>\n\n"
                    "Your trading history will appear here once you start copy trading."
                ),
                "positions": (
                    "💼 <b>No Open Positions</b>\n\n"
                    "Your active positions will be displayed here."
                ),
            }

            message_text = empty_messages.get(entity_type, f"❌ <b>No {entity_type.title()} Found</b>")

            keyboard_buttons = []

            if add_action:
                keyboard_buttons.append([
                    InlineKeyboardButton(text=f"➕ {add_text}", callback_data=add_action)
                ])

            keyboard_buttons.extend(NavigationButtons.create_standard_navigation())
            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

            await callback.message.edit_text(
                message_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except Exception as e:
            logger.error("Empty state response error", error=str(e))
            await ResponseManager.error_response(callback, "displaying empty state")

    @staticmethod
    async def confirmation_response(
        callback: CallbackQuery,
        item_type: str,  # "leader", "trade", "setting"
        item_details: Dict[str, Any],
        confirm_action: str,
        warning: Optional[str] = None,
        return_to: str = "hub_main"
    ) -> None:
        """Enhanced confirmation dialog with item details"""
        try:
            confirmation_text = f"🤔 <b>Confirm {item_type.title()} Action</b>\n\n"

            # Add item details
            for key, value in item_details.items():
                formatted_key = key.replace('_', ' ').title()
                confirmation_text += f"<b>{formatted_key}:</b> {value}\n"

            if warning:
                confirmation_text += f"\n{MessageFormatter.warning_message(warning)}"

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Confirm", callback_data=confirm_action),
                        InlineKeyboardButton(text="❌ Cancel", callback_data=return_to),
                    ],
                    [InlineKeyboardButton(text="← Back to Main Menu", callback_data="hub_main")],
                ]
            )

            await callback.message.edit_text(
                confirmation_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except Exception as e:
            logger.error("Confirmation response error", error=str(e))
            await ResponseManager.error_response(callback, "displaying confirmation")

    @staticmethod
    async def step_by_step_response(
        message: Message,
        step_number: int,
        total_steps: int,
        step_title: str,
        step_content: str,
        cancel_action: Optional[str] = None
    ) -> None:
        """Standardized multi-step process response"""
        try:
            step_text = f"🔐 <b>Step {step_number}/{total_steps}: {step_title}</b>\n\n{step_content}"

            keyboard_buttons = []
            if cancel_action:
                keyboard_buttons.append([
                    InlineKeyboardButton(text="❌ Cancel", callback_data=cancel_action)
                ])
                keyboard_buttons.extend(NavigationButtons.create_standard_navigation())
                keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
            else:
                keyboard = None

            await message.reply(
                step_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except Exception as e:
            logger.error("Step by step response error", error=str(e))
            await message.reply("❌ Error in process flow. Please try again.")

    @staticmethod
    async def list_response(
        callback: CallbackQuery,
        items: list,
        item_type: str,
        formatter_func: Callable,
        title: str,
        empty_message: Optional[str] = None,
        action_buttons: Optional[Dict[str, str]] = None,
        return_to: str = "hub_main"
    ) -> None:
        """Standardized list display response with consistent formatting"""
        try:
            if not items:
                if empty_message:
                    message_text = empty_message
                else:
                    message_text = f"❌ <b>No {item_type.title()} Found</b>"

                keyboard_buttons = []
                if action_buttons:
                    for button_text, button_callback in action_buttons.items():
                        keyboard_buttons.append([
                            InlineKeyboardButton(text=button_text, callback_data=button_callback)
                        ])

                keyboard_buttons.extend(NavigationButtons.create_standard_navigation())
                keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

                await callback.message.edit_text(
                    message_text,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
                return

            # Format items using provided formatter
            message_text = f"📋 <b>{title}</b>\n\n"

            for i, item in enumerate(items, 1):
                formatted_item = formatter_func(item, i)
                message_text += f"{formatted_item}\n\n"

            # Add action buttons
            keyboard_buttons = []
            if action_buttons:
                for button_text, button_callback in action_buttons.items():
                    keyboard_buttons.append([
                        InlineKeyboardButton(text=button_text, callback_data=button_callback)
                    ])

            keyboard_buttons.extend(NavigationButtons.create_standard_navigation())
            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

            await callback.message.edit_text(
                message_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except Exception as e:
            logger.error("List response error", error=str(e))
            await ResponseManager.error_response(callback, "displaying list")

    @staticmethod
    async def status_response(
        callback: CallbackQuery,
        status_data: Dict[str, Any],
        refresh_action: Optional[str] = None,
        detail_actions: Optional[Dict[str, str]] = None
    ) -> None:
        """Standardized status display with refresh and detail options"""
        try:
            # Format status using centralized text
            status_text = UIText.format_text(
                UIText.STATUS_HEADER,
                account_status=StatusText.format_account_status(status_data.get("is_active", False)),
                registration_date=status_data.get("created_at", "Unknown"),
                active_leaders=status_data.get("active_leaders", 0),
                total_leaders=status_data.get("total_leaders", 0),
                trading_status=StatusText.format_trading_status(status_data.get("active_leaders", 0))
            )

            keyboard_buttons = []

            if refresh_action:
                keyboard_buttons.append([
                    InlineKeyboardButton(text="🔄 Refresh", callback_data=refresh_action)
                ])

            if detail_actions:
                for action_text, action_callback in detail_actions.items():
                    keyboard_buttons.append([
                        InlineKeyboardButton(text=action_text, callback_data=action_callback)
                    ])

            keyboard_buttons.extend(NavigationButtons.create_standard_navigation())
            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

            await callback.message.edit_text(
                status_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except Exception as e:
            logger.error("Status response error", error=str(e))
            await ResponseManager.error_response(callback, "displaying status")
