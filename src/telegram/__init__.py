"""
Telegram bot package for copy trading functionality.

This package provides a complete Telegram bot interface with modular
architecture for maintainable and scalable bot development.
"""

# Core framework
# Main bot components (kept at root level)
from .bot import TelegramBot
from .core import (
    HandlerCoordinator,
    HandlerRequest,
    HandlerResponse,
    HandlerType,
    ResponseManager,
    StateManager,
    handle_errors,
    log_handler_usage,
    require_api_keys,
    require_callback_answer,
    require_registration,
    standard_handler,
    validate_state_context,
)

# Feature handlers
from .handlers import (
    AnalyticsHandlers,
    BasicHandlers,
    CopyControlHandlers,
    CopytradeHandlers,
    MonitoringHandlers,
    NavigationHandlers,
    SettingsHandlers,
    WalletHandlers,
)
from .main_handlers import MainHandlers

# UI components
from .ui import (
    ButtonStyle,
    CallbackPattern,
    KeyboardFactory,
    LeaderSetupStates,
    MessageFormatter,
    NavigationContext,
    NavigationStates,
    RegistrationStates,
    SettingsStates,
    StandardButtons,
    UIComponents,
    WalletStates,
)

# Utilities
from .utils import FeedbackSystem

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
    "NavigationHandlers",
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
