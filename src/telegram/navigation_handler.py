"""
Central navigation handler for Telegram bot hub interface
Implements single-message interface with inline keyboard navigation
"""

from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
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

    def create_main_menu(self, user_id: int = None, user_registered: bool = False) -> InlineKeyboardMarkup:
        """Create the main navigation menu based on user state"""
        keyboard = []

        if user_registered:
            # Core Features
            keyboard.extend([
                [InlineKeyboardButton(text="📊 Manage Leaders", callback_data="hub_copytrade")],
                [InlineKeyboardButton(text="🎮 Control Room", callback_data="hub_copycontrol")],
                [InlineKeyboardButton(text="📈 Monitor", callback_data="hub_monitor")],
                [
                    InlineKeyboardButton(text="Wallet", callback_data="hub_wallet"),
                    InlineKeyboardButton(text="Settings", callback_data="hub_settings")
                ],
            ])

            # Quick Actions
            keyboard.append([
                InlineKeyboardButton(text="Help", callback_data="hub_help")
            ])
        else:
            # Unregistered user
            keyboard.extend([
                [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                [InlineKeyboardButton(text="Help", callback_data="hub_help")]
            ])

        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_copy_control_menu(self, is_trading_paused: bool = False) -> InlineKeyboardMarkup:
        """Create copy control menu with pause/resume toggle"""
        # TODO: Backend - implement global pause/resume state that doesn't affect individual leader enable/disable status
        # TODO: Backend - when resumed, only copy trades for leaders that are individually enabled
        # TODO: Backend - maintain separate state: global_trading_paused vs individual leader is_active

        if is_trading_paused:
            toggle_text = "▶️ Resume Copy Trading"
            toggle_callback = "copy_resume_trading"
        else:
            toggle_text = "⏸️ Pause Copy Trading"
            toggle_callback = "copy_pause_trading"

        keyboard = [
            [InlineKeyboardButton(text=toggle_text, callback_data=toggle_callback)],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_status_menu(self) -> InlineKeyboardMarkup:
        """Create interactive status menu with actions"""
        keyboard = [
            [InlineKeyboardButton(text="🔄 Refresh", callback_data="status_refresh")],
            [InlineKeyboardButton(text="View Details", callback_data="status_details")],
            [InlineKeyboardButton(text="Performance", callback_data="status_performance")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_breadcrumb_text(self, current_section: str, subsection: str = None) -> str:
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
            "register": "Main Menu › Register"
        }

        base_breadcrumb = breadcrumb_map.get(current_section, "Main Menu")

        if subsection:
            subsection_map = {
                "open_orders": "Open Orders",
                "open_positions": "Open Positions",
                "history": "Trade History"
            }
            if subsection in subsection_map:
                return f"{base_breadcrumb} › {subsection_map[subsection]}"

        return base_breadcrumb

    async def show_main_hub(self, callback: CallbackQuery, state: FSMContext = None):
        """Show the main navigation hub"""
        user_id = callback.from_user.id
        username = callback.from_user.username or "Anonymous"

        try:
            # Clear any existing FSM state
            if state:
                await state.clear()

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
                welcome_text,
                parse_mode="HTML",
                reply_markup=keyboard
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
            logger.error("Hub navigation error", user_id=user_id, action=action, error=str(e))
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
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )
            return

        # Create wallet menu with navigation context
        breadcrumb = self.create_breadcrumb_text("wallet")
        wallet_text = f"""{breadcrumb}

💰 <b>Wallet Management</b>

Manage your Hyperliquid wallet and API credentials.

Securely store and update your trading keys."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Check Balance", callback_data="wallet_balance")],
            [InlineKeyboardButton(text="Update API Keys", callback_data="wallet_update_keys")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            wallet_text,
            parse_mode="HTML",
            reply_markup=keyboard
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
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )
            return

        # Get current user settings for display
        settings = await self.db.get_user_settings(user_id)

        # TODO: Backend - add take_profit and stop_loss columns to user_settings table
        # TODO: Backend - update get_user_settings to return take_profit/stop_loss defaults

        # Create settings menu with navigation context
        breadcrumb = self.create_breadcrumb_text("settings")
        settings_text = f"""{breadcrumb}

⚙️ <b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""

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

        await callback.message.edit_text(
            settings_text,
            parse_mode="HTML",
            reply_markup=keyboard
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
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )
            return

        # Create copytrade menu with navigation context
        breadcrumb = self.create_breadcrumb_text("copytrade")
        copytrade_text = f"""{breadcrumb}

📊 <b>Manage Leaders</b>

Add and manage the professional traders you want to copy.

Configure copy ratios and monitor leader performance."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Add Leader", callback_data="copytrade_add_leader")],
            [InlineKeyboardButton(text="View Leaders", callback_data="copytrade_view_subs")],
            [InlineKeyboardButton(text="Edit Leaders", callback_data="copytrade_manage")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            copytrade_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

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
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )
            return

        breadcrumb = self.create_breadcrumb_text("copycontrol")

        # TODO: Backend - get global trading pause state from backend
        # For now, assume trading is not paused (backend needs to implement this)
        is_trading_paused = False  # TODO: Backend - implement get_global_trading_status()

        keyboard = self.create_copy_control_menu(is_trading_paused)

        # Get current leader status (for display only)
        try:
            subscriptions = await self.db.get_user_subscriptions(user_id)
            if subscriptions:
                enabled_count = sum(1 for sub in subscriptions if sub.get('is_active', False))
                total_count = len(subscriptions)
                leader_status = f"📊 Leaders: {enabled_count}/{total_count} enabled"
            else:
                leader_status = "📊 Leaders: None configured"
        except:
            leader_status = "📊 Leaders: Unknown"

        # Trading status for display
        if is_trading_paused:
            trading_status = "⏸️ Trading: <b>Paused</b>"
        else:
            trading_status = "▶️ Trading: <b>Active</b>"

        copycontrol_text = f"""{breadcrumb}

🎮 <b>Control Room</b>

Start, stop, and control your copy trading operations.

{leader_status}
{trading_status}

Pause/Resume affects copying without changing leader settings."""

        await callback.message.edit_text(
            copycontrol_text,
            parse_mode="HTML",
            reply_markup=keyboard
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
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )
            return

        # TODO: Backend - implement get_open_orders() to fetch current pending orders
        # TODO: Backend - implement get_open_positions() to fetch current active positions
        # TODO: Backend - implement get_trade_history() to fetch completed trades
        # TODO: Backend - add orders table with columns: id, user_id, symbol, side, size, price, status, created_at
        # TODO: Backend - add positions table with columns: id, user_id, symbol, size, entry_price, current_pnl, created_at
        # TODO: Backend - add trades table with columns: id, user_id, symbol, side, size, entry_price, exit_price, pnl, created_at, closed_at

        breadcrumb = self.create_breadcrumb_text("monitor")
        monitor_text = f"""{breadcrumb}

📈 <b>Trading Monitor</b>

Track your orders, positions, and trading performance.

View real-time trading activity and trade history."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Open Orders", callback_data="monitor_open_orders")],
            [InlineKeyboardButton(text="Open Positions", callback_data="monitor_open_positions")],
            [InlineKeyboardButton(text="Trade History", callback_data="monitor_history")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            monitor_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

    async def _show_open_orders(self, callback: CallbackQuery):
        """Show open orders with TODO placeholders"""
        # TODO: Backend - implement get_open_orders() database method
        # TODO: Backend - fetch pending orders from orders table
        # TODO: Backend - display order details: symbol, side, size, price, status

        breadcrumb = self.create_breadcrumb_text("monitor", "open_orders")
        orders_text = f"""{breadcrumb}

📋 <b>Open Orders</b>

View all pending orders waiting for execution.

⚠️ <b>Feature In Development</b>

Order monitoring will be available in the next update."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Refresh", callback_data="monitor_open_orders")],
            [InlineKeyboardButton(text="← Monitor", callback_data="hub_monitor")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            orders_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

    async def _show_open_positions(self, callback: CallbackQuery):
        """Show open positions with TODO placeholders"""
        # TODO: Backend - implement get_open_positions() database method
        # TODO: Backend - fetch active positions from positions table
        # TODO: Backend - display position details: symbol, size, entry_price, current_pnl, unrealized_pnl

        breadcrumb = self.create_breadcrumb_text("monitor", "open_positions")
        positions_text = f"""{breadcrumb}

📈 <b>Open Positions</b>

View all active trading positions and P&L.

⚠️ <b>Feature In Development</b>

Position monitoring will be available in the next update."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Refresh", callback_data="monitor_open_positions")],
            [InlineKeyboardButton(text="← Monitor", callback_data="hub_monitor")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            positions_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

    async def _show_trade_history(self, callback: CallbackQuery):
        """Show trade history with TODO placeholders"""
        # TODO: Backend - implement get_trade_history() database method
        # TODO: Backend - fetch completed trades from trades table
        # TODO: Backend - display trade details: symbol, side, size, entry_price, exit_price, pnl, closed_at
        # TODO: Backend - add pagination for large trade histories
        # TODO: Backend - add filtering by date range, symbol, profit/loss

        breadcrumb = self.create_breadcrumb_text("monitor", "history")
        history_text = f"""{breadcrumb}

📜 <b>Trade History</b>

View completed trades, profits, and performance metrics.

⚠️ <b>Feature In Development</b>

Trade history will be available in the next update."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Refresh", callback_data="monitor_history")],
            [InlineKeyboardButton(text="← Monitor", callback_data="hub_monitor")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            history_text,
            parse_mode="HTML",
            reply_markup=keyboard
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
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )
            return

        breadcrumb = self.create_breadcrumb_text("status")
        keyboard = self.create_status_menu()

        try:
            # Get comprehensive status information
            subscriptions = await self.db.get_user_subscriptions(user_id)
            active_leaders = sum(1 for sub in subscriptions if sub.get('is_active', False)) if subscriptions else 0
            total_leaders = len(subscriptions) if subscriptions else 0

            status_text = f"""{breadcrumb}

📈 <b>Account Status</b>

Overview of your trading account and copy trading activity.

<b>Account:</b> {'Active' if user_data.get("is_active") else 'Inactive'}
<b>Registration:</b> {user_data.get("created_at", "Unknown")}
<b>Active Leaders:</b> {active_leaders} of {total_leaders}
<b>Copy Trading:</b> {'Running' if active_leaders > 0 else 'Stopped'}

<b>System:</b> All services operational"""

        except Exception as e:
            logger.error("Status retrieval error", user_id=user_id, error=str(e))
            status_text = f"""{breadcrumb}

📈 <b>Account Status</b>

Overview of your trading account and copy trading activity.

<b>Account:</b> Registered
<b>System:</b> Status temporarily unavailable"""

        await callback.message.edit_text(
            status_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

    async def _show_help(self, callback: CallbackQuery, state: FSMContext):
        """Show help with navigation context"""
        breadcrumb = self.create_breadcrumb_text("help")

        help_text = f"""{breadcrumb}

❓ <b>Help & Getting Started</b>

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

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            help_text,
            parse_mode="HTML",
            reply_markup=keyboard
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
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="📈 View Status", callback_data="hub_status")],
                    [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
                ])
            )
            return

        breadcrumb = self.create_breadcrumb_text("register")

        register_text = f"""{breadcrumb}

🔐 <b>Account Registration</b>

Create your account to start copy trading with secure credentials.

Your API keys will be encrypted and stored securely.

<b>Required Information:</b>
• Hyperliquid wallet address
• Trading API key
• API secret key

Ready to create your account?"""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="▶️ Start Registration", callback_data="reg_start_flow")],
            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            register_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router