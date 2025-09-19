"""
Copy trading control handlers for Telegram bot (/copy_start, /copy_stop)
"""

from aiogram import Router
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from aiogram.filters import Command
import structlog
from ..core.response_manager import ResponseManager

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

            if action == "copy_pause_trading":
                await self._handle_pause_trading(callback)
            elif action == "copy_resume_trading":
                await self._handle_resume_trading(callback)
            # Legacy callbacks for backward compatibility
            elif action == "copy_start_confirm":
                await self._handle_copy_start_interactive(callback)
            elif action == "copy_stop_confirm":
                await self._handle_copy_stop_interactive(callback)
            elif action == "copy_pause_all":
                await self._handle_pause_trading(callback)
            elif action == "copy_status_refresh":
                await self._refresh_copy_control_interface(callback)

        except Exception as e:
            logger.error(
                "Copy control callback error",
                user_id=user_id,
                action=action,
                error=str(e),
            )
            await callback.answer("❌ Error processing request")

    async def _handle_copy_start_interactive(self, callback: CallbackQuery):
        """Interactive copy start with confirmation"""
        user_id = callback.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await ResponseManager.registration_required(callback, "copy control features")
                return

            # Validate API keys
            api_key = await self.db.get_user_api_key(user_id)
            secret_key = await self.db.get_user_secret_key(user_id)

            if not api_key or not secret_key:
                await callback.message.edit_text(
                    "❌ <b>API Keys Required</b>\n\n"
                    "Configure your API credentials before trading.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="Configure Wallet", callback_data="hub_wallet"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )
                return

            # Get subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)
            if not subscriptions:
                await callback.message.edit_text(
                    "❌ <b>No Leaders Found</b>\n\n"
                    "Add professional traders to copy before starting.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="Add Leaders", callback_data="hub_copytrade"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )
                return

            # Execute copy start logic (reuse existing logic)
            inactive_count = sum(
                1 for sub in subscriptions if not sub.get("is_active", False)
            )

            if inactive_count == 0:
                await callback.message.edit_text(
                    "ℹ️ <b>Already Active</b>\n\n"
                    "All your subscriptions are already active!",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="View Status", callback_data="hub_status"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )
                return

            # Activate subscriptions
            success_count = 0
            for subscription in subscriptions:
                if not subscription.get("is_active", False):
                    success = await self.db.toggle_subscription_status(
                        subscription.get("id", subscription.get("leader_id")), True
                    )
                    if success:
                        success_count += 1

            if success_count > 0:
                active_leaders = [
                    sub["leader_address"]
                    for sub in subscriptions
                    if sub.get("is_active", False)
                ]
                active_leaders += [
                    sub["leader_address"]
                    for sub in subscriptions
                    if not sub.get("is_active", False)
                ][:success_count]

                leader_list = "\n".join(
                    [
                        f"• <code>{addr[:10]}...{addr[-6:]}</code>"
                        for addr in active_leaders
                    ]
                )

                await callback.message.edit_text(
                    f"🟢 <b>Copy Trading Started!</b>\n\n"
                    f"✅ Activated {success_count} subscription(s)\n"
                    f"📊 Total active: {len(active_leaders)} leader(s)\n\n"
                    f"<b>Active Leaders:</b>\n{leader_list}\n\n"
                    f"🔄 <b>Status:</b> Monitoring and copying trades",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="View Status", callback_data="hub_status"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )

                logger.info(
                    "Copy trading started via hub",
                    user_id=user_id,
                    activated_count=success_count,
                )
            else:
                await callback.message.edit_text(
                    "❌ <b>Failed to Start</b>\n\n"
                    "Unable to activate subscriptions. Please try again.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )

        except Exception as e:
            logger.error("Interactive copy start error", user_id=user_id, error=str(e))
            await callback.message.edit_text(
                "❌ <b>Error</b>\n\nUnable to start copy trading. Please try again.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="Control Room", callback_data="hub_copycontrol"
                            )
                        ],
                    ]
                ),
            )

    async def _handle_copy_stop_interactive(self, callback: CallbackQuery):
        """Interactive copy stop with confirmation"""
        user_id = callback.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await ResponseManager.registration_required(callback, "copy control features")
                return

            # Get subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)
            if not subscriptions:
                await callback.message.edit_text(
                    "ℹ️ <b>No Subscriptions</b>\n\n"
                    "You don't have any leader subscriptions.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="Add Leaders", callback_data="hub_copytrade"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )
                return

            # Execute copy stop logic
            active_count = sum(
                1 for sub in subscriptions if sub.get("is_active", False)
            )

            if active_count == 0:
                await callback.message.edit_text(
                    "ℹ️ <b>Already Stopped</b>\n\n"
                    "Copy trading is already stopped for all leaders.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="▶️ Start Trading",
                                    callback_data="copy_start_confirm",
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )
                return

            # Deactivate subscriptions
            success_count = 0
            for subscription in subscriptions:
                if subscription.get("is_active", False):
                    success = await self.db.toggle_subscription_status(
                        subscription.get("id", subscription.get("leader_id")), False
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
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="▶️ Start Trading",
                                    callback_data="copy_start_confirm",
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )

                logger.info(
                    "Copy trading stopped via hub",
                    user_id=user_id,
                    deactivated_count=success_count,
                )
            else:
                await callback.message.edit_text(
                    "❌ <b>Failed to Stop</b>\n\n"
                    "Unable to stop subscriptions. Please try again.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="Control Room", callback_data="hub_copycontrol"
                                )
                            ],
                        ]
                    ),
                )

        except Exception as e:
            logger.error("Interactive copy stop error", user_id=user_id, error=str(e))
            await callback.message.edit_text(
                "❌ <b>Error</b>\n\nUnable to stop copy trading. Please try again.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="Control Room", callback_data="hub_copycontrol"
                            )
                        ],
                    ]
                ),
            )

    async def _handle_pause_trading(self, callback: CallbackQuery):
        """Handle pause trading - redirect to unified Control Room after action"""
        user_id = callback.from_user.id

        try:
            # Set global pause state in database
            await self.db.set_global_trading_pause(user_id, True)
            logger.info("Trading paused via control room", user_id=user_id)

            # Redirect to unified Control Room menu (DRY principle)
            await self._refresh_copy_control_interface(callback)

        except Exception as e:
            logger.error("Pause trading error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error pausing trading")

    async def _handle_resume_trading(self, callback: CallbackQuery):
        """Handle resume trading - redirect to unified Control Room after action"""
        user_id = callback.from_user.id

        try:
            # Clear global pause state in database
            await self.db.set_global_trading_pause(user_id, False)
            logger.info("Trading resumed via control room", user_id=user_id)

            # Redirect to unified Control Room menu (DRY principle)
            await self._refresh_copy_control_interface(callback)

        except Exception as e:
            logger.error("Resume trading error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error resuming trading")


    async def handle_copy_start(self, message: Message):
        """Handle /copy_start command - activate all subscriptions"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await ResponseManager.registration_required_message(message, "copy control features")
                return

            # Validate API keys are configured
            api_key = await self.db.get_user_api_key(user_id)
            secret_key = await self.db.get_user_secret_key(user_id)

            if not api_key or not secret_key:
                await message.reply(
                    "❌ <b>API Keys Required</b>\n\n"
                    "Please configure your API keys first using /wallet",
                    parse_mode="HTML",
                )
                return

            # Get user's subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)

            if not subscriptions:
                await message.reply(
                    "❌ <b>No Leaders Found</b>\n\n"
                    "Add leaders to copy first using /copytrade",
                    parse_mode="HTML",
                )
                return

            # Count inactive subscriptions
            inactive_count = sum(
                1 for sub in subscriptions if not sub.get("is_active", False)
            )

            if inactive_count == 0:
                await message.reply(
                    "ℹ️ <b>Already Active</b>\n\n"
                    "All your subscriptions are already active!\n"
                    "Use /status to see current trading status.",
                    parse_mode="HTML",
                )
                return

            # Activate all subscriptions
            success_count = 0
            for subscription in subscriptions:
                if not subscription.get("is_active", False):
                    success = await self.db.toggle_subscription_status(
                        subscription.get("id", subscription.get("leader_id")), True
                    )
                    if success:
                        success_count += 1

            if success_count > 0:
                # Send success message with summary
                active_leaders = [
                    sub["leader_address"]
                    for sub in subscriptions
                    if sub.get("is_active", False)
                ]
                active_leaders += [
                    sub["leader_address"]
                    for sub in subscriptions
                    if not sub.get("is_active", False)
                ][:success_count]

                leader_list = "\n".join(
                    [
                        f"• <code>{addr[:10]}...{addr[-6:]}</code>"
                        for addr in active_leaders
                    ]
                )

                await message.reply(
                    f"🟢 <b>Copy Trading Started!</b>\n\n"
                    f"✅ Activated {success_count} subscription(s)\n"
                    f"📊 Total active: {len(active_leaders)} leader(s)\n\n"
                    f"<b>Active Leaders:</b>\n{leader_list}\n\n"
                    f"🔄 <b>Status:</b> Monitoring and copying trades\n"
                    f"⚠️ <b>Note:</b> Trades will be executed according to your risk settings.",
                    parse_mode="HTML",
                )

                logger.info(
                    "Copy trading started",
                    user_id=user_id,
                    activated_count=success_count,
                )
            else:
                await message.reply(
                    "❌ Failed to activate subscriptions. Please try again later."
                )

        except Exception as e:
            logger.error("Copy start error", user_id=user_id, error=str(e))
            await message.reply(
                "❌ Unable to start copy trading. Please try again later."
            )

    async def handle_copy_stop(self, message: Message):
        """Handle /copy_stop command - deactivate all subscriptions"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await ResponseManager.registration_required_message(message, "copy control features")
                return

            # Get user's subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)

            if not subscriptions:
                await message.reply(
                    "ℹ️ <b>No Subscriptions</b>\n\n"
                    "You don't have any leader subscriptions to stop.",
                    parse_mode="HTML",
                )
                return

            # Count active subscriptions
            active_count = sum(
                1 for sub in subscriptions if sub.get("is_active", False)
            )

            if active_count == 0:
                await message.reply(
                    "ℹ️ <b>Already Stopped</b>\n\n"
                    "Copy trading is already stopped for all leaders.\n"
                    "Use /copy_start to resume trading.",
                    parse_mode="HTML",
                )
                return

            # Deactivate all subscriptions
            success_count = 0
            for subscription in subscriptions:
                if subscription.get("is_active", False):
                    success = await self.db.toggle_subscription_status(
                        subscription.get("id", subscription.get("leader_id")), False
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
                    parse_mode="HTML",
                )

                logger.info(
                    "Copy trading stopped",
                    user_id=user_id,
                    deactivated_count=success_count,
                )
            else:
                await message.reply(
                    "❌ Failed to stop subscriptions. Please try again later."
                )

        except Exception as e:
            logger.error("Copy stop error", user_id=user_id, error=str(e))
            await message.reply(
                "❌ Unable to stop copy trading. Please try again later."
            )

    async def _refresh_copy_control_interface(self, callback: CallbackQuery):
        """Helper method to refresh the copy control interface without mock state objects"""
        from .navigation_handler import NavigationHandler
        from aiogram.fsm.context import FSMContext

        nav = NavigationHandler(self.db)

        # Get the FSMContext from the callback - proper way to handle state
        state = FSMContext(
            storage=callback.bot.session.storage,
            key=callback.bot._get_context_key(
                bot_id=callback.bot.id,
                user_id=callback.from_user.id,
                chat_id=callback.message.chat.id
            )
        ) if hasattr(callback.bot, 'session') else None

        # If we can't get proper state context, call the method directly without state
        if state is None:
            # Check if user is registered
            user_data = await self.db.get_user(callback.from_user.id)
            if not user_data:
                from ..core.response_manager import ResponseManager
                await ResponseManager.registration_required(callback, "this feature")
                return

            # Get trading status and show interface directly
            is_trading_paused = await self.db.get_global_trading_status(callback.from_user.id)
            keyboard = nav.create_copy_control_menu(is_trading_paused)

            # Get current leader status for display
            try:
                subscriptions = await self.db.get_user_subscriptions(callback.from_user.id)
                enabled_count = sum(1 for sub in subscriptions if sub.get("is_active", False)) if subscriptions else 0
                total_count = len(subscriptions) if subscriptions else 0
            except Exception:
                enabled_count = 0
                total_count = 0

            status_text = "⏸️ Paused" if is_trading_paused else "▶️ Running"

            control_text = f"""🎛️ <b>Control Room</b>

Manage your copy trading operations.

<b>Trading Status:</b> {status_text}
<b>Active Leaders:</b> {enabled_count}/{total_count}

Control your copy trading from here."""

            await callback.message.edit_text(
                control_text,
                parse_mode="HTML",
                reply_markup=keyboard
            )
        else:
            # Use proper state context
            await nav._show_copy_control(callback, state)

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router
