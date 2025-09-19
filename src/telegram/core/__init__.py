"""
Core framework components for the Telegram bot.

This module provides the foundational components for building modular
and maintainable Telegram bot handlers.
"""

from .decorators import (
    require_registration,
    require_api_keys,
    handle_errors,
    require_callback_answer,
    log_handler_usage,
    validate_state_context,
    standard_handler,
)
from .response_manager import ResponseManager
from .handler_coordinator import (
    HandlerCoordinator,
    HandlerType,
    HandlerRequest,
    HandlerResponse,
)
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
