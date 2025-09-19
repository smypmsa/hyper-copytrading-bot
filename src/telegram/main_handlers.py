"""
Main handlers module that combines all Telegram bot handlers
"""

from typing import Any

from aiogram import Router

from .handlers.analytics_handlers import AnalyticsHandlers
from .handlers.basic_handlers import BasicHandlers
from .handlers.copy_control_handlers import CopyControlHandlers
from .handlers.copytrade_handlers import CopytradeHandlers
from .handlers.monitoring_handlers import MonitoringHandlers
from .handlers.navigation_handler import NavigationHandlers
from .handlers.settings_handlers import SettingsHandlers
from .handlers.wallet_handlers import WalletHandlers


class MainHandlers:
    """Main handlers class that combines all handler modules"""

    def __init__(self, database_manager: Any) -> None:
        self.db = database_manager
        self.router = Router()

        # Initialize all handler modules
        self.navigation_handler = NavigationHandlers(
            database_manager
        )  # Navigation must be first
        self.basic_handlers = BasicHandlers(database_manager)
        self.settings_handlers = SettingsHandlers(database_manager)
        self.wallet_handlers = WalletHandlers(database_manager)
        self.copytrade_handlers = CopytradeHandlers(database_manager)
        self.copy_control_handlers = CopyControlHandlers(database_manager)
        self.analytics_handlers = AnalyticsHandlers(database_manager)
        self.monitoring_handlers = MonitoringHandlers(database_manager)

        # Include all routers (navigation handler first for hub_ callbacks)
        self.router.include_router(self.navigation_handler.get_router())
        self.router.include_router(self.basic_handlers.get_router())
        self.router.include_router(self.settings_handlers.get_router())
        self.router.include_router(self.wallet_handlers.get_router())
        self.router.include_router(self.copytrade_handlers.get_router())
        self.router.include_router(self.copy_control_handlers.get_router())
        self.router.include_router(self.analytics_handlers.get_router())
        self.router.include_router(self.monitoring_handlers.get_router())

    def get_router(self) -> Router:
        """Get the combined router with all handlers"""
        return self.router
