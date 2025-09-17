"""
Telegram bot command handlers - clean version.
"""

from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import structlog

logger = structlog.get_logger()


class RegistrationStates(StatesGroup):
    """States for user registration flow"""

    waiting_for_wallet_address = State()
    waiting_for_api_key = State()
    waiting_for_secret_key = State()
    waiting_for_confirmation = State()


class LeaderSetupStates(StatesGroup):
    """States for leader setup flow"""

    waiting_for_address = State()
    waiting_for_ratio = State()
    waiting_for_confirmation = State()


class CommandHandlers:
    """
    Telegram bot command handlers for user interaction.
    """

    def __init__(self, database_manager):
        self.db = database_manager
        self.router = Router()
        self._setup_handlers()

    def _setup_handlers(self):
        """Setup all command handlers"""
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
            self.process_api_key, StateFilter(RegistrationStates.waiting_for_api_key)
        )
        self.router.message.register(
            self.process_secret_key,
            StateFilter(RegistrationStates.waiting_for_secret_key),
        )
        self.router.message.register(
            self.process_registration_confirmation,
            StateFilter(RegistrationStates.waiting_for_confirmation),
        )

    async def handle_start(self, message: Message):
        """Handle /start command"""
        user_id = message.from_user.id
        username = message.from_user.username or "Anonymous"

        welcome_text = f"""🤖 **Hyperliquid Copy Trading Bot**

Welcome {username}!

**Available Commands:**
• /register - Create your account
• /status - Check trading status
• /help - Get detailed help

Ready to begin? Type /register to get started!"""

        await message.reply(welcome_text, parse_mode="Markdown")

    async def handle_help(self, message: Message):
        """Handle /help command"""
        help_text = """📚 **Help - Copy Trading Bot**

**Commands:**
• /register - Create account with API key
• /status - View current status
• /help - Show this help

**Getting Started:**
1. Use /register to create account
2. Add your Hyperliquid API key
3. Set up copy trading

Bot is currently in development mode."""

        await message.reply(help_text, parse_mode="Markdown")

    async def handle_register(self, message: Message, state: FSMContext):
        """Handle /register command"""
        user_id = message.from_user.id

        # Check if already registered
        existing_user = await self.db.get_user(user_id)
        if existing_user:
            await message.reply("✅ You're already registered!")
            return

        registration_text = """🔐 **Account Registration**

Let's set up your Hyperliquid account for copy trading.

First, please send me your **Wallet Address** (0x...):

**Security:** All credentials will be encrypted and stored securely.

Send your wallet address now:"""

        await message.reply(registration_text, parse_mode="Markdown")
        await state.set_state(RegistrationStates.waiting_for_wallet_address)

    async def process_wallet_address(self, message: Message, state: FSMContext):
        """Process wallet address input during registration"""
        user_id = message.from_user.id
        username = message.from_user.username or f"user_{user_id}"
        wallet_address = message.text.strip()

        # Delete the message for security
        try:
            await message.delete()
        except Exception:
            pass

        # Basic validation for Ethereum address
        if not (wallet_address.startswith("0x") and len(wallet_address) == 42):
            await message.reply(
                "❌ Invalid wallet address format. Please send a valid Ethereum address (0x...):"
            )
            return

        # Validate hexadecimal characters
        try:
            int(wallet_address[2:], 16)  # Try to parse as hex
        except ValueError:
            await message.reply(
                "❌ Invalid wallet address format. Please send a valid Ethereum address (0x...):"
            )
            return

        # Store wallet address
        await state.update_data(wallet_address=wallet_address, username=username)

        api_key_text = """✅ **Wallet Address Received**

Now please send me your **API Key**:

Send your API key now:"""

        await message.reply(api_key_text, parse_mode="Markdown")
        await state.set_state(RegistrationStates.waiting_for_api_key)

    async def process_api_key(self, message: Message, state: FSMContext):
        """Process API key input during registration"""
        api_key = message.text.strip()

        # Delete the message with API key for security
        try:
            await message.delete()
        except Exception:
            pass

        # Basic validation
        if len(api_key) < 20:
            await message.reply("❌ Invalid API key format. Please try again:")
            return

        # Store API key
        await state.update_data(api_key=api_key)

        secret_key_text = """✅ **API Key Received**

Finally, please send me your **Private Key** (for signing transactions):

⚠️ **Important:** This should be your private key in hexadecimal format (0x...).

Send your private key now:"""

        await message.reply(secret_key_text, parse_mode="Markdown")
        await state.set_state(RegistrationStates.waiting_for_secret_key)

    async def process_secret_key(self, message: Message, state: FSMContext):
        """Process secret key input during registration"""
        user_id = message.from_user.id
        username = message.from_user.username or f"user_{user_id}"
        secret_key = message.text.strip()

        # Delete the message with secret key for security
        try:
            await message.delete()
        except Exception:
            pass

        # Basic validation for private key
        if not (secret_key.startswith("0x") and len(secret_key) == 66):
            await message.reply(
                "❌ Invalid private key format. Should be 64 hex characters with 0x prefix. Please try again:"
            )
            return

        # Validate hexadecimal characters
        try:
            int(secret_key[2:], 16)  # Try to parse as hex
        except ValueError:
            await message.reply(
                "❌ Invalid private key format. Should be 64 hex characters with 0x prefix. Please try again:"
            )
            return

        # Store secret key
        await state.update_data(secret_key=secret_key)

        # Get all stored data for confirmation
        data = await state.get_data()
        wallet_address = data.get("wallet_address")

        confirmation_text = f"""✅ **All Credentials Received**

All information received and hidden for security.

**Account:** {username} ({user_id})
**Wallet:** {wallet_address[:6]}...{wallet_address[-4:]}
**API Key:** ••••••••••••••••{data.get("api_key", "")[-4:]}
**Private Key:** ••••••••••••••••{secret_key[-4:]}

Type 'CONFIRM' to create your account.
Type 'CANCEL' to abort."""

        await message.reply(confirmation_text, parse_mode="Markdown")
        await state.set_state(RegistrationStates.waiting_for_confirmation)

    async def process_registration_confirmation(
        self, message: Message, state: FSMContext
    ):
        """Process registration confirmation"""
        user_id = message.from_user.id
        response = message.text.strip().upper()

        if response == "CANCEL":
            await message.reply("❌ Registration cancelled.")
            await state.clear()
            return

        if response != "CONFIRM":
            await message.reply(
                "Please type 'CONFIRM' to proceed or 'CANCEL' to abort:"
            )
            return

        # Get stored data
        data = await state.get_data()
        wallet_address = data.get("wallet_address")
        api_key = data.get("api_key")
        secret_key = data.get("secret_key")
        username = data.get("username")

        try:
            # Create user in database
            success = await self.db.create_user(
                user_id, username, wallet_address, api_key, secret_key
            )

            if success:
                await message.reply(
                    "🎉 **Registration Successful!**\n\nYour account is now ready for copy trading!"
                )
                logger.info(
                    "User registration completed", user_id=user_id, username=username
                )
            else:
                await message.reply("❌ Registration failed. Please try again.")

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

            status_text = f"""📊 **Status**

**Account:** {"✅ Active" if user_data.get("is_active") else "❌ Inactive"}
**Registered:** {user_data.get("created_at", "Unknown")}
**Copy Trading:** Development mode

All systems operational!"""

            await message.reply(status_text, parse_mode="Markdown")

        except Exception as e:
            logger.error("Status command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to retrieve status. Please try again later.")

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router
