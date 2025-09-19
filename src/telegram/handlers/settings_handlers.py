"""
Settings management handlers for Telegram bot
"""

from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
import structlog

from ..ui.states import SettingsStates
from .navigation_handler import NavigationHandler
from ..ui.keyboards import KeyboardFactory
from ..core.decorators import standard_handler, require_registration
from ..core.response_manager import ResponseManager
from ..ui.ui_components import UIComponents

logger = structlog.get_logger()


class SettingsHandlers:
    """Settings management command handlers"""

    def __init__(self, database_manager):
        self.db = database_manager
        self.router = Router()
        self.navigation_handler = NavigationHandler(database_manager)
        self._setup_handlers()

    def _setup_handlers(self):
        """Setup settings command handlers"""
        # Settings command
        self.router.message.register(self.handle_settings, Command("settings"))

        # Settings callback handlers
        self.router.callback_query.register(
            self.handle_settings_callback, lambda c: c.data.startswith("settings_")
        )

        # Settings flow states
        self.router.message.register(
            self.process_take_profit,
            StateFilter(SettingsStates.waiting_for_take_profit),
        )
        self.router.message.register(
            self.process_stop_loss,
            StateFilter(SettingsStates.waiting_for_stop_loss),
        )
        self.router.message.register(
            self.process_max_position_size,
            StateFilter(SettingsStates.waiting_for_max_position_size),
        )

    @require_registration(context_name="settings")
    async def handle_settings(self, message: Message, state: FSMContext):
        """Handle /settings command with inline keyboard menu"""
        user_id = message.from_user.id
        await state.clear()

        try:
            settings = await self.db.get_user_settings(user_id)
            keyboard = KeyboardFactory.settings_menu(settings)

            settings_display = UIComponents.settings_display(settings)
            breadcrumb = self.navigation_handler.create_breadcrumb_text("settings")

            await message.reply(
                f"{breadcrumb}\n\n{settings_display}",
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except Exception as e:
            logger.error("Settings command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to load settings. Please try again later.")

    @standard_handler(requires_registration=True, context_name="settings")
    async def handle_settings_callback(
        self, callback: CallbackQuery, state: FSMContext
    ):
        """Handle settings inline keyboard callbacks"""
        action = callback.data.replace("settings_", "")

        if action == "take_profit":
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="3%", callback_data="settings_tp_3"),
                    InlineKeyboardButton(text="5%", callback_data="settings_tp_5"),
                    InlineKeyboardButton(text="10%", callback_data="settings_tp_10"),
                ],
                [InlineKeyboardButton(text="Custom Value", callback_data="settings_tp_custom")],
                [InlineKeyboardButton(text="← Back to Settings", callback_data="settings_back")]
            ])
            await callback.message.edit_text(
                "<b>Take Profit Setting</b>\n\n"
                "Select your take profit percentage or enter a custom value.\n\n"
                "This sets automatic profit-taking when trades reach the target.",
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        elif action == "stop_loss":
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="2%", callback_data="settings_sl_2"),
                    InlineKeyboardButton(text="5%", callback_data="settings_sl_5"),
                    InlineKeyboardButton(text="8%", callback_data="settings_sl_8"),
                ],
                [InlineKeyboardButton(text="Custom Value", callback_data="settings_sl_custom")],
                [InlineKeyboardButton(text="← Back to Settings", callback_data="settings_back")]
            ])
            await callback.message.edit_text(
                "<b>Stop Loss Setting</b>\n\n"
                "Select your stop loss percentage or enter a custom value.\n\n"
                "This sets automatic loss-cutting when trades move against you.",
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        elif action.startswith("tp_"):
            value = action.replace("tp_", "")
            if value == "custom":
                await state.set_state(SettingsStates.waiting_for_take_profit)
                await callback.message.edit_text(
                    "<b>Custom Take Profit</b>\n\n"
                    "Enter your custom take profit percentage (1-100).\n\n"
                    "Example: 15 (for 15% profit target)\n\n"
                    "Type your percentage value:",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="← Back to Settings", callback_data="settings_back")]
                    ]),
                )
            else:
                # Convert percentage to decimal for database storage
                await self.db.update_user_settings(
                    callback.from_user.id, {"take_profit": float(value) / 100}
                )
                # Update settings menu with new value
                updated_settings = await self.db.get_user_settings(callback.from_user.id)
                keyboard = KeyboardFactory.settings_menu(updated_settings)
                settings_text = """<b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""
                await callback.message.edit_text(
                    settings_text,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )

        elif action.startswith("sl_"):
            value = action.replace("sl_", "")
            if value == "custom":
                await state.set_state(SettingsStates.waiting_for_stop_loss)
                await callback.message.edit_text(
                    "<b>Custom Stop Loss</b>\n\n"
                    "Enter your custom stop loss percentage (1-100).\n\n"
                    "Example: 8 (for 8% loss limit)\n\n"
                    "Type your percentage value:",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="← Back to Settings", callback_data="settings_back")]
                    ]),
                )
            else:
                # Convert percentage to decimal for database storage
                await self.db.update_user_settings(
                    callback.from_user.id, {"stop_loss": float(value) / 100}
                )
                # Update settings menu with new value
                updated_settings = await self.db.get_user_settings(callback.from_user.id)
                keyboard = KeyboardFactory.settings_menu(updated_settings)
                settings_text = """<b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""
                await callback.message.edit_text(
                    settings_text,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )

        elif action == "max_position":
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="$500", callback_data="settings_mp_500"),
                    InlineKeyboardButton(text="$1000", callback_data="settings_mp_1000"),
                    InlineKeyboardButton(text="$2000", callback_data="settings_mp_2000"),
                ],
                [InlineKeyboardButton(text="Custom Value", callback_data="settings_mp_custom")],
                [InlineKeyboardButton(text="← Back to Settings", callback_data="settings_back")]
            ])
            await callback.message.edit_text(
                "<b>Max Position Size</b>\n\n"
                "Set the maximum position size for copy trades.\n\n"
                "Select a preset value or enter a custom amount.",
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        elif action.startswith("mp_"):
            value = action.replace("mp_", "")
            if value == "custom":
                await state.set_state(SettingsStates.waiting_for_max_position_size)
                await callback.message.edit_text(
                    "<b>Custom Max Position Size</b>\n\n"
                    "Enter your custom maximum USD amount per position.\n\n"
                    "Example: 1000 (for $1,000 max per trade)\n\n"
                    "Type your amount:",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="← Back to Settings", callback_data="settings_back")]
                    ]),
                )
            else:
                # Update max position size
                await self.db.update_user_settings(
                    callback.from_user.id, {"max_position_size": str(value)}
                )
                # Update settings menu with new value
                updated_settings = await self.db.get_user_settings(callback.from_user.id)
                keyboard = KeyboardFactory.settings_menu(updated_settings)
                settings_text = """<b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""
                await callback.message.edit_text(
                    settings_text,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )

        elif action == "notifications":
            settings = await self.db.get_user_settings(callback.from_user.id)
            new_value = not settings["notifications_enabled"]
            await self.db.update_user_settings(
                callback.from_user.id, {"notifications_enabled": new_value}
            )

            # Get updated settings and only update the keyboard, not the text
            updated_settings = await self.db.get_user_settings(callback.from_user.id)
            keyboard = KeyboardFactory.settings_menu(updated_settings)

            # Only update the reply markup, keep the same message text
            await callback.message.edit_reply_markup(reply_markup=keyboard)

        elif action in ["back", "cancel"]:
            await state.clear()
            await self._show_settings_menu(callback.message, callback.from_user.id)

    async def _show_settings_menu(self, message: Message, user_id: int):
        """Helper method to show the settings menu"""
        try:
            settings = await self.db.get_user_settings(user_id)
            keyboard = KeyboardFactory.settings_menu(settings)
            settings_display = UIComponents.settings_display(settings)
            breadcrumb = self.navigation_handler.create_breadcrumb_text("settings")

            await message.edit_text(
                f"{breadcrumb}\n\n{settings_display}",
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        except Exception as e:
            logger.error("Show settings menu error", user_id=user_id, error=str(e))

    async def process_take_profit(self, message: Message, state: FSMContext):
        """Process take profit percentage input"""
        if message.text and message.text.startswith("/"):
            await state.clear()
            return

        try:
            value = float(message.text.strip())
            if value <= 0 or value > 100:
                await message.reply(
                    "❌ Take profit must be between 1-100%. Please try again:"
                )
                return

            await self.db.update_user_settings(
                message.from_user.id, {"take_profit": float(value) / 100}
            )
            await state.clear()

            # Return to settings menu with updated values
            updated_settings = await self.db.get_user_settings(message.from_user.id)
            keyboard = KeyboardFactory.settings_menu(updated_settings)
            settings_text = """<b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""

            await message.reply(
                f"✅ Take profit updated to {int(value)}%\n\n" + settings_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except ValueError:
            await message.reply(
                "❌ Invalid number format. Please enter a valid percentage:"
            )
        except Exception as e:
            logger.error(
                "Process take profit error", user_id=message.from_user.id, error=str(e)
            )
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    async def process_stop_loss(self, message: Message, state: FSMContext):
        """Process stop loss percentage input"""
        if message.text and message.text.startswith("/"):
            await state.clear()
            return

        try:
            value = float(message.text.strip())
            if value <= 0 or value > 100:
                await message.reply(
                    "❌ Stop loss must be between 1-100%. Please try again:"
                )
                return

            await self.db.update_user_settings(
                message.from_user.id, {"stop_loss": float(value) / 100}
            )
            await state.clear()

            # Return to settings menu with updated values
            updated_settings = await self.db.get_user_settings(message.from_user.id)
            keyboard = KeyboardFactory.settings_menu(updated_settings)
            settings_text = """<b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""

            await message.reply(
                f"✅ Stop loss updated to {int(value)}%\n\n" + settings_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except ValueError:
            await message.reply(
                "❌ Invalid number format. Please enter a valid percentage:"
            )
        except Exception as e:
            logger.error(
                "Process stop loss error", user_id=message.from_user.id, error=str(e)
            )
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    async def process_max_position_size(self, message: Message, state: FSMContext):
        """Process max position size input"""
        if message.text and message.text.startswith("/"):
            await state.clear()
            return

        try:
            value = float(message.text.strip())
            if value <= 0:
                await message.reply(
                    "❌ Position size must be greater than 0. Please try again:"
                )
                return
            if value > 100000:
                await message.reply(
                    "❌ Position size too large (max $100,000). Please try again:"
                )
                return

            await self.db.update_user_settings(
                message.from_user.id, {"max_position_size": str(int(value))}
            )
            await state.clear()

            # Return to settings menu with updated values
            updated_settings = await self.db.get_user_settings(message.from_user.id)
            keyboard = KeyboardFactory.settings_menu(updated_settings)
            settings_text = """<b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""

            await message.reply(
                f"✅ Max position size updated to ${int(value)}\n\n" + settings_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        except ValueError:
            await message.reply(
                "❌ Invalid number format. Please enter a valid amount:"
            )
        except Exception as e:
            logger.error(
                "Process max position size error",
                user_id=message.from_user.id,
                error=str(e),
            )
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router
