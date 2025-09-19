"""
Basic Telegram bot command handlers (start, help, status, register)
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

from ..ui.states import RegistrationStates
from .navigation_handler import NavigationHandler
from ..core.state_manager import StateManager

logger = structlog.get_logger()


class BasicHandlers:
    """Basic command handlers for the Telegram bot"""

    def __init__(self, database_manager):
        self.db = database_manager
        self.router = Router()
        self.navigation_handler = NavigationHandler(database_manager)
        self._setup_handlers()

    def _setup_handlers(self):
        """Setup basic command handlers"""
        # Basic commands
        self.router.message.register(self.handle_start, Command("start"))
        self.router.message.register(self.handle_help, Command("help"))
        self.router.message.register(self.handle_status, Command("status"))
        self.router.message.register(self.handle_register, Command("register"))

        # Registration flow states
        self.router.message.register(
            self.process_wallet_address,
            StateFilter(RegistrationStates.waiting_for_wallet_address),
        )
        self.router.message.register(
            self.process_api_key,
            StateFilter(RegistrationStates.waiting_for_api_key),
        )
        self.router.message.register(
            self.process_secret_key,
            StateFilter(RegistrationStates.waiting_for_secret_key),
        )
        self.router.message.register(
            self.process_registration_confirmation,
            StateFilter(RegistrationStates.waiting_for_confirmation),
        )

        # Status callback handlers for interactive actions
        self.router.callback_query.register(
            self.handle_status_callback, lambda c: c.data.startswith("status_")
        )

        # Registration callback handlers for interactive flow
        self.router.callback_query.register(
            self.handle_registration_callback, lambda c: c.data.startswith("reg_")
        )

    async def handle_status_callback(self, callback: CallbackQuery):
        """Handle status interactive callbacks"""
        user_id = callback.from_user.id
        action = callback.data

        try:
            await callback.answer()  # Acknowledge the callback

            if action == "status_refresh":
                await self._refresh_status(callback)
            elif action == "status_details":
                await self._show_status_details(callback)
            elif action == "status_performance":
                await self._show_status_performance(callback)

        except Exception as e:
            logger.error(
                "Status callback error", user_id=user_id, action=action, error=str(e)
            )
            await callback.answer("❌ Error processing request")

    async def _refresh_status(self, callback: CallbackQuery):
        """Refresh status information"""
        user_id = callback.from_user.id

        try:
            # Get updated user data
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

            # Get updated subscription information
            try:
                subscriptions = await self.db.get_user_subscriptions(user_id)
                active_leaders = (
                    sum(1 for sub in subscriptions if sub.get("is_active", False))
                    if subscriptions
                    else 0
                )
                total_leaders = len(subscriptions) if subscriptions else 0
            except Exception:
                active_leaders = 0
                total_leaders = 0

            # Create interactive status menu
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="🔄 Refresh", callback_data="status_refresh"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="View Details", callback_data="status_details"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Performance", callback_data="status_performance"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Back to Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            breadcrumb = self.navigation_handler.create_breadcrumb_text("status")
            status_text = f"""{breadcrumb}

📈 <b>Account Status</b> ⚡ <i>Refreshed</i>

Overview of your trading account and copy trading activity.

<b>Account:</b> {"Active" if user_data.get("is_active") else "Inactive"}
<b>Registration:</b> {user_data.get("created_at", "Unknown")}
<b>Active Leaders:</b> {active_leaders} of {total_leaders}
<b>Copy Trading:</b> {"Running" if active_leaders > 0 else "Stopped"}

<b>System:</b> All services operational"""

            await callback.message.edit_text(
                status_text, parse_mode="HTML", reply_markup=keyboard
            )

        except Exception as e:
            logger.error("Status refresh error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error refreshing status")

    async def _show_status_details(self, callback: CallbackQuery):
        """Show detailed status information"""
        user_id = callback.from_user.id

        try:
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

            # Get detailed information
            try:
                subscriptions = await self.db.get_user_subscriptions(user_id)
                settings = await self.db.get_user_settings(user_id)
            except Exception:
                subscriptions = []
                settings = {}

            active_leaders = (
                sum(1 for sub in subscriptions if sub.get("is_active", False))
                if subscriptions
                else 0
            )
            total_leaders = len(subscriptions) if subscriptions else 0

            # Mask wallet address
            wallet_addr = user_data.get("wallet_address") or "Not set"
            if wallet_addr != "Not set" and len(wallet_addr) > 10:
                masked_address = f"{wallet_addr[:6]}...{wallet_addr[-4:]}"
            else:
                masked_address = wallet_addr

            details_text = f"""📈 <b>Account Status Details</b>

