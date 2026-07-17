# Conector Google Calendar (CON-009)

Conector Ruvic para Google Calendar (cuenta personal o Google Workspace).
Permite crear eventos (con horario o de día completo, con invitados),
listar los eventos de un rango de fechas con búsqueda por texto, y
cancelar eventos notificando a los invitados, usando OAuth2 con un
refresh token obtenido una única vez durante la configuración.

## Instalación

```bash
pip install git+https://github.com/Dgirto/Calendar.git#subdirectory=lib
```

Python 3.10+. Dependencias: `google-auth` y `google-api-python-client`.

## Obtener credenciales

El formulario del conector ofrece 3 formas de autorizar (mismo patrón que los conectores `gmail`, `sheets`, `drive_oauth` y `docs`):

### Opción recomendada: "Autorizar con Google"

Guarda la instancia y pulsa **Autorizar** — usa la app OAuth propia de la plataforma Ruvic, no requiere que tú crees nada en Google Cloud Console.

### Opción "Usar credenciales propias" o pruebas locales

Si ya configuraste otro conector de Google (Gmail, Sheets, Drive, Docs)
para esta misma cuenta, puedes **reutilizar el mismo proyecto, pantalla
de consentimiento y cliente OAuth** — solo falta habilitar la Calendar API.

1. Crea (o reutiliza) un proyecto en [Google Cloud Console](https://console.cloud.google.com/).
2. Habilita la **Google Calendar API** (buscar "Google Calendar API" → Habilitar).
3. Configura la pantalla de consentimiento OAuth si no existe ya, con tu correo en "Usuarios de prueba".
4. Crea (o reutiliza) un cliente OAuth:
   - Para "Usar credenciales propias" en Ruvic: tipo **Aplicación web**, con URI de redirección `{WEB_URL}/api/v1/connectors/oauth/callback`.
   - Para pruebas locales con `get_refresh_token.py`: tipo **Aplicación de escritorio**.
5. Copia el **Client ID** y **Client Secret**.

Para pruebas locales, obtén el refresh token una sola vez:

```bash
pip install google-auth-oauthlib
python get_refresh_token.py --client-id TU_CLIENT_ID --client-secret TU_CLIENT_SECRET
```

> **Importante:** mientras la app de OAuth esté en estado "Testing" en
> Google Cloud, el refresh token puede expirar a los 7 días de
> inactividad. Para uso productivo continuo, publica la app o usa el
> modo "Autorizar con Google".

## Uso

```python
from ruvic_calendar_connector import CalendarClient

client = CalendarClient()  # lee RUVIC_CALENDAR_* del entorno

# Crear un evento
event = client.create_event(
    "Reunión de seguimiento",
    start="2026-07-20T15:00:00",
    end="2026-07-20T16:00:00",
    timezone="America/Bogota",
    attendees=["cliente@empresa.com"],
)

# Listar eventos de la semana
events = client.list_events(
    time_min="2026-07-20T00:00:00Z",
    time_max="2026-07-27T00:00:00Z",
)

# Cancelar un evento
client.cancel_event(event["id"])
```

Ver [SKILL.md](SKILL.md) para la referencia completa de operaciones y manejo de errores.

## Variables de entorno

| Variable | Obligatoria | Contenido |
|----------|-------------|-----------|
| `RUVIC_CALENDAR_CLIENT_ID` | Sí | Client ID del cliente OAuth |
| `RUVIC_CALENDAR_CLIENT_SECRET` | Sí | Client Secret del mismo cliente |
| `RUVIC_CALENDAR_REFRESH_TOKEN` | Sí | Refresh token de la cuenta autorizada |
| `RUVIC_CALENDAR_REQUEST_TIMEOUT` | No | Timeout en segundos (default 30) |

## Pruebas

```bash
# Prueba de conexión (refresca el access token)
python test_connection.py

# Validación end-to-end: crea un evento de prueba, lo lista y lo cancela
python validate_local.py
```

## Permisos y seguridad

- Scope único: `https://www.googleapis.com/auth/calendar.events` — crear,
  listar y cancelar eventos. **No** puede cambiar la configuración de los
  calendarios, ni compartirlos, ni acceder a correo/archivos de la cuenta.
- Las credenciales viven solo en variables de entorno; la librería nunca
  las registra en logs.
- Revocación inmediata: retira el acceso de la app en
  [myaccount.google.com/permissions](https://myaccount.google.com/permissions).

## Estructura

```text
CON-009/
├── manifest.json          # definición del conector para el catálogo Ruvic
├── SKILL.md               # skill para el agente (operaciones y ejemplos)
├── get_refresh_token.py   # utilidad one-shot para obtener el refresh token
├── test_connection.py     # prueba de conexión estándar
├── validate_local.py      # validación end-to-end de las 3 capacidades
├── docs/                  # guía de configuración para el portal
└── lib/                   # paquete pip-instalable ruvic-calendar-connector
    └── ruvic_calendar_connector/
```
