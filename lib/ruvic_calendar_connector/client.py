"""Cliente de Google Calendar (cuenta personal o Google Workspace) vía
OAuth2 con refresh token de usuario.

Capacidades:
- create_event():  crear un evento (con hora o de día completo, con invitados).
- list_events():   listar eventos de un rango de fechas (con búsqueda por texto).
- cancel_event():  cancelar (eliminar) un evento.

Las credenciales SIEMPRE provienen de variables de entorno RUVIC_CALENDAR_*
(ver config.CalendarConfig.from_env). Prohibido hardcodearlas.
"""

from __future__ import annotations

import socket
from typing import Any

from google.auth.exceptions import GoogleAuthError, RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .config import CalendarConfig
from .exceptions import (
    CalendarAuthError,
    CalendarConnectorError,
    CalendarDataError,
    CalendarNetworkError,
)
from .logging_utils import get_logger

_TOKEN_URI = "https://oauth2.googleapis.com/token"
_SCOPES = ["https://www.googleapis.com/auth/calendar.events"]

_MAX_RESULTS_LIMIT = 250


def _service_disabled_info(exc: HttpError) -> tuple[str, str] | None:
    """Detecta el caso 403 SERVICE_DISABLED (la API no está habilitada en
    el proyecto de Google Cloud) y retorna (nombre de la API, URL de
    activación), o None si el error es de otro tipo."""
    try:
        details = exc.error_details or []
    except Exception:
        details = []
    for detail in details:
        if isinstance(detail, dict) and detail.get("reason") == "SERVICE_DISABLED":
            meta = detail.get("metadata", {})
            return (
                meta.get("serviceTitle", "API de Google"),
                meta.get(
                    "activationUrl",
                    "Google Cloud Console -> APIs y servicios -> Biblioteca",
                ),
            )
    return None


def _wrap_http_error(exc: HttpError) -> CalendarConnectorError:
    """Traduce un error HTTP de la API de Calendar a una excepción propia,
    sin dejar escapar nunca el tipo crudo del cliente HTTP."""
    status = exc.resp.status if getattr(exc, "resp", None) is not None else None
    if status == 403:
        disabled = _service_disabled_info(exc)
        if disabled is not None:
            service_title, activation_url = disabled
            return CalendarAuthError(
                f"La {service_title} no está habilitada en el proyecto de "
                f"Google Cloud del Client ID configurado. Habilítala en "
                f"{activation_url} y espera 1-2 minutos antes de reintentar."
            )
    if status in (401, 403):
        return CalendarAuthError(
            "Credenciales inválidas o sin permiso suficiente sobre este "
            "calendario. Verifica que el refresh token no esté revocado o "
            "vencido, que se haya autorizado con el scope de Calendar, y que "
            "la cuenta autenticada tenga acceso al calendario indicado."
        )
    if status in (404, 410):
        return CalendarDataError(
            "El evento o calendario solicitado no existe, ya fue eliminado, "
            "o la cuenta autenticada no tiene acceso a él."
        )
    if status == 429 or (status is not None and status >= 500):
        return CalendarNetworkError(
            f"Calendar API no respondió correctamente (HTTP {status}). "
            "Puede ser un límite de cuota temporal; reintenta en unos segundos."
        )
    return CalendarDataError(f"Error de Calendar API (HTTP {status}): {exc}")


def _validate_non_empty(value: str, field: str) -> str:
    value = (value or "").strip()
    if not value:
        raise CalendarDataError(f"{field} no puede estar vacío.")
    return value


def _to_event_time(value: str, timezone: str | None) -> dict[str, str]:
    """Convierte un string ISO 8601 al formato start/end de la API.

    "2026-07-20T15:00:00" (con hora) -> {"dateTime": ..., "timeZone": ...}
    "2026-07-20" (solo fecha)        -> {"date": ...} (evento de día completo)
    """
    value = _validate_non_empty(value, "start/end")
    if "T" in value:
        time_obj: dict[str, str] = {"dateTime": value}
        if timezone:
            time_obj["timeZone"] = timezone
        return time_obj
    return {"date": value}


def _simplify_event(event: dict[str, Any]) -> dict[str, Any]:
    """Reduce un evento de la API a un dict plano y predecible."""
    start = event.get("start", {})
    end = event.get("end", {})
    return {
        "id": event.get("id"),
        "summary": event.get("summary", ""),
        "description": event.get("description", ""),
        "location": event.get("location", ""),
        "start": start.get("dateTime") or start.get("date"),
        "end": end.get("dateTime") or end.get("date"),
        "all_day": "date" in start,
        "status": event.get("status"),
        "organizer": event.get("organizer", {}).get("email", ""),
        "attendees": [
            {
                "email": a.get("email", ""),
                "response_status": a.get("responseStatus", ""),
            }
            for a in event.get("attendees", [])
        ],
        "url": event.get("htmlLink", ""),
    }