Complete overview of your account configuration and settings.

<b>Account Information:</b>
• Telegram ID: <code>{user_data.get("telegram_id")}</code>
• Username: <code>{user_data.get("username", "Not set")}</code>
• Wallet: <code>{masked_address}</code>
• Registration: <code>{user_data.get("created_at", "Unknown")}</code>
• Status: <code>{"Active" if user_data.get("is_active") else "Inactive"}</code>

<b>API Configuration:</b>
• API Key: <code>{"Configured" if user_data.get("encrypted_api_key") else "Not Configured"}</code>
• Secret Key: <code>{"Configured" if user_data.get("encrypted_secret_key") else "Not Configured"}</code>

<b>Copy Trading Status:</b>
• Total Leaders: <code>{total_leaders}</code>
• Active Leaders: <code>{active_leaders}</code>
• Trading Status: <code>{"Running" if active_leaders > 0 else "Stopped"}</code>

<b>Risk Management:</b>
• Max Position: <code>${settings.get("max_position_size", "Not configured")}</code>
• Max Daily Loss: <code>${settings.get("max_daily_loss", "Not configured")}</code>
• Max Leverage: <code>{settings.get("max_leverage", "Not configured")}x</code>"""

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="← Back to Status", callback_data="status_refresh"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Back to Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            await callback.message.edit_text(
                details_text, parse_mode="HTML", reply_markup=keyboard
            )

        except Exception as e:
            logger.error("Status details error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error loading details")

    async def _show_status_performance(self, callback: CallbackQuery):
        """Show performance information - redirect to analytics dashboard"""
        from .analytics_handlers import AnalyticsHandlers

        # Initialize analytics handlers if not already done
        if not hasattr(self, "analytics_handlers"):
            self.analytics_handlers = AnalyticsHandlers(self.db, None)  # No client available in BasicHandlers

        # Redirect to comprehensive analytics dashboard
        await self.analytics_handlers.handle_analytics_menu(callback)

    async def handle_registration_callback(
        self, callback: CallbackQuery, state: FSMContext
    ):
        """Handle registration interactive callbacks"""
        user_id = callback.from_user.id
        action = callback.data

        try:
            await callback.answer()  # Acknowledge the callback

            if action == "reg_start_flow":
                await self._start_registration_flow(callback, state)
            elif action == "reg_cancel":
                await self._cancel_registration(callback, state)

        except Exception as e:
            logger.error(
                "Registration callback error",
                user_id=user_id,
                action=action,
                error=str(e),
            )
            await callback.answer("❌ Error processing request")

    async def _start_registration_flow(
        self, callback: CallbackQuery, state: FSMContext
    ):
        """Start the registration flow with inline keyboards"""
        user_id = callback.from_user.id

        try:
            # Check if user already registered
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

            # Start registration flow
            await StateManager.set_state_safely(
                state,
                RegistrationStates.waiting_for_wallet_address,
                user_id,
                "registration_wallet_address",
            )

            registration_text = """🔐 <b>Account Registration</b>

Let's set up your account for copy trading.

<b>Step 1: Wallet Address</b>
Please enter your Hyperliquid wallet address:

Example: <code>0x1234567890abcdef1234567890abcdef12345678</code>"""

            # Add navigation buttons
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="❌ Cancel Registration", callback_data="reg_cancel"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Back to Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            await callback.message.edit_text(
                registration_text, parse_mode="HTML", reply_markup=keyboard
            )

        except Exception as e:
            logger.error("Start registration flow error", user_id=user_id, error=str(e))
            await callback.message.edit_text(
                "❌ <b>Error</b>\n\nUnable to start registration. Please try again.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="🔐 Try Again", callback_data="reg_start_flow"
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

    async def _cancel_registration(self, callback: CallbackQuery, state: FSMContext):
        """Cancel registration and return to main menu"""
        await StateManager.clear_state_safely(
            state, callback.from_user.id, "cancel_registration"
        )

        await callback.message.edit_text(
            "❌ <b>Registration Cancelled</b>\n\n"
            "You can start registration again anytime.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="🔐 Start Registration", callback_data="reg_start_flow"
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

    async def handle_start(self, message: Message, state: FSMContext):
        """Handle /start command - now serves as main navigation hub"""
        user_id = message.from_user.id
        username = message.from_user.username or "Anonymous"

        # Clear any existing FSM state
        await StateManager.clear_state_safely(state, user_id, "handle_start")

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            user_registered = user_data is not None

            # Create appropriate menu
            keyboard = self.navigation_handler.create_main_menu(
                user_id, user_registered
            )

            if user_registered:
                welcome_text = f"""🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome back, {username}!

