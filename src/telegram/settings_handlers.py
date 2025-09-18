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
            self.process_max_position_size,
            StateFilter(SettingsStates.waiting_for_max_position_size),
        )
        self.router.message.register(
            self.process_max_daily_loss,
            StateFilter(SettingsStates.waiting_for_max_daily_loss),
        )
        self.router.message.register(
            self.process_max_leverage,
            StateFilter(SettingsStates.waiting_for_max_leverage),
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

            # Create inline keyboard for settings menu with hub navigation
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"💰 Max Position: ${settings['max_position_size']}",
                        callback_data="settings_max_position"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"📉 Max Daily Loss: ${settings['max_daily_loss']}",
                        callback_data="settings_max_loss"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"⚡ Max Leverage: {settings['max_leverage']}x",
                        callback_data="settings_max_leverage"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🎯 Risk Level: {(settings['risk_level'] or 'medium').title()}",
                        callback_data="settings_risk_level"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🔔 Notifications: {'✅' if settings['notifications_enabled'] else '❌'}",
                        callback_data="settings_notifications"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📊 View All Settings",
                        callback_data="settings_view_all"
                    )
                ],
                [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
            ])

            breadcrumb = self.navigation_handler.create_breadcrumb_text("settings")
            settings_text = f"""{breadcrumb}

⚙️ <b>Settings Menu</b>

<b>Current Settings:</b>
• Max Position Size: <code>${settings['max_position_size']}</code>
• Max Daily Loss: <code>${settings['max_daily_loss']}</code>
• Max Leverage: <code>{settings['max_leverage']}x</code>
• Risk Level: <code>{(settings['risk_level'] or 'medium').title()}</code>
• Notifications: <code>{'Enabled' if settings['notifications_enabled'] else 'Disabled'}</code>

Click any setting below to modify it:"""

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
            if action == "max_position":
                await state.set_state(SettingsStates.waiting_for_max_position_size)

                # Create keyboard with cancel option
                cancel_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="❌ Cancel", callback_data="settings_cancel")],
                    [InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")]
                ])

                await callback.message.edit_text(
                    "💰 <b>Max Position Size</b>\n\n"
                    "Enter the maximum position size in USD:\n"
                    "Example: 1000\n\n"
                    "Or use the buttons below to cancel:",
                    parse_mode="HTML",
                    reply_markup=cancel_keyboard
                )

            elif action == "max_loss":
                await state.set_state(SettingsStates.waiting_for_max_daily_loss)

                # Create keyboard with cancel option
                cancel_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="❌ Cancel", callback_data="settings_cancel")],
                    [InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")]
                ])

                await callback.message.edit_text(
                    "📉 <b>Max Daily Loss</b>\n\n"
                    "Enter the maximum daily loss in USD:\n"
                    "Example: 100\n\n"
                    "Or use the buttons below to cancel:",
                    parse_mode="HTML",
                    reply_markup=cancel_keyboard
                )

            elif action == "max_leverage":
                await state.set_state(SettingsStates.waiting_for_max_leverage)

                # Create keyboard with cancel option
                cancel_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="❌ Cancel", callback_data="settings_cancel")],
                    [InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")]
                ])

                await callback.message.edit_text(
                    "⚡ <b>Max Leverage</b>\n\n"
                    "Enter the maximum leverage (1-20):\n"
                    "Example: 5\n\n"
                    "Or use the buttons below to cancel:",
                    parse_mode="HTML",
                    reply_markup=cancel_keyboard
                )

            elif action == "risk_level":
                # Create risk level selection keyboard
                risk_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="🟢 Low", callback_data="settings_risk_low"),
                        InlineKeyboardButton(text="🟡 Medium", callback_data="settings_risk_medium"),
                        InlineKeyboardButton(text="🔴 High", callback_data="settings_risk_high")
                    ],
                    [
                        InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")
                    ]
                ])

                await callback.message.edit_text(
                    "🎯 <b>Risk Level</b>\n\n"
                    "Select your risk level:\n"
                    "• <b>Low:</b> Conservative approach\n"
                    "• <b>Medium:</b> Balanced approach\n"
                    "• <b>High:</b> Aggressive approach",
                    parse_mode="HTML",
                    reply_markup=risk_keyboard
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

            elif action == "view_all":
                settings = await self.db.get_user_settings(user_id)

                all_settings_text = f"""📊 <b>All Settings</b>

💰 <b>Max Position Size:</b> ${settings['max_position_size']}
📉 <b>Max Daily Loss:</b> ${settings['max_daily_loss']}
⚡ <b>Max Leverage:</b> {settings['max_leverage']}x
🎯 <b>Risk Level:</b> {(settings['risk_level'] or 'medium').title()}
🔔 <b>Notifications:</b> {'Enabled' if settings['notifications_enabled'] else 'Disabled'}

<i>These settings control your risk management and trading behavior.</i>"""

                back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")]
                ])

                await callback.message.edit_text(
                    all_settings_text,
                    parse_mode="HTML",
                    reply_markup=back_keyboard
                )

            elif action.startswith("risk_"):
                risk_level = action.replace("risk_", "")
                await self.db.update_user_settings(user_id, {"risk_level": risk_level})

                await callback.answer(f"Risk level set to {risk_level.title()} ✅")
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
                        text=f"💰 Max Position: ${settings['max_position_size']}",
                        callback_data="settings_max_position"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"📉 Max Daily Loss: ${settings['max_daily_loss']}",
                        callback_data="settings_max_loss"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"⚡ Max Leverage: {settings['max_leverage']}x",
                        callback_data="settings_max_leverage"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🎯 Risk Level: {(settings['risk_level'] or 'medium').title()}",
                        callback_data="settings_risk_level"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🔔 Notifications: {'✅' if settings['notifications_enabled'] else '❌'}",
                        callback_data="settings_notifications"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📊 View All Settings",
                        callback_data="settings_view_all"
                    )
                ],
                [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
            ])

            settings_text = f"""⚙️ <b>Settings Menu</b>

<b>Current Settings:</b>
• Max Position Size: <code>${settings['max_position_size']}</code>
• Max Daily Loss: <code>${settings['max_daily_loss']}</code>
• Max Leverage: <code>{settings['max_leverage']}x</code>
• Risk Level: <code>{(settings['risk_level'] or 'medium').title()}</code>
• Notifications: <code>{'Enabled' if settings['notifications_enabled'] else 'Disabled'}</code>

Click any setting below to modify it:"""

            await message.edit_text(settings_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Show settings menu error", user_id=user_id, error=str(e))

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
                [InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")]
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

    async def process_max_daily_loss(self, message: Message, state: FSMContext):
        """Process max daily loss input"""
        user_id = message.from_user.id

        # Check if the message is a command - if so, clear state and ignore
        if message.text and message.text.startswith('/'):
            await state.clear()
            return

        try:
            value = float(message.text.strip())

            if value <= 0:
                await message.reply("❌ Daily loss limit must be greater than 0. Please try again:")
                return

            if value > 10000:  # Reasonable upper limit
                await message.reply("❌ Daily loss limit too high (max $10,000). Please try again:")
                return

            await self.db.update_user_settings(user_id, {"max_daily_loss": str(value)})

            # Create keyboard to go back to settings
            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")]
            ])

            await message.reply(
                f"✅ Max daily loss updated to ${value}",
                reply_markup=back_keyboard
            )
            await state.clear()

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a valid amount:")
        except Exception as e:
            logger.error("Process max daily loss error", user_id=user_id, error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    async def process_max_leverage(self, message: Message, state: FSMContext):
        """Process max leverage input"""
        user_id = message.from_user.id

        # Check if the message is a command - if so, clear state and ignore
        if message.text and message.text.startswith('/'):
            await state.clear()
            return

        try:
            value = int(message.text.strip())

            if value < 1 or value > 20:
                await message.reply("❌ Leverage must be between 1 and 20. Please try again:")
                return

            await self.db.update_user_settings(user_id, {"max_leverage": value})

            # Create keyboard to go back to settings
            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")]
            ])

            await message.reply(
                f"✅ Max leverage updated to {value}x",
                reply_markup=back_keyboard
            )
            await state.clear()

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a valid leverage (1-20):")
        except Exception as e:
            logger.error("Process max leverage error", user_id=user_id, error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router