"""
Core framework components for the Telegram bot.

This module provides the foundational components for building modular
and maintainable Telegram bot handlers.
"""

from .decorators import (
    handle_errors,
    log_handler_usage,
    require_api_keys,
    require_callback_answer,
    require_registration,
    standard_handler,
    validate_state_context,
)
from .handler_coordinator import (
    HandlerCoordinator,
    HandlerRequest,
    HandlerResponse,
    HandlerType,
)
from .response_manager import ResponseManager
from .state_manager import StateManager

__all__ = [
    # Decorators
    "require_registration",
    "require_api_keys",
    "handle_errors",
    "require_callback_answer",
    "log_handler_usage",
    "validate_state_context",
    "standard_handler",
    # Response management
    "ResponseManager",
    # Handler coordination
    "HandlerCoordinator",
    "HandlerType",
    "HandlerRequest",
    "HandlerResponse",
    # State management
    "StateManager",
]