Copy trades from successful traders automatically."""
            else:
                welcome_text = f"""🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome {username}!

Copy trades from successful traders automatically.
Register to get started."""

            await message.reply(welcome_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Start command error", user_id=user_id, error=str(e))
            # Fallback to simple message if there's an error
            fallback_text = f"""🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome {username}!

Copy trades from successful traders automatically.

<b>Commands:</b>
• /register - Create account
• /help - Show help

Type /register to get started."""
            await message.reply(fallback_text, parse_mode="HTML")

    async def handle_help(self, message: Message):
        """Handle /help command"""
        help_text = """📚 <b>Help - Copy Trading Bot</b>

<b>Commands:</b>
• /register - Create account with API key
• /status - View current status
• /help - Show this help

<b>Getting Started:</b>
1. Use /register to create account
2. Add your Hyperliquid API key
3. Set up copy trading

Bot is currently in development mode."""

        await message.reply(help_text, parse_mode="HTML")

    async def handle_register(self, message: Message, state: FSMContext):
        """Handle /register command"""
        user_id = message.from_user.id

        try:
            # Check if user already registered
            existing_user = await self.db.get_user(user_id)
            if existing_user:
                await message.reply(
                    "✅ You're already registered!\n\n"
                    "Use /status to check your account or /help for available commands."
                )
                return

            # Start registration flow
            await StateManager.set_state_safely(
                state,
                RegistrationStates.waiting_for_wallet_address,
                user_id,
                "registration_wallet_address",
            )

            registration_text = """🔐 <b>Account Registration</b>

Let's set up your account for copy trading.

<b>Step 1: Wallet Address</b>
Please enter your Hyperliquid wallet address:

Example: <code>0x1234567890abcdef1234567890abcdef12345678</code>"""

            await message.reply(registration_text, parse_mode="HTML")

        except Exception as e:
            logger.error("Registration start error", user_id=user_id, error=str(e))
            await message.reply(
                "❌ Unable to start registration. Please try again later."
            )

    async def process_wallet_address(self, message: Message, state: FSMContext):
        """Process wallet address input during registration"""
        user_id = message.from_user.id

        try:
            wallet_address = message.text.strip()

            # Basic validation for Ethereum address format
            if not wallet_address.startswith("0x") or len(wallet_address) != 42:
                await message.reply(
                    "❌ Invalid wallet address format. Please try again:"
                )
                return

            # Store address and move to next step
            await state.update_data(wallet_address=wallet_address)
            await StateManager.set_state_safely(
                state,
                RegistrationStates.waiting_for_api_key,
                user_id,
                "registration_api_key",
            )

            await message.reply(
                "✅ Wallet address saved!\n\n"
                "<b>Step 2: API Key</b>\n"
                "Please enter your Hyperliquid API key:\n\n"
                "Example: <code>0x1234567890abcdef...</code>",
                parse_mode="HTML",
            )

        except Exception as e:
            logger.error("Process wallet address error", user_id=user_id, error=str(e))
            await message.reply(
                "❌ Error processing wallet address. Please try again later."
            )
            await StateManager.clear_state_safely(state, user_id, "state_clear")

    async def process_api_key(self, message: Message, state: FSMContext):
        """Process API key input during registration"""
        user_id = message.from_user.id

        try:
            api_key = message.text.strip()

            # Basic validation for API key format
            if not api_key.startswith("0x") or len(api_key) < 42:
                await message.reply("❌ Invalid API key format. Please try again:")
                return

            # Store API key and move to next step
            await state.update_data(api_key=api_key)
            await StateManager.set_state_safely(
                state,
                RegistrationStates.waiting_for_secret_key,
                user_id,
                "registration_secret_key",
            )

            await message.reply(
                "✅ API key saved!\n\n"
                "<b>Step 3: Secret Key</b>\n"
                "Please enter your Hyperliquid secret key:\n\n"
                "Example: <code>0xabcdef1234567890...</code>",
                parse_mode="HTML",
            )

        except Exception as e:
            logger.error("Process API key error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing API key. Please try again later.")
            await StateManager.clear_state_safely(state, user_id, "state_clear")

    async def process_secret_key(self, message: Message, state: FSMContext):
        """Process secret key input during registration"""
        user_id = message.from_user.id

        try:
            secret_key = message.text.strip()

            # Basic validation for secret key format
            if not secret_key.startswith("0x") or len(secret_key) < 42:
                await message.reply("❌ Invalid secret key format. Please try again:")
                return

            # Store secret key and move to confirmation
            await state.update_data(secret_key=secret_key)
            await StateManager.set_state_safely(
                state,
                RegistrationStates.waiting_for_confirmation,
                user_id,
                "registration_confirmation",
            )

            # Get stored data for confirmation
            state_data = await state.get_data()
            wallet_address = state_data.get("wallet_address")

            confirmation_text = f"""✅ <b>Confirm Registration</b>

<b>Your Details:</b>
• Wallet: <code>{wallet_address[:6]}...{wallet_address[-4:]}</code>
• API Key: <code>Configured</code>
• Secret Key: <code>Configured</code>

⚠️ <b>Important:</b> Your keys will be encrypted and stored securely.

Type <b>CONFIRM</b> to complete registration or <b>CANCEL</b> to abort:"""

            await message.reply(confirmation_text, parse_mode="HTML")

        except Exception as e:
            logger.error("Process secret key error", user_id=user_id, error=str(e))
            await message.reply(
                "❌ Error processing secret key. Please try again later."
            )
            await StateManager.clear_state_safely(state, user_id, "state_clear")

    async def process_registration_confirmation(
        self, message: Message, state: FSMContext
    ):
        """Process registration confirmation"""
        user_id = message.from_user.id
        username = message.from_user.username or "Anonymous"

        try:
            confirmation = message.text.strip().upper()

            if confirmation == "CONFIRM":
                # Get stored data
                state_data = await state.get_data()
                wallet_address = state_data.get("wallet_address")
                api_key = state_data.get("api_key")
                secret_key = state_data.get("secret_key")

                if not all([wallet_address, api_key, secret_key]):
                    await message.reply(
                        "❌ Missing registration data. Please start over with /register"
                    )
                    await StateManager.clear_state_safely(state, user_id, "state_clear")
                    return

                # Create user account
                success = await self.db.create_user(
                    telegram_id=user_id,
                    username=username,
                    wallet_address=wallet_address,
                    api_key=api_key,
                    secret_key=secret_key,
                )

                if success:
                    await message.reply(
                        "🎉 <b>Registration Complete!</b>\n\n"
                        "Your account has been created successfully!\n"
                        "Your API keys are encrypted and stored securely.\n\n"
                        "<b>Next Steps:</b>\n"
                        "• Use /settings to configure your trading preferences\n"
                        "• Use /copytrade to add leaders to follow\n"
                        "• Use /status to check your account status",
                        parse_mode="HTML",
                    )
                else:
                    await message.reply(
                        "❌ Registration failed. Please try again later."
                    )

            elif confirmation == "CANCEL":
                await message.reply(
                    "❌ Registration cancelled. Use /register to try again."
                )

            else:
                await message.reply(
                    "❌ Please type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:",
                    parse_mode="HTML",
                )
                return  # Don't clear state, wait for proper response

        except Exception as e:
            logger.error("Registration error", user_id=user_id, error=str(e))
            await message.reply("❌ Registration failed. Please try again later.")

        await StateManager.clear_state_safely(state, user_id, "state_clear")

    async def handle_status(self, message: Message):
        """Handle /status command with interactive menu"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply(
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

            # Get comprehensive status information
            try:
                subscriptions = await self.db.get_user_subscriptions(user_id)
                active_leaders = (
                    sum(1 for sub in subscriptions if sub.get("is_active", False))
                    if subscriptions
                    else 0
                )
                total_leaders = len(subscriptions) if subscriptions else 0
            except Exception:
                active_leaders = 0
                total_leaders = 0

            # Create interactive status menu
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="🔄 Refresh", callback_data="status_refresh"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="View Details", callback_data="status_details"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Performance", callback_data="status_performance"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Back to Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            breadcrumb = self.navigation_handler.create_breadcrumb_text("status")
            status_text = f"""{breadcrumb}

📈 <b>Trading Status</b>

<b>Account:</b> {"Active" if user_data.get("is_active") else "Inactive"}
<b>Registered:</b> {user_data.get("created_at", "Unknown")}
<b>Leaders:</b> {active_leaders}/{total_leaders} active
<b>Copy Trading:</b> {"Running" if active_leaders > 0 else "Stopped"}

<b>System Status:</b> All systems operational"""

            await message.reply(status_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Status command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to retrieve status. Please try again later.")

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router
