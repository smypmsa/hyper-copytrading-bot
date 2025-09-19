"""
Centralized response management for Telegram bot UI.

This module provides standardized response patterns to eliminate code duplication
across handlers and ensure consistent user experience.
"""

from typing import Optional
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from ..ui.keyboards import MessageFormatter
import structlog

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
    async def feature_coming_soon(
        callback: CallbackQuery,
        feature_name: str,
        description: str,
        details: Optional[str] = None,
        return_to: str = "hub_main",
    ) -> None:
        """Standard coming soon response using MessageFormatter"""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="← Back to Main Menu", callback_data=return_to)]
            ]
        )

        await callback.message.edit_text(
            MessageFormatter.coming_soon_message(feature_name, description, details),
            parse_mode="HTML",
            reply_markup=keyboard,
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
