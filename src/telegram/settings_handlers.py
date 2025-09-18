"""
Settings management handlers for Telegram bot
"""

from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
import structlog

from .states import SettingsStates
from .navigation_handler import NavigationHandler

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

    async def handle_settings(self, message: Message, state: FSMContext):
        """Handle /settings command with inline keyboard menu"""
        user_id = message.from_user.id

        # Clear any existing FSM state first
        await state.clear()

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Get current user settings
            settings = await self.db.get_user_settings(user_id)

            # ✅ Backend - take_profit and stop_loss columns added to user_settings table
            # ✅ Backend - get_user_settings updated to return take_profit/stop_loss defaults

            # Create inline keyboard for settings layout
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"Take Profit: {settings.get('take_profit', 0.05) * 100:.1f}%",
                        callback_data="settings_take_profit"
                    ),
                    InlineKeyboardButton(
                        text=f"Stop Loss: {settings.get('stop_loss', 0.02) * 100:.1f}%",
                        callback_data="settings_stop_loss"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"Max Position: ${settings['max_position_size']}",
                        callback_data="settings_max_position"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"Notifications: {'ON' if settings['notifications_enabled'] else 'OFF'}",
                        callback_data="settings_notifications"
                    )
                ],
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
            ])

            breadcrumb = self.navigation_handler.create_breadcrumb_text("settings")
            settings_text = f"""{breadcrumb}

⚙️ <b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""

            await message.reply(settings_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Settings command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to load settings. Please try again later.")

    async def handle_settings_callback(self, callback: CallbackQuery, state: FSMContext):
        """Handle settings inline keyboard callbacks"""
        user_id = callback.from_user.id
        action = callback.data.replace("settings_", "")

        try:
            await callback.answer()  # Acknowledge callback early

            if action == "take_profit":
                # Create TP selection keyboard with predefined options
                tp_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="5%", callback_data="settings_tp_5"),
                        InlineKeyboardButton(text="10%", callback_data="settings_tp_10"),
                        InlineKeyboardButton(text="20%", callback_data="settings_tp_20")
                    ],
                    [InlineKeyboardButton(text="Custom Value", callback_data="settings_tp_custom")],
                    [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                ])

                await callback.message.edit_text(
                    "📈 <b>Take Profit Setting</b>\n\n"
                    "Select your take profit percentage or enter a custom value.\n\n"
                    "This sets automatic profit-taking when trades reach the target.",
                    parse_mode="HTML",
                    reply_markup=tp_keyboard
                )

            elif action == "stop_loss":
                # Create SL selection keyboard with predefined options
                sl_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="5%", callback_data="settings_sl_5"),
                        InlineKeyboardButton(text="10%", callback_data="settings_sl_10"),
                        InlineKeyboardButton(text="20%", callback_data="settings_sl_20")
                    ],
                    [InlineKeyboardButton(text="Custom Value", callback_data="settings_sl_custom")],
                    [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                ])

                await callback.message.edit_text(
                    "📉 <b>Stop Loss Setting</b>\n\n"
                    "Select your stop loss percentage or enter a custom value.\n\n"
                    "This sets automatic loss-cutting when trades move against you.",
                    parse_mode="HTML",
                    reply_markup=sl_keyboard
                )

            elif action.startswith("tp_"):
                value = action.replace("tp_", "")
                if value == "custom":
                    await state.set_state(SettingsStates.waiting_for_take_profit)
                    cancel_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                    ])
                    await callback.message.edit_text(
                        "📈 <b>Custom Take Profit</b>\n\n"
                        "Enter your custom take profit percentage (1-100).\n\n"
                        "Example: 15 (for 15% profit target)\n\n"
                        "Type your percentage value:",
                        parse_mode="HTML",
                        reply_markup=cancel_keyboard
                    )
                else:
                    # Set predefined TP value
                    # ✅ Backend - take_profit implemented in update_user_settings database method
                    await self.db.update_user_settings(user_id, {"take_profit": int(value)})
                    await callback.answer(f"Take profit set to {value}% ✅")
                    await self._show_settings_menu(callback.message, user_id)

            elif action.startswith("sl_"):
                value = action.replace("sl_", "")
                if value == "custom":
                    await state.set_state(SettingsStates.waiting_for_stop_loss)
                    cancel_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                    ])
                    await callback.message.edit_text(
                        "📉 <b>Custom Stop Loss</b>\n\n"
                        "Enter your custom stop loss percentage (1-100).\n\n"
                        "Example: 8 (for 8% loss limit)\n\n"
                        "Type your percentage value:",
                        parse_mode="HTML",
                        reply_markup=cancel_keyboard
                    )
                else:
                    # Set predefined SL value
                    # ✅ Backend - stop_loss implemented in update_user_settings database method
                    await self.db.update_user_settings(user_id, {"stop_loss": int(value)})
                    await callback.answer(f"Stop loss set to {value}% ✅")
                    await self._show_settings_menu(callback.message, user_id)

            elif action == "max_position":
                await state.set_state(SettingsStates.waiting_for_max_position_size)

                cancel_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                ])

                await callback.message.edit_text(
                    "💰 <b>Max Position Size</b>\n\n"
                    "Set the maximum position size for copy trades.\n\n"
                    "Enter the maximum USD amount per position:\n"
                    "Example: 1000 (for $1,000 max per trade)\n\n"
                    "Type your amount:",
                    parse_mode="HTML",
                    reply_markup=cancel_keyboard
                )

            elif action == "notifications":
                # Toggle notifications
                settings = await self.db.get_user_settings(user_id)
                new_value = not settings['notifications_enabled']

                await self.db.update_user_settings(user_id, {
                    "notifications_enabled": new_value
                })

                status = "enabled" if new_value else "disabled"
                await callback.answer(f"Notifications {status} ✅")

                # Refresh the settings menu
                await self._show_settings_menu(callback.message, user_id)

            elif action == "back":
                await self._show_settings_menu(callback.message, user_id)

            elif action == "cancel":
                await state.clear()
                await callback.answer("Settings update cancelled")
                await self._show_settings_menu(callback.message, user_id)

        except Exception as e:
            logger.error("Settings callback error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error processing request")

    async def _show_settings_menu(self, message: Message, user_id: int):
        """Helper method to show the settings menu"""
        try:
            settings = await self.db.get_user_settings(user_id)

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"Take Profit: {settings.get('take_profit', 10)}%",
                        callback_data="settings_take_profit"
                    ),
                    InlineKeyboardButton(
                        text=f"Stop Loss: {settings.get('stop_loss', 5)}%",
                        callback_data="settings_stop_loss"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"Max Position: ${settings['max_position_size']}",
                        callback_data="settings_max_position"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"Notifications: {'ON' if settings['notifications_enabled'] else 'OFF'}",
                        callback_data="settings_notifications"
                    )
                ],
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
            ])

            breadcrumb = self.navigation_handler.create_breadcrumb_text("settings")
            settings_text = f"""{breadcrumb}

