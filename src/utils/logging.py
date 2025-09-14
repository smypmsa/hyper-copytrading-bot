"""
Logging utilities for structured logging across the application.
"""

import os
import sys
import logging
from typing import Any, Dict
import structlog
from pythonjsonlogger import jsonlogger


def setup_logging(
    level: str = "INFO",
    json_logs: bool = False,
    correlation_id_processor: bool = True
) -> structlog.BoundLogger:
    """
    Setup structured logging with proper configuration.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        json_logs: Whether to output JSON formatted logs
        correlation_id_processor: Whether to add correlation ID processor

    Returns:
        Configured structlog logger
    """
    # Configure stdlib logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper())
    )

    # Setup processors
    processors = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="ISO"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if correlation_id_processor:
        processors.append(add_correlation_id)

    if json_logs:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        context_class=dict,
        cache_logger_on_first_use=True,
    )

    return structlog.get_logger()


def add_correlation_id(logger: Any, name: str, event_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Add correlation ID to log events for tracing requests.
    """
    import uuid
    if 'correlation_id' not in event_dict:
        event_dict['correlation_id'] = str(uuid.uuid4())[:8]
    return event_dict


def get_logger(name: str = None) -> structlog.BoundLogger:
    """
    Get a logger instance with optional name.

    Args:
        name: Logger name, defaults to calling module

    Returns:
        Configured logger instance
    """
    return structlog.get_logger(name)