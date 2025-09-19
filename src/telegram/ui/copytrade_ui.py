"""
Copy trading UI components and menu management.

This module handles UI generation and display logic for copy trading,
separated from business logic for better maintainability.
"""

from typing import Any, Dict, List, Union

import structlog
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from .keyboards import ButtonStyle, KeyboardFactory, NavigationButtons

logger = structlog.get_logger()


class CopyTradeUI:
    """Handles UI generation and display for copy trading features."""

    def __init__(self, database_manager: Any) -> None:
        self.db = database_manager

    async def show_main_menu(
        self,
        context: Union[Message, CallbackQuery],
        user_data: Dict[str, Any],
        leaders: List[Dict[str, Any]]
    ) -> None:
        """
        Show the main copy trading menu.

        Args:
            context: Message or CallbackQuery
            user_data: User data from database
            leaders: List of user's leaders
        """
        try:
            keyboard = KeyboardFactory.copytrade_menu()
            menu_text = KeyboardFactory.copytrade_menu_text(user_data, leaders)

            if isinstance(context, CallbackQuery):
                await context.message.edit_text(
                    menu_text,
                    parse_mode="HTML",
                    reply_markup=keyboard
                )
            else:
                await context.reply(
                    menu_text,
                    parse_mode="HTML",
                    reply_markup=keyboard
                )

        except Exception as e:
            logger.error(
                "Failed to show copytrade main menu",
                user_id=context.from_user.id,
                error=str(e)
            )
            raise

    async def show_leader_management(
        self,
        callback: CallbackQuery,
        leaders: List[Dict[str, Any]]
    ) -> None:
        """
        Show leader management interface.

        Args:
            callback: CallbackQuery
            leaders: List of user's leaders
        """
        try:
            if not leaders:
                await self._show_empty_leaders_state(callback)
                return

            # Create leader list with management options
            keyboard = self._create_leader_management_keyboard(leaders)
            leader_text = self._format_leader_list_text(leaders)

            await callback.message.edit_text(
                leader_text,
                parse_mode="HTML",
                reply_markup=keyboard
            )

        except Exception as e:
            logger.error(
                "Failed to show leader management",
                user_id=callback.from_user.id,
                error=str(e)
            )
            raise

    async def show_add_leader_prompt(self, callback: CallbackQuery) -> None:
        """Show prompt for adding a new leader."""
        try:
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="❌ Cancel", callback_data="copytrade_back")],
                ]
            )

            prompt_text = """➕ <b>Add Trading Leader</b>

Please enter the leader's wallet address:

<b>Example:</b> <code>0x1234567890abcdef1234567890abcdef12345678</code>

⚠️ <b>Important:</b>
• Use addresses from trusted traders only
• Verify the address carefully before confirming
• You can add multiple leaders with different ratios"""

            await callback.message.edit_text(
                prompt_text,
                parse_mode="HTML",
                reply_markup=keyboard
            )

        except Exception as e:
            logger.error(
                "Failed to show add leader prompt",
                user_id=callback.from_user.id,
                error=str(e)
            )
            raise

    async def show_ratio_selection(
        self,
        context: Union[Message, CallbackQuery],
        leader_address: str
    ) -> None:
        """
        Show ratio selection interface for a leader.

        Args:
            context: Message or CallbackQuery
            leader_address: Leader's address
        """
        try:
            # Create ratio selection keyboard
            keyboard = self._create_ratio_selection_keyboard(leader_address)

            ratio_text = f"""📊 <b>Set Copy Ratio</b>

<b>Leader:</b> <code>{leader_address[:10]}...{leader_address[-6:]}</code>

Choose what percentage of their trades to copy:

⚠️ <b>Note:</b> Higher ratios mean larger position sizes and more risk."""

            if isinstance(context, CallbackQuery):
                await context.message.edit_text(
                    ratio_text,
                    parse_mode="HTML",
                    reply_markup=keyboard
                )
            else:
                await context.reply(
                    ratio_text,
                    parse_mode="HTML",
                    reply_markup=keyboard
                )

        except Exception as e:
            logger.error(
                "Failed to show ratio selection",
                user_id=context.from_user.id,
                error=str(e)
            )
            raise

    async def show_leader_added_success(
        self,
        callback: CallbackQuery,
        leader_address: str,
        copy_ratio: float
    ) -> None:
        """Show success message after adding a leader."""
        try:
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="➕ Add Another", callback_data="copytrade_add_leader")],
                    [InlineKeyboardButton(text="📋 Manage Leaders", callback_data="copytrade_manage")],
                    [InlineKeyboardButton(text="← Back", callback_data="copytrade_back")]
                ]
            )

            success_text = f"""✅ <b>Leader Added Successfully!</b>

<b>Leader Address:</b>
<code>{leader_address}</code>

<b>Copy Ratio:</b> {copy_ratio * 100:.1f}%

You can now start copy trading or add more leaders."""

            await callback.message.edit_text(
                success_text,
                parse_mode="HTML",
                reply_markup=keyboard
            )

        except Exception as e:
            logger.error(
                "Failed to show leader added success",
                user_id=callback.from_user.id,
                error=str(e)
            )
            raise

    async def show_removal_confirmation(
        self,
        callback: CallbackQuery,
        leader_data: Dict[str, Any]
    ) -> None:
        """Show confirmation dialog for leader removal."""
        try:
            leader_address = leader_data.get("leader_address", "Unknown")
            leader_name = leader_data.get("leader_name", f"Leader {leader_address[:8]}...")

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="✅ Confirm Removal",
                            callback_data=f"copytrade_confirm_remove_{leader_data.get('id')}"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="❌ Cancel",
                            callback_data="copytrade_manage"
                        )
                    ]
                ]
            )

            confirmation_text = f"""🗑️ <b>Remove Leader?</b>

<b>Leader:</b> {leader_name}
<b>Address:</b> <code>{leader_address[:10]}...{leader_address[-6:]}</code>
<b>Copy Ratio:</b> {leader_data.get('copy_ratio', 0) * 100:.1f}%

⚠️ <b>Warning:</b>
• This will stop copying this leader's trades
• Your existing positions will remain unchanged
• You can re-add this leader later if needed

Are you sure you want to remove this leader?"""

            await callback.message.edit_text(
                confirmation_text,
                parse_mode="HTML",
                reply_markup=keyboard
            )

        except Exception as e:
            logger.error(
                "Failed to show removal confirmation",
                user_id=callback.from_user.id,
                error=str(e)
            )
            raise

    def _create_leader_management_keyboard(
        self,
        leaders: List[Dict[str, Any]]
    ) -> InlineKeyboardMarkup:
        """Create keyboard for leader management."""
        buttons = []

        # Add individual leader buttons
        for leader in leaders:
            leader_id = str(leader.get("id", leader.get("leader_id", "")))
            leader_name = leader.get("leader_name", f"Leader {leader.get('leader_address', '')[:8]}...")
            is_active = leader.get("is_active", False)

            status_icon = ButtonStyle.STATUS_ACTIVE.value if is_active else ButtonStyle.STATUS_INACTIVE.value

            # Leader toggle button
            buttons.append([
                InlineKeyboardButton(
                    text=f"{status_icon} {leader_name}",
                    callback_data=f"copytrade_toggle_{leader_id[:10]}"
                )
            ])

            # Management buttons for this leader
            leader_buttons = [
                InlineKeyboardButton(
                    text="✏️ Edit Ratio",
                    callback_data=f"copytrade_edit_ratio_{leader_id[:10]}"
                ),
                InlineKeyboardButton(
                    text="🗑️ Remove",
                    callback_data=f"copytrade_remove_{leader_id[:10]}"
                )
            ]
            buttons.append(leader_buttons)

        # Add control buttons
        buttons.append([
            InlineKeyboardButton(text="➕ Add Leader", callback_data="copytrade_add_leader")
        ])

        # Add navigation
        buttons.extend(NavigationButtons.create_standard_navigation())

        return InlineKeyboardMarkup(inline_keyboard=buttons)

    def _create_ratio_selection_keyboard(self, leader_address: str) -> InlineKeyboardMarkup:
        """Create keyboard for ratio selection."""
        address_prefix = leader_address[:10]

        buttons = [
            [
                InlineKeyboardButton(
                    text="10%",
                    callback_data=f"copytrade_add_ratio_10_{address_prefix}"
                ),
                InlineKeyboardButton(
                    text="25%",
                    callback_data=f"copytrade_add_ratio_25_{address_prefix}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="50%",
                    callback_data=f"copytrade_add_ratio_50_{address_prefix}"
                ),
                InlineKeyboardButton(
                    text="75%",
                    callback_data=f"copytrade_add_ratio_75_{address_prefix}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="100%",
                    callback_data=f"copytrade_add_ratio_100_{address_prefix}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ Cancel",
                    callback_data="copytrade_back"
                )
            ]
        ]

        return InlineKeyboardMarkup(inline_keyboard=buttons)

    def _format_leader_list_text(self, leaders: List[Dict[str, Any]]) -> str:
        """Format text for leader list display."""
        active_count = sum(1 for leader in leaders if leader.get("is_active", False))
        total_count = len(leaders)

        text = f"""📋 <b>Manage Leaders</b>

<b>Leaders Status:</b>
• Total: {total_count}
• Active: {active_count}
• Inactive: {total_count - active_count}

<b>Your Leaders:</b>
"""

        for leader in leaders:
            leader_name = leader.get("leader_name", "Unknown Leader")
            leader_address = leader.get("leader_address", "")
            copy_ratio = leader.get("copy_ratio", 0)
            is_active = leader.get("is_active", False)

            status_icon = "🟢" if is_active else "🔴"
            address_display = f"{leader_address[:6]}...{leader_address[-4:]}" if leader_address else "N/A"

            text += f"""
{status_icon} <b>{leader_name}</b>
   Address: <code>{address_display}</code>
   Ratio: {copy_ratio * 100:.1f}%
"""

        text += "\n💡 <b>Tip:</b> Click on a leader to toggle active/inactive status"

        return text

    async def _show_empty_leaders_state(self, callback: CallbackQuery) -> None:
        """Show UI when user has no leaders."""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="➕ Add First Leader", callback_data="copytrade_add_leader")],
                [InlineKeyboardButton(text="← Back", callback_data="copytrade_back")]
            ]
        )

        empty_text = """📋 <b>No Leaders Yet</b>

You haven't added any trading leaders to copy.

<b>To get started:</b>
1. Find a professional trader's address
2. Add them as a leader
3. Set your copy ratio
4. Start copy trading!

<b>Benefits:</b>
• Copy successful traders automatically
• Diversify with multiple leaders
• Control your risk with custom ratios"""

        await callback.message.edit_text(
            empty_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )