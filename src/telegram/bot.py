"""
Real Telegram bot implementation with full command handling.
"""

import asyncio
from typing import Dict, Any
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
import structlog
from .handlers import CommandHandlers

logger = structlog.get_logger()


class TelegramBot:
    """
    Real Telegram bot with full command handling and user registration.
    """

    def __init__(self, token: str, database_manager):
        self.token = token
        self.db = database_manager
        self.bot = None
        self.dp = None
        self.running = False
        self.handlers = None

        # Only initialize bot if token is valid format
        if (
            self.token != "dummy_token"
            and ":" in self.token
            and len(self.token.split(":")) == 2
        ):
            try:
                self.bot = Bot(token=token)
                self.dp = Dispatcher(storage=MemoryStorage())
                self.handlers = CommandHandlers(database_manager)

                # Include handlers router
                self.dp.include_router(self.handlers.get_router())

                logger.info(
                    "Real Telegram bot initialized", token_preview=f"{token[:10]}..."
                )

            except Exception as e:
                logger.warning(
                    "Bot initialization failed, falling back to dummy mode",
                    error=str(e),
                )
                self.bot = None
                self.dp = None

    async def start(self):
        """Start the telegram bot"""
        logger.info("Starting Telegram bot", mode="real" if self.bot else "dummy")
        self.running = True

        if self.bot and self.dp:
            # Start real bot with polling
            try:
                logger.info("Starting bot polling...")
                await self.dp.start_polling(self.bot, skip_updates=True)

            except Exception as e:
                logger.error("Bot polling failed", error=str(e))
                # Fall back to dummy mode
                await self._dummy_mode()
        else:
            # Run in dummy mode
            await self._dummy_mode()

    async def _dummy_mode(self):
        """Run bot in dummy mode for testing"""
        logger.info("Bot running in dummy mode")

        while self.running:
            await asyncio.sleep(5)
            logger.debug("Bot dummy heartbeat")

    async def stop(self):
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
            logger.debug("Notification not sent - bot in dummy mode", user_id=user_id)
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
            logger.debug(
                "Broadcast not sent - bot in dummy mode", user_count=len(user_ids)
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
            "real_mode": self.bot is not None,
            "token_set": bool(self.token and self.token != "dummy_token"),
            "handlers_loaded": self.handlers is not None,
        }
