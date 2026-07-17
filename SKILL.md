---
name: calendar
description: >
  Usa la librería ruvic_calendar_connector para gestionar eventos de
  Google Calendar - crear un evento con horario o de día completo, con
  invitados (create_event), listar los eventos de un rango de fechas con
  búsqueda por texto (list_events) y cancelar un evento notificando a
  los invitados (cancel_event). Úsala cuando el usuario pida agendar,
  programar o cancelar una reunión o cita, revisar su agenda, o buscar
  eventos en su calendario de Google.
triggers:
- google calendar
- calendario
- evento
- eventos
- reunión
- agendar
- agenda
- cita
- programar reunión
- cancelar evento
---

# Conector Google Calendar (ruvic_calendar_connector)

Librería Python para crear, listar y cancelar eventos de Google Calendar (cuenta personal o Google Workspace). Está **preinstalada en el runtime** cuando el conector está configurado (si no, instálala con `pip install git+https://github.com/Dgirto/Calendar.git#subdirectory=lib`). Usa la API oficial de Calendar con OAuth2 y un refresh token obtenido una única vez durante la configuración.

## Regla crítica de credenciales

El código generado **NUNCA hardcodea credenciales**. Siempre se leen de variables de entorno, disponibles cuando el conector `calendar` está configurado:

| Variable | Contenido |
|----------|-----------|
| `RUVIC_CALENDAR_CLIENT_ID` | Client ID del cliente OAuth de Google Cloud |
| `RUVIC_CALENDAR_CLIENT_SECRET` | Client Secret del mismo cliente OAuth |
| `RUVIC_CALENDAR_REFRESH_TOKEN` | Refresh token obtenido al autorizar el acceso |
| `RUVIC_CALENDAR_REQUEST_TIMEOUT` | (opcional) timeout en segundos, default 30 |

Estas mismas variables se usan sin importar cuál de los 3 modos de autorización eligió el usuario en el formulario (Autorizar con Google, credenciales propias, o refresh token manual).

Si estas variables NO existen, el conector no está configurado: no generes código que lo use; indica al usuario que lo configure en **Settings → Conectores**. El código generado **NUNCA** usa nombres con segmento de alias (`_DEFAULT_INSTANCIA_`, `_PRODUCCION_`, etc.) salvo que aparezcan en una sección autogenerada `## Variables en tu entorno` al final de este skill.

## Conexión (siempre igual)

```python
from ruvic_calendar_connector import CalendarClient

client = CalendarClient()  # lee RUVIC_CALENDAR_* del entorno automáticamente
```

## Formato de fechas

- Con hora: ISO 8601, ej. `"2026-07-20T15:00:00"` + `timezone="America/Bogota"` (o con offset: `"2026-07-20T15:00:00-05:00"`).
- Día completo: solo fecha, ej. `"2026-07-20"`. El `end` de eventos de día completo es **exclusivo** (evento de un día el 20 → `end="2026-07-21"`).
- En `list_events`, `time_min`/`time_max` requieren zona horaria (`Z` u offset), ej. `"2026-07-20T00:00:00Z"`.

## Capacidad 1 — Crear un evento

```python
event = client.create_event(
    "Reunión de seguimiento",
    start="2026-07-20T15:00:00",
    end="2026-07-20T16:00:00",
    timezone="America/Bogota",
    description="Revisión mensual de avances.",
    location="Google Meet",
    attendees=["cliente@empresa.com"],   # opcional; reciben invitación por correo
)
print(event["id"], event["url"])
```

Parámetros opcionales: `description`, `location`, `attendees`, `timezone`, `calendar_id` (default `"primary"`).

## Capacidad 2 — Listar eventos

```python
events = client.list_events(
    time_min="2026-07-20T00:00:00Z",
    time_max="2026-07-27T00:00:00Z",
    query="seguimiento",     # opcional: búsqueda por texto
    max_results=50,          # 1-250
)
for e in events:
    print(e["start"], e["summary"], e["id"])
```

Cada evento retorna: `id`, `summary`, `description`, `location`, `start`, `end`, `all_day`, `status`, `organizer`, `attendees`, `url`. Los eventos recurrentes vienen expandidos en instancias individuales.

## Capacidad 3 — Cancelar un evento

```python
client.cancel_event("abc123")            # id obtenido de list_events/create_event
# {'id': 'abc123', 'cancelled': True}
```

Los invitados reciben la notificación de cancelación por correo.

## Manejo de errores

```python
from ruvic_calendar_connector import (
    CalendarAuthError,      # credenciales inválidas o token revocado
    CalendarNetworkError,   # sin conexión, timeout o error temporal del servidor
    CalendarDataError,      # evento/calendario inexistente o parámetros inválidos
)

try:
    events = client.list_events()
except CalendarAuthError:
    print("Vuelve a autorizar el conector en Settings → Conectores.")
except CalendarNetworkError:
    print("Reintenta en unos segundos.")
except CalendarDataError as exc:
    print(f"Revisa los datos: {exc}")
```

Todas las excepciones heredan de `CalendarConnectorError`; ninguna operación deja escapar errores crudos del cliente HTTP.
