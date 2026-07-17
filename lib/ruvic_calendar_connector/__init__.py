"""Conector Ruvic para Google Calendar (cuenta personal o Google Workspace)
vía OAuth2 con refresh token."""

from .client import CalendarClient
from .config import ENV_PREFIX, CalendarConfig
from .exceptions import (
    CalendarAuthError,
    CalendarConnectorError,
    CalendarDataError,
    CalendarNetworkError,
)
from .logging_utils import setup_logging

__all__ = [
    "ENV_PREFIX",
    "CalendarAuthError",
    "CalendarClient",
    "CalendarConfig",
    "CalendarConnectorError",
    "CalendarDataError",
    "CalendarNetworkError",
    "setup_logging",
]

__version__ = "1.0.0"
