"""
Centralized FSM state management for consistent state handling across all handlers.
"""

import logging
from typing import Any, Dict, Optional

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State

logger = logging.getLogger(__name__)


class StateManager:
    """Centralized state management utility for consistent FSM operations."""

    @staticmethod
    async def clear_state_safely(
        state: FSMContext, user_id: int, context: str = ""
    ) -> bool:
        """
        Safely clear FSM state with proper logging.

        Args:
            state: FSM context to clear
            user_id: User ID for logging
            context: Context description for logging

        Returns:
            bool: True if successful, False if failed
        """
        if not state:
            logger.debug("No state to clear", user_id=user_id, context=context)
            return True

        try:
            await state.clear()
            logger.debug("State cleared successfully", user_id=user_id, context=context)
            return True
        except Exception as e:
            logger.error(
                "Failed to clear FSM state",
                user_id=user_id,
                context=context,
                error=str(e),
            )
            return False

    @staticmethod
    async def set_state_safely(
        state: FSMContext,
        new_state: State,
        user_id: int,
        context: str = "",
        data: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Safely set FSM state with proper logging and optional data.

        Args:
            state: FSM context to update
            new_state: New state to set
            user_id: User ID for logging
            context: Context description for logging
            data: Optional data to store in state

        Returns:
            bool: True if successful, False if failed
        """
        if not state:
            logger.error("No state context provided", user_id=user_id, context=context)
            return False

        try:
            await state.set_state(new_state)
            if data:
                await state.update_data(**data)
            logger.debug(
                "State set successfully",
                user_id=user_id,
                context=context,
                new_state=new_state.state,
            )
            return True
        except Exception as e:
            logger.error(
                "Failed to set FSM state",
                user_id=user_id,
                context=context,
                new_state=new_state.state if new_state else "None",
                error=str(e),
            )
            return False

    @staticmethod
    async def get_state_data_safely(
        state: FSMContext, user_id: int, context: str = ""
    ) -> Optional[Dict[str, Any]]:
        """
        Safely retrieve state data with proper error handling.

        Args:
            state: FSM context to read from
            user_id: User ID for logging
            context: Context description for logging

        Returns:
            Optional[Dict[str, Any]]: State data if successful, None if failed
        """
        if not state:
            logger.debug("No state context provided", user_id=user_id, context=context)
            return None

        try:
            data = await state.get_data()
            logger.debug(
                "State data retrieved successfully", user_id=user_id, context=context
            )
            return data
        except Exception as e:
            logger.error(
                "Failed to get FSM state data",
                user_id=user_id,
                context=context,
                error=str(e),
            )
            return None

    @staticmethod
    async def update_state_data_safely(
        state: FSMContext, user_id: int, update_data: Dict[str, Any], context: str = ""
    ) -> bool:
        """
        Safely update state data with proper error handling.

        Args:
            state: FSM context to update
            user_id: User ID for logging
            update_data: Data to update in state
            context: Context description for logging

        Returns:
            bool: True if successful, False if failed
        """
        if not state:
            logger.error("No state context provided", user_id=user_id, context=context)
            return False

        try:
            await state.update_data(**update_data)
            logger.debug(
                "State data updated successfully", user_id=user_id, context=context
            )
            return True
        except Exception as e:
            logger.error(
                "Failed to update FSM state data",
                user_id=user_id,
                context=context,
                error=str(e),
            )
            return False

    @staticmethod
    async def ensure_clean_state(
        state: FSMContext, user_id: int, context: str = ""
    ) -> bool:
        """
        Ensure state is clean before starting new operations.
        This is useful for handlers that need to guarantee a clean state.

        Args:
            state: FSM context to clean
            user_id: User ID for logging
            context: Context description for logging

        Returns:
            bool: True if state is clean, False if failed to clean
        """
        if not state:
            logger.debug("No state to clean", user_id=user_id, context=context)
            return True

        try:
            current_state = await state.get_state()
            if current_state:
                logger.info(
                    "Cleaning existing state before new operation",
                    user_id=user_id,
                    context=context,
                    previous_state=current_state,
                )
                await state.clear()
            return True
        except Exception as e:
            logger.error(
                "Failed to ensure clean state",
                user_id=user_id,
                context=context,
                error=str(e),
            )
            return False

    @staticmethod
    def create_navigation_context(from_menu: str, action: str = "navigation") -> str:
        """
        Create standardized context string for navigation operations.

        Args:
            from_menu: Source menu/handler name
            action: Action being performed

        Returns:
            str: Formatted context string
        """
        return f"{from_menu}_{action}"


class NavigationHelper:
    """Helper class for consistent navigation state management."""

    @staticmethod
    async def handle_back_navigation(
        state: FSMContext, user_id: int, target_menu: str = "hub_main"
    ) -> bool:
        """
        Handle back navigation with proper state cleanup.

        Args:
            state: FSM context
            user_id: User ID for logging
            target_menu: Target menu to navigate to

        Returns:
            bool: True if successful
        """
        context = StateManager.create_navigation_context("back_navigation", target_menu)
        return await StateManager.clear_state_safely(state, user_id, context)

    @staticmethod
    async def handle_menu_entry(
        state: FSMContext, user_id: int, menu_name: str, ensure_clean: bool = True
    ) -> bool:
        """
        Handle entry into a new menu with optional state cleanup.

        Args:
            state: FSM context
            user_id: User ID for logging
            menu_name: Name of the menu being entered
            ensure_clean: Whether to ensure clean state before entry

        Returns:
            bool: True if successful
        """
        context = StateManager.create_navigation_context("menu_entry", menu_name)

        if ensure_clean:
            return await StateManager.ensure_clean_state(state, user_id, context)

        return True

    @staticmethod
    async def handle_operation_completion(
        state: FSMContext, user_id: int, operation_name: str
    ) -> bool:
        """
        Handle completion of an operation with state cleanup.

        Args:
            state: FSM context
            user_id: User ID for logging
            operation_name: Name of the completed operation

        Returns:
            bool: True if successful
        """
        context = StateManager.create_navigation_context(
            "operation_complete", operation_name
        )
        return await StateManager.clear_state_safely(state, user_id, context)


# Export main classes
__all__ = ["StateManager", "NavigationHelper"]
