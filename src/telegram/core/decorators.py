"""
Validation and error handling decorators for Telegram bot handlers.

This module provides decorators to eliminate duplicate validation logic
and ensure consistent error handling across all handlers.
"""

import functools
from typing import Callable, Optional, List, Any
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
from .response_manager import ResponseManager
import structlog

logger = structlog.get_logger()


def require_registration(
    context_name: str = "this feature", return_to: str = "hub_main"
):
    """
    Decorator to ensure user is registered before accessing handler.

    Args:
        context_name: Name of the feature requiring registration
        return_to: Callback data for return navigation
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(self, callback: CallbackQuery, *args, **kwargs):
            user_id = callback.from_user.id

            try:
                # Check if user is registered
                user_data = await self.db.get_user(user_id)
                if not user_data:
                    logger.info(
                        "Registration required", user_id=user_id, feature=context_name
                    )
                    await ResponseManager.registration_required(
                        callback, context=context_name, return_to=return_to
                    )
                    return

                # User is registered, proceed with handler
                return await func(self, callback, *args, **kwargs)

            except Exception as e:
                logger.error(
                    "Registration check failed",
                    user_id=user_id,
                    feature=context_name,
                    error=str(e),
                )
                await ResponseManager.error_response(
                    callback, error_type="checking registration", return_to=return_to
                )

        return wrapper

    return decorator


def require_api_keys(context_name: str = "this feature", return_to: str = "hub_main"):
    """
    Decorator to ensure user has API keys configured before accessing handler.

    Args:
        context_name: Name of the feature requiring API keys
        return_to: Callback data for return navigation
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(self, callback: CallbackQuery, *args, **kwargs):
            user_id = callback.from_user.id

            try:
                # Check if user has API keys configured
                # First check if user is registered
                user_data = await self.db.get_user(user_id)
                if not user_data:
                    logger.info("Registration required for API keys", user_id=user_id)
                    await ResponseManager.registration_required(
                        callback, context=context_name, return_to=return_to
                    )
                    return

                # Check for API keys
                api_key = user_data.get("encrypted_api_key")
                if not api_key:
                    logger.info(
                        "API keys required", user_id=user_id, feature=context_name
                    )
                    await ResponseManager.api_keys_required(
                        callback, context=context_name, return_to=return_to
                    )
                    return

                # API keys are configured, proceed with handler
                return await func(self, callback, *args, **kwargs)

            except Exception as e:
                logger.error(
                    "API keys check failed",
                    user_id=user_id,
                    feature=context_name,
                    error=str(e),
                )
                await ResponseManager.error_response(
                    callback, error_type="checking API keys", return_to=return_to
                )

        return wrapper

    return decorator


def handle_errors(
    error_message: str = "processing your request",
    return_to: str = "hub_main",
    show_retry: bool = False,
    log_level: str = "error",
):
    """
    Decorator to provide consistent error handling for handlers.

    Args:
        error_message: Custom error message for user
        return_to: Callback data for return navigation
        show_retry: Whether to show retry button
        log_level: Logging level for errors
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(self, callback: CallbackQuery, *args, **kwargs):
            user_id = callback.from_user.id
            handler_name = func.__name__

            try:
                return await func(self, callback, *args, **kwargs)

            except Exception as e:
                # Log the error at specified level
                log_func = getattr(logger, log_level, logger.error)
                log_func(
                    f"Handler error: {handler_name}",
                    user_id=user_id,
                    handler=handler_name,
                    callback_data=callback.data,
                    error=str(e),
                    exc_info=True,
                )

                # Send user-friendly error response
                await ResponseManager.error_response(
                    callback,
                    error_type=error_message,
                    return_to=return_to,
                    show_retry=show_retry,
                )

        return wrapper

    return decorator


def require_callback_answer(answer_text: str = "Processing..."):
    """
    Decorator to automatically answer callback queries to prevent loading state.

    Args:
        answer_text: Text to show in callback answer
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(self, callback: CallbackQuery, *args, **kwargs):
            try:
                result = await func(self, callback, *args, **kwargs)
                # Answer callback query if not already answered
                if not callback.bot.session.is_closed():
                    try:
                        await callback.answer(answer_text)
                    except Exception:
                        pass  # Callback may already be answered
                return result
            except Exception:
                # Answer callback even on error
                try:
                    await callback.answer("Error occurred")
                except Exception:
                    pass
                raise

        return wrapper

    return decorator


def log_handler_usage(log_level: str = "info"):
    """
    Decorator to log handler usage for analytics and debugging.

    Args:
        log_level: Logging level for usage logs
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(self, callback: CallbackQuery, *args, **kwargs):
            user_id = callback.from_user.id
            handler_name = func.__name__

            # Log handler usage
            log_func = getattr(logger, log_level, logger.info)
            log_func(
                f"Handler called: {handler_name}",
                user_id=user_id,
                handler=handler_name,
                callback_data=callback.data,
                username=callback.from_user.username,
            )

            return await func(self, callback, *args, **kwargs)

        return wrapper

    return decorator


def validate_state_context(required_states: Optional[List[Any]] = None):
    """
    Decorator to validate FSM state context before handler execution.

    Args:
        required_states: List of valid states for this handler
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(
            self, callback_or_message, state: FSMContext = None, *args, **kwargs
        ):
            if state and required_states:
                current_state = await state.get_state()
                if current_state not in [s.state for s in required_states]:
                    logger.warning(
                        "Invalid state for handler",
                        handler=func.__name__,
                        current_state=current_state,
                        required_states=[s.state for s in required_states],
                    )
                    await state.clear()
                    # Redirect to main menu
                    if hasattr(callback_or_message, "message"):
                        await callback_or_message.message.edit_text(
                            "Session expired. Please try again.",
                            reply_markup=self.navigation_handler.create_main_menu(
                                callback_or_message.from_user.id, user_registered=True
                            ),
                        )
                    return

            return await func(self, callback_or_message, state, *args, **kwargs)

        return wrapper

    return decorator


# Convenience combined decorators
def standard_handler(
    requires_registration: bool = True,
    requires_api_keys: bool = False,
    context_name: str = "this feature",
    error_message: str = "processing your request",
    return_to: str = "hub_main",
    show_retry: bool = False,
    log_usage: bool = True,
):
    """
    Combined decorator for standard handler patterns.

    Args:
        requires_registration: Whether handler requires user registration
        requires_api_keys: Whether handler requires API keys
        context_name: Name of feature for error messages
        error_message: Custom error message
        return_to: Return navigation callback
        show_retry: Show retry button on errors
        log_usage: Log handler usage
    """

    def decorator(func: Callable) -> Callable:
        # Apply decorators in reverse order (inner to outer)
        decorated_func = func

        if log_usage:
            decorated_func = log_handler_usage()(decorated_func)

        decorated_func = handle_errors(error_message, return_to, show_retry)(
            decorated_func
        )
        decorated_func = require_callback_answer()(decorated_func)

        if requires_api_keys:
            decorated_func = require_api_keys(context_name, return_to)(decorated_func)
        elif requires_registration:
            decorated_func = require_registration(context_name, return_to)(
                decorated_func
            )

        return decorated_func

    return decorator
