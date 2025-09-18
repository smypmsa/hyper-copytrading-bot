"""
Telegram bot command handlers - clean version.
"""

from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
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


class SettingsStates(StatesGroup):
    """States for settings modification flow"""

    waiting_for_max_position_size = State()
    waiting_for_max_daily_loss = State()
    waiting_for_max_leverage = State()


class WalletStates(StatesGroup):
    """States for wallet management flow"""

    waiting_for_new_api_key = State()
    waiting_for_new_secret_key = State()
    waiting_for_wallet_confirmation = State()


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
        self.router.message.register(self.handle_settings, Command("settings"))
        self.router.message.register(self.handle_wallet, Command("wallet"))
        self.router.message.register(self.handle_copytrade, Command("copytrade"))
        self.router.message.register(self.handle_copy_start, Command("copy_start"))
        self.router.message.register(self.handle_copy_stop, Command("copy_stop"))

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

        # Settings callback handlers
        self.router.callback_query.register(
            self.handle_settings_callback, lambda c: c.data.startswith("settings_")
        )

        # Wallet callback handlers
        self.router.callback_query.register(
            self.handle_wallet_callback, lambda c: c.data.startswith("wallet_")
        )

        # Copytrade callback handlers
        self.router.callback_query.register(
            self.handle_copytrade_callback, lambda c: c.data.startswith("copytrade_")
        )

        # Settings flow states
        self.router.message.register(
            self.process_max_position_size,
            StateFilter(SettingsStates.waiting_for_max_position_size),
        )
        self.router.message.register(
            self.process_max_daily_loss,
            StateFilter(SettingsStates.waiting_for_max_daily_loss),
        )
        self.router.message.register(
            self.process_max_leverage,
            StateFilter(SettingsStates.waiting_for_max_leverage),
        )

        # Wallet flow states
        self.router.message.register(
            self.process_new_api_key,
            StateFilter(WalletStates.waiting_for_new_api_key),
        )
        self.router.message.register(
            self.process_new_secret_key,
            StateFilter(WalletStates.waiting_for_new_secret_key),
        )
        self.router.message.register(
            self.process_wallet_confirmation,
            StateFilter(WalletStates.waiting_for_wallet_confirmation),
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

    async def handle_start(self, message: Message):
        """Handle /start command"""
        user_id = message.from_user.id
        username = message.from_user.username or "Anonymous"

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

        # Check if already registered
        existing_user = await self.db.get_user(user_id)
        if existing_user:
            await message.reply("✅ You're already registered!")
            return

        registration_text = """🔐 <b>Account Registration</b>

Let's set up your Hyperliquid account for copy trading.

First, please send me your <b>Wallet Address</b> (0x...):

<b>Security:</b> All credentials will be encrypted and stored securely.

Send your wallet address now:"""

        await message.reply(registration_text, parse_mode="HTML")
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

        # Basic validation for Ethereum address (42 chars) or extended address format (66 chars for some protocols)
        if not (wallet_address.startswith("0x") and len(wallet_address) in [42, 66]):
            await message.answer(
                "❌ Invalid wallet address format. Please send a valid address starting with 0x:"
            )
            return

        # Validate hexadecimal characters
        try:
            int(wallet_address[2:], 16)  # Try to parse as hex
        except ValueError:
            await message.answer(
                "❌ Invalid wallet address format. Please send a valid address with hex characters:"
            )
            return

        # Store wallet address
        await state.update_data(wallet_address=wallet_address, username=username)

        api_key_text = """✅ <b>Wallet Address Received</b>

Now please send me your <b>API Key</b>:

Send your API key now:"""

        await message.answer(api_key_text, parse_mode="HTML")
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
            await message.answer("❌ Invalid API key format. Please try again:")
            return

        # Store API key
        await state.update_data(api_key=api_key)

        secret_key_text = """✅ <b>API Key Received</b>

Finally, please send me your <b>Private Key</b> (for signing transactions):

⚠️ <b>Important:</b> This should be your private key in hexadecimal format (0x...).

Send your private key now:"""

        await message.answer(secret_key_text, parse_mode="HTML")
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

        # Auto-add 0x prefix if missing but key length is correct
        if not secret_key.startswith("0x") and len(secret_key) == 64:
            # Try adding 0x prefix for 64-character hex strings
            secret_key = "0x" + secret_key

        # Basic validation for private key
        if not (secret_key.startswith("0x") and len(secret_key) == 66):
            await message.answer(
                "❌ Invalid private key format. Should be 64 hex characters (with or without 0x prefix). Please try again:"
            )
            return

        # Validate hexadecimal characters
        try:
            int(secret_key[2:], 16)  # Try to parse as hex
        except ValueError:
            await message.answer(
                "❌ Invalid private key format. Should be 64 hex characters (with or without 0x prefix). Please try again:"
            )
            return

        # Store secret key
        await state.update_data(secret_key=secret_key)

        # Get all stored data for confirmation
        data = await state.get_data()
        wallet_address = data.get("wallet_address")

        confirmation_text = f"""✅ <b>All Credentials Received</b>

All information received and hidden for security.

<b>Account:</b> {username} ({user_id})
<b>Wallet:</b> {wallet_address[:6]}...{wallet_address[-4:]}
<b>API Key:</b> ••••••••••••••••{data.get("api_key", "")[-4:]}
<b>Private Key:</b> ••••••••••••••••{secret_key[-4:]}

Type 'CONFIRM' to create your account.
Type 'CANCEL' to abort."""

        await message.answer(confirmation_text, parse_mode="HTML")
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
                    "🎉 <b>Registration Successful!</b>\n\nYour account is now ready for copy trading!",
                    parse_mode="HTML"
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

            status_text = f"""📊 <b>Status</b>

<b>Account:</b> {"✅ Active" if user_data.get("is_active") else "❌ Inactive"}
<b>Registered:</b> {user_data.get("created_at", "Unknown")}
<b>Copy Trading:</b> Development mode

All systems operational!"""

            await message.reply(status_text, parse_mode="HTML")

        except Exception as e:
            logger.error("Status command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to retrieve status. Please try again later.")

    async def handle_settings(self, message: Message):
        """Handle /settings command with inline keyboard menu"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Get current user settings
            settings = await self.db.get_user_settings(user_id)

            # Create inline keyboard for settings menu
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"💰 Max Position: ${settings['max_position_size']}",
                        callback_data="settings_max_position"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"📉 Max Daily Loss: ${settings['max_daily_loss']}",
                        callback_data="settings_max_loss"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"⚡ Max Leverage: {settings['max_leverage']}x",
                        callback_data="settings_max_leverage"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🎯 Risk Level: {settings['risk_level'].title()}",
                        callback_data="settings_risk_level"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🔔 Notifications: {'✅' if settings['notifications_enabled'] else '❌'}",
                        callback_data="settings_notifications"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📊 View All Settings",
                        callback_data="settings_view_all"
                    )
                ]
            ])

            settings_text = f"""⚙️ <b>Settings Menu</b>

<b>Current Settings:</b>
• Max Position Size: <code>${settings['max_position_size']}</code>
• Max Daily Loss: <code>${settings['max_daily_loss']}</code>
• Max Leverage: <code>{settings['max_leverage']}x</code>
• Risk Level: <code>{settings['risk_level'].title()}</code>
• Notifications: <code>{'Enabled' if settings['notifications_enabled'] else 'Disabled'}</code>

Click any setting below to modify it:"""

            await message.reply(settings_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Settings command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to load settings. Please try again later.")

    async def handle_settings_callback(self, callback: CallbackQuery, state: FSMContext):
        """Handle settings inline keyboard callbacks"""
        user_id = callback.from_user.id
        action = callback.data.replace("settings_", "")

        try:
            if action == "max_position":
                await state.set_state(SettingsStates.waiting_for_max_position_size)
                await callback.message.edit_text(
                    "💰 <b>Max Position Size</b>\n\n"
                    "Enter the maximum position size in USD:\n"
                    "Example: 1000",
                    parse_mode="HTML"
                )

            elif action == "max_loss":
                await state.set_state(SettingsStates.waiting_for_max_daily_loss)
                await callback.message.edit_text(
                    "📉 <b>Max Daily Loss</b>\n\n"
                    "Enter the maximum daily loss in USD:\n"
                    "Example: 100",
                    parse_mode="HTML"
                )

            elif action == "max_leverage":
                await state.set_state(SettingsStates.waiting_for_max_leverage)
                await callback.message.edit_text(
                    "⚡ <b>Max Leverage</b>\n\n"
                    "Enter the maximum leverage (1-20):\n"
                    "Example: 5",
                    parse_mode="HTML"
                )

            elif action == "risk_level":
                # Create risk level selection keyboard
                risk_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="🟢 Low", callback_data="settings_risk_low"),
                        InlineKeyboardButton(text="🟡 Medium", callback_data="settings_risk_medium"),
                        InlineKeyboardButton(text="🔴 High", callback_data="settings_risk_high")
                    ],
                    [
                        InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")
                    ]
                ])

                await callback.message.edit_text(
                    "🎯 <b>Risk Level</b>\n\n"
                    "Select your risk level:\n"
                    "• <b>Low:</b> Conservative approach\n"
                    "• <b>Medium:</b> Balanced approach\n"
                    "• <b>High:</b> Aggressive approach",
                    parse_mode="HTML",
                    reply_markup=risk_keyboard
                )

            elif action == "notifications":
                # Toggle notifications
                settings = await self.db.get_user_settings(user_id)
                new_value = not settings['notifications_enabled']

                await self.db.update_user_settings(user_id, {
                    "notifications_enabled": new_value
                })

                status = "enabled" if new_value else "disabled"
                await callback.answer(f"Notifications {status} ✅")

                # Refresh the settings menu
                await self._show_settings_menu(callback.message, user_id)

            elif action == "view_all":
                settings = await self.db.get_user_settings(user_id)

                all_settings_text = f"""📊 <b>All Settings</b>

💰 <b>Max Position Size:</b> ${settings['max_position_size']}
📉 <b>Max Daily Loss:</b> ${settings['max_daily_loss']}
⚡ <b>Max Leverage:</b> {settings['max_leverage']}x
🎯 <b>Risk Level:</b> {settings['risk_level'].title()}
🔔 <b>Notifications:</b> {'Enabled' if settings['notifications_enabled'] else 'Disabled'}

<i>These settings control your risk management and trading behavior.</i>"""

                back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="↩️ Back to Settings", callback_data="settings_back")]
                ])

                await callback.message.edit_text(
                    all_settings_text,
                    parse_mode="HTML",
                    reply_markup=back_keyboard
                )

            elif action.startswith("risk_"):
                risk_level = action.replace("risk_", "")
                await self.db.update_user_settings(user_id, {"risk_level": risk_level})

                await callback.answer(f"Risk level set to {risk_level.title()} ✅")
                await self._show_settings_menu(callback.message, user_id)

            elif action == "back":
                await self._show_settings_menu(callback.message, user_id)

            await callback.answer()

        except Exception as e:
            logger.error("Settings callback error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error processing request")

    async def _show_settings_menu(self, message: Message, user_id: int):
        """Helper method to show the settings menu"""
        try:
            settings = await self.db.get_user_settings(user_id)

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"💰 Max Position: ${settings['max_position_size']}",
                        callback_data="settings_max_position"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"📉 Max Daily Loss: ${settings['max_daily_loss']}",
                        callback_data="settings_max_loss"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"⚡ Max Leverage: {settings['max_leverage']}x",
                        callback_data="settings_max_leverage"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🎯 Risk Level: {settings['risk_level'].title()}",
                        callback_data="settings_risk_level"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🔔 Notifications: {'✅' if settings['notifications_enabled'] else '❌'}",
                        callback_data="settings_notifications"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📊 View All Settings",
                        callback_data="settings_view_all"
                    )
                ]
            ])

            settings_text = f"""⚙️ <b>Settings Menu</b>

<b>Current Settings:</b>
• Max Position Size: <code>${settings['max_position_size']}</code>
• Max Daily Loss: <code>${settings['max_daily_loss']}</code>
• Max Leverage: <code>{settings['max_leverage']}x</code>
• Risk Level: <code>{settings['risk_level'].title()}</code>
• Notifications: <code>{'Enabled' if settings['notifications_enabled'] else 'Disabled'}</code>

Click any setting below to modify it:"""

            await message.edit_text(settings_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Show settings menu error", user_id=user_id, error=str(e))

    async def process_max_position_size(self, message: Message, state: FSMContext):
        """Process max position size input"""
        user_id = message.from_user.id

        try:
            value = float(message.text.strip())

            if value <= 0:
                await message.reply("❌ Position size must be greater than 0. Please try again:")
                return

            if value > 100000:  # Reasonable upper limit
                await message.reply("❌ Position size too large (max $100,000). Please try again:")
                return

            await self.db.update_user_settings(user_id, {"max_position_size": str(value)})

            await message.reply(f"✅ Max position size updated to ${value}")
            await state.clear()

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a valid amount:")
        except Exception as e:
            logger.error("Process max position size error", user_id=user_id, error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    async def process_max_daily_loss(self, message: Message, state: FSMContext):
        """Process max daily loss input"""
        user_id = message.from_user.id

        try:
            value = float(message.text.strip())

            if value <= 0:
                await message.reply("❌ Daily loss limit must be greater than 0. Please try again:")
                return

            if value > 10000:  # Reasonable upper limit
                await message.reply("❌ Daily loss limit too high (max $10,000). Please try again:")
                return

            await self.db.update_user_settings(user_id, {"max_daily_loss": str(value)})

            await message.reply(f"✅ Max daily loss updated to ${value}")
            await state.clear()

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a valid amount:")
        except Exception as e:
            logger.error("Process max daily loss error", user_id=user_id, error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    async def process_max_leverage(self, message: Message, state: FSMContext):
        """Process max leverage input"""
        user_id = message.from_user.id

        try:
            value = int(message.text.strip())

            if value < 1 or value > 20:
                await message.reply("❌ Leverage must be between 1 and 20. Please try again:")
                return

            await self.db.update_user_settings(user_id, {"max_leverage": value})

            await message.reply(f"✅ Max leverage updated to {value}x")
            await state.clear()

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a valid leverage (1-20):")
        except Exception as e:
            logger.error("Process max leverage error", user_id=user_id, error=str(e))
            await message.reply("❌ Error updating setting. Please try again later.")
            await state.clear()

    async def handle_wallet(self, message: Message):
        """Handle /wallet command with wallet management menu"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Create inline keyboard for wallet menu
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="📋 View Wallet Info",
                        callback_data="wallet_info"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔐 Update API Keys",
                        callback_data="wallet_update_keys"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="💰 Check Balance",
                        callback_data="wallet_balance"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔍 Test Connection",
                        callback_data="wallet_test"
                    )
                ]
            ])

            # Mask wallet address for security
            wallet_addr = user_data.get("wallet_address") or "Not set"
            if wallet_addr != "Not set" and len(wallet_addr) > 10:
                masked_address = f"{wallet_addr[:6]}...{wallet_addr[-4:]}"
            else:
                masked_address = wallet_addr

            wallet_text = f"""👛 <b>Wallet Management</b>

<b>Current Wallet:</b>
• Address: <code>{masked_address}</code>
• Registration: <code>{user_data.get('created_at', 'Unknown')}</code>
• Status: <code>{'Active' if user_data.get('is_active') else 'Inactive'}</code>
• API Keys: <code>{'Configured' if user_data.get('encrypted_api_key') else 'Not Set'}</code>

Select an option below:"""

            await message.reply(wallet_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Wallet command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to load wallet information. Please try again later.")

    async def handle_wallet_callback(self, callback: CallbackQuery, state: FSMContext):
        """Handle wallet inline keyboard callbacks"""
        user_id = callback.from_user.id
        action = callback.data.replace("wallet_", "")

        try:
            if action == "info":
                # Show detailed wallet information
                user_data = await self.db.get_user(user_id)

                wallet_addr = user_data.get("wallet_address") or "Not set"
                if wallet_addr != "Not set" and len(wallet_addr) > 10:
                    masked_address = f"{wallet_addr[:6]}...{wallet_addr[-4:]}"
                else:
                    masked_address = wallet_addr

                info_text = f"""📋 <b>Wallet Information</b>

<b>Account Details:</b>
• Telegram ID: <code>{user_data.get('telegram_id')}</code>
• Username: <code>{user_data.get('username', 'Not set')}</code>
• Wallet Address: <code>{masked_address}</code>
• Registered: <code>{user_data.get('created_at')}</code>
• Last Login: <code>{user_data.get('last_login', 'Never')}</code>
• Status: <code>{'✅ Active' if user_data.get('is_active') else '❌ Inactive'}</code>

<b>API Configuration:</b>
• API Key: <code>{'✅ Configured' if user_data.get('encrypted_api_key') else '❌ Not Set'}</code>
• Secret Key: <code>{'✅ Configured' if user_data.get('encrypted_secret_key') else '❌ Not Set'}</code>
• Encryption: <code>{'✅ Active' if user_data.get('encryption_salt') else '❌ None'}</code>"""

                back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="↩️ Back to Wallet", callback_data="wallet_back")]
                ])

                await callback.message.edit_text(
                    info_text,
                    parse_mode="HTML",
                    reply_markup=back_keyboard
                )

            elif action == "update_keys":
                await state.set_state(WalletStates.waiting_for_new_api_key)
                await callback.message.edit_text(
                    "🔐 <b>Update API Keys</b>\n\n"
                    "⚠️ <b>Warning:</b> This will replace your current API keys.\n\n"
                    "Please enter your new Hyperliquid API key:\n"
                    "Example: 0x1234567890abcdef...",
                    parse_mode="HTML"
                )

            elif action == "balance":
                await callback.answer("🔄 Checking balance...")

                try:
                    # This would require integration with HyperliquidClient
                    # For now, show a placeholder message
                    await callback.message.edit_text(
                        "💰 <b>Account Balance</b>\n\n"
                        "⚠️ <b>Feature coming soon!</b>\n\n"
                        "Balance checking requires integration with your wallet.\n"
                        "Make sure your API keys are properly configured.\n\n"
                        "<i>This feature will show your real-time account balance and positions.</i>",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="↩️ Back to Wallet", callback_data="wallet_back")]
                        ])
                    )
                except Exception as e:
                    logger.error("Balance check error", user_id=user_id, error=str(e))
                    await callback.answer("❌ Unable to check balance")

            elif action == "test":
                await callback.answer("🔄 Testing connection...")

                # Test API connection
                try:
                    api_key = await self.db.get_user_api_key(user_id)
                    secret_key = await self.db.get_user_secret_key(user_id)

                    if not api_key or not secret_key:
                        await callback.message.edit_text(
                            "🔍 <b>Connection Test</b>\n\n"
                            "❌ <b>API keys not configured</b>\n\n"
                            "Please set up your API keys first using the 'Update API Keys' option.",
                            parse_mode="HTML",
                            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                                [InlineKeyboardButton(text="↩️ Back to Wallet", callback_data="wallet_back")]
                            ])
                        )
                    else:
                        # For now, just show that keys are configured
                        # Real implementation would test actual API connection
                        await callback.message.edit_text(
                            "🔍 <b>Connection Test</b>\n\n"
                            "✅ <b>API keys are configured</b>\n\n"
                            "Your encrypted API keys are stored securely.\n"
                            "Real-time connection testing will be available soon.\n\n"
                            "<i>This feature will test your actual Hyperliquid API connection.</i>",
                            parse_mode="HTML",
                            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                                [InlineKeyboardButton(text="↩️ Back to Wallet", callback_data="wallet_back")]
                            ])
                        )
                except Exception as e:
                    logger.error("Connection test error", user_id=user_id, error=str(e))
                    await callback.answer("❌ Connection test failed")

            elif action == "back":
                await self._show_wallet_menu(callback.message, user_id)

            await callback.answer()

        except Exception as e:
            logger.error("Wallet callback error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error processing request")

    async def _show_wallet_menu(self, message: Message, user_id: int):
        """Helper method to show the wallet menu"""
        try:
            user_data = await self.db.get_user(user_id)

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="📋 View Wallet Info",
                        callback_data="wallet_info"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔐 Update API Keys",
                        callback_data="wallet_update_keys"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="💰 Check Balance",
                        callback_data="wallet_balance"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔍 Test Connection",
                        callback_data="wallet_test"
                    )
                ]
            ])

            # Mask wallet address for security
            wallet_addr = user_data.get("wallet_address") or "Not set"
            if wallet_addr != "Not set" and len(wallet_addr) > 10:
                masked_address = f"{wallet_addr[:6]}...{wallet_addr[-4:]}"
            else:
                masked_address = wallet_addr

            wallet_text = f"""👛 <b>Wallet Management</b>

<b>Current Wallet:</b>
• Address: <code>{masked_address}</code>
• Registration: <code>{user_data.get('created_at', 'Unknown')}</code>
• Status: <code>{'Active' if user_data.get('is_active') else 'Inactive'}</code>
• API Keys: <code>{'Configured' if user_data.get('encrypted_api_key') else 'Not Set'}</code>

Select an option below:"""

            await message.edit_text(wallet_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Show wallet menu error", user_id=user_id, error=str(e))

    async def process_new_api_key(self, message: Message, state: FSMContext):
        """Process new API key input"""
        user_id = message.from_user.id

        try:
            api_key = message.text.strip()

            # Basic validation for API key format
            if not api_key.startswith('0x') or len(api_key) < 42:
                await message.reply("❌ Invalid API key format. Must start with '0x' and be at least 42 characters. Please try again:")
                return

            # Store API key in state for later use
            await state.update_data(new_api_key=api_key)
            await state.set_state(WalletStates.waiting_for_new_secret_key)

            await message.reply(
                "🔐 <b>New Secret Key</b>\n\n"
                "Now please enter your Hyperliquid secret key:\n"
                "Example: 0xabcdef1234567890...",
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Process new API key error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing API key. Please try again later.")
            await state.clear()

    async def process_new_secret_key(self, message: Message, state: FSMContext):
        """Process new secret key input"""
        user_id = message.from_user.id

        try:
            secret_key = message.text.strip()

            # Basic validation for secret key format
            if not secret_key.startswith('0x') or len(secret_key) < 42:
                await message.reply("❌ Invalid secret key format. Must start with '0x' and be at least 42 characters. Please try again:")
                return

            # Store secret key in state
            await state.update_data(new_secret_key=secret_key)
            await state.set_state(WalletStates.waiting_for_wallet_confirmation)

            # Show confirmation message
            confirmation_text = """🔐 <b>Confirm API Key Update</b>

⚠️ <b>Warning:</b> You are about to update your API keys.

<b>New Keys:</b>
• API Key: <code>0x***...{}</code>
• Secret Key: <code>0x***...{}</code>

<b>⚠️ This action will:</b>
• Replace your current API keys
• Re-encrypt all stored credentials
• Require you to re-configure trading settings

Type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:""".format(
                secret_key[-4:] if len(secret_key) > 4 else secret_key,
                secret_key[-4:] if len(secret_key) > 4 else secret_key
            )

            await message.reply(confirmation_text, parse_mode="HTML")

        except Exception as e:
            logger.error("Process new secret key error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing secret key. Please try again later.")
            await state.clear()

    async def process_wallet_confirmation(self, message: Message, state: FSMContext):
        """Process wallet update confirmation"""
        user_id = message.from_user.id

        try:
            confirmation = message.text.strip().upper()

            if confirmation == "CONFIRM":
                # Get stored keys from state
                state_data = await state.get_data()
                new_api_key = state_data.get("new_api_key")
                new_secret_key = state_data.get("new_secret_key")

                if not new_api_key or not new_secret_key:
                    await message.reply("❌ Error: Missing key data. Please start over with /wallet")
                    await state.clear()
                    return

                # Update API keys in database
                success = await self.db.update_user_api_keys(user_id, new_api_key, new_secret_key)

                if success:
                    await message.reply(
                        "✅ <b>API Keys Updated Successfully!</b>\n\n"
                        "Your new API keys have been encrypted and stored securely.\n"
                        "You can now use /wallet to test the connection.",
                        parse_mode="HTML"
                    )
                else:
                    await message.reply("❌ Failed to update API keys. Please try again later.")

            elif confirmation == "CANCEL":
                await message.reply("❌ API key update cancelled. Your current keys remain unchanged.")

            else:
                await message.reply("❌ Please type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:", parse_mode="HTML")
                return  # Don't clear state, wait for proper response

            await state.clear()

        except Exception as e:
            logger.error("Process wallet confirmation error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing confirmation. Please try again later.")
            await state.clear()

    async def handle_copytrade(self, message: Message):
        """Handle /copytrade command for leader setup and management"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Get current subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)

            # Create inline keyboard for copytrade menu
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="➕ Add New Leader",
                        callback_data="copytrade_add_leader"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📋 View Subscriptions",
                        callback_data="copytrade_view_subs"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔄 Manage Active Leaders",
                        callback_data="copytrade_manage"
                    )
                ]
            ])

            # Build status text
            active_subs = [sub for sub in subscriptions if sub.get("is_active")]
            total_subs = len(subscriptions)
            active_count = len(active_subs)

            copytrade_text = f"""📈 <b>Copy Trading Management</b>

<b>Current Status:</b>
• Total Leaders: <code>{total_subs}</code>
• Active: <code>{active_count}</code>
• Inactive: <code>{total_subs - active_count}</code>

<b>Account Settings:</b>
• API Keys: <code>{'✅ Configured' if user_data.get('encrypted_api_key') else '❌ Not Set'}</code>
• Wallet: <code>{'✅ Connected' if user_data.get('wallet_address') else '❌ Not Set'}</code>

Select an option below to manage your copy trading:"""

            await message.reply(copytrade_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Copytrade command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to load copy trading information. Please try again later.")

    async def handle_copytrade_callback(self, callback: CallbackQuery, state: FSMContext):
        """Handle copytrade inline keyboard callbacks"""
        user_id = callback.from_user.id
        action = callback.data.replace("copytrade_", "")

        try:
            if action == "add_leader":
                await state.set_state(LeaderSetupStates.waiting_for_address)
                await callback.message.edit_text(
                    "➕ <b>Add New Leader</b>\n\n"
                    "Please enter the Hyperliquid wallet address of the trader you want to copy:\n\n"
                    "Example: <code>0x1234567890abcdef1234567890abcdef12345678</code>\n\n"
                    "⚠️ <b>Important:</b> Make sure this is a verified trader address.",
                    parse_mode="HTML"
                )

            elif action == "view_subs":
                # Show current subscriptions
                subscriptions = await self.db.get_user_subscriptions(user_id)

                if not subscriptions:
                    await callback.message.edit_text(
                        "📋 <b>Your Subscriptions</b>\n\n"
                        "❌ <b>No leaders found</b>\n\n"
                        "You haven't subscribed to any leaders yet.\n"
                        "Use 'Add New Leader' to start copy trading.",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="↩️ Back to Copy Trading", callback_data="copytrade_back")]
                        ])
                    )
                else:
                    # Build subscriptions list
                    subs_text = "📋 <b>Your Subscriptions</b>\n\n"

                    for i, sub in enumerate(subscriptions, 1):
                        status = "🟢 Active" if sub.get("is_active") else "🔴 Inactive"
                        leader_addr = sub.get("leader_address", "Unknown")
                        masked_addr = f"{leader_addr[:6]}...{leader_addr[-4:]}" if len(leader_addr) > 10 else leader_addr
                        leader_name = sub.get("leader_name") or "Unknown"
                        copy_ratio = sub.get("copy_ratio", 0)

                        subs_text += f"""<b>{i}. {leader_name}</b>
• Address: <code>{masked_addr}</code>
• Copy Ratio: <code>{copy_ratio*100:.1f}%</code>
• Status: {status}
• Created: <code>{sub.get('created_at', 'Unknown')}</code>

"""

                    await callback.message.edit_text(
                        subs_text,
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="↩️ Back to Copy Trading", callback_data="copytrade_back")]
                        ])
                    )

            elif action == "manage":
                subscriptions = await self.db.get_user_subscriptions(user_id)

                if not subscriptions:
                    await callback.message.edit_text(
                        "🔄 <b>Manage Active Leaders</b>\n\n"
                        "❌ <b>No subscriptions found</b>\n\n"
                        "Add some leaders first to manage them.",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="↩️ Back to Copy Trading", callback_data="copytrade_back")]
                        ])
                    )
                else:
                    # Create management keyboard with individual leader controls
                    management_buttons = []

                    for sub in subscriptions[:5]:  # Limit to 5 for UI
                        leader_addr = sub.get("leader_address", "")
                        leader_name = sub.get("leader_name") or f"Leader {leader_addr[:6]}..."
                        status_icon = "🟢" if sub.get("is_active") else "🔴"

                        management_buttons.append([
                            InlineKeyboardButton(
                                text=f"{status_icon} {leader_name}",
                                callback_data=f"copytrade_leader_{leader_addr[:10]}"
                            )
                        ])

                    management_buttons.append([
                        InlineKeyboardButton(text="↩️ Back to Copy Trading", callback_data="copytrade_back")
                    ])

                    await callback.message.edit_text(
                        "🔄 <b>Manage Active Leaders</b>\n\n"
                        "Select a leader to modify their settings:\n\n"
                        "🟢 = Active subscription\n"
                        "🔴 = Inactive subscription",
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=management_buttons)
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
                    await self._show_leader_management(callback.message, user_id, selected_sub)
                else:
                    await callback.answer("❌ Leader not found")

            await callback.answer()

        except Exception as e:
            logger.error("Copytrade callback error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error processing request")

    async def _show_copytrade_menu(self, message: Message, user_id: int):
        """Helper method to show the copytrade menu"""
        try:
            user_data = await self.db.get_user(user_id)
            subscriptions = await self.db.get_user_subscriptions(user_id)

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="➕ Add New Leader",
                        callback_data="copytrade_add_leader"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📋 View Subscriptions",
                        callback_data="copytrade_view_subs"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔄 Manage Active Leaders",
                        callback_data="copytrade_manage"
                    )
                ]
            ])

            active_subs = [sub for sub in subscriptions if sub.get("is_active")]
            total_subs = len(subscriptions)
            active_count = len(active_subs)

            copytrade_text = f"""📈 <b>Copy Trading Management</b>

<b>Current Status:</b>
• Total Leaders: <code>{total_subs}</code>
• Active: <code>{active_count}</code>
• Inactive: <code>{total_subs - active_count}</code>

<b>Account Settings:</b>
• API Keys: <code>{'✅ Configured' if user_data.get('encrypted_api_key') else '❌ Not Set'}</code>
• Wallet: <code>{'✅ Connected' if user_data.get('wallet_address') else '❌ Not Set'}</code>

Select an option below to manage your copy trading:"""

            await message.edit_text(copytrade_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Show copytrade menu error", user_id=user_id, error=str(e))

    async def _show_leader_management(self, message: Message, user_id: int, subscription: dict):
        """Show management options for a specific leader"""
        try:
            leader_addr = subscription.get("leader_address", "")
            leader_name = subscription.get("leader_name") or "Unknown"
            copy_ratio = subscription.get("copy_ratio", 0)
            is_active = subscription.get("is_active", False)

            masked_addr = f"{leader_addr[:6]}...{leader_addr[-4:]}" if len(leader_addr) > 10 else leader_addr

            # Create management buttons
            status_button_text = "⏸️ Pause" if is_active else "▶️ Resume"
            status_callback = f"copytrade_toggle_{leader_addr[:10]}"

            management_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=status_button_text,
                        callback_data=status_callback
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="📊 Edit Copy Ratio",
                        callback_data=f"copytrade_ratio_{leader_addr[:10]}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🗑️ Remove Leader",
                        callback_data=f"copytrade_remove_{leader_addr[:10]}"
                    )
                ],
                [
                    InlineKeyboardButton(text="↩️ Back to Management", callback_data="copytrade_manage")
                ]
            ])

            leader_text = f"""👤 <b>Leader Management</b>

<b>Leader Details:</b>
• Name: <code>{leader_name}</code>
• Address: <code>{masked_addr}</code>
• Copy Ratio: <code>{copy_ratio*100:.1f}%</code>
• Status: <code>{'🟢 Active' if is_active else '🔴 Inactive'}</code>
• Created: <code>{subscription.get('created_at', 'Unknown')}</code>

Select an action:"""

            await message.edit_text(leader_text, parse_mode="HTML", reply_markup=management_keyboard)

        except Exception as e:
            logger.error("Show leader management error", user_id=user_id, error=str(e))

    async def process_leader_address(self, message: Message, state: FSMContext):
        """Process leader address input"""
        user_id = message.from_user.id

        try:
            address = message.text.strip()

            # Basic validation for Ethereum address format
            if not address.startswith('0x') or len(address) != 42:
                await message.reply("❌ Invalid address format. Must be a valid Ethereum address (0x...). Please try again:")
                return

            # Check if user is already subscribed to this leader
            subscriptions = await self.db.get_user_subscriptions(user_id)
            for sub in subscriptions:
                if sub.get("leader_address", "").lower() == address.lower():
                    await message.reply("❌ You are already subscribed to this leader. Please enter a different address:")
                    return

            # Store address in state and move to ratio input
            await state.update_data(leader_address=address)
            await state.set_state(LeaderSetupStates.waiting_for_ratio)

            await message.reply(
                "📊 <b>Copy Ratio</b>\n\n"
                f"Leader address: <code>{address[:6]}...{address[-4:]}</code>\n\n"
                "Please enter your copy ratio as a percentage (1-100):\n\n"
                "Examples:\n"
                "• <code>10</code> = Copy 10% of leader's position size\n"
                "• <code>50</code> = Copy 50% of leader's position size\n"
                "• <code>100</code> = Copy 100% of leader's position size",
                parse_mode="HTML"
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
                await message.reply("❌ Copy ratio must be between 1 and 100 percent. Please try again:")
                return

            # Convert to decimal (0.01 to 1.0)
            copy_ratio = ratio_pct / 100.0

            # Store ratio in state and move to confirmation
            await state.update_data(copy_ratio=copy_ratio, copy_ratio_pct=ratio_pct)
            await state.set_state(LeaderSetupStates.waiting_for_confirmation)

            # Get stored address for confirmation
            state_data = await state.get_data()
            leader_address = state_data.get("leader_address")

            confirmation_text = f"""✅ <b>Confirm Leader Subscription</b>

<b>Leader Details:</b>
• Address: <code>{leader_address[:6]}...{leader_address[-4:]}</code>
• Copy Ratio: <code>{ratio_pct:.1f}%</code>

<b>⚠️ This will:</b>
• Create a new subscription to this leader
• Start copying their trades automatically
• Use your configured risk settings

Type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:"""

            await message.reply(confirmation_text, parse_mode="HTML")

        except ValueError:
            await message.reply("❌ Invalid number format. Please enter a number between 1 and 100:")
        except Exception as e:
            logger.error("Process copy ratio error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing ratio. Please try again later.")
            await state.clear()

    async def process_leader_confirmation(self, message: Message, state: FSMContext):
        """Process leader subscription confirmation"""
        user_id = message.from_user.id

        try:
            confirmation = message.text.strip().upper()

            if confirmation == "CONFIRM":
                # Get stored data from state
                state_data = await state.get_data()
                leader_address = state_data.get("leader_address")
                copy_ratio = state_data.get("copy_ratio")

                if not leader_address or not copy_ratio:
                    await message.reply("❌ Error: Missing subscription data. Please start over with /copytrade")
                    await state.clear()
                    return

                # Create leader if doesn't exist
                leader_name = f"Trader {leader_address[:8]}..."
                await self.db.create_leader(leader_address, leader_name)

                # Create subscription
                success = await self.db.create_subscription(user_id, leader_address, copy_ratio)

                if success:
                    await message.reply(
                        "✅ <b>Leader Subscription Created!</b>\n\n"
                        f"You are now subscribed to <code>{leader_address[:6]}...{leader_address[-4:]}</code>\n"
                        f"Copy ratio: <code>{copy_ratio*100:.1f}%</code>\n\n"
                        "Use /copy_start to begin copy trading!",
                        parse_mode="HTML"
                    )
                else:
                    await message.reply("❌ Failed to create subscription. Please try again later.")

            elif confirmation == "CANCEL":
                await message.reply("❌ Leader subscription cancelled.")

            else:
                await message.reply("❌ Please type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:", parse_mode="HTML")
                return  # Don't clear state, wait for proper response

            await state.clear()

        except Exception as e:
            logger.error("Process leader confirmation error", user_id=user_id, error=str(e))
            await message.reply("❌ Error processing confirmation. Please try again later.")
            await state.clear()

    async def handle_copy_start(self, message: Message):
        """Handle /copy_start command to activate copy trading"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Check if API keys are configured
            if not user_data.get('encrypted_api_key') or not user_data.get('encrypted_secret_key'):
                await message.reply(
                    "❌ <b>API Keys Required</b>\n\n"
                    "You need to configure your Hyperliquid API keys before starting copy trading.\n"
                    "Use /wallet to set up your API keys.",
                    parse_mode="HTML"
                )
                return

            # Get user subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)

            if not subscriptions:
                await message.reply(
                    "❌ <b>No Leaders Found</b>\n\n"
                    "You haven't subscribed to any leaders yet.\n"
                    "Use /copytrade to add leaders to follow.",
                    parse_mode="HTML"
                )
                return

            # Count active and inactive subscriptions
            active_subs = [sub for sub in subscriptions if sub.get("is_active")]
            inactive_subs = [sub for sub in subscriptions if not sub.get("is_active")]

            if not inactive_subs:
                await message.reply(
                    "✅ <b>Copy Trading Already Active</b>\n\n"
                    f"All {len(active_subs)} of your subscriptions are already active.\n\n"
                    "<b>Active Leaders:</b>\n" +
                    "\n".join([f"• {sub.get('leader_name', 'Unknown')} ({sub.get('copy_ratio', 0)*100:.1f}%)"
                              for sub in active_subs[:5]]) +
                    ("\n• ..." if len(active_subs) > 5 else "") +
                    "\n\nUse /copytrade to manage your subscriptions.",
                    parse_mode="HTML"
                )
                return

            # Activate all inactive subscriptions
            activated_count = 0
            for sub in inactive_subs:
                try:
                    success = await self.db.toggle_subscription_status(sub.get("id"), True)
                    if success:
                        activated_count += 1
                except Exception as e:
                    logger.error("Failed to activate subscription", sub_id=sub.get("id"), error=str(e))

            # Build response message
            if activated_count > 0:
                success_text = f"✅ <b>Copy Trading Started!</b>\n\n"
                success_text += f"Activated {activated_count} subscription{'s' if activated_count != 1 else ''}.\n\n"

                success_text += "<b>Now Active:</b>\n"
                all_active = [sub for sub in subscriptions if sub.get("is_active")] + inactive_subs[:activated_count]
                for sub in all_active[:5]:
                    leader_name = sub.get('leader_name', 'Unknown')
                    copy_ratio = sub.get('copy_ratio', 0) * 100
                    success_text += f"• {leader_name} ({copy_ratio:.1f}%)\n"

                if len(all_active) > 5:
                    success_text += f"• ... and {len(all_active) - 5} more\n"

                success_text += f"\n🔄 <b>Status:</b> Copy trading is now active for {len(all_active)} leader{'s' if len(all_active) != 1 else ''}."

                await message.reply(success_text, parse_mode="HTML")
            else:
                await message.reply("❌ Failed to activate any subscriptions. Please try again later.")

        except Exception as e:
            logger.error("Copy start command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to start copy trading. Please try again later.")

    async def handle_copy_stop(self, message: Message):
        """Handle /copy_stop command to deactivate copy trading"""
        user_id = message.from_user.id

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Get user subscriptions
            subscriptions = await self.db.get_user_subscriptions(user_id)

            if not subscriptions:
                await message.reply(
                    "❌ <b>No Subscriptions Found</b>\n\n"
                    "You don't have any leader subscriptions.\n"
                    "Use /copytrade to add leaders to follow.",
                    parse_mode="HTML"
                )
                return

            # Count active and inactive subscriptions
            active_subs = [sub for sub in subscriptions if sub.get("is_active")]
            inactive_subs = [sub for sub in subscriptions if not sub.get("is_active")]

            if not active_subs:
                await message.reply(
                    "⏸️ <b>Copy Trading Already Stopped</b>\n\n"
                    f"All {len(inactive_subs)} of your subscriptions are already inactive.\n\n"
                    "Use /copy_start to resume copy trading or /copytrade to manage subscriptions.",
                    parse_mode="HTML"
                )
                return

            # Deactivate all active subscriptions
            deactivated_count = 0
            for sub in active_subs:
                try:
                    success = await self.db.toggle_subscription_status(sub.get("id"), False)
                    if success:
                        deactivated_count += 1
                except Exception as e:
                    logger.error("Failed to deactivate subscription", sub_id=sub.get("id"), error=str(e))

            # Build response message
            if deactivated_count > 0:
                stop_text = f"⏸️ <b>Copy Trading Stopped!</b>\n\n"
                stop_text += f"Deactivated {deactivated_count} subscription{'s' if deactivated_count != 1 else ''}.\n\n"

                stop_text += "<b>Stopped Leaders:</b>\n"
                for sub in active_subs[:5]:
                    leader_name = sub.get('leader_name', 'Unknown')
                    copy_ratio = sub.get('copy_ratio', 0) * 100
                    stop_text += f"• {leader_name} ({copy_ratio:.1f}%)\n"

                if len(active_subs) > 5:
                    stop_text += f"• ... and {len(active_subs) - 5} more\n"

                stop_text += f"\n⏸️ <b>Status:</b> Copy trading is now stopped for all leaders.\n"
                stop_text += f"💡 Use /copy_start to resume when ready."

                await message.reply(stop_text, parse_mode="HTML")
            else:
                await message.reply("❌ Failed to stop any subscriptions. Please try again later.")

        except Exception as e:
            logger.error("Copy stop command error", user_id=user_id, error=str(e))
            await message.reply("❌ Unable to stop copy trading. Please try again later.")

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router
