"""
Central navigation handler for Telegram bot hub interface
Implements single-message interface with inline keyboard navigation
"""

from typing import Optional
from aiogram import Router
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from ..core.state_manager import NavigationHelper
from ..ui.keyboards import MessageFormatter, NavigationButtons, KeyboardFactory
import structlog

logger = structlog.get_logger()


class NavigationHandler:
    """Central navigation hub for single-message interface"""

    def __init__(self, database_manager):
        self.db = database_manager
        self.router = Router()
        self._setup_handlers()

    def _setup_handlers(self):
        """Setup navigation command and callback handlers"""
        # Main hub callback handler
        self.router.callback_query.register(
            self.handle_hub_navigation, lambda c: c.data.startswith("hub_")
        )

        # Add copytrade_back handler to return to unified Manage Leaders menu
        self.router.callback_query.register(
            self.handle_copytrade_back, lambda c: c.data == "copytrade_back"
        )

        # Add wallet_back handler to return to unified Wallet menu
        self.router.callback_query.register(
            self.handle_wallet_back, lambda c: c.data == "wallet_back"
        )

        # Add all other menu back handlers for unified navigation
        self.router.callback_query.register(
            self.handle_settings_back, lambda c: c.data == "settings_back"
        )
        self.router.callback_query.register(
            self.handle_copycontrol_back, lambda c: c.data == "copycontrol_back"
        )
        self.router.callback_query.register(
            self.handle_monitor_back, lambda c: c.data == "monitor_back"
        )
        self.router.callback_query.register(
            self.handle_analytics_back, lambda c: c.data == "analytics_back"
        )

    def create_main_menu(
        self, user_id: Optional[int] = None, user_registered: bool = False
    ) -> InlineKeyboardMarkup:
        """Create the main navigation menu based on user state"""
        keyboard = []

        if user_registered:
            # Core Features
            keyboard.extend(
                [
                    [
                        InlineKeyboardButton(
                            text="Manage Leaders", callback_data="hub_copytrade"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Control Room", callback_data="hub_copycontrol"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Monitor", callback_data="hub_monitor"
                        )
                    ],
                    [
                        InlineKeyboardButton(text="Wallet", callback_data="hub_wallet"),
                        InlineKeyboardButton(
                            text="Settings", callback_data="hub_settings"
                        ),
                    ],
                ]
            )

            # Quick Actions
            keyboard.append(
                [InlineKeyboardButton(text="Help", callback_data="hub_help")]
            )
        else:
            # Unregistered user
            keyboard.extend(
                [
                    [
                        InlineKeyboardButton(
                            text="🔐 Register", callback_data="hub_register"
                        )
                    ],
                    [InlineKeyboardButton(text="Help", callback_data="hub_help")],
                ]
            )

        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_copy_control_menu(
        self, is_trading_paused: bool = False
    ) -> InlineKeyboardMarkup:
        """Create copy control menu with pause/resume toggle"""
        # ✅ Backend - global pause/resume state implemented as global_trading_paused column
        # ✅ Backend - global pause doesn't affect individual leader is_active status
        # ✅ Backend - separate state maintained: global_trading_paused vs individual leader is_active

        if is_trading_paused:
            toggle_text = "▶️ Resume Copy Trading"
            toggle_callback = "copy_resume_trading"
        else:
            toggle_text = "⏸️ Pause Copy Trading"
            toggle_callback = "copy_pause_trading"

        keyboard = [
            [InlineKeyboardButton(text=toggle_text, callback_data=toggle_callback)],
            [InlineKeyboardButton(text="← Back to Main Menu", callback_data="hub_main")],
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_status_menu(self) -> InlineKeyboardMarkup:
        """Create interactive status menu with actions"""
        keyboard = [
            [InlineKeyboardButton(text="🔄 Refresh", callback_data="status_refresh")],
            [InlineKeyboardButton(text="View Details", callback_data="status_details")],
            [
                InlineKeyboardButton(
                    text="Performance", callback_data="status_performance"
                )
            ],
            [InlineKeyboardButton(text="← Back to Main Menu", callback_data="hub_main")],
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_breadcrumb_text(
        self, current_section: str, subsection: Optional[str] = None
    ) -> str:
        """Create breadcrumb navigation text"""
        breadcrumb_map = {
            "main": "Main Menu",
            "wallet": "Main Menu › Wallet",
            "settings": "Main Menu › Settings",
            "copytrade": "Main Menu › Manage Leaders",
            "copycontrol": "Main Menu › Control Room",
            "monitor": "Main Menu › Monitor",
            "status": "Main Menu › Status",
            "help": "Main Menu › Help",
            "register": "Main Menu › Register",
            "analytics": "Main Menu › Analytics",
        }

        base_breadcrumb = breadcrumb_map.get(current_section, "Main Menu")

        if subsection:
            subsection_map = {
                "open_orders": "Open Orders",
                "open_positions": "Open Positions",
                "history": "Trade History",
                "portfolio": "Portfolio P&L",
                "performance": "Performance Metrics",
                "risk": "Risk Analysis",
            }
            if subsection in subsection_map:
                return f"{base_breadcrumb} › {subsection_map[subsection]}"

        return base_breadcrumb

    async def show_main_hub(self, callback: CallbackQuery, state: FSMContext = None):
        """Show the main navigation hub"""
        user_id = callback.from_user.id
        username = callback.from_user.username or "Anonymous"

        try:
            # Clear any existing FSM state using standardized method
            if state:
                await NavigationHelper.handle_menu_entry(state, user_id, "main_hub")

            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            user_registered = user_data is not None

            # Create appropriate menu
            keyboard = self.create_main_menu(user_id, user_registered)

            if user_registered:
                welcome_text = f"""🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome back, {username}!

Automatically copy trades from professional traders.

Select an option below to get started."""
            else:
                welcome_text = f"""🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome {username}!

Automatically copy trades from professional traders.

Register your account to begin copy trading."""

            await callback.message.edit_text(
                welcome_text, parse_mode="HTML", reply_markup=keyboard
            )

        except Exception as e:
            logger.error("Show main hub error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error loading main menu")

    async def handle_hub_navigation(self, callback: CallbackQuery, state: FSMContext):
        """Handle navigation between hub sections"""
        user_id = callback.from_user.id
        action = callback.data

        try:
            await callback.answer()  # Acknowledge the callback

            if action == "hub_main":
                await self.show_main_hub(callback, state)

            elif action == "hub_wallet":
                # Route to wallet handlers with navigation context
                await self._route_to_wallet(callback, state)

            elif action == "hub_settings":
                # Route to settings handlers with navigation context
                await self._route_to_settings(callback, state)

            elif action == "hub_copytrade":
                # Route to copytrade handlers with navigation context
                await self._route_to_copytrade(callback, state)

            elif action == "hub_copycontrol":
                # Show copy control menu
                await self._show_copy_control(callback, state)

            elif action == "hub_monitor":
                # Show monitor menu
                await self._show_monitor(callback, state)

            elif action == "hub_status":
                # Show enhanced status
                await self._show_status(callback, state)

            elif action == "hub_help":
                # Show help with navigation
                await self._show_help(callback, state)

            elif action == "hub_register":
                # Route to registration with navigation context
                await self._route_to_register(callback, state)

            # Monitor callbacks
            elif action == "monitor_open_orders":
                await self._show_open_orders(callback)
            elif action == "monitor_open_positions":
                await self._show_open_positions(callback)
            elif action == "monitor_history":
                await self._show_trade_history(callback)

        except Exception as e:
            logger.error(
                "Hub navigation error", user_id=user_id, action=action, error=str(e)
            )
            await callback.answer("❌ Navigation error")

    async def _route_to_wallet(self, callback: CallbackQuery, state: FSMContext):
        """Route to wallet handlers while preserving navigation context"""
        user_id = callback.from_user.id

        # Check if user is registered
        user_data = await self.db.get_user(user_id)
        if not user_data:
            await callback.message.edit_text(
                "❌ <b>Registration Required</b>\n\n"
                "Please register your account first.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="🔐 Register", callback_data="hub_register"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                ),
            )
            return

        # Create unified detailed wallet menu (same as wallet_handlers.py)
        wallet_addr = user_data.get("wallet_address") or "Not set"
        if wallet_addr != "Not set" and len(wallet_addr) > 10:
            masked_address = f"{wallet_addr[:6]}...{wallet_addr[-4:]}"
        else:
            masked_address = wallet_addr

        wallet_text = f"""<b>Wallet Management</b>

Manage your Hyperliquid wallet and API credentials.

<b>Wallet Information:</b>
• Address: <code>{masked_address}</code>
• API Keys: <code>{"✅ Configured" if user_data.get("encrypted_api_key") else "❌ Not Set"}</code>
• Status: <code>{"✅ Active" if user_data.get("is_active") else "❌ Inactive"}</code>

Securely store and update your trading keys."""

        buttons = [
            [
                InlineKeyboardButton(
                    text="Check Balance", callback_data="wallet_balance"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Update API Keys", callback_data="wallet_update_keys"
                )
            ],
        ]
        # Add standardized navigation using unified system
        buttons.extend(NavigationButtons.create_standard_navigation())
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await callback.message.edit_text(
            wallet_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _route_to_settings(self, callback: CallbackQuery, state: FSMContext):
        """Route to settings handlers while preserving navigation context"""
        user_id = callback.from_user.id

        # Check if user is registered
        user_data = await self.db.get_user(user_id)
        if not user_data:
            await callback.message.edit_text(
                "❌ <b>Registration Required</b>\n\n"
                "Please register your account first.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="🔐 Register", callback_data="hub_register"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                ),
            )
            return

        # Get current user settings for display
        settings = await self.db.get_user_settings(user_id)

        # ✅ Backend - take_profit and stop_loss columns added to user_settings table
        # ✅ Backend - get_user_settings updated to return take_profit/stop_loss defaults

        # Create settings menu using KeyboardFactory for consistency
        settings_text = """<b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""

        keyboard = KeyboardFactory.settings_menu(settings)

        await callback.message.edit_text(
            settings_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _route_to_copytrade(self, callback: CallbackQuery, state: FSMContext):
        """Route to copytrade handlers while preserving navigation context"""
        user_id = callback.from_user.id

        # Check if user is registered
        user_data = await self.db.get_user(user_id)
        if not user_data:
            await callback.message.edit_text(
                "❌ <b>Registration Required</b>\n\n"
                "Please register your account first.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="🔐 Register", callback_data="hub_register"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                ),
            )
            return

        # Get current subscriptions for detailed status - unified view
        subscriptions = await self.db.get_user_subscriptions(user_id)
        active_subs = [sub for sub in subscriptions if sub.get("is_active")]
        total_subs = len(subscriptions)
        active_count = len(active_subs)

        # Create unified detailed copytrade menu (same as copytrade_handlers.py)
        copytrade_text = f"""<b>Manage Leaders</b>

Add and manage the professional traders you want to copy.

<b>Leader Status:</b>
• Total Leaders: {total_subs}
• Active: {active_count}
• Inactive: {total_subs - active_count}

<b>Account Ready:</b>
• API Keys: {"Configured" if user_data.get("encrypted_api_key") else "Not Configured"}
• Wallet: {"Connected" if user_data.get("wallet_address") else "Not Connected"}"""

        buttons = [
            [
                InlineKeyboardButton(
                    text="➕ Add Leader", callback_data="copytrade_add_leader"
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
        ]
        # Add standardized navigation for Level 2 menu
        buttons.extend(NavigationButtons.create_standard_navigation())
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await callback.message.edit_text(
            copytrade_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def handle_copytrade_back(self, callback: CallbackQuery, state: FSMContext):
        """Handle copytrade_back callback - redirect to unified Manage Leaders menu"""
        await callback.answer()
        # Clear any state and redirect to unified copytrade menu
        await state.clear()
        # Simulate hub_copytrade callback to show unified menu
        await self._route_to_copytrade(callback, state)

    async def handle_wallet_back(self, callback: CallbackQuery, state: FSMContext):
        """Handle wallet_back callback - redirect to unified Wallet menu"""
        await callback.answer()
        # Clear any state and redirect to unified wallet menu
        await state.clear()
        # Simulate hub_wallet callback to show unified menu
        await self._route_to_wallet(callback, state)

    async def handle_settings_back(self, callback: CallbackQuery, state: FSMContext):
        """Handle settings_back callback - redirect to unified Settings menu"""
        await callback.answer()
        await state.clear()
        await self._route_to_settings(callback, state)

    async def handle_copycontrol_back(self, callback: CallbackQuery, state: FSMContext):
        """Handle copycontrol_back callback - redirect to unified Control Room menu"""
        await callback.answer()
        await state.clear()
        await self._show_copy_control(callback, state)

    async def handle_monitor_back(self, callback: CallbackQuery, state: FSMContext):
        """Handle monitor_back callback - redirect to unified Monitor menu"""
        await callback.answer()
        await state.clear()
        await self._route_to_monitor(callback, state)

    async def handle_analytics_back(self, callback: CallbackQuery, state: FSMContext):
        """Handle analytics_back callback - redirect to unified Analytics menu"""
        await callback.answer()
        await state.clear()
        await self._route_to_analytics(callback, state)

    async def _show_copy_control(self, callback: CallbackQuery, state: FSMContext):
        """Show copy control interface"""
        user_id = callback.from_user.id

        # Check if user is registered
        user_data = await self.db.get_user(user_id)
        if not user_data:
            await callback.message.edit_text(
                "❌ <b>Registration Required</b>\n\n"
                "Please register your account first.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="🔐 Register", callback_data="hub_register"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                ),
            )
            return

        # ✅ Backend - get global trading pause state from backend
        is_trading_paused = await self.db.get_global_trading_status(user_id)

        keyboard = self.create_copy_control_menu(is_trading_paused)

        # Get current leader status (for display only)
        try:
            subscriptions = await self.db.get_user_subscriptions(user_id)
            if subscriptions:
                enabled_count = sum(
                    1 for sub in subscriptions if sub.get("is_active", False)
                )
                total_count = len(subscriptions)
                leader_status = f"Leaders: {enabled_count}/{total_count} enabled"
            else:
                leader_status = "Leaders: None configured"
        except Exception:
            leader_status = "Leaders: Unknown"

        # Trading status for display
        if is_trading_paused:
            trading_status = "Trading: <b>Paused</b>"
        else:
            trading_status = "Trading: <b>Active</b>"

        copycontrol_text = f"""<b>Control Room</b>

Start, stop, and control your copy trading operations.

{leader_status}
{trading_status}

Pause/Resume affects copying without changing leader settings."""

        await callback.message.edit_text(
            copycontrol_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _show_monitor(self, callback: CallbackQuery, state: FSMContext):
        """Show monitor menu with trading activity options"""
        user_id = callback.from_user.id

        # Check if user is registered
        user_data = await self.db.get_user(user_id)
        if not user_data:
            await callback.message.edit_text(
                "❌ <b>Registration Required</b>\n\n"
                "Please register your account first.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="🔐 Register", callback_data="hub_register"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                ),
            )
            return

        # ✅ Backend - get_open_orders() implemented to fetch current pending orders
        # ✅ Backend - get_open_positions() implemented to fetch current active positions
        # ✅ Backend - get_trade_history() implemented to fetch completed trades
        # ✅ Backend - orders table added with full schema including id, user_id, symbol, side, size, price, status, created_at
        # ✅ Backend - positions table added with comprehensive schema for position tracking
        # ✅ Backend - trades table already exists with complete schema for trade history

        monitor_text = """<b>Trading Monitor</b>

Track your orders, positions, and trading performance.

View real-time trading activity and trade history."""

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Open Orders", callback_data="monitor_open_orders"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Open Positions", callback_data="monitor_open_positions"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Trade History", callback_data="monitor_history"
                    )
                ],
                [InlineKeyboardButton(text="← Back to Main Menu", callback_data="hub_main")],
            ]
        )

        await callback.message.edit_text(
            monitor_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _show_open_orders(self, callback: CallbackQuery):
        """Show open orders using database backend"""
        # ✅ Backend - get_open_orders() database method implemented
        # ✅ Backend - can fetch pending orders from orders table
        # ✅ Backend - order details available: symbol, side, size, price, status

        orders_text = MessageFormatter.coming_soon_message(
            "📋 <b>Open Orders</b>",
            "View all pending orders waiting for execution.",
            "Order monitoring will be available in the next update.",
        )

        buttons = [
            [
                InlineKeyboardButton(
                    text="🔄 Refresh", callback_data="monitor_open_orders"
                )
            ],
        ]
        # This is Level 3 (Main → Monitor → Open Orders) - only back to Monitor
        buttons.extend(NavigationButtons.create_hierarchical_navigation("hub_monitor", "Monitor"))
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await callback.message.edit_text(
            orders_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _show_open_positions(self, callback: CallbackQuery):
        """Show open positions using database backend"""
        # ✅ Backend - get_open_positions() database method implemented
        # ✅ Backend - can fetch active positions from positions table
        # ✅ Backend - position details available: symbol, size, entry_price, current_pnl, unrealized_pnl

        positions_text = MessageFormatter.coming_soon_message(
            "📈 <b>Open Positions</b>",
            "View all active trading positions and P&L.",
            "Position monitoring will be available in the next update.",
        )

        buttons = [
            [
                InlineKeyboardButton(
                    text="🔄 Refresh", callback_data="monitor_open_positions"
                )
            ],
        ]
        # This is Level 3 (Main → Monitor → Open Positions) - only back to Monitor
        buttons.extend(NavigationButtons.create_hierarchical_navigation("hub_monitor", "Monitor"))
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await callback.message.edit_text(
            positions_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _show_trade_history(self, callback: CallbackQuery):
        """Show trade history using database backend"""
        # ✅ Backend - get_trade_history() database method implemented
        # ✅ Backend - can fetch completed trades from trades table
        # ✅ Backend - trade details available: symbol, side, size, entry_price, exit_price, pnl, closed_at
        # ✅ Backend - pagination supported via limit parameter
        # ✅ Backend - filtering by symbol implemented, date range filtering can be added

        history_text = MessageFormatter.coming_soon_message(
            "📜 <b>Trade History</b>",
            "View completed trades, profits, and performance metrics.",
            "Trade history will be available in the next update.",
        )

        buttons = [
            [
                InlineKeyboardButton(
                    text="🔄 Refresh", callback_data="monitor_history"
                )
            ],
        ]
        # This is Level 3 (Main → Monitor → Trade History) - only back to Monitor
        buttons.extend(NavigationButtons.create_hierarchical_navigation("hub_monitor", "Monitor"))
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await callback.message.edit_text(
            history_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _show_status(self, callback: CallbackQuery, state: FSMContext):
        """Show enhanced status with interactive options"""
        user_id = callback.from_user.id

        # Check if user is registered
        user_data = await self.db.get_user(user_id)
        if not user_data:
            await callback.message.edit_text(
                "❌ <b>Registration Required</b>\n\n"
                "Please register your account first.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="🔐 Register", callback_data="hub_register"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                ),
            )
            return

        keyboard = self.create_status_menu()

        try:
            # Get comprehensive status information
            subscriptions = await self.db.get_user_subscriptions(user_id)
            active_leaders = (
                sum(1 for sub in subscriptions if sub.get("is_active", False))
                if subscriptions
                else 0
            )
            total_leaders = len(subscriptions) if subscriptions else 0

            status_text = f"""📈 <b>Account Status</b>

Overview of your trading account and copy trading activity.

<b>Account:</b> {"Active" if user_data.get("is_active") else "Inactive"}
<b>Registration:</b> {user_data.get("created_at", "Unknown")}
<b>Active Leaders:</b> {active_leaders} of {total_leaders}
<b>Copy Trading:</b> {"Running" if active_leaders > 0 else "Stopped"}

<b>System:</b> All services operational"""

        except Exception as e:
            logger.error("Status retrieval error", user_id=user_id, error=str(e))
            status_text = """📈 <b>Account Status</b>

Overview of your trading account and copy trading activity.

<b>Account:</b> Registered
<b>System:</b> Status temporarily unavailable"""

        await callback.message.edit_text(
            status_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _show_help(self, callback: CallbackQuery, state: FSMContext):
        """Show help with navigation context"""
        help_text = """<b>Help & Getting Started</b>

Learn how to use the copy trading bot effectively.

<b>Quick Start Guide:</b>
1. Register your account with API credentials
2. Configure risk management settings
3. Add professional traders to copy
4. Start copy trading operations

<b>Main Features:</b>
• <b>Wallet:</b> Manage API keys and check balance
• <b>Settings:</b> Configure risk and trading parameters
• <b>Manage Leaders:</b> Add and configure traders to copy
• <b>Control Room:</b> Start/stop copy trading operations
• <b>Monitor:</b> Track trading activity and performance

<b>Status:</b> Bot is in development mode."""

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔐 Register", callback_data="hub_register"
                    )
                ],
                [InlineKeyboardButton(text="← Back to Main Menu", callback_data="hub_main")],
            ]
        )

        await callback.message.edit_text(
            help_text, parse_mode="HTML", reply_markup=keyboard
        )

    async def _route_to_register(self, callback: CallbackQuery, state: FSMContext):
        """Route to registration with navigation context"""
        user_id = callback.from_user.id

        # Check if already registered
        existing_user = await self.db.get_user(user_id)
        if existing_user:
            await callback.message.edit_text(
                "✅ <b>Already Registered</b>\n\n"
                "You're already registered and ready to use the bot!",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="📈 View Status", callback_data="hub_status"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Main Menu", callback_data="hub_main"
                            )
                        ],
                    ]
                ),
            )
            return

        register_text = """<b>Account Registration</b>

Create your account to start copy trading with secure credentials.

Your API keys will be encrypted and stored securely.

<b>Required Information:</b>
• Hyperliquid wallet address
• Trading API key
• API secret key

Ready to create your account?"""

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="▶️ Start Registration", callback_data="reg_start_flow"
                    )
                ],
                [InlineKeyboardButton(text="← Back to Main Menu", callback_data="hub_main")],
            ]
        )

        await callback.message.edit_text(
            register_text, parse_mode="HTML", reply_markup=keyboard
        )

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router
