"""Excepciones propias del conector Google Calendar.

Separan los tres tipos de fallo que el usuario debe distinguir:
autenticación, red/servidor y datos. Nunca exponemos excepciones
crípticas del cliente HTTP subyacente.
"""


class CalendarConnectorError(Exception):
    """Error base del conector."""


class CalendarAuthError(CalendarConnectorError):
    """Credenciales inválidas, refresh token vencido o permisos insuficientes."""


class CalendarNetworkError(CalendarConnectorError):
    """No se pudo alcanzar la API de Calendar (red, timeout, error temporal del servidor)."""


class CalendarDataError(CalendarConnectorError):
    """La operación es válida pero el recurso no existe o los datos son inválidos."""