class CalendarClient:
    """Cliente de Google Calendar para crear, listar y cancelar eventos
    vía OAuth2 (refresh token).

    Args:
        config: configuración de conexión. Si se omite, se lee de las
            variables de entorno RUVIC_CALENDAR_* (comportamiento estándar
            en el runtime de la plataforma).

    Ejemplo:
        >>> client = CalendarClient()       # lee RUVIC_CALENDAR_* del entorno
        >>> client.list_events(time_min="2026-07-20T00:00:00Z")
        [{'id': 'abc123', 'summary': 'Reunión de equipo', ...}]
    """

    def __init__(self, config: CalendarConfig | None = None) -> None:
        self.config = config or CalendarConfig.from_env()
        self._logger = get_logger()
        self._service: Any = None
        self._credentials: Credentials | None = None

    # ------------------------------------------------------------------ #
    # Conexión
    # ------------------------------------------------------------------ #

    def _get_credentials(self) -> Credentials:
        if self._credentials is None:
            self._credentials = Credentials(
                token=None,
                refresh_token=self.config.refresh_token,
                token_uri=_TOKEN_URI,
                client_id=self.config.client_id,
                client_secret=self.config.client_secret,
                scopes=_SCOPES,
            )
        return self._credentials

    def _get_service(self) -> Any:
        if self._service is not None:
            return self._service
        credentials = self._get_credentials()
        try:
            self._service = build(
                "calendar",
                "v3",
                credentials=credentials,
                cache_discovery=False,
                static_discovery=False,
            )
        except (GoogleAuthError, OSError) as exc:
            raise CalendarNetworkError(
                f"No se pudo inicializar el cliente de Calendar: {exc}"
            ) from exc
        return self._service

    def ping(self) -> bool:
        """Verifica que las credenciales OAuth sean válidas refrescando el
        token de acceso (no requiere ningún evento específico).

        Returns:
            True si las credenciales funcionan.

        Raises:
            CalendarAuthError / CalendarNetworkError según el fallo.
        """
        credentials = self._get_credentials()
        try:
            credentials.refresh(Request())
        except RefreshError as exc:
            raise CalendarAuthError(
                "No se pudo autenticar: el refresh token puede estar revocado, "
                "vencido, o el client_id/client_secret no corresponden al mismo "
                "cliente OAuth con el que se generó. Vuelve a autorizar el "
                "conector para obtener un refresh token nuevo."
            ) from exc
        except (socket.error, TimeoutError, OSError) as exc:
            raise CalendarNetworkError(
                f"No se pudo conectar con Google OAuth: {exc}"
            ) from exc
        self._logger.info("Ping exitoso: credenciales OAuth válidas.")
        return True

    # ------------------------------------------------------------------ #
    # Capacidad 1 — Crear un evento
    # ------------------------------------------------------------------ #

    def create_event(
        self,
        summary: str,
        start: str,
        end: str,
        description: str | None = None,
        location: str | None = None,
        attendees: list[str] | None = None,
        timezone: str | None = None,
        calendar_id: str = "primary",
    ) -> dict[str, Any]:
        """Crea un evento en el calendario.

        Args:
            summary: título del evento.
            start: inicio en ISO 8601. Con hora ("2026-07-20T15:00:00")
                crea un evento con horario; solo fecha ("2026-07-20")
                crea un evento de día completo.
            end: fin en ISO 8601 (mismo formato que start). En eventos de
                día completo el fin es EXCLUSIVO (un evento de un solo día
                el 20 termina el "2026-07-21").
            description: descripción del evento (opcional).
            location: ubicación (opcional).
            attendees: lista de correos de invitados (opcional; reciben
                la invitación por correo).
            timezone: zona horaria IANA (ej. "America/Bogota"). Necesaria
                si start/end llevan hora sin offset (+00:00 / Z).
            calendar_id: calendario destino (default "primary", el
                calendario principal de la cuenta autenticada).

        Returns:
            Dict del evento creado: id, summary, start, end, url, ...

        Ejemplo:
            >>> client.create_event(
            ...     "Reunión de seguimiento",
            ...     start="2026-07-20T15:00:00",
            ...     end="2026-07-20T16:00:00",
            ...     timezone="America/Bogota",
            ...     attendees=["cliente@empresa.com"],
            ... )
            {'id': 'abc123', 'summary': 'Reunión de seguimiento', ...}
        """
        summary = _validate_non_empty(summary, "summary")
        body: dict[str, Any] = {
            "summary": summary,
            "start": _to_event_time(start, timezone),
            "end": _to_event_time(end, timezone),
        }
        if description:
            body["description"] = description
        if location:
            body["location"] = location
        if attendees:
            body["attendees"] = [
                {"email": email.strip()} for email in attendees if email.strip()
            ]
        service = self._get_service()
        try:
            event = (
                service.events()
                .insert(calendarId=calendar_id, body=body, sendUpdates="all")
                .execute(num_retries=1)
            )
        except (RefreshError, GoogleAuthError) as exc:
            raise CalendarAuthError(
                f"No se pudo autenticar: el token OAuth/credenciales pueden "
                f"estar revocados, vencidos o ser inválidos. Vuelve a "
                f"autorizar el conector. Detalle: {exc}"
            ) from exc
        except HttpError as exc:
            raise _wrap_http_error(exc) from exc
        self._logger.info("Evento '%s' creado (id=%s)", summary, event.get("id"))
        return _simplify_event(event)

    # ------------------------------------------------------------------ #
    # Capacidad 2 — Listar eventos
    # ------------------------------------------------------------------ #

    def list_events(
        self,
        time_min: str | None = None,
        time_max: str | None = None,
        query: str | None = None,
        max_results: int = 50,
        calendar_id: str = "primary",
    ) -> list[dict[str, Any]]:
        """Lista eventos del calendario ordenados por fecha de inicio.

        Los eventos recurrentes se expanden en sus instancias individuales.

        Args:
            time_min: solo eventos que terminen después de este instante
                (ISO 8601 con zona, ej. "2026-07-20T00:00:00Z"). Opcional.
            time_max: solo eventos que empiecen antes de este instante.
                Opcional.
            query: búsqueda de texto libre (título, descripción,
                ubicación, invitados). Opcional.
            max_results: máximo de eventos a retornar (1-250, default 50).
            calendar_id: calendario a consultar (default "primary").

        Returns:
            Lista de dicts: id, summary, start, end, all_day, status,
            organizer, attendees, url.

        Ejemplo:
            >>> client.list_events(
            ...     time_min="2026-07-20T00:00:00Z",
            ...     time_max="2026-07-27T00:00:00Z",
            ... )
            [{'id': 'abc123', 'summary': 'Reunión de equipo', ...}]
        """
        if not 1 <= max_results <= _MAX_RESULTS_LIMIT:
            raise CalendarDataError(
                f"max_results debe estar entre 1 y {_MAX_RESULTS_LIMIT}."
            )
        params: dict[str, Any] = {
            "calendarId": calendar_id,
            "maxResults": max_results,
            "singleEvents": True,
            "orderBy": "startTime",
        }
        if time_min:
            params["timeMin"] = time_min
        if time_max:
            params["timeMax"] = time_max
        if query:
            params["q"] = query
        service = self._get_service()
        try:
            result = service.events().list(**params).execute(num_retries=1)
        except (RefreshError, GoogleAuthError) as exc:
            raise CalendarAuthError(
                f"No se pudo autenticar: el token OAuth/credenciales pueden "
                f"estar revocados, vencidos o ser inválidos. Vuelve a "
                f"autorizar el conector. Detalle: {exc}"
            ) from exc
        except HttpError as exc:
            raise _wrap_http_error(exc) from exc
        events = [_simplify_event(e) for e in result.get("items", [])]
        self._logger.info(
            "Listados %d eventos del calendario %s", len(events), calendar_id
        )
        return events

    # ------------------------------------------------------------------ #
    # Capacidad 3 — Cancelar un evento
    # ------------------------------------------------------------------ #

    def cancel_event(
        self, event_id: str, calendar_id: str = "primary"
    ) -> dict[str, Any]:
        """Cancela (elimina) un evento del calendario. Los invitados
        reciben la notificación de cancelación por correo.

        Args:
            event_id: ID del evento (el campo "id" de list_events o
                create_event).
            calendar_id: calendario del evento (default "primary").

        Returns:
            Dict con: id, cancelled=True.

        Ejemplo:
            >>> client.cancel_event("abc123")
            {'id': 'abc123', 'cancelled': True}
        """
        event_id = _validate_non_empty(event_id, "event_id")
        service = self._get_service()
        try:
            service.events().delete(
                calendarId=calendar_id, eventId=event_id, sendUpdates="all"
            ).execute(num_retries=1)
        except (RefreshError, GoogleAuthError) as exc:
            raise CalendarAuthError(
                f"No se pudo autenticar: el token OAuth/credenciales pueden "
                f"estar revocados, vencidos o ser inválidos. Vuelve a "
                f"autorizar el conector. Detalle: {exc}"
            ) from exc
        except HttpError as exc:
            raise _wrap_http_error(exc) from exc
        self._logger.info("Evento %s cancelado", event_id)
        return {"id": event_id, "cancelled": True}
