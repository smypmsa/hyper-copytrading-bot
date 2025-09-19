"""
Telegram bot package for copy trading functionality.

This package provides a complete Telegram bot interface with modular
architecture for maintainable and scalable bot development.
"""

# Core framework
from .core import (
    require_registration,
    require_api_keys,
    handle_errors,
    require_callback_answer,
    log_handler_usage,
    validate_state_context,
    standard_handler,
    ResponseManager,
    HandlerCoordinator,
    HandlerType,
    HandlerRequest,
    HandlerResponse,
    StateManager,
)

# UI components
from .ui import (
    ButtonStyle,
    CallbackPattern,
    StandardButtons,
    KeyboardFactory,
    MessageFormatter,
    UIComponents,
    NavigationContext,
    RegistrationStates,
    WalletStates,
    SettingsStates,
    LeaderSetupStates,
    NavigationStates,
)

# Feature handlers
from .handlers import (
    NavigationHandler,
    BasicHandlers,
    WalletHandlers,
    SettingsHandlers,
    CopytradeHandlers,
    CopyControlHandlers,
    AnalyticsHandlers,
    MonitoringHandlers,
)

# Utilities
from .utils import FeedbackSystem

# Main bot components (kept at root level)
from .bot import TelegramBot
from .main_handlers import MainHandlers

__all__ = [
    # Core framework
    "require_registration",
    "require_api_keys",
    "handle_errors",
    "require_callback_answer",
    "log_handler_usage",
    "validate_state_context",
    "standard_handler",
    "ResponseManager",
    "HandlerCoordinator",
    "HandlerType",
    "HandlerRequest",
    "HandlerResponse",
    "StateManager",
    # UI components
    "ButtonStyle",
    "CallbackPattern",
    "StandardButtons",
    "KeyboardFactory",
    "MessageFormatter",
    "UIComponents",
    "NavigationContext",
    "RegistrationStates",
    "WalletStates",
    "SettingsStates",
    "LeaderSetupStates",
    "NavigationStates",
    # Feature handlers
    "NavigationHandler",
    "BasicHandlers",
    "WalletHandlers",
    "SettingsHandlers",
    "CopytradeHandlers",
    "CopyControlHandlers",
    "AnalyticsHandlers",
    "MonitoringHandlers",
    # Utilities
    "FeedbackSystem",
    # Main components
    "TelegramBot",
    "MainHandlers",
]
