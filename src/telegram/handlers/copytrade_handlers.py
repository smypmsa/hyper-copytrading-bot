"""
Copy trading management handlers for Telegram bot
"""

from aiogram import Router
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
import structlog

from ..ui.states import LeaderSetupStates
from ..ui.keyboards import ButtonStyle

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
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Add Leader", callback_data="copytrade_add_leader"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="View Leaders", callback_data="copytrade_view_subs"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Edit Leaders", callback_data="copytrade_manage"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            # Build status text
            active_subs = [sub for sub in subscriptions if sub.get("is_active")]
            total_subs = len(subscriptions)
            active_count = len(active_subs)

            copytrade_text = f"""📊 <b>Manage Leaders</b>

Add and manage the professional traders you want to copy.

<b>Leader Status:</b>
• Total Leaders: {total_subs}
• Active: {active_count}
• Inactive: {total_subs - active_count}

<b>Account Ready:</b>
• API Keys: {"Configured" if user_data.get("encrypted_api_key") else "Not Configured"}
• Wallet: {"Connected" if user_data.get("wallet_address") else "Not Connected"}"""

            await message.reply(
                copytrade_text, parse_mode="HTML", reply_markup=keyboard
            )

        except Exception as e:
            logger.error("Copytrade command error", user_id=user_id, error=str(e))
            await message.reply(
                "❌ Unable to load copy trading information. Please try again later."
            )

    async def handle_copytrade_callback(
        self, callback: CallbackQuery, state: FSMContext
    ):
        """Handle copytrade inline keyboard callbacks"""
        user_id = callback.from_user.id
        action = callback.data.replace("copytrade_", "")

        try:
            if action == "add_leader":
                # Go directly to custom address entry
                await state.set_state(LeaderSetupStates.waiting_for_address)
                await callback.message.edit_text(
                    "➕ <b>Add New Leader</b>\n\n"
                    "Enter the Hyperliquid wallet address of the trader you want to copy.\n\n"
                    "<b>Address Format:</b>\n"
                    "<code>0x1234567890abcdef1234567890abcdef12345678</code>\n\n"
                    "⚠️ Make sure this is a verified professional trader address.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="❌ Cancel", callback_data="copytrade_back"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="← Main Menu", callback_data="hub_main"
                                )
                            ],
                        ]
                    ),
                )

            elif action == "view_subs":
                # Show current subscriptions
                subscriptions = await self.db.get_user_subscriptions(user_id)

                if not subscriptions:
                    await callback.message.edit_text(
                        "📋 <b>Your Leaders</b>\n\n"
                        "View all traders you are currently copying.\n\n"
                        "❌ <b>No Leaders Added</b>\n\n"
                        "You haven't added any leaders yet.\n"
                        "Use 'Add Leader' to start copy trading.",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text="← Back to Manage Leaders",
                                        callback_data="copytrade_back",
                                    )
                                ]
                            ]
                        ),
                    )
                else:
                    # Build subscriptions list
                    subs_text = "📋 <b>Your Leaders</b>\n\n"
                    subs_text += "All traders you are currently copying:\n\n"

                    for i, sub in enumerate(subscriptions, 1):
                        status = "Active" if sub.get("is_active") else "Inactive"
                        leader_addr = sub.get("leader_address", "Unknown")
                        masked_addr = (
                            f"{leader_addr[:6]}...{leader_addr[-4:]}"
                            if len(leader_addr) > 10
                            else leader_addr
                        )
                        leader_name = sub.get("leader_name") or "Unknown"
                        copy_ratio = sub.get("copy_ratio", 0)

                        subs_text += f"""<b>{i}. {leader_name}</b>
• Address: <code>{masked_addr}</code>
• Copy Ratio: <code>{copy_ratio * 100:.1f}%</code>
• Status: <code>{status}</code>
• Added: <code>{sub.get("created_at", "Unknown")}</code>

"""

                    await callback.message.edit_text(
                        subs_text,
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text="← Back to Manage Leaders",
                                        callback_data="copytrade_back",
                                    )
                                ]
                            ]
                        ),
                    )

            elif action == "manage":
                subscriptions = await self.db.get_user_subscriptions(user_id)

                if not subscriptions:
                    await callback.message.edit_text(
                        "✏️ <b>Edit Leaders</b>\n\n"
                        "Modify settings for your copy trading leaders.\n\n"
                        "❌ <b>No Leaders Found</b>\n\n"
                        "Add some leaders first to manage them.",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text="← Back to Manage Leaders",
                                        callback_data="copytrade_back",
                                    )
                                ]
                            ]
                        ),
                    )
                else:
                    # Create management keyboard with individual leader controls
                    management_buttons = []

                    for sub in subscriptions[:5]:  # Limit to 5 for UI
                        leader_addr = sub.get("leader_address", "")
                        leader_name = (
                            sub.get("leader_name") or f"Leader {leader_addr[:6]}..."
                        )
                        is_active = sub.get("is_active", False)
                        status_icon = (
                            ButtonStyle.STATUS_ACTIVE.value
                            if is_active
                            else ButtonStyle.STATUS_INACTIVE.value
                        )

                        # Debug logging to verify status
                        logger.debug(
                            "Leader status",
                            leader_name=leader_name,
                            is_active=is_active,
                            status_icon=status_icon,
                        )

                        management_buttons.append(
                            [
                                InlineKeyboardButton(
                                    text=f"{status_icon} {leader_name}",
                                    callback_data=f"copytrade_leader_{leader_addr[:10]}",
                                )
                            ]
                        )

                    management_buttons.append(
                        [
                            InlineKeyboardButton(
                                text="← Back to Manage Leaders",
                                callback_data="copytrade_back",
                            )
                        ]
                    )

                    await callback.message.edit_text(
                        "✏️ <b>Edit Leaders</b>\n\n"
                        "Select a leader to modify their copy trading settings.\n\n"
                        "Active: Currently copying trades\n"
                        "Inactive: Trading paused",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(
                            inline_keyboard=management_buttons
                        ),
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
                    await self._show_leader_management(
                        callback.message, user_id, selected_sub
                    )
                else:
                    await callback.answer("❌ Leader not found")

            elif action.startswith("toggle_"):
                # Handle leader pause/resume
                leader_prefix = action.replace("toggle_", "")
                await self._handle_leader_toggle(callback, user_id, leader_prefix)

            elif action.startswith("ratio_"):
                # Handle ratio editing
                leader_prefix = action.replace("ratio_", "")
                await self._handle_ratio_edit(callback, user_id, leader_prefix, state)

            elif action.startswith("remove_"):
                # Handle leader removal
                leader_prefix = action.replace("remove_", "")
                await self._handle_leader_removal(callback, user_id, leader_prefix)

            elif action == "ratios":
                # Handle set copy ratios (moved from manage leaders to control room)
                await self._handle_set_copy_ratios(callback, user_id)

            elif action.startswith("confirm_remove_"):
                # Handle confirmed leader removal
                leader_prefix = action.replace("confirm_remove_", "")
                await self._handle_confirmed_removal(callback, user_id, leader_prefix)

            elif action.startswith("add_ratio_"):
                # Handle inline ratio selection for new leader
                await self._handle_inline_ratio_selection(callback, user_id, action)

            # Removed popular leaders functionality - Add Leader goes directly to address entry

            await callback.answer()

        except Exception as e:
            logger.error("Copytrade callback error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error processing request")

    async def _show_copytrade_menu(self, message: Message, user_id: int):
        """Helper method to show the copytrade menu"""
        try:
            user_data = await self.db.get_user(user_id)
            subscriptions = await self.db.get_user_subscriptions(user_id)

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Add Leader", callback_data="copytrade_add_leader"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="View Leaders", callback_data="copytrade_view_subs"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Edit Leaders", callback_data="copytrade_manage"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            active_subs = [sub for sub in subscriptions if sub.get("is_active")]
            total_subs = len(subscriptions)
            active_count = len(active_subs)

            copytrade_text = f"""📊 <b>Manage Leaders</b>

Add and manage the professional traders you want to copy.

<b>Leader Status:</b>
• Total Leaders: {total_subs}
• Active: {active_count}
• Inactive: {total_subs - active_count}

<b>Account Ready:</b>
• API Keys: {"Configured" if user_data.get("encrypted_api_key") else "Not Configured"}
• Wallet: {"Connected" if user_data.get("wallet_address") else "Not Connected"}"""

            await message.edit_text(
                copytrade_text, parse_mode="HTML", reply_markup=keyboard
            )

        except Exception as e:
            logger.error("Show copytrade menu error", user_id=user_id, error=str(e))

    async def _show_leader_management(
        self, message: Message, user_id: int, subscription: dict
    ):
        """Show management options for a specific leader"""
        try:
            leader_addr = subscription.get("leader_address", "")
            leader_name = subscription.get("leader_name") or "Unknown"
            copy_ratio = subscription.get("copy_ratio", 0)
            is_active = subscription.get("is_active", False)

            masked_addr = (
                f"{leader_addr[:6]}...{leader_addr[-4:]}"
                if len(leader_addr) > 10
                else leader_addr
            )

            # Create management buttons
            status_button_text = (
                f"{ButtonStyle.PAUSE.value} Pause"
                if is_active
                else f"{ButtonStyle.PLAY.value} Resume"
            )
            status_callback = f"copytrade_toggle_{leader_addr[:10]}"

            management_keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text=status_button_text, callback_data=status_callback
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="📊 Edit Copy Ratio",
                            callback_data=f"copytrade_ratio_{leader_addr[:10]}",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="🗑️ Remove Leader",
                            callback_data=f"copytrade_remove_{leader_addr[:10]}",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Back to Management",
                            callback_data="copytrade_manage",
                        )
                    ],
                ]
            )

            leader_text = f"""👤 <b>Leader Management</b>

<b>Leader Details:</b>
• Name: <code>{leader_name}</code>
• Address: <code>{masked_addr}</code>
• Copy Ratio: <code>{copy_ratio * 100:.1f}%</code>
• Status: <code>{"Active" if is_active else "Inactive"}</code>
• Created: <code>{subscription.get("created_at", "Unknown")}</code>

Select an action:"""

            await message.edit_text(
                leader_text, parse_mode="HTML", reply_markup=management_keyboard
            )

        except Exception as e:
            logger.error("Show leader management error", user_id=user_id, error=str(e))

    async def process_leader_address(self, message: Message, state: FSMContext):
        """Process leader address input for custom address entry"""
        user_id = message.from_user.id

        try:
            address = message.text.strip()

            # Basic validation for Ethereum address format
            if not address.startswith("0x") or len(address) != 42:
                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="❌ Cancel", callback_data="copytrade_back"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                )

                await message.reply(
                    "❌ <b>Invalid Address Format</b>\n\n"
                    "Address must be a valid Ethereum address starting with 0x and 42 characters long.\n\n"
                    "<b>Example:</b> <code>0x1234567890abcdef1234567890abcdef12345678</code>\n\n"
                    "Please try again:",
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
                return

            # Check if user is already subscribed to this leader
            subscriptions = await self.db.get_user_subscriptions(user_id)
            for sub in subscriptions:
                if sub.get("leader_address", "").lower() == address.lower():
                    keyboard = InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="❌ Cancel", callback_data="copytrade_back"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="← Main Menu", callback_data="hub_main"
                                )
                            ],
                        ]
                    )

                    await message.reply(
                        "❌ <b>Leader Already Added</b>\n\n"
                        f"You already have this leader in your list:\n"
                        f"<code>{address[:6]}...{address[-4:]}</code>\n\n"
                        "Please try a different address:",
                        parse_mode="HTML",
                        reply_markup=keyboard,
                    )
                    await state.clear()
                    return

            # Store address and show ratio selection with inline buttons
            await state.update_data(leader_address=address)
            await state.clear()  # Clear state since we're moving to inline interface

            # Show ratio selection inline interface
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="10%",
                            callback_data=f"copytrade_add_ratio_10_{address[:10]}",
                        ),
                        InlineKeyboardButton(
                            text="25%",
                            callback_data=f"copytrade_add_ratio_25_{address[:10]}",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            text="50%",
                            callback_data=f"copytrade_add_ratio_50_{address[:10]}",
                        ),
                        InlineKeyboardButton(
                            text="100%",
                            callback_data=f"copytrade_add_ratio_100_{address[:10]}",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Back to Add Leader",
                            callback_data="copytrade_add_leader",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            await message.reply(
                f"📊 <b>Select Copy Ratio</b>\n\n"
                f"<b>Leader Address:</b> <code>{address[:6]}...{address[-4:]}</code>\n\n"
                f"Choose what percentage of this leader's position size you want to copy:",
                parse_mode="HTML",
                reply_markup=keyboard,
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
                await message.reply(
                    "❌ Copy ratio must be between 1 and 100 percent. Please try again:"
                )
                return

            # Convert to decimal (0.01 to 1.0)
            copy_ratio = ratio_pct / 100.0

            # Get stored data to check if this is editing or new leader
            state_data = await state.get_data()
            editing_leader_address = state_data.get("editing_leader_address")

            if editing_leader_address:
                # This is editing an existing leader's ratio
                editing_leader_name = state_data.get("editing_leader_name", "Unknown")

                # Update the ratio in database
                success = await self.db.update_subscription_ratio(
                    user_id, editing_leader_address, copy_ratio
                )

                if success:
                    await message.reply(
                        f"✅ <b>Copy Ratio Updated!</b>\n\n"
                        f"Leader: <code>{editing_leader_name}</code>\n"
                        f"New ratio: <code>{ratio_pct:.1f}%</code>",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text="← Back to Manage Leaders",
                                        callback_data="copytrade_manage",
                                    )
                                ]
                            ]
                        ),
                    )
                else:
                    await message.reply(
                        "❌ Failed to update copy ratio. Please try again later."
                    )

                await state.clear()
            else:
                # This is new leader setup - create the leader directly (inactive by default)
                leader_address = state_data.get("leader_address")

                if not leader_address:
                    await message.reply(
                        "❌ Error: Missing leader address. Please start over."
                    )
                    await state.clear()
                    return

                # Create leader if doesn't exist
                leader_name = f"Trader {leader_address[:8]}..."
                await self.db.create_leader(leader_address, leader_name)

                # Create subscription (inactive by default)
                success = await self.db.create_subscription(
                    user_id, leader_address, copy_ratio
                )

                if success:
                    keyboard = InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="📋 View Leaders",
                                    callback_data="copytrade_view_subs",
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="➕ Add Another Leader",
                                    callback_data="copytrade_add_leader",
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="← Back to Manage Leaders",
                                    callback_data="copytrade_back",
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="← Main Menu", callback_data="hub_main"
                                )
                            ],
                        ]
                    )

                    await message.reply(
                        f"✅ <b>Leader Added Successfully!</b>\n\n"
                        f"<b>Address:</b> <code>{leader_address[:6]}...{leader_address[-4:]}</code>\n"
                        f"<b>Copy Ratio:</b> <code>{ratio_pct:.1f}%</code>\n"
                        f"<b>Status:</b> <code>Inactive</code>\n\n"
                        f"🎉 Leader added to your list!\n"
                        f"Use <b>Control Room → Start Copy Trading</b> to activate.",
                        parse_mode="HTML",
                        reply_markup=keyboard,
                    )
                else:
                    await message.reply(
                        "❌ <b>Failed to Add Leader</b>\n\n"
                        "Unable to create subscription. Please try again later.",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text="🔄 Try Again",
                                        callback_data="copytrade_add_leader",
                                    )
                                ],
                                [
                                    InlineKeyboardButton(
                                        text="← Back to Manage Leaders",
                                        callback_data="copytrade_back",
                                    )
                                ],
                                [
                                    InlineKeyboardButton(
                                        text="← Main Menu", callback_data="hub_main"
                                    )
                                ],
                            ]
                        ),
                    )

                await state.clear()

        except ValueError:
            await message.reply(
                "❌ Invalid number format. Please enter a number between 1 and 100:"
            )
        except Exception as e:
            logger.error("Process copy ratio error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing ratio. Please try again later.")
            await state.clear()

    async def process_leader_confirmation(self, message: Message, state: FSMContext):
        """Process leader subscription confirmation - DEPRECATED: Use inline buttons instead"""

        # Redirect to inline interface
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="➕ Add Leader", callback_data="copytrade_add_leader"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="← Back to Manage Leaders", callback_data="copytrade_back"
                    )
                ],
                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")],
            ]
        )

        await message.reply(
            "ℹ️ <b>Use Inline Interface</b>\n\n"
            "Please use the button interface to add leaders.\n"
            "Text-based commands are no longer supported.",
            parse_mode="HTML",
            reply_markup=keyboard,
        )
        await state.clear()

    async def _handle_leader_toggle(
        self, callback: CallbackQuery, user_id: int, leader_prefix: str
    ):
        """Handle toggling leader active/inactive status"""
        try:
            # Find the leader
            subscriptions = await self.db.get_user_subscriptions(user_id)
            selected_sub = None

            for sub in subscriptions:
                if sub.get("leader_address", "").startswith(leader_prefix):
                    selected_sub = sub
                    break

            if not selected_sub:
                await callback.answer("❌ Leader not found")
                return

            # Toggle status
            current_status = selected_sub.get("is_active", False)
            new_status = not current_status
            leader_id = selected_sub.get("id") or selected_sub.get("leader_id")

            success = await self.db.toggle_subscription_status(leader_id, new_status)

            if success:
                status_text = "activated" if new_status else "paused"
                await callback.answer(f"✅ Leader {status_text}")
                # Refresh the leader management view
                await self._show_leader_management(
                    callback.message, user_id, {**selected_sub, "is_active": new_status}
                )
            else:
                await callback.answer("❌ Failed to update leader status")

        except Exception as e:
            logger.error("Leader toggle error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error updating leader status")

    async def _handle_ratio_edit(
        self,
        callback: CallbackQuery,
        user_id: int,
        leader_prefix: str,
        state: FSMContext,
    ):
        """Handle editing leader copy ratio"""
        try:
            # Find the leader
            subscriptions = await self.db.get_user_subscriptions(user_id)
            selected_sub = None

            for sub in subscriptions:
                if sub.get("leader_address", "").startswith(leader_prefix):
                    selected_sub = sub
                    break

            if not selected_sub:
                await callback.answer("❌ Leader not found")
                return

            # Store leader info in state for ratio update
            await state.update_data(
                editing_leader_address=selected_sub.get("leader_address"),
                editing_leader_name=selected_sub.get("leader_name", "Unknown"),
            )
            await state.set_state(LeaderSetupStates.waiting_for_ratio)

            leader_name = selected_sub.get("leader_name", "Unknown")
            current_ratio = selected_sub.get("copy_ratio", 0) * 100

            await callback.message.edit_text(
                f"📊 <b>Edit Copy Ratio</b>\n\n"
                f"Leader: <code>{leader_name}</code>\n"
                f"Current ratio: <code>{current_ratio:.1f}%</code>\n\n"
                f"Enter new copy ratio (1-100):",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="❌ Cancel", callback_data="copytrade_manage"
                            )
                        ]
                    ]
                ),
            )

        except Exception as e:
            logger.error("Ratio edit error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error editing ratio")

    async def _handle_leader_removal(
        self, callback: CallbackQuery, user_id: int, leader_prefix: str
    ):
        """Handle removing a leader"""
        try:
            # Find the leader
            subscriptions = await self.db.get_user_subscriptions(user_id)
            selected_sub = None

            for sub in subscriptions:
                if sub.get("leader_address", "").startswith(leader_prefix):
                    selected_sub = sub
                    break

            if not selected_sub:
                await callback.answer("❌ Leader not found")
                return

            leader_name = selected_sub.get("leader_name", "Unknown")
            leader_addr = selected_sub.get("leader_address", "")

            # Show confirmation dialog
            confirmation_keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="✅ Yes, Remove",
                            callback_data=f"copytrade_confirm_remove_{leader_prefix}",
                        ),
                        InlineKeyboardButton(
                            text="❌ Cancel",
                            callback_data=f"copytrade_leader_{leader_prefix}",
                        ),
                    ]
                ]
            )

            await callback.message.edit_text(
                f"🗑️ <b>Remove Leader</b>\n\n"
                f"Are you sure you want to remove this leader?\n\n"
                f"<b>Leader:</b> {leader_name}\n"
                f"<b>Address:</b> <code>{leader_addr[:6]}...{leader_addr[-4:]}</code>\n\n"
                f"⚠️ <b>This action cannot be undone.</b>",
                parse_mode="HTML",
                reply_markup=confirmation_keyboard,
            )

        except Exception as e:
            logger.error("Leader removal error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error removing leader")

    async def _handle_set_copy_ratios(self, callback: CallbackQuery, user_id: int):
        """Handle bulk copy ratio setting (moved from manage leaders to control room)"""
        try:
            subscriptions = await self.db.get_user_subscriptions(user_id)

            if not subscriptions:
                await callback.message.edit_text(
                    "🎯 <b>Set Copy Ratios</b>\n\n"
                    "❌ <b>No leaders found</b>\n\n"
                    "Add some leaders first before setting ratios.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="← Back to Control Room",
                                    callback_data="hub_copycontrol",
                                )
                            ]
                        ]
                    ),
                )
                return

            # Build ratio management interface
            ratio_text = "🎯 <b>Set Copy Ratios</b>\n\n"
            ratio_buttons = []

            for sub in subscriptions[:5]:  # Limit to 5 for UI
                leader_name = sub.get("leader_name", "Unknown")
                current_ratio = sub.get("copy_ratio", 0) * 100
                leader_addr = sub.get("leader_address", "")

                ratio_text += f"• <b>{leader_name}</b>: {current_ratio:.1f}%\n"
                ratio_buttons.append(
                    [
                        InlineKeyboardButton(
                            text=f"📊 {leader_name} ({current_ratio:.1f}%)",
                            callback_data=f"copytrade_ratio_{leader_addr[:10]}",
                        )
                    ]
                )

            ratio_buttons.append(
                [
                    InlineKeyboardButton(
                        text="← Back to Control Room", callback_data="hub_copycontrol"
                    )
                ]
            )

            await callback.message.edit_text(
                ratio_text,
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=ratio_buttons),
            )

        except Exception as e:
            logger.error("Set copy ratios error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error loading copy ratios")

    async def _handle_confirmed_removal(
        self, callback: CallbackQuery, user_id: int, leader_prefix: str
    ):
        """Handle confirmed leader removal"""
        try:
            # Find the leader
            subscriptions = await self.db.get_user_subscriptions(user_id)
            selected_sub = None

            for sub in subscriptions:
                if sub.get("leader_address", "").startswith(leader_prefix):
                    selected_sub = sub
                    break

            if not selected_sub:
                await callback.answer("❌ Leader not found")
                return

            leader_name = selected_sub.get("leader_name", "Unknown")
            selected_sub.get("id") or selected_sub.get("leader_id")

            # Remove the subscription
            success = await self.db.remove_leader_subscription(
                user_id, selected_sub.get("leader_address")
            )

            if success:
                await callback.message.edit_text(
                    f"✅ <b>Leader Removed</b>\n\n"
                    f"Successfully removed <b>{leader_name}</b> from your leaders list.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="← Back to Manage Leaders",
                                    callback_data="copytrade_manage",
                                )
                            ]
                        ]
                    ),
                )
                await callback.answer("✅ Leader removed successfully")
            else:
                await callback.answer("❌ Failed to remove leader")
                # Return to leader management
                await self._show_leader_management(
                    callback.message, user_id, selected_sub
                )

        except Exception as e:
            logger.error("Confirmed removal error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error removing leader")

    async def _handle_inline_ratio_selection(
        self, callback: CallbackQuery, user_id: int, action: str
    ):
        """Handle inline ratio selection from ratio buttons"""
        try:
            # Parse the action to extract ratio and address
            # Format: add_ratio_PERCENTAGE_ADDRESSPREFIX
            parts = action.split("_")
            if len(parts) < 4 or parts[0] != "add" or parts[1] != "ratio":
                await callback.answer("❌ Invalid ratio selection")
                return

            ratio_pct = int(parts[2])  # percentage (10, 25, 50, 100)
            address_prefix = parts[3]  # first 10 chars of address

            # Get the full address from the message or context
            # We need to extract the full address from the message text
            message_text = callback.message.text or ""

            # Extract the full address from the message text
            # Look for the address pattern in the message
            import re

            address_pattern = r"0x[a-fA-F0-9]{40}"
            address_match = re.search(address_pattern, message_text)

            if not address_match:
                await callback.answer("❌ Could not find leader address")
                return

            leader_address = address_match.group()

            # Verify the address prefix matches
            if not leader_address.startswith(f"0x{address_prefix}"):
                await callback.answer("❌ Address mismatch")
                return

            # Convert percentage to decimal (0.01 to 1.0)
            copy_ratio = ratio_pct / 100.0

            # Validate ratio
            if copy_ratio <= 0 or copy_ratio > 1.0:
                await callback.answer("❌ Invalid copy ratio")
                return

            # Create leader if doesn't exist
            leader_name = f"Trader {leader_address[:8]}..."
            await self.db.create_leader(leader_address, leader_name)

            # Create subscription (inactive by default)
            success = await self.db.create_subscription(
                user_id, leader_address, copy_ratio
            )

            if success:
                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="📋 View Leaders",
                                callback_data="copytrade_view_subs",
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="➕ Add Another Leader",
                                callback_data="copytrade_add_leader",
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Manage Leaders",
                                callback_data="copytrade_back",
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                )

                await callback.message.edit_text(
                    f"✅ <b>Leader Added Successfully!</b>\n\n"
                    f"<b>Address:</b> <code>{leader_address[:6]}...{leader_address[-4:]}</code>\n"
                    f"<b>Copy Ratio:</b> <code>{ratio_pct}%</code>\n"
                    f"<b>Status:</b> <code>Inactive</code>\n\n"
                    f"🎉 Leader added to your list!\n"
                    f"Use <b>Control Room → Start Copy Trading</b> to activate.",
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
                await callback.answer("✅ Leader added successfully!")
            else:
                await callback.message.edit_text(
                    "❌ <b>Failed to Add Leader</b>\n\n"
                    "Unable to create subscription. Leader may already exist.\n"
                    "Please check your leaders list or try again later.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="🔄 Try Again",
                                    callback_data="copytrade_add_leader",
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="← Back to Manage Leaders",
                                    callback_data="copytrade_back",
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="← Main Menu", callback_data="hub_main"
                                )
                            ],
                        ]
                    ),
                )
                await callback.answer("❌ Failed to add leader")

        except ValueError as e:
            logger.error(
                "Invalid ratio selection", user_id=user_id, action=action, error=str(e)
            )
            await callback.answer("❌ Invalid ratio value")
        except Exception as e:
            logger.error(
                "Inline ratio selection error",
                user_id=user_id,
                action=action,
                error=str(e),
            )
            await callback.answer("❌ Error processing ratio selection")

    # Removed popular leaders functionality - Add Leader goes directly to address entry

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router
