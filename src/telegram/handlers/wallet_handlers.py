"""
Wallet management handlers for Telegram bot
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

from ..ui.states import WalletStates
from ..ui.keyboards import MessageFormatter
from ..core.decorators import standard_handler, require_registration

logger = structlog.get_logger()


class WalletHandlers:
    """Wallet management command handlers"""

    def __init__(self, database_manager):
        self.db = database_manager
        self.router = Router()
        self._setup_handlers()

    def _setup_handlers(self):
        """Setup wallet command handlers"""
        # Wallet command
        self.router.message.register(self.handle_wallet, Command("wallet"))

        # Wallet callback handlers
        self.router.callback_query.register(
            self.handle_wallet_callback, lambda c: c.data.startswith("wallet_")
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

    @require_registration(context_name="wallet management")
    async def handle_wallet(self, message: Message, state: FSMContext):
        """Handle /wallet command with wallet management menu"""
        user_id = message.from_user.id

        # Clear any existing FSM state first
        await state.clear()

        try:
            # Check if user is registered
            user_data = await self.db.get_user(user_id)
            if not user_data:
                await message.reply("❌ Please register first using /register")
                return

            # Create inline keyboard for wallet menu with hub navigation
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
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
                    [
                        InlineKeyboardButton(
                            text="← Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            # Mask wallet address for security
            wallet_addr = user_data.get("wallet_address") or "Not set"
            if wallet_addr != "Not set" and len(wallet_addr) > 10:
                masked_address = f"{wallet_addr[:6]}...{wallet_addr[-4:]}"
            else:
                masked_address = wallet_addr

            wallet_text = f"""💰 <b>Wallet Management</b>

Manage your Hyperliquid wallet and API credentials.

<b>Wallet Information:</b>
• Address: <code>{masked_address}</code>
• Registration: <code>{user_data.get("created_at", "Unknown")}</code>
• Status: <code>{"Active" if user_data.get("is_active") else "Inactive"}</code>
• API Keys: <code>{"Configured" if user_data.get("encrypted_api_key") else "Not Configured"}</code>

