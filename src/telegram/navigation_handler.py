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
            # Core Features (existing functionality)
            keyboard.extend([
                [InlineKeyboardButton(text="👛 Wallet", callback_data="hub_wallet")],
                [InlineKeyboardButton(text="⚙️ Settings", callback_data="hub_settings")],
                [InlineKeyboardButton(text="📊 Copy Trading", callback_data="hub_copytrade")],
                [InlineKeyboardButton(text="🔄 Copy Control", callback_data="hub_copycontrol")],
            ])

            # Quick Actions
            keyboard.append([
                InlineKeyboardButton(text="📈 Status", callback_data="hub_status"),
                InlineKeyboardButton(text="❓ Help", callback_data="hub_help")
            ])
        else:
            # Unregistered user - highlight registration
            keyboard.extend([
                [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
                [InlineKeyboardButton(text="❓ Help", callback_data="hub_help")]
            ])

        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_copy_control_menu(self) -> InlineKeyboardMarkup:
        """Create copy control menu with interactive options"""
        keyboard = [
            [InlineKeyboardButton(text="▶️ Start Copy Trading", callback_data="copy_start_confirm")],
            [InlineKeyboardButton(text="⏹️ Stop Copy Trading", callback_data="copy_stop_confirm")],
            [InlineKeyboardButton(text="⏸️ Pause All Leaders", callback_data="copy_pause_all")],
            [InlineKeyboardButton(text="🔄 Refresh Status", callback_data="copy_status_refresh")],
            [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_status_menu(self) -> InlineKeyboardMarkup:
        """Create interactive status menu with actions"""
        keyboard = [
            [InlineKeyboardButton(text="🔄 Refresh", callback_data="status_refresh")],
            [InlineKeyboardButton(text="📊 View Details", callback_data="status_details")],
            [InlineKeyboardButton(text="📈 Performance", callback_data="status_performance")],
            [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    def create_breadcrumb_text(self, current_section: str) -> str:
        """Create breadcrumb navigation text"""
        breadcrumb_map = {
            "main": "🏠 Main Menu",
            "wallet": "🏠 Main Menu > 👛 Wallet",
            "settings": "🏠 Main Menu > ⚙️ Settings",
            "copytrade": "🏠 Main Menu > 📊 Copy Trading",
            "copycontrol": "🏠 Main Menu > 🔄 Copy Control",
            "status": "🏠 Main Menu > 📈 Status",
            "help": "🏠 Main Menu > ❓ Help",
            "register": "🏠 Main Menu > 🔐 Register"
        }
        return breadcrumb_map.get(current_section, "🏠 Main Menu")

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

<b>Select an option below:</b>"""
            else:
                welcome_text = f"""🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome {username}!

<b>Get started by registering your account:</b>"""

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

            elif action == "hub_status":
                # Show enhanced status
                await self._show_status(callback, state)

            elif action == "hub_help":
                # Show help with navigation
                await self._show_help(callback, state)

            elif action == "hub_register":
                # Route to registration with navigation context
                await self._route_to_register(callback, state)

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

👛 <b>Wallet Management</b>

Manage your Hyperliquid wallet and API keys securely."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Check Balance", callback_data="wallet_balance")],
            [InlineKeyboardButton(text="📋 View Info", callback_data="wallet_info")],
            [InlineKeyboardButton(text="🔐 Update Keys", callback_data="wallet_update_keys")],
            [InlineKeyboardButton(text="🔍 Test Connection", callback_data="wallet_test")],
            [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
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

        # Create settings menu with navigation context
        breadcrumb = self.create_breadcrumb_text("settings")
        settings_text = f"""{breadcrumb}

⚙️ <b>Risk Management Settings</b>

Configure your trading parameters and risk limits."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📊 View All Settings", callback_data="settings_view")],
            [InlineKeyboardButton(text="💰 Position Size", callback_data="settings_position_size")],
            [InlineKeyboardButton(text="📉 Daily Loss Limit", callback_data="settings_daily_loss")],
            [InlineKeyboardButton(text="⚡ Max Leverage", callback_data="settings_leverage")],
            [InlineKeyboardButton(text="🎚️ Risk Level", callback_data="settings_risk_level")],
            [InlineKeyboardButton(text="🔔 Notifications", callback_data="settings_notifications")],
            [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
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

📊 <b>Copy Trading Setup</b>

Manage the traders you want to copy and their settings."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Add Leader", callback_data="copytrade_add")],
            [InlineKeyboardButton(text="📋 View Leaders", callback_data="copytrade_view")],
            [InlineKeyboardButton(text="✏️ Manage Leaders", callback_data="copytrade_manage")],
            [InlineKeyboardButton(text="🎯 Set Copy Ratios", callback_data="copytrade_ratios")],
            [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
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
        keyboard = self.create_copy_control_menu()

        # Get current copy trading status
        try:
            subscriptions = await self.db.get_user_subscriptions(user_id)
            if subscriptions:
                active_count = sum(1 for sub in subscriptions if sub.get('is_active', False))
                total_count = len(subscriptions)
                status_text = f"📊 Status: {active_count}/{total_count} leaders active"
            else:
                status_text = "📊 Status: No leaders configured"
        except:
            status_text = "📊 Status: Unknown"

        copycontrol_text = f"""{breadcrumb}

🔄 <b>Copy Control Center</b>

Start, stop, or manage your copy trading operations.

{status_text}"""

        await callback.message.edit_text(
            copycontrol_text,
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

📈 <b>Trading Status</b>

<b>Account:</b> {"✅ Active" if user_data.get("is_active") else "❌ Inactive"}
<b>Registered:</b> {user_data.get("created_at", "Unknown")}
<b>Leaders:</b> {active_leaders}/{total_leaders} active
<b>Copy Trading:</b> {"🟢 Running" if active_leaders > 0 else "🔴 Stopped"}

<b>System Status:</b> ✅ All systems operational"""

        except Exception as e:
            logger.error("Status retrieval error", user_id=user_id, error=str(e))
            status_text = f"""{breadcrumb}

📈 <b>Trading Status</b>

<b>Account:</b> ✅ Registered
<b>System Status:</b> ⚠️ Status temporarily unavailable"""

        await callback.message.edit_text(
            status_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

    async def _show_help(self, callback: CallbackQuery, state: FSMContext):
        """Show help with navigation context"""
        breadcrumb = self.create_breadcrumb_text("help")

        help_text = f"""{breadcrumb}

❓ <b>Help - Copy Trading Bot</b>

<b>Getting Started:</b>
1. 🔐 Register your account with API keys
2. ⚙️ Configure risk management settings
3. 📊 Add leaders to copy
4. 🔄 Start copy trading

<b>Main Features:</b>
• <b>Wallet:</b> Manage API keys and check balance
• <b>Settings:</b> Configure risk parameters
• <b>Copy Trading:</b> Add and manage leaders
• <b>Copy Control:</b> Start/stop trading operations
• <b>Status:</b> Monitor your trading activity

<b>Support:</b> Bot is in development mode."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔐 Register", callback_data="hub_register")],
            [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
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

Create your account to start copy trading with secure API key storage.

<b>What you'll need:</b>
• Hyperliquid wallet address
• API key
• Secret key

<b>Ready to start?</b>"""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="▶️ Start Registration", callback_data="reg_start_flow")],
            [InlineKeyboardButton(text="🏠 Main Menu", callback_data="hub_main")]
        ])

        await callback.message.edit_text(
            register_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router