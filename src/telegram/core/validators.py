"""
Common validation utilities for Telegram handlers.

This module provides reusable validation functions to eliminate
code duplication across different handler classes.
"""

from typing import Any, Dict, List, Optional, Union

import structlog
from aiogram.types import CallbackQuery, Message

from ..core.response_manager import ResponseManager

logger = structlog.get_logger()


class ValidationError(Exception):
    """Custom exception for validation failures."""
    pass


class UserValidator:
    """Validator for user-related operations."""

    def __init__(self, database_manager: Any) -> None:
        self.db = database_manager

    async def require_registration(
        self,
        context: Union[Message, CallbackQuery],
        feature_name: str = "this feature"
    ) -> Optional[Dict[str, Any]]:
        """
        Validate that user is registered and return user data.

        Args:
            context: Message or CallbackQuery object
            feature_name: Name of the feature requiring registration

        Returns:
            User data dict if valid, None if validation failed

        Raises:
            ValidationError: If user is not registered
        """
        user_id = context.from_user.id

        try:
            user_data = await self.db.get_user(user_id)
            if not user_data:
                if isinstance(context, CallbackQuery):
                    await ResponseManager.registration_required(context, feature_name)
                else:
                    await ResponseManager.registration_required_message(context, feature_name)
                raise ValidationError(f"User {user_id} not registered for {feature_name}")

            return user_data

        except Exception as e:
            logger.error("Registration validation error", user_id=user_id, error=str(e))
            raise ValidationError(f"Failed to validate user registration: {str(e)}")

    async def require_api_keys(
        self,
        context: Union[Message, CallbackQuery],
        user_id: int
    ) -> tuple[Optional[str], Optional[str]]:
        """
        Validate that user has configured API keys.

        Args:
            context: Message or CallbackQuery object
            user_id: User ID

        Returns:
            Tuple of (api_key, secret_key) if valid

        Raises:
            ValidationError: If API keys are not configured
        """
        try:
            api_key = await self.db.get_user_api_key(user_id)
            secret_key = await self.db.get_user_secret_key(user_id)

            if not api_key or not secret_key:
                error_message = (
                    "❌ <b>API Keys Required</b>\n\n"
                    "Configure your API credentials before trading."
                )

                if isinstance(context, CallbackQuery):
                    from ..ui.keyboards import KeyboardFactory
                    keyboard = KeyboardFactory.api_keys_required_keyboard()
                    await context.message.edit_text(
                        error_message,
                        parse_mode="HTML",
                        reply_markup=keyboard
                    )
                else:
                    await context.reply(
                        "❌ <b>API Keys Required</b>\n\n"
                        "Please configure your API keys first using /wallet",
                        parse_mode="HTML"
                    )

                raise ValidationError(f"User {user_id} missing API keys")

            return api_key, secret_key

        except Exception as e:
            logger.error("API keys validation error", user_id=user_id, error=str(e))
            raise ValidationError(f"Failed to validate API keys: {str(e)}")

    async def require_subscriptions(
        self,
        context: Union[Message, CallbackQuery],
        user_id: int,
        require_active: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Validate that user has leader subscriptions.

        Args:
            context: Message or CallbackQuery object
            user_id: User ID
            require_active: Whether to require at least one active subscription

        Returns:
            List of subscriptions if valid

        Raises:
            ValidationError: If user has no subscriptions (or no active ones if required)
        """
        try:
            subscriptions = await self.db.get_user_subscriptions(user_id)

            if not subscriptions:
                error_message = (
                    "❌ <b>No Leaders Found</b>\n\n"
                    "Add professional traders to copy before starting."
                )

                if isinstance(context, CallbackQuery):
                    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
                    keyboard = InlineKeyboardMarkup(
                        inline_keyboard=[
                            [InlineKeyboardButton(text="Add Leaders", callback_data="hub_copytrade")],
                            [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                        ]
                    )
                    await context.message.edit_text(
                        error_message,
                        parse_mode="HTML",
                        reply_markup=keyboard
                    )
                else:
                    await context.reply(
                        "❌ <b>No Leaders Found</b>\n\n"
                        "Add leaders to copy first using /copytrade",
                        parse_mode="HTML"
                    )

                raise ValidationError(f"User {user_id} has no subscriptions")

            if require_active:
                active_subscriptions = [sub for sub in subscriptions if sub.get("is_active", False)]
                if not active_subscriptions:
                    error_message = (
                        "❌ <b>No Active Leaders</b>\n\n"
                        "You need at least one active leader subscription."
                    )

                    if isinstance(context, CallbackQuery):
                        from aiogram.types import (
                            InlineKeyboardButton,
                            InlineKeyboardMarkup,
                        )
                        keyboard = InlineKeyboardMarkup(
                            inline_keyboard=[
                                [InlineKeyboardButton(text="Manage Leaders", callback_data="hub_copytrade")],
                                [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                            ]
                        )
                        await context.message.edit_text(
                            error_message,
                            parse_mode="HTML",
                            reply_markup=keyboard
                        )
                    else:
                        await context.reply(error_message, parse_mode="HTML")

                    raise ValidationError(f"User {user_id} has no active subscriptions")

            return subscriptions

        except Exception as e:
            logger.error("Subscriptions validation error", user_id=user_id, error=str(e))
            raise ValidationError(f"Failed to validate subscriptions: {str(e)}")


class TradingValidator:
    """Validator for trading-related operations."""

    def __init__(self, database_manager: Any) -> None:
        self.db = database_manager
        self.user_validator = UserValidator(database_manager)

    async def validate_trading_prerequisites(
        self,
        context: Union[Message, CallbackQuery],
        feature_name: str = "trading"
    ) -> tuple[Dict[str, Any], tuple[str, str], List[Dict[str, Any]]]:
        """
        Validate all prerequisites for trading operations.

        Args:
            context: Message or CallbackQuery object
            feature_name: Name of the trading feature

        Returns:
            Tuple of (user_data, (api_key, secret_key), subscriptions)

        Raises:
            ValidationError: If any validation fails
        """
        user_id = context.from_user.id

        # Check registration
        user_data = await self.user_validator.require_registration(context, feature_name)

        # Check API keys
        api_key, secret_key = await self.user_validator.require_api_keys(context, user_id)

        # Check subscriptions
        subscriptions = await self.user_validator.require_subscriptions(context, user_id)

        return user_data, (api_key, secret_key), subscriptions


def create_validators(database_manager):
    """Factory function to create validator instances."""
    return {
        'user': UserValidator(database_manager),
        'trading': TradingValidator(database_manager)
    }