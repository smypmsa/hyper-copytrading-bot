"""
Handler coordination system for loose coupling between Telegram bot handlers.

This module provides centralized routing and communication between handlers
without creating tight coupling dependencies.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, Optional

import structlog
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

logger = structlog.get_logger()


class HandlerType(Enum):
    """Enumeration of available handler types"""

    NAVIGATION = "navigation"
    WALLET = "wallet"
    COPYTRADE = "copytrade"
    ANALYTICS = "analytics"
    SETTINGS = "settings"
    MONITORING = "monitoring"
    COPY_CONTROL = "copy_control"
    BASIC = "basic"
    FEEDBACK = "feedback"


@dataclass
class HandlerRequest:
    """Request object for handler coordination"""

    handler_type: HandlerType
    action: str
    user_id: int
    callback_data: str
    context: Optional[Dict[str, Any]] = None
    callback_query: Optional[CallbackQuery] = None
    message: Optional[Message] = None
    state: Optional[FSMContext] = None

    def __post_init__(self):
        """Initialize context if not provided"""
        if self.context is None:
            self.context = {}


@dataclass
class HandlerResponse:
    """Response object from handler execution"""

    success: bool
    message: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    next_handler: Optional[HandlerRequest] = None
    error: Optional[str] = None


class HandlerCoordinator:
    """Central coordination system for handlers without tight coupling"""

    def __init__(self, database_manager: Any) -> None:
        self.db = database_manager
        self._handlers: Dict[HandlerType, Any] = {}
        self._routes: Dict[str, HandlerType] = {}
        self._middleware: list = []

        # Initialize routing table
        self._setup_routing()

    def _setup_routing(self) -> None:
        """Setup callback data routing to handlers"""
        self._routes.update(
            {
                # Navigation routes
                "hub_": HandlerType.NAVIGATION,
                "nav_": HandlerType.NAVIGATION,
                # Wallet routes
                "wallet_": HandlerType.WALLET,
                # Copy trading routes
                "copytrade_": HandlerType.COPYTRADE,
                "copy_": HandlerType.COPYTRADE,
                # Analytics routes
                "analytics_": HandlerType.ANALYTICS,
                # Settings routes
                "settings_": HandlerType.SETTINGS,
                # Monitoring routes
                "monitor_": HandlerType.MONITORING,
                # Copy control routes
                "control_": HandlerType.COPY_CONTROL,
                "pause_": HandlerType.COPY_CONTROL,
                "resume_": HandlerType.COPY_CONTROL,
                # Basic routes
                "reg_": HandlerType.BASIC,
                "status_": HandlerType.BASIC,
                # Feedback routes
                "feedback_": HandlerType.FEEDBACK,
            }
        )

    def register_handler(self, handler_type: HandlerType, handler_instance: Any) -> None:
        """Register a handler instance with the coordinator"""
        self._handlers[handler_type] = handler_instance
        logger.info("Handler registered", handler_type=handler_type.value)

    def register_middleware(self, middleware_func: Callable) -> None:
        """Register middleware function to be called before handler execution"""
        self._middleware.append(middleware_func)

    def get_handler_type(self, callback_data: str) -> Optional[HandlerType]:
        """Determine handler type from callback data"""
        for prefix, handler_type in self._routes.items():
            if callback_data.startswith(prefix):
                return handler_type
        return None

    async def route_callback(
        self,
        callback: CallbackQuery,
        state: Optional[FSMContext] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> HandlerResponse:
        """Route callback query to appropriate handler"""
        callback_data = callback.data
        handler_type = self.get_handler_type(callback_data)

        if not handler_type:
            logger.warning("No handler found for callback", callback_data=callback_data)
            return HandlerResponse(
                success=False, error=f"No handler found for callback: {callback_data}"
            )

        request = HandlerRequest(
            handler_type=handler_type,
            action=callback_data,
            user_id=callback.from_user.id,
            callback_data=callback_data,
            context=context or {},
            callback_query=callback,
            state=state,
        )

        return await self.execute_handler(request)

    async def route_message(
        self, message: Message, state: Optional[FSMContext] = None, context: Optional[Dict[str, Any]] = None
    ) -> HandlerResponse:
        """Route message to appropriate handler"""
        # Default to basic handler for messages
        request = HandlerRequest(
            handler_type=HandlerType.BASIC,
            action="message",
            user_id=message.from_user.id,
            callback_data="",
            context=context or {},
            message=message,
            state=state,
        )

        return await self.execute_handler(request)

    async def execute_handler(self, request: HandlerRequest) -> HandlerResponse:
        """Execute handler with middleware and error handling"""
        try:
            # Run middleware
            for middleware in self._middleware:
                request = await middleware(request)
                if not request:
                    return HandlerResponse(
                        success=False, error="Request blocked by middleware"
                    )

            # Get handler instance
            handler = self._handlers.get(request.handler_type)
            if not handler:
                logger.error(
                    "Handler not registered", handler_type=request.handler_type.value
                )
                return HandlerResponse(
                    success=False,
                    error=f"Handler {request.handler_type.value} not registered",
                )

            # Route to specific handler method
            response = await self._route_to_handler_method(handler, request)

            # Handle chained requests
            if response.next_handler:
                return await self.execute_handler(response.next_handler)

            return response

        except Exception as e:
            logger.error(
                "Handler execution failed",
                handler_type=request.handler_type.value,
                action=request.action,
                error=str(e),
                exc_info=True,
            )
            return HandlerResponse(
                success=False, error=f"Handler execution failed: {str(e)}"
            )

    async def _route_to_handler_method(
        self, handler: Any, request: HandlerRequest
    ) -> HandlerResponse:
        """Route request to specific handler method"""
        try:
            # Try callback query handlers first
            if request.callback_query and hasattr(handler, "handle_callback"):
                await handler.handle_callback(request.callback_query, request.state)
                return HandlerResponse(success=True)

            # Try specific action handlers
            if hasattr(handler, f"handle_{request.action}"):
                method = getattr(handler, f"handle_{request.action}")
                if request.callback_query:
                    await method(request.callback_query, request.state)
                elif request.message:
                    await method(request.message, request.state)
                return HandlerResponse(success=True)

            # Try generic handlers based on callback pattern
            if request.callback_query:
                # Navigation handler
                if request.handler_type == HandlerType.NAVIGATION:
                    await handler.handle_navigation_callback(
                        request.callback_query, request.state
                    )
                    return HandlerResponse(success=True)

                # Wallet handler
                elif request.handler_type == HandlerType.WALLET:
                    await handler.handle_wallet_callback(
                        request.callback_query, request.state
                    )
                    return HandlerResponse(success=True)

                # Copy trading handler
                elif request.handler_type == HandlerType.COPYTRADE:
                    await handler.handle_copytrade_callback(
                        request.callback_query, request.state
                    )
                    return HandlerResponse(success=True)

                # Analytics handler
                elif request.handler_type == HandlerType.ANALYTICS:
                    await handler.handle_analytics_callback(request.callback_query)
                    return HandlerResponse(success=True)

                # Settings handler
                elif request.handler_type == HandlerType.SETTINGS:
                    await handler.handle_settings_callback(
                        request.callback_query, request.state
                    )
                    return HandlerResponse(success=True)

                # Copy control handler
                elif request.handler_type == HandlerType.COPY_CONTROL:
                    await handler.handle_copy_control_callback(
                        request.callback_query, request.state
                    )
                    return HandlerResponse(success=True)

                # Basic handler
                elif request.handler_type == HandlerType.BASIC:
                    await handler.handle_basic_callback(
                        request.callback_query, request.state
                    )
                    return HandlerResponse(success=True)

            logger.warning(
                "No suitable handler method found",
                handler_type=request.handler_type.value,
                action=request.action,
            )
            return HandlerResponse(
                success=False, error=f"No handler method found for {request.action}"
            )

        except Exception as e:
            logger.error(
                "Handler method execution failed",
                handler_type=request.handler_type.value,
                action=request.action,
                error=str(e),
            )
            raise

    async def cross_handler_call(
        self,
        from_handler: HandlerType,
        to_handler: HandlerType,
        action: str,
        user_id: int,
        context: Optional[Dict[str, Any]] = None,
        callback: Optional[CallbackQuery] = None,
        state: Optional[FSMContext] = None,
    ) -> HandlerResponse:
        """Make a call from one handler to another without tight coupling"""
        logger.info(
            "Cross-handler call",
            from_handler=from_handler.value,
            to_handler=to_handler.value,
            action=action,
            user_id=user_id,
        )

        request = HandlerRequest(
            handler_type=to_handler,
            action=action,
            user_id=user_id,
            callback_data=action,
            context=context or {},
            callback_query=callback,
            state=state,
        )

        return await self.execute_handler(request)

    def create_navigation_context(
        self,
        current_section: str,
        previous_section: Optional[str] = None,
        breadcrumb_path: Optional[list] = None,
    ) -> Dict[str, Any]:
        """Create navigation context for handlers"""
        return {
            "current_section": current_section,
            "previous_section": previous_section,
            "breadcrumb_path": breadcrumb_path or [],
            "timestamp": None,  # Could add timestamp for session tracking
        }

    async def get_user_context(self, user_id: int) -> Dict[str, Any]:
        """Get user context for handlers"""
        try:
            user_data = await self.db.get_user(user_id)
            return {
                "user_registered": user_data is not None,
                "has_api_keys": bool(user_data and user_data.get("encrypted_api_key")),
                "user_data": user_data,
            }
        except Exception as e:
            logger.error("Failed to get user context", user_id=user_id, error=str(e))
            return {"user_registered": False, "has_api_keys": False, "user_data": None}

    def get_registered_handlers(self) -> Dict[str, Any]:
        """Get list of all registered handlers for debugging"""
        return {
            handler_type.value: type(handler).__name__
            for handler_type, handler in self._handlers.items()
        }


# Middleware functions
async def logging_middleware(request: HandlerRequest) -> HandlerRequest:
    """Log all handler requests"""
    logger.info(
        "Handler request",
        handler_type=request.handler_type.value,
        action=request.action,
        user_id=request.user_id,
    )
    return request


async def user_context_middleware(request: HandlerRequest) -> HandlerRequest:
    """Add user context to all requests"""
    # This would add user context automatically
    # Implementation depends on coordinator instance access
    return request


async def rate_limiting_middleware(request: HandlerRequest) -> Optional[HandlerRequest]:
    """Rate limiting middleware"""
    # Could implement rate limiting here
    # Return None to block request
    return request
