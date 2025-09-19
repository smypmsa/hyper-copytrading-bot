"""
Real Telegram bot implementation with full command handling.
"""

import asyncio
from typing import Any, Dict

import structlog
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from .main_handlers import MainHandlers

logger = structlog.get_logger()


class TelegramBot:
    """
    Real Telegram bot with full command handling and user registration.
    """

    def __init__(self, token: str, database_manager) -> None:
        self.token = token
        self.db = database_manager
        self.bot = None
        self.dp = None
        self.running = False
        self.handlers = None

        # Validate token format
        if not token or ":" not in token or len(token.split(":")) != 2:
            raise ValueError(
                "Invalid Telegram bot token format. Expected format: 'bot_id:token'"
            )

        try:
            self.bot = Bot(token=token)
            self.dp = Dispatcher(storage=MemoryStorage())
            self.handlers = MainHandlers(database_manager)

            # Include handlers router
            self.dp.include_router(self.handlers.get_router())

            logger.info("Telegram bot initialized successfully")

        except Exception as e:
            logger.error("Bot initialization failed", error=str(e))
            raise RuntimeError(f"Failed to initialize Telegram bot: {e}") from e

    async def start(self) -> None:
        """Start the telegram bot"""
        logger.info("Starting Telegram bot")
        self.running = True

        if not self.bot or not self.dp:
            raise RuntimeError("Telegram bot not properly initialized")

        try:
            logger.info("Starting bot polling...")
            await self.dp.start_polling(self.bot, skip_updates=True)

        except Exception as e:
            logger.error("Bot polling failed", error=str(e))
            raise RuntimeError(f"Failed to start Telegram bot: {e}") from e

    async def stop(self) -> None:
        """Stop the bot"""
        logger.info("Stopping Telegram bot")
        self.running = False

        if self.bot:
            try:
                await self.bot.session.close()
            except Exception as e:
                logger.error("Error closing bot session", error=str(e))

    async def send_notification(
        self, user_id: int, message: str, parse_mode: str = "Markdown"
    ) -> bool:
        """Send notification to user"""
        if not self.bot:
            logger.error(
                "Cannot send notification - bot not initialized", user_id=user_id
            )
            return False

        try:
            await self.bot.send_message(
                chat_id=user_id, text=message, parse_mode=parse_mode
            )
            logger.info("Notification sent", user_id=user_id)
            return True

        except Exception as e:
            logger.error("Failed to send notification", user_id=user_id, error=str(e))
            return False

    async def broadcast_message(
        self, user_ids: list, message: str, parse_mode: str = "Markdown"
    ) -> int:
        """Broadcast message to multiple users"""
        if not self.bot:
            logger.error(
                "Cannot broadcast message - bot not initialized",
                user_count=len(user_ids),
            )
            return 0

        sent_count = 0
        for user_id in user_ids:
            success = await self.send_notification(user_id, message, parse_mode)
            if success:
                sent_count += 1

            # Small delay to avoid rate limiting
            await asyncio.sleep(0.1)

        logger.info("Broadcast completed", sent=sent_count, total=len(user_ids))
        return sent_count

    def is_active(self) -> bool:
        """Check if bot is running"""
        return self.running and self.bot is not None

    def get_bot_info(self) -> Dict[str, Any]:
        """Get bot information"""
        return {
            "running": self.running,
            "initialized": self.bot is not None,
            "token_set": bool(self.token),
            "handlers_loaded": self.handlers is not None,
        }
