"""
Copy trading control handlers for Telegram bot (/copy_start, /copy_stop)
"""

from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
import structlog

logger = structlog.get_logger()


class CopyControlHandlers:
    """Copy trading control command handlers"""

    def __init__(self, database_manager):
        self.db = database_manager
        self.router = Router()
        self._setup_handlers()

    def _setup_handlers(self):
        """Setup copy control command handlers"""
        # Legacy commands (backward compatibility)
        self.router.message.register(self.handle_copy_start, Command("copy_start"))
        self.router.message.register(self.handle_copy_stop, Command("copy_stop"))

        # New interactive callback handlers for hub integration
        self.router.callback_query.register(
            self.handle_copy_control_callback, lambda c: c.data.startswith("copy_")
        )

    async def handle_copy_control_callback(self, callback: CallbackQuery):
        """Handle copy control interactive callbacks"""
        user_id = callback.from_user.id
        action = callback.data

        try:
            await callback.answer()  # Acknowledge the callback

            if action == "copy_start_confirm":
                await self._handle_copy_start_interactive(callback)
            elif action == "copy_stop_confirm":
                await self._handle_copy_stop_interactive(callback)
            elif action == "copy_pause_all":
                await self._handle_copy_pause_interactive(callback)
            elif action == "copy_status_refresh":
                await self._handle_copy_status_refresh(callback)

        except Exception as e:
            logger.error("Copy control callback error", user_id=user_id, action=action, error=str(e))
            await callback.answer("❌ Error processing request")

    async def _handle_copy_start_interactive(self, callback: CallbackQuery):
        """Interactive copy start with confirmation"""
        user_id = callback.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await callback.message.edit_text(
                    "❌ <b>Registration Required</b>\n\n"
                    "Please register your account first.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )
                return

            # Validate API keys
            api_key = await self.db.get_user_api_key(user_id)
            secret_key = await self.db.get_user_secret_key(user_id)

            if not api_key or not secret_key:
                await callback.message.edit_text(
                    "❌ <b>API Keys Required</b>\n\n"
                    "Please configure your API keys first.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="👛 Configure Wallet", callback_data="hub_wallet")],
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )
                return

            # Get subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)
            if not subscriptions:
                await callback.message.edit_text(
                    "❌ <b>No Leaders Found</b>\n\n"
                    "Add leaders to copy first.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="📊 Add Leaders", callback_data="hub_copytrade")],
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )
                return

            # Execute copy start logic (reuse existing logic)
            inactive_count = sum(1 for sub in subscriptions if not sub.get('is_active', False))

            if inactive_count == 0:
                await callback.message.edit_text(
                    "ℹ️ <b>Already Active</b>\n\n"
                    "All your subscriptions are already active!",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="📈 View Status", callback_data="hub_status")],
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )
                return

            # Activate subscriptions
            success_count = 0
            for subscription in subscriptions:
                if not subscription.get('is_active', False):
                    success = await self.db.toggle_subscription_status(
                        subscription.get('id', subscription.get('leader_id')), True
                    )
                    if success:
                        success_count += 1

            if success_count > 0:
                active_leaders = [sub['leader_address'] for sub in subscriptions if sub.get('is_active', False)]
                active_leaders += [sub['leader_address'] for sub in subscriptions
                                 if not sub.get('is_active', False)][:success_count]

                leader_list = "\n".join([
                    f"• <code>{addr[:10]}...{addr[-6:]}</code>"
                    for addr in active_leaders
                ])

                await callback.message.edit_text(
                    f"🟢 <b>Copy Trading Started!</b>\n\n"
                    f"✅ Activated {success_count} subscription(s)\n"
                    f"📊 Total active: {len(active_leaders)} leader(s)\n\n"
                    f"<b>Active Leaders:</b>\n{leader_list}\n\n"
                    f"🔄 <b>Status:</b> Monitoring and copying trades",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="📈 View Status", callback_data="hub_status")],
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )

                logger.info("Copy trading started via hub", user_id=user_id, activated_count=success_count)
            else:
                await callback.message.edit_text(
                    "❌ <b>Failed to Start</b>\n\n"
                    "Unable to activate subscriptions. Please try again.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )

        except Exception as e:
            logger.error("Interactive copy start error", user_id=user_id, error=str(e))
            await callback.message.edit_text(
                "❌ <b>Error</b>\n\n"
                "Unable to start copy trading. Please try again.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )

    async def _handle_copy_stop_interactive(self, callback: CallbackQuery):
        """Interactive copy stop with confirmation"""
        user_id = callback.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await callback.message.edit_text(
                    "❌ <b>Registration Required</b>\n\n"
                    "Please register your account first.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )
                return

            # Get subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)
            if not subscriptions:
                await callback.message.edit_text(
                    "ℹ️ <b>No Subscriptions</b>\n\n"
                    "You don't have any leader subscriptions.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="📊 Add Leaders", callback_data="hub_copytrade")],
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )
                return

            # Execute copy stop logic
            active_count = sum(1 for sub in subscriptions if sub.get('is_active', False))

            if active_count == 0:
                await callback.message.edit_text(
                    "ℹ️ <b>Already Stopped</b>\n\n"
                    "Copy trading is already stopped for all leaders.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="▶️ Start Trading", callback_data="copy_start_confirm")],
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )
                return

            # Deactivate subscriptions
            success_count = 0
            for subscription in subscriptions:
                if subscription.get('is_active', False):
                    success = await self.db.toggle_subscription_status(
                        subscription.get('id', subscription.get('leader_id')), False
                    )
                    if success:
                        success_count += 1

            if success_count > 0:
                total_leaders = len(subscriptions)

                await callback.message.edit_text(
                    f"🔴 <b>Copy Trading Stopped!</b>\n\n"
                    f"✅ Deactivated {success_count} subscription(s)\n"
                    f"📊 Total subscriptions: {total_leaders}\n\n"
                    f"🛑 <b>Status:</b> Copy trading paused\n"
                    f"💡 <b>Note:</b> Your existing positions are unchanged.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="▶️ Start Trading", callback_data="copy_start_confirm")],
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )

                logger.info("Copy trading stopped via hub", user_id=user_id, deactivated_count=success_count)
            else:
                await callback.message.edit_text(
                    "❌ <b>Failed to Stop</b>\n\n"
                    "Unable to stop subscriptions. Please try again.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )

        except Exception as e:
            logger.error("Interactive copy stop error", user_id=user_id, error=str(e))
            await callback.message.edit_text(
                "❌ <b>Error</b>\n\n"
                "Unable to stop copy trading. Please try again.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )

    async def _handle_copy_pause_interactive(self, callback: CallbackQuery):
        """Interactive pause all leaders"""
        await callback.message.edit_text(
            "⏸️ <b>Pause Feature</b>\n\n"
            "⚠️ <b>Coming Soon!</b>\n\n"
            "Individual leader pause/resume functionality will be available in a future update.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
                [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
            ])
        )

    async def _handle_copy_status_refresh(self, callback: CallbackQuery):
        """Refresh copy trading status"""
        user_id = callback.from_user.id

        try:
            # Get current status
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await callback.message.edit_text(
                    "❌ <b>Registration Required</b>\n\n"
                    "Please register your account first.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                        [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                    ])
                )
                return

            subscriptions = await self.db.get_user_subscriptions(user_id)
            if subscriptions:
                active_count = sum(1 for sub in subscriptions if sub.get('is_active', False))
                total_count = len(subscriptions)
                status_text = f"📊 Status: {active_count}/{total_count} leaders active"
            else:
                status_text = "📊 Status: No leaders configured"

            # Create copy control menu
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="▶️ Start Copy Trading", callback_data="copy_start_confirm")],
                [InlineKeyboardButton(text="⏹️ Stop Copy Trading", callback_data="copy_stop_confirm")],
                [InlineKeyboardButton(text="⏸️ Pause All Leaders", callback_data="copy_pause_all")],
                [InlineKeyboardButton(text="🔄 Refresh Status", callback_data="copy_status_refresh")],
                [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
            ])

            copycontrol_text = f"""🏠 Main Menu > 🔄 Copy Control

🔄 <b>Copy Control Center</b>

Start, stop, or manage your copy trading operations.

{status_text}"""

            await callback.message.edit_text(
                copycontrol_text,
                parse_mode="HTML",
                reply_markup=keyboard
            )

        except Exception as e:
            logger.error("Copy status refresh error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error refreshing status")

    async def handle_copy_start(self, message: Message):
        """Handle /copy_start command - activate all subscriptions"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Validate API keys are configured
            api_key = await self.db.get_user_api_key(user_id)
            secret_key = await self.db.get_user_secret_key(user_id)

            if not api_key or not secret_key:
                await message.reply(
                    "❌ <b>API Keys Required</b>\n\n"
                    "Please configure your API keys first using /wallet",
                    parse_mode="HTML"
                )
                return

            # Get user's subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)

            if not subscriptions:
                await message.reply(
                    "❌ <b>No Leaders Found</b>\n\n"
                    "Add leaders to copy first using /copytrade",
                    parse_mode="HTML"
                )
                return

            # Count inactive subscriptions
            inactive_count = sum(1 for sub in subscriptions if not sub.get('is_active', False))

            if inactive_count == 0:
                await message.reply(
                    "ℹ️ <b>Already Active</b>\n\n"
                    "All your subscriptions are already active!\n"
                    "Use /status to see current trading status.",
                    parse_mode="HTML"
                )
                return

            # Activate all subscriptions
            success_count = 0
            for subscription in subscriptions:
                if not subscription.get('is_active', False):
                    success = await self.db.toggle_subscription_status(
                        subscription.get('id', subscription.get('leader_id')), True
                    )
                    if success:
                        success_count += 1

            if success_count > 0:
                # Send success message with summary
                active_leaders = [sub['leader_address'] for sub in subscriptions if sub.get('is_active', False)]
                active_leaders += [sub['leader_address'] for sub in subscriptions
                                 if not sub.get('is_active', False)][:success_count]

                leader_list = "\n".join([
                    f"• <code>{addr[:10]}...{addr[-6:]}</code>"
                    for addr in active_leaders
                ])

                await message.reply(
                    f"🟢 <b>Copy Trading Started!</b>\n\n"
                    f"✅ Activated {success_count} subscription(s)\n"
                    f"📊 Total active: {len(active_leaders)} leader(s)\n\n"
                    f"<b>Active Leaders:</b>\n{leader_list}\n\n"
                    f"🔄 <b>Status:</b> Monitoring and copying trades\n"
                    f"⚠️ <b>Note:</b> Trades will be executed according to your risk settings.",
                    parse_mode="HTML"
                )

                logger.info("Copy trading started", user_id=user_id, activated_count=success_count)
            else:
                await message.reply("❌ Failed to activate subscriptions. Please try again later.")

        except Exception as e:
            logger.error("Copy start error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to start copy trading. Please try again later.")

    async def handle_copy_stop(self, message: Message):
        """Handle /copy_stop command - deactivate all subscriptions"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Get user's subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)

            if not subscriptions:
                await message.reply(
                    "ℹ️ <b>No Subscriptions</b>\n\n"
                    "You don't have any leader subscriptions to stop.",
                    parse_mode="HTML"
                )
                return

            # Count active subscriptions
            active_count = sum(1 for sub in subscriptions if sub.get('is_active', False))

            if active_count == 0:
                await message.reply(
                    "ℹ️ <b>Already Stopped</b>\n\n"
                    "Copy trading is already stopped for all leaders.\n"
                    "Use /copy_start to resume trading.",
                    parse_mode="HTML"
                )
                return

            # Deactivate all subscriptions
            success_count = 0
            for subscription in subscriptions:
                if subscription.get('is_active', False):
                    success = await self.db.toggle_subscription_status(
                        subscription.get('id', subscription.get('leader_id')), False
                    )
                    if success:
                        success_count += 1

            if success_count > 0:
                # Send success message with summary
                total_leaders = len(subscriptions)

                await message.reply(
                    f"🔴 <b>Copy Trading Stopped!</b>\n\n"
                    f"✅ Deactivated {success_count} subscription(s)\n"
                    f"📊 Total subscriptions: {total_leaders}\n\n"
                    f"🛑 <b>Status:</b> Copy trading paused\n"
                    f"💡 <b>Note:</b> Your existing positions are unchanged.\n"
                    f"Use /copy_start to resume copying trades.",
                    parse_mode="HTML"
                )

                logger.info("Copy trading stopped", user_id=user_id, deactivated_count=success_count)
            else:
                await message.reply("❌ Failed to stop subscriptions. Please try again later.")

        except Exception as e:
            logger.error("Copy stop error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to stop copy trading. Please try again later.")

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router