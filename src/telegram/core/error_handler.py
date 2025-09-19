"""
Standardized error handling utilities for Telegram handlers.

This module provides consistent error handling patterns to ensure
uniform user experience and proper logging across all handlers.
"""

import uuid
from typing import Dict, Optional, Union

import structlog
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

logger = structlog.get_logger()


class ErrorSeverity:
    """Error severity levels for consistent classification."""

    CRITICAL = "critical"  # System failures, data corruption
    HIGH = "high"         # Feature failures, user workflow blocked
    MEDIUM = "medium"     # Partial failures, degraded functionality
    LOW = "low"          # Minor issues, cosmetic problems


class ErrorCategory:
    """Error categories for better organization and debugging."""

    VALIDATION = "validation"      # Input validation, business rules
    DATABASE = "database"         # Database connection, queries
    API = "api"                   # External API calls, hyperliquid
    AUTHENTICATION = "auth"       # User authentication, permissions
    NETWORK = "network"          # Network connectivity, timeouts
    SYSTEM = "system"            # System resources, configuration
    USER_INPUT = "user_input"    # User input processing
    BUSINESS_LOGIC = "business"  # Business logic execution


class StandardizedErrorHandler:
    """Centralized error handling with consistent logging and user feedback."""

    def __init__(self) -> None:
        self.default_keyboards = self._create_default_keyboards()

    def _create_default_keyboards(self) -> Dict[str, InlineKeyboardMarkup]:
        """Create default keyboard responses for different error scenarios."""
        return {
            "main_menu": InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                ]
            ),
            "try_again": InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Try Again", callback_data="retry_last_action")],
                    [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                ]
            ),
            "contact_support": InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="📞 Contact Support", url="https://t.me/your_support")],
                    [InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")]
                ]
            )
        }

    async def handle_error(
        self,
        error: Exception,
        context: Union[Message, CallbackQuery],
        operation: str,
        severity: str = ErrorSeverity.MEDIUM,
        category: str = ErrorCategory.SYSTEM,
        user_message: Optional[str] = None,
        show_retry: bool = False,
        custom_keyboard: Optional[InlineKeyboardMarkup] = None,
        **log_context
    ) -> str:
        """
        Handle errors with standardized logging and user feedback.

        Args:
            error: The exception that occurred
            context: Message or CallbackQuery that triggered the error
            operation: Human-readable operation name
            severity: Error severity level
            category: Error category
            user_message: Custom user-facing message (optional)
            show_retry: Whether to show retry button
            custom_keyboard: Custom keyboard for response
            **log_context: Additional context for logging

        Returns:
            correlation_id: Unique ID for tracking this error
        """
        # Generate correlation ID for tracking
        correlation_id = str(uuid.uuid4())[:8]

        # Extract user info
        user_id = context.from_user.id
        username = context.from_user.username or "Unknown"

        # Prepare structured log context
        log_data = {
            "correlation_id": correlation_id,
            "user_id": user_id,
            "username": username,
            "operation": operation,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "severity": severity,
            "category": category,
            **log_context
        }

        # Log error with appropriate level
        if severity == ErrorSeverity.CRITICAL:
            logger.critical("Critical error occurred", **log_data)
        elif severity == ErrorSeverity.HIGH:
            logger.error("High severity error occurred", **log_data)
        elif severity == ErrorSeverity.MEDIUM:
            logger.warning("Medium severity error occurred", **log_data)
        else:
            logger.info("Low severity error occurred", **log_data)

        # Send user response
        await self._send_user_response(
            context,
            user_message or self._generate_user_message(severity, operation),
            show_retry,
            custom_keyboard,
            correlation_id
        )

        return correlation_id

    def _generate_user_message(self, severity: str, operation: str) -> str:
        """Generate appropriate user message based on severity and operation."""
        if severity == ErrorSeverity.CRITICAL:
            return (
                "🚨 <b>System Error</b>\n\n"
                "We're experiencing technical difficulties. "
                "Our team has been notified and is working on a fix.\n\n"
                "Please try again in a few minutes."
            )
        elif severity == ErrorSeverity.HIGH:
            return (
                "❌ <b>Operation Failed</b>\n\n"
                f"Unable to complete {operation}. "
                "Please try again or contact support if the issue persists."
            )
        elif severity == ErrorSeverity.MEDIUM:
            return (
                "⚠️ <b>Temporary Issue</b>\n\n"
                f"There was a problem with {operation}. "
                "Please try again in a moment."
            )
        else:
            return (
                "ℹ️ <b>Minor Issue</b>\n\n"
                f"Couldn't complete {operation} right now. "
                "Please try again."
            )

    async def _send_user_response(
        self,
        context: Union[Message, CallbackQuery],
        message: str,
        show_retry: bool,
        custom_keyboard: Optional[InlineKeyboardMarkup],
        correlation_id: str
    ) -> None:
        """Send standardized user response."""
        # Choose keyboard
        if custom_keyboard:
            keyboard = custom_keyboard
        elif show_retry:
            keyboard = self.default_keyboards["try_again"]
        else:
            keyboard = self.default_keyboards["main_menu"]

        # Add correlation ID to message for support
        full_message = f"{message}\n\n<i>Error ID: {correlation_id}</i>"

        try:
            if isinstance(context, CallbackQuery):
                # For callback queries, edit the message
                if context.message and context.message.text:
                    await context.message.edit_text(
                        full_message,
                        parse_mode="HTML",
                        reply_markup=keyboard
                    )
                else:
                    # If message doesn't exist, answer the callback
                    await context.answer(message.replace("<b>", "").replace("</b>", "").replace("<i>", "").replace("</i>", ""), show_alert=True)
            else:
                # For regular messages, reply
                await context.reply(
                    full_message,
                    parse_mode="HTML",
                    reply_markup=keyboard
                )
        except Exception as send_error:
            # Fallback if sending response fails
            logger.error(
                "Failed to send error response",
                correlation_id=correlation_id,
                send_error=str(send_error)
            )

            # Try minimal callback answer as last resort
            if isinstance(context, CallbackQuery):
                try:
                    await context.answer("❌ Error occurred", show_alert=True)
                except Exception:
                    pass  # Nothing more we can do

    async def handle_validation_error(
        self,
        context: Union[Message, CallbackQuery],
        field_name: str,
        error_details: str,
        **log_context
    ) -> str:
        """Handle validation errors with specific formatting."""
        return await self.handle_error(
            ValueError(error_details),
            context,
            f"validating {field_name}",
            severity=ErrorSeverity.LOW,
            category=ErrorCategory.VALIDATION,
            user_message=f"❌ <b>Invalid {field_name}</b>\n\n{error_details}",
            **log_context
        )

    async def handle_database_error(
        self,
        error: Exception,
        context: Union[Message, CallbackQuery],
        operation: str,
        **log_context
    ) -> str:
        """Handle database errors with specific messaging."""
        return await self.handle_error(
            error,
            context,
            operation,
            severity=ErrorSeverity.HIGH,
            category=ErrorCategory.DATABASE,
            user_message=(
                "🗄️ <b>Database Issue</b>\n\n"
                "We're having trouble accessing your data. "
                "Please try again in a moment."
            ),
            show_retry=True,
            **log_context
        )

    async def handle_api_error(
        self,
        error: Exception,
        context: Union[Message, CallbackQuery],
        api_name: str,
        operation: str,
        **log_context
    ) -> str:
        """Handle external API errors with specific messaging."""
        return await self.handle_error(
            error,
            context,
            f"{api_name} {operation}",
            severity=ErrorSeverity.MEDIUM,
            category=ErrorCategory.API,
            user_message=(
                f"🔗 <b>{api_name} Connection Issue</b>\n\n"
                "Unable to connect to trading services. "
                "Please check your connection and try again."
            ),
            show_retry=True,
            **log_context
        )

    async def handle_business_logic_error(
        self,
        error: Exception,
        context: Union[Message, CallbackQuery],
        operation: str,
        user_friendly_message: str,
        **log_context
    ) -> str:
        """Handle business logic errors with custom user messages."""
        return await self.handle_error(
            error,
            context,
            operation,
            severity=ErrorSeverity.MEDIUM,
            category=ErrorCategory.BUSINESS_LOGIC,
            user_message=f"⚠️ <b>Business Rule Violation</b>\n\n{user_friendly_message}",
            **log_context
        )


# Global error handler instance
error_handler = StandardizedErrorHandler()


def create_error_decorator(default_operation: str = "operation"):
    """
    Decorator for automatic error handling in handler methods.

    Usage:
        @handle_errors("processing user registration")
        async def register_user(self, message: Message):
            # Method implementation
    """
    def decorator(func):
        async def wrapper(self, context: Union[Message, CallbackQuery], *args, **kwargs):
            try:
                return await func(self, context, *args, **kwargs)
            except Exception as e:
                await error_handler.handle_error(
                    e,
                    context,
                    default_operation,
                    handler_method=func.__name__,
                    handler_class=self.__class__.__name__
                )
        return wrapper
    return decorator


# Convenience decorator for common use
handle_errors = create_error_decorator