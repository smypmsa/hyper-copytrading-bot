"""
Copy trading management handlers for Telegram bot
"""

from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
import structlog

from .states import LeaderSetupStates

logger = structlog.get_logger()


class CopytradeHandlers:
    """Copy trading management command handlers"""

    def __init__(self, database_manager):
        self.db = database_manager
        self.router = Router()
        self._setup_handlers()

    def _setup_handlers(self):
        """Setup copytrade command handlers"""
        # Copytrade command
        self.router.message.register(self.handle_copytrade, Command("copytrade"))

        # Copytrade callback handlers
        self.router.callback_query.register(
            self.handle_copytrade_callback, lambda c: c.data.startswith("copytrade_")
        )

        # Leader setup flow states
        self.router.message.register(
            self.process_leader_address,
            StateFilter(LeaderSetupStates.waiting_for_address),
        )
        self.router.message.register(
            self.process_copy_ratio,
            StateFilter(LeaderSetupStates.waiting_for_ratio),
        )
        self.router.message.register(
            self.process_leader_confirmation,
            StateFilter(LeaderSetupStates.waiting_for_confirmation),
        )

    async def handle_copytrade(self, message: Message, state: FSMContext):
        """Handle /copytrade command for leader setup and management"""
        user_id = message.from_user.id

        # Clear any existing FSM state first
        await state.clear()

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Get current subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)

            # Create inline keyboard for copytrade menu with hub navigation
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="➕ Add New Leader",
                        callback_data="copytrade_add_leader"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📋 View Subscriptions",
                        callback_data="copytrade_view_subs"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔄 Manage Active Leaders",
                        callback_data="copytrade_manage"
                    )
                ],
                [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
            ])

            # Build status text
            active_subs = [sub for sub in subscriptions if sub.get("is_active")]
            total_subs = len(subscriptions)
            active_count = len(active_subs)

            copytrade_text = f"""🏠 Main Menu > 📊 Copy Trading

📈 <b>Copy Trading Management</b>

<b>Current Status:</b>
• Total Leaders: <code>{total_subs}</code>
• Active: <code>{active_count}</code>
• Inactive: <code>{total_subs - active_count}</code>

<b>Account Settings:</b>
• API Keys: <code>{'✅ Configured' if user_data.get('encrypted_api_key') else '❌ Not Set'}</code>
• Wallet: <code>{'✅ Connected' if user_data.get('wallet_address') else '❌ Not Set'}</code>

Select an option below to manage your copy trading:"""

            await message.reply(copytrade_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Copytrade command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to load copy trading information. Please try again later.")

    async def handle_copytrade_callback(self, callback: CallbackQuery, state: FSMContext):
        """Handle copytrade inline keyboard callbacks"""
        user_id = callback.from_user.id
        action = callback.data.replace("copytrade_", "")

        try:
            if action == "add_leader":
                await state.set_state(LeaderSetupStates.waiting_for_address)
                await callback.message.edit_text(
                    "➕ <b>Add New Leader</b>\n\n"
                    "Please enter the Hyperliquid wallet address of the trader you want to copy:\n\n"
                    "Example: <code>0x1234567890abcdef1234567890abcdef12345678</code>\n\n"
                    "⚠️ <b>Important:</b> Make sure this is a verified trader address.",
                    parse_mode="HTML"
                )

            elif action == "view_subs":
                # Show current subscriptions
                subscriptions = await self.db.get_user_subscriptions(user_id)

                if not subscriptions:
                    await callback.message.edit_text(
                        "📋 <b>Your Subscriptions</b>\n\n"
                        "❌ <b>No leaders found</b>\n\n"
                        "You haven't subscribed to any leaders yet.\n"
                        "Use 'Add New Leader' to start copy trading.",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="↩️ Back to Copy Trading", callback_data="copytrade_back")]
                        ])
                    )
                else:
                    # Build subscriptions list
                    subs_text = "📋 <b>Your Subscriptions</b>\n\n"

                    for i, sub in enumerate(subscriptions, 1):
                        status = "🟢 Active" if sub.get("is_active") else "🔴 Inactive"
                        leader_addr = sub.get("leader_address", "Unknown")
                        masked_addr = f"{leader_addr[:6]}...{leader_addr[-4:]}" if len(leader_addr) > 10 else leader_addr
                        leader_name = sub.get("leader_name") or "Unknown"
                        copy_ratio = sub.get("copy_ratio", 0)

                        subs_text += f"""<b>{i}. {leader_name}</b>
• Address: <code>{masked_addr}</code>
• Copy Ratio: <code>{copy_ratio*100:.1f}%</code>
• Status: {status}
• Created: <code>{sub.get('created_at', 'Unknown')}</code>

"""

                    await callback.message.edit_text(
                        subs_text,
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="↩️ Back to Copy Trading", callback_data="copytrade_back")]
                        ])
                    )

            elif action == "manage":
                subscriptions = await self.db.get_user_subscriptions(user_id)

                if not subscriptions:
                    await callback.message.edit_text(
                        "🔄 <b>Manage Active Leaders</b>\n\n"
                        "❌ <b>No subscriptions found</b>\n\n"
                        "Add some leaders first to manage them.",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="↩️ Back to Copy Trading", callback_data="copytrade_back")]
                        ])
                    )
                else:
                    # Create management keyboard with individual leader controls
                    management_buttons = []

                    for sub in subscriptions[:5]:  # Limit to 5 for UI
                        leader_addr = sub.get("leader_address", "")
                        leader_name = sub.get("leader_name") or f"Leader {leader_addr[:6]}..."
                        status_icon = "🟢" if sub.get("is_active") else "🔴"

                        management_buttons.append([
                            InlineKeyboardButton(
                                text=f"{status_icon} {leader_name}",
                                callback_data=f"copytrade_leader_{leader_addr[:10]}"
                            )
                        ])

                    management_buttons.append([
                        InlineKeyboardButton(text="↩️ Back to Copy Trading", callback_data="copytrade_back")
                    ])

                    await callback.message.edit_text(
                        "🔄 <b>Manage Active Leaders</b>\n\n"
                        "Select a leader to modify their settings:\n\n"
                        "🟢 = Active subscription\n"
                        "🔴 = Inactive subscription",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=management_buttons)
                    )

            elif action == "back":
                await self._show_copytrade_menu(callback.message, user_id)

            elif action.startswith("leader_"):
                # Handle individual leader management
                leader_prefix = action.replace("leader_", "")

                # Find the full leader address from subscriptions
                subscriptions = await self.db.get_user_subscriptions(user_id)
                selected_sub = None

                for sub in subscriptions:
                    if sub.get("leader_address", "").startswith(leader_prefix):
                        selected_sub = sub
                        break

                if selected_sub:
                    await self._show_leader_management(callback.message, user_id, selected_sub)
                else:
                    await callback.answer("❌ Leader not found")

            await callback.answer()

        except Exception as e:
            logger.error("Copytrade callback error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error processing request")

    async def _show_copytrade_menu(self, message: Message, user_id: int):
        """Helper method to show the copytrade menu"""
        try:
            user_data = await self.db.get_user(user_id)
            subscriptions = await self.db.get_user_subscriptions(user_id)

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="➕ Add New Leader",
                        callback_data="copytrade_add_leader"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📋 View Subscriptions",
                        callback_data="copytrade_view_subs"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔄 Manage Active Leaders",
                        callback_data="copytrade_manage"
                    )
                ],
                [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
            ])

            active_subs = [sub for sub in subscriptions if sub.get("is_active")]
            total_subs = len(subscriptions)
            active_count = len(active_subs)

            copytrade_text = f"""📈 <b>Copy Trading Management</b>

<b>Current Status:</b>
• Total Leaders: <code>{total_subs}</code>
• Active: <code>{active_count}</code>
• Inactive: <code>{total_subs - active_count}</code>

<b>Account Settings:</b>
• API Keys: <code>{'✅ Configured' if user_data.get('encrypted_api_key') else '❌ Not Set'}</code>
• Wallet: <code>{'✅ Connected' if user_data.get('wallet_address') else '❌ Not Set'}</code>

Select an option below to manage your copy trading:"""

            await message.edit_text(copytrade_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Show copytrade menu error", user_id=user_id, error=str(e))

    async def _show_leader_management(self, message: Message, user_id: int, subscription: dict):
        """Show management options for a specific leader"""
        try:
            leader_addr = subscription.get("leader_address", "")
            leader_name = subscription.get("leader_name") or "Unknown"
            copy_ratio = subscription.get("copy_ratio", 0)
            is_active = subscription.get("is_active", False)

            masked_addr = f"{leader_addr[:6]}...{leader_addr[-4:]}" if len(leader_addr) > 10 else leader_addr

            # Create management buttons
            status_button_text = "⏸️ Pause" if is_active else "▶️ Resume"
            status_callback = f"copytrade_toggle_{leader_addr[:10]}"

            management_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=status_button_text,
                        callback_data=status_callback
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📊 Edit Copy Ratio",
                        callback_data=f"copytrade_ratio_{leader_addr[:10]}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🗑️ Remove Leader",
                        callback_data=f"copytrade_remove_{leader_addr[:10]}"
                    )
                ],
                [
                    InlineKeyboardButton(text="↩️ Back to Management", callback_data="copytrade_manage")
                ]
            ])

            leader_text = f"""👤 <b>Leader Management</b>

<b>Leader Details:</b>
• Name: <code>{leader_name}</code>
• Address: <code>{masked_addr}</code>
• Copy Ratio: <code>{copy_ratio*100:.1f}%</code>
• Status: <code>{'🟢 Active' if is_active else '🔴 Inactive'}</code>
• Created: <code>{subscription.get('created_at', 'Unknown')}</code>

Select an action:"""

            await message.edit_text(leader_text, parse_mode="HTML", reply_markup=management_keyboard)

        except Exception as e:
            logger.error("Show leader management error", user_id=user_id, error=str(e))

    async def process_leader_address(self, message: Message, state: FSMContext):
        """Process leader address input"""
        user_id = message.from_user.id

        try:
            address = message.text.strip()

            # Basic validation for Ethereum address format
            if not address.startswith('0x') or len(address) != 42:
                await message.reply("❌ Invalid address format. Must be a valid Ethereum address (0x...). Please try again:")
                return

            # Check if user is already subscribed to this leader
            subscriptions = await self.db.get_user_subscriptions(user_id)
            for sub in subscriptions:
                if sub.get("leader_address", "").lower() == address.lower():
                    await message.reply("❌ You are already subscribed to this leader. Please enter a different address:")
                    return

            # Store address in state and move to ratio input
            await state.update_data(leader_address=address)
            await state.set_state(LeaderSetupStates.waiting_for_ratio)

            await message.reply(
                "📊 <b>Copy Ratio</b>\n\n"
                f"Leader address: <code>{address[:6]}...{address[-4:]}</code>\n\n"
                "Please enter your copy ratio as a percentage (1-100):\n\n"
                "Examples:\n"
                "• <code>10</code> = Copy 10% of leader's position size\n"
                "• <code>50</code> = Copy 50% of leader's position size\n"
                "• <code>100</code> = Copy 100% of leader's position size",
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Process leader address error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing address. Please try again later.")
            await state.clear()

    async def process_copy_ratio(self, message: Message, state: FSMContext):
        """Process copy ratio input"""
        user_id = message.from_user.id

        try:
            ratio_str = message.text.strip()

            # Convert percentage to decimal
            ratio_pct = float(ratio_str)

            if ratio_pct <= 0 or ratio_pct > 100:
                await message.reply("❌ Copy ratio must be between 1 and 100 percent. Please try again:")
                return

            # Convert to decimal (0.01 to 1.0)
            copy_ratio = ratio_pct / 100.0

            # Store ratio in state and move to confirmation
            await state.update_data(copy_ratio=copy_ratio, copy_ratio_pct=ratio_pct)
            await state.set_state(LeaderSetupStates.waiting_for_confirmation)

            # Get stored address for confirmation
            state_data = await state.get_data()
            leader_address = state_data.get("leader_address")

            confirmation_text = f"""✅ <b>Confirm Leader Subscription</b>

<b>Leader Details:</b>
• Address: <code>{leader_address[:6]}...{leader_address[-4:]}</code>
• Copy Ratio: <code>{ratio_pct:.1f}%</code>

<b>⚠️ This will:</b>
• Create a new subscription to this leader
• Start copying their trades automatically
• Use your configured risk settings

Type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:"""

            await message.reply(confirmation_text, parse_mode="HTML")

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a number between 1 and 100:")
        except Exception as e:
            logger.error("Process copy ratio error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing ratio. Please try again later.")
            await state.clear()

    async def process_leader_confirmation(self, message: Message, state: FSMContext):
        """Process leader subscription confirmation"""
        user_id = message.from_user.id

        try:
            confirmation = message.text.strip().upper()

            if confirmation == "CONFIRM":
                # Get stored data from state
                state_data = await state.get_data()
                leader_address = state_data.get("leader_address")
                copy_ratio = state_data.get("copy_ratio")

                if not leader_address or not copy_ratio:
                    await message.reply("❌ Error: Missing subscription data. Please start over with /copytrade")
                    await state.clear()
                    return

                # Create leader if doesn't exist
                leader_name = f"Trader {leader_address[:8]}..."
                await self.db.create_leader(leader_address, leader_name)

                # Create subscription
                success = await self.db.create_subscription(user_id, leader_address, copy_ratio)

                if success:
                    await message.reply(
                        "✅ <b>Leader Subscription Created!</b>\n\n"
                        f"You are now subscribed to <code>{leader_address[:6]}...{leader_address[-4:]}</code>\n"
                        f"Copy ratio: <code>{copy_ratio*100:.1f}%</code>\n\n"
                        "Use /copy_start to begin copy trading!",
                        parse_mode="HTML"
                    )
                else:
                    await message.reply("❌ Failed to create subscription. Please try again later.")

            elif confirmation == "CANCEL":
                await message.reply("❌ Leader subscription cancelled.")

            else:
                await message.reply("❌ Please type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:", parse_mode="HTML")
                return  # Don't clear state, wait for proper response

            await state.clear()

        except Exception as e:
            logger.error("Process leader confirmation error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing confirmation. Please try again later.")
            await state.clear()

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router