Select an option below:"""

            await message.reply(wallet_text, parse_mode="HTML", reply_markup=keyboard)

        except Exception as e:
            logger.error("Wallet command error", user_id=user_id, error=str(e))
            await message.reply(
                "❌ Unable to load wallet information. Please try again later."
            )

    @standard_handler(requires_registration=True, context_name="wallet management")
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
• Telegram ID: <code>{user_data.get("telegram_id")}</code>
• Username: <code>{user_data.get("username", "Not set")}</code>
• Wallet Address: <code>{masked_address}</code>
• Registered: <code>{user_data.get("created_at")}</code>
• Last Login: <code>{user_data.get("last_login", "Never")}</code>
• Status: <code>{"✅ Active" if user_data.get("is_active") else "❌ Inactive"}</code>

<b>API Configuration:</b>
• API Key: <code>{"✅ Configured" if user_data.get("encrypted_api_key") else "❌ Not Set"}</code>
• Secret Key: <code>{"✅ Configured" if user_data.get("encrypted_secret_key") else "❌ Not Set"}</code>
• Encryption: <code>{"✅ Active" if user_data.get("encryption_salt") else "❌ None"}</code>"""

                back_keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="← Back to Wallet", callback_data="wallet_back"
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
                    info_text, parse_mode="HTML", reply_markup=back_keyboard
                )

            elif action == "update_keys":
                await state.set_state(WalletStates.waiting_for_new_api_key)

                # Create keyboard with cancel option
                cancel_keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="Cancel", callback_data="wallet_cancel_update"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Wallet", callback_data="wallet_back"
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
                    "🔐 <b>Update API Keys</b>\n\n"
                    "Replace your current API keys with new credentials.\n\n"
                    "⚠️ <b>Warning:</b> This will overwrite existing keys.\n\n"
                    "Please enter your new Hyperliquid API key:\n"
                    "• Format: Can include or omit '0x' prefix\n"
                    "• Example: 1234567890abcdef... or 0x1234567890abcdef...\n\n"
                    "Use the buttons below to cancel if needed.",
                    parse_mode="HTML",
                    reply_markup=cancel_keyboard,
                )

            elif action == "balance":
                await callback.answer("🔄 Checking balance...")

                try:
                    # This would require integration with HyperliquidClient
                    # For now, show a placeholder message
                    back_keyboard = InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="← Back to Wallet", callback_data="wallet_back"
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
                        MessageFormatter.coming_soon_message(
                            "💰 <b>Account Balance</b>",
                            "Balance checking requires integration with your wallet.\n"
                            "Make sure your API keys are properly configured.",
                            "This feature will show your real-time account balance and positions.",
                        ),
                        parse_mode="HTML",
                        reply_markup=back_keyboard,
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

                    back_keyboard = InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="← Back to Wallet", callback_data="wallet_back"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="← Main Menu", callback_data="hub_main"
                                )
                            ],
                        ]
                    )

                    if not api_key or not secret_key:
                        await callback.message.edit_text(
                            "🔍 <b>Connection Test</b>\n\n"
                            "Test connectivity with Hyperliquid trading API.\n\n"
                            "❌ <b>API Keys Not Configured</b>\n\n"
                            "Configure your API keys first using 'Update API Keys'.",
                            parse_mode="HTML",
                            reply_markup=back_keyboard,
                        )
                    else:
                        # For now, just show that keys are configured
                        # Real implementation would test actual API connection
                        await callback.message.edit_text(
                            "🔍 <b>Connection Test</b>\n\n"
                            "✅ <b>API Keys Configured</b>\n\n"
                            "Your encrypted API keys are stored securely.\n\n"
                            + MessageFormatter.coming_soon_message(
                                "",
                                "Real-time connection testing requires additional API integration.",
                                "This feature will test connectivity with Hyperliquid trading API.",
                            ),
                            parse_mode="HTML",
                            reply_markup=back_keyboard,
                        )
                except Exception as e:
                    logger.error("Connection test error", user_id=user_id, error=str(e))
                    await callback.answer("❌ Connection test failed")

            elif action == "back":
                await self._show_wallet_menu(callback.message, user_id)

            elif action == "cancel_update":
                await state.clear()
                await callback.answer("API key update cancelled")
                await self._show_wallet_menu(callback.message, user_id)

            elif action == "confirm_keys":
                # Handle inline confirmation of API key update
                try:
                    # Get stored keys from state
                    state_data = await state.get_data()
                    new_api_key = state_data.get("new_api_key")
                    new_secret_key = state_data.get("new_secret_key")

                    if not new_api_key or not new_secret_key:
                        await callback.answer("❌ Error: Missing key data")
                        await self._show_wallet_menu(callback.message, user_id)
                        await state.clear()
                        return

                    # Update API keys in database
                    success = await self.db.update_user_api_keys(
                        user_id, new_api_key, new_secret_key
                    )

                    if success:
                        # Show success message and return to wallet menu
                        back_keyboard = InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text="← Back to Wallet",
                                        callback_data="wallet_back",
                                    )
                                ]
                            ]
                        )

                        await callback.message.edit_text(
                            "✅ <b>API Keys Updated Successfully</b>\n\n"
                            "Your new API keys have been encrypted and stored securely.\n\n"
                            "You can now:\n"
                            "• Test connection using 'Test Connection'\n"
                            "• Check your account balance\n"
                            "• Start copy trading operations\n\n"
                            "All credentials are encrypted with enterprise-grade security.",
                            parse_mode="HTML",
                            reply_markup=back_keyboard,
                        )
                        await callback.answer("✅ API keys updated successfully!")
                    else:
                        await callback.answer("❌ Failed to update API keys")
                        await self._show_wallet_menu(callback.message, user_id)

                    await state.clear()

                except Exception as e:
                    logger.error("Confirm keys error", user_id=user_id, error=str(e))
                    await callback.answer("❌ Error updating keys")
                    await state.clear()

            await callback.answer()

        except Exception as e:
            logger.error("Wallet callback error", user_id=user_id, error=str(e))
            await callback.answer("❌ Error processing request")

    async def _show_wallet_menu(self, message: Message, user_id: int):
        """Helper method to show the wallet menu"""
        try:
            user_data = await self.db.get_user(user_id)

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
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
                    [
                        InlineKeyboardButton(
                            text="← Main Menu", callback_data="hub_main"
                        )
                    ],
                ]
            )

            # Mask wallet address for security
            wallet_addr = user_data.get("wallet_address") or "Not set"
            if wallet_addr != "Not set" and len(wallet_addr) > 10:
                masked_address = f"{wallet_addr[:6]}...{wallet_addr[-4:]}"
            else:
                masked_address = wallet_addr

            wallet_text = f"""💰 <b>Wallet Management</b>

Manage your Hyperliquid wallet and API credentials.

<b>Wallet Information:</b>
• Address: <code>{masked_address}</code>
• Registration: <code>{user_data.get("created_at", "Unknown")}</code>
• Status: <code>{"Active" if user_data.get("is_active") else "Inactive"}</code>
• API Keys: <code>{"Configured" if user_data.get("encrypted_api_key") else "Not Configured"}</code>

Select an option below:"""

            await message.edit_text(
                wallet_text, parse_mode="HTML", reply_markup=keyboard
            )

        except Exception as e:
            logger.error("Show wallet menu error", user_id=user_id, error=str(e))

    async def process_new_api_key(self, message: Message, state: FSMContext):
        """Process new API key input"""
        user_id = message.from_user.id

        try:
            api_key = message.text.strip()

            # SECURITY: Delete the user's message containing the API key immediately
            try:
                await message.delete()
                logger.info("Successfully deleted API key message", user_id=user_id)
            except Exception as e:
                logger.error(
                    "SECURITY ALERT: Failed to delete API key message",
                    user_id=user_id,
                    error=str(e),
                )
                # If we can't delete the message, we must not process the key
                await message.reply(
                    "❌ <b>Security Error</b>\n\n"
                    "Unable to securely delete your message. "
                    "Please delete your message manually and try again.",
                    parse_mode="HTML",
                )
                await state.clear()
                return

            # Auto-prepend 0x if not present
            if not api_key.startswith("0x"):
                api_key = "0x" + api_key

            # Basic validation for API key format (must be at least 42 chars with 0x)
            if len(api_key) < 42:
                # Create keyboard with cancel option
                cancel_keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="❌ Cancel", callback_data="wallet_cancel_update"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Wallet", callback_data="wallet_back"
                            )
                        ],
                    ]
                )

                # Send new message to user instead of replying to deleted message
                await message.bot.send_message(
                    chat_id=user_id,
                    text="❌ <b>Invalid API Key Format</b>\n\n"
                    "Please enter a valid Hyperliquid API key:\n"
                    "• Can start with or without '0x' (we'll add it automatically)\n"
                    "• Must be at least 40 hex characters long\n"
                    "• Example: 1234567890abcdef... or 0x1234567890abcdef...\n\n"
                    "Please try again:",
                    parse_mode="HTML",
                    reply_markup=cancel_keyboard,
                )
                return

            # Store API key in state for later use
            await state.update_data(new_api_key=api_key)
            await state.set_state(WalletStates.waiting_for_new_secret_key)

            # Create keyboard with cancel option
            cancel_keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="❌ Cancel", callback_data="wallet_cancel_update"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Back to Wallet", callback_data="wallet_back"
                        )
                    ],
                ]
            )

            # Send new message to user instead of replying to deleted message
            await message.bot.send_message(
                chat_id=user_id,
                text="🔐 <b>Secret Key Required</b>\n\n"
                f"✅ API Key: <code>0x***...{api_key[-4:]}</code>\n"
                "🔒 <i>Your API key message was securely deleted</i>\n\n"
                "Now please enter your Hyperliquid secret key:\n"
                "• Can start with or without '0x' (we'll add it automatically)\n"
                "• Example: abcdef1234567890... or 0xabcdef1234567890...\n\n"
                "Or use the buttons below to cancel:",
                parse_mode="HTML",
                reply_markup=cancel_keyboard,
            )

        except Exception as e:
            logger.error("Process new API key error", user_id=user_id, error=str(e))
            # Send error message using bot instance from message context
            try:
                await message.bot.send_message(
                    chat_id=user_id,
                    text="❌ <b>Error Processing API Key</b>\n\n"
                    "An unexpected error occurred. Please try again later.",
                    parse_mode="HTML",
                )
            except Exception as send_error:
                logger.error(
                    "Failed to send error message",
                    user_id=user_id,
                    error=str(send_error),
                )
            await state.clear()

    async def process_new_secret_key(self, message: Message, state: FSMContext):
        """Process new secret key input"""
        user_id = message.from_user.id

        try:
            secret_key = message.text.strip()

            # SECURITY: Delete the user's message containing the secret key immediately
            try:
                await message.delete()
                logger.info("Successfully deleted secret key message", user_id=user_id)
            except Exception as e:
                logger.error(
                    "SECURITY ALERT: Failed to delete secret key message",
                    user_id=user_id,
                    error=str(e),
                )
                # If we can't delete the message, we must not process the key
                await message.reply(
                    "❌ <b>Security Error</b>\n\n"
                    "Unable to securely delete your message. "
                    "Please delete your message manually and try again.",
                    parse_mode="HTML",
                )
                await state.clear()
                return

            # Auto-prepend 0x if not present
            if not secret_key.startswith("0x"):
                secret_key = "0x" + secret_key

            # Basic validation for secret key format (must be at least 42 chars with 0x)
            if len(secret_key) < 42:
                # Get API key from state for display
                state_data = await state.get_data()
                api_key = state_data.get("new_api_key", "")

                # Create keyboard with cancel option
                cancel_keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="❌ Cancel", callback_data="wallet_cancel_update"
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="← Back to Wallet", callback_data="wallet_back"
                            )
                        ],
                    ]
                )

                # Send new message to user instead of replying to deleted message
                await message.bot.send_message(
                    chat_id=user_id,
                    text="❌ <b>Invalid Secret Key Format</b>\n\n"
                    f"✅ API Key: <code>0x***...{api_key[-4:] if len(api_key) > 4 else api_key}</code>\n\n"
                    "Please enter a valid Hyperliquid secret key:\n"
                    "• Can start with or without '0x' (we'll add it automatically)\n"
                    "• Must be at least 40 hex characters long\n"
                    "• Example: abcdef1234567890... or 0xabcdef1234567890...\n\n"
                    "Please try again:",
                    parse_mode="HTML",
                    reply_markup=cancel_keyboard,
                )
                return

            # Store secret key in state
            await state.update_data(new_secret_key=secret_key)

            # Get API key from state for display
            state_data = await state.get_data()
            api_key = state_data.get("new_api_key", "")

            # Create inline confirmation keyboard
            confirm_keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="✅ CONFIRM UPDATE",
                            callback_data="wallet_confirm_keys",
                        ),
                        InlineKeyboardButton(
                            text="❌ Cancel", callback_data="wallet_cancel_update"
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            text="← Back to Wallet", callback_data="wallet_back"
                        )
                    ],
                ]
            )

            confirmation_text = f"""🔐 <b>Confirm API Key Update</b>

⚠️ <b>Warning:</b> You are about to update your API keys.

<b>New Keys:</b>
• API Key: <code>0x***...{api_key[-4:] if len(api_key) > 4 else api_key}</code>
• Secret Key: <code>0x***...{secret_key[-4:] if len(secret_key) > 4 else secret_key}</code>

🔒 <i>Your sensitive messages have been securely deleted from chat</i>

<b>⚠️ This action will:</b>
• Replace your current API keys
• Re-encrypt all stored credentials
• Require you to re-configure trading settings

Click <b>CONFIRM UPDATE</b> to proceed or <b>Cancel</b> to abort:"""

            # Send new message to user instead of replying to deleted message
            await message.bot.send_message(
                chat_id=user_id,
                text=confirmation_text,
                parse_mode="HTML",
                reply_markup=confirm_keyboard,
            )

        except Exception as e:
            logger.error("Process new secret key error", user_id=user_id, error=str(e))
            # Send error message using bot instance from message context
            try:
                await message.bot.send_message(
                    chat_id=user_id,
                    text="❌ <b>Error Processing Secret Key</b>\n\n"
                    "An unexpected error occurred. Please try again later.",
                    parse_mode="HTML",
                )
            except Exception as send_error:
                logger.error(
                    "Failed to send error message",
                    user_id=user_id,
                    error=str(send_error),
                )
            await state.clear()

    def get_router(self) -> Router:
        """Get the configured router"""
        return self.router