⚙️ <b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""

            await message.edit_text(settings_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Show settings menu error", user_id=user_id, error=str(e))

    async def process_take_profit(self, message: Message, state: FSMContext):
        """Process take profit percentage input"""
        user_id = message.from_user.id

        # Check if the message is a command - if so, clear state and ignore
        if message.text and message.text.startswith('/'):
            await state.clear()
            return

        try:
            value = float(message.text.strip())

            if value <= 0 or value > 100:
                await message.reply("❌ Take profit must be between 1-100%. Please try again:")
                return

            # ✅ Backend - take_profit implemented in update_user_settings database method
            await self.db.update_user_settings(user_id, {"take_profit": float(value) / 100})

            # Create keyboard to go back to settings
            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
            ])

            await message.reply(
                f"✅ Take profit updated to {int(value)}%",
                reply_markup=back_keyboard
            )
            await state.clear()

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a valid percentage:")
        except Exception as e:
            logger.error("Process take profit error", user_id=user_id, error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    async def process_stop_loss(self, message: Message, state: FSMContext):
        """Process stop loss percentage input"""
        user_id = message.from_user.id

        # Check if the message is a command - if so, clear state and ignore
        if message.text and message.text.startswith('/'):
            await state.clear()
            return

        try:
            value = float(message.text.strip())

            if value <= 0 or value > 100:
                await message.reply("❌ Stop loss must be between 1-100%. Please try again:")
                return

            # ✅ Backend - stop_loss implemented in update_user_settings database method
            await self.db.update_user_settings(user_id, {"stop_loss": float(value) / 100})

            # Create keyboard to go back to settings
            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
            ])

            await message.reply(
                f"✅ Stop loss updated to {int(value)}%",
                reply_markup=back_keyboard
            )
            await state.clear()

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a valid percentage:")
        except Exception as e:
            logger.error("Process stop loss error", user_id=user_id, error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    async def process_max_position_size(self, message: Message, state: FSMContext):
        """Process max position size input"""
        user_id = message.from_user.id

        # Check if the message is a command - if so, clear state and ignore
        if message.text and message.text.startswith('/'):
            await state.clear()
            return

        try:
            value = float(message.text.strip())

            if value <= 0:
                await message.reply("❌ Position size must be greater than 0. Please try again:")
                return

            if value > 100000:  # Reasonable upper limit
                await message.reply("❌ Position size too large (max $100,000). Please try again:")
                return

            await self.db.update_user_settings(user_id, {"max_position_size": str(value)})

            # Create keyboard to go back to settings
            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
            ])

            await message.reply(
                f"✅ Max position size updated to ${value}",
                reply_markup=back_keyboard
            )
            await state.clear()

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a valid amount:")
        except Exception as e:
            logger.error("Process max position size error", user_id=user_id, error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router