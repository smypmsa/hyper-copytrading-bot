"""
Basic Telegram bot command handlers (start, help, status, register)
"""

from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
import structlog

from .states import RegistrationStates

logger = structlog.get_logger()


class BasicHandlers:
    """Basic command handlers for the Telegram bot"""

    def __init__(self, database_manager):
        self.db = database_manager
        self.router = Router()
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

    async def handle_start(self, message: Message, state: FSMContext):
        """Handle /start command"""
        user_id = message.from_user.id
        username = message.from_user.username or "Anonymous"

        # Clear any existing FSM state
        await state.clear()

        welcome_text = f"""🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome {username}!

<b>Available Commands:</b>
• /register - Create your account
• /status - Check trading status
• /help - Get detailed help

Ready to begin? Type /register to get started!"""

        await message.reply(welcome_text, parse_mode="HTML")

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
            await state.set_state(RegistrationStates.waiting_for_wallet_address)

            registration_text = """🔐 <b>Account Registration</b>

Let's set up your account for copy trading.

<b>Step 1: Wallet Address</b>
Please enter your Hyperliquid wallet address:

Example: <code>0x1234567890abcdef1234567890abcdef12345678</code>"""

            await message.reply(registration_text, parse_mode="HTML")

        except Exception as e:
            logger.error("Registration start error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to start registration. Please try again later.")

    async def process_wallet_address(self, message: Message, state: FSMContext):
        """Process wallet address input during registration"""
        user_id = message.from_user.id

        try:
            wallet_address = message.text.strip()

            # Basic validation for Ethereum address format
            if not wallet_address.startswith('0x') or len(wallet_address) != 42:
                await message.reply("❌ Invalid wallet address format. Please try again:")
                return

            # Store address and move to next step
            await state.update_data(wallet_address=wallet_address)
            await state.set_state(RegistrationStates.waiting_for_api_key)

            await message.reply(
                "✅ Wallet address saved!\n\n"
                "<b>Step 2: API Key</b>\n"
                "Please enter your Hyperliquid API key:\n\n"
                "Example: <code>0x1234567890abcdef...</code>",
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Process wallet address error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing wallet address. Please try again later.")
            await state.clear()

    async def process_api_key(self, message: Message, state: FSMContext):
        """Process API key input during registration"""
        user_id = message.from_user.id

        try:
            api_key = message.text.strip()

            # Basic validation for API key format
            if not api_key.startswith('0x') or len(api_key) < 42:
                await message.reply("❌ Invalid API key format. Please try again:")
                return

            # Store API key and move to next step
            await state.update_data(api_key=api_key)
            await state.set_state(RegistrationStates.waiting_for_secret_key)

            await message.reply(
                "✅ API key saved!\n\n"
                "<b>Step 3: Secret Key</b>\n"
                "Please enter your Hyperliquid secret key:\n\n"
                "Example: <code>0xabcdef1234567890...</code>",
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Process API key error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing API key. Please try again later.")
            await state.clear()

    async def process_secret_key(self, message: Message, state: FSMContext):
        """Process secret key input during registration"""
        user_id = message.from_user.id

        try:
            secret_key = message.text.strip()

            # Basic validation for secret key format
            if not secret_key.startswith('0x') or len(secret_key) < 42:
                await message.reply("❌ Invalid secret key format. Please try again:")
                return

            # Store secret key and move to confirmation
            await state.update_data(secret_key=secret_key)
            await state.set_state(RegistrationStates.waiting_for_confirmation)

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
            await message.reply("❌ Error processing secret key. Please try again later.")
            await state.clear()

    async def process_registration_confirmation(self, message: Message, state: FSMContext):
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
                    await message.reply("❌ Missing registration data. Please start over with /register")
                    await state.clear()
                    return

                # Create user account
                success = await self.db.create_user(
                    telegram_id=user_id,
                    username=username,
                    wallet_address=wallet_address,
                    api_key=api_key,
                    secret_key=secret_key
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
                        parse_mode="HTML"
                    )
                else:
                    await message.reply("❌ Registration failed. Please try again later.")

            elif confirmation == "CANCEL":
                await message.reply("❌ Registration cancelled. Use /register to try again.")

            else:
                await message.reply("❌ Please type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:", parse_mode="HTML")
                return  # Don't clear state, wait for proper response

        except Exception as e:
            logger.error("Registration error", user_id=user_id, error=str(e))
            await message.reply("❌ Registration failed. Please try again later.")

        await state.clear()

    async def handle_status(self, message: Message):
        """Handle /status command"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            status_text = f"""📊 <b>Status</b>

<b>Account:</b> {"✅ Active" if user_data.get("is_active") else "❌ Inactive"}
<b>Registered:</b> {user_data.get("created_at", "Unknown")}
<b>Copy Trading:</b> Development mode

All systems operational!"""

            await message.reply(status_text, parse_mode="HTML")

        except Exception as e:
            logger.error("Status command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to retrieve status. Please try again later.")

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router