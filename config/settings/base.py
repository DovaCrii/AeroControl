from datetime import timedelta
from pathlib import Path
from decouple import config
from django.contrib.messages import constants as message_constants
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# LV-252: **un mensaje de error salía sin color.** `base.html` dibuja cada mensaje
# como `alert-{{ message.tags }}`, y la etiqueta que Django le pone a
# `messages.error` es `error` — así que el HTML decía `alert-error`, una clase que
# no existe ni en Bootstrap (que usa `alert-danger`) ni en `app.css`. Los 32
# `messages.error` de la aplicación se veían como texto suelto, sin el rojo que los
# distingue de un aviso cualquiera. Mismo defecto que las clases fantasma de
# `LV-246` y `LV-247`: una clase desconocida no falla, no pinta.
MESSAGE_TAGS = {message_constants.ERROR: "danger"}
SECRET_KEY = config("SECRET_KEY")
DEBUG = config("DEBUG", default=False, cast=bool)
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "crispy_forms",
    "crispy_bootstrap5",
    "rest_framework",
    "rest_framework.authtoken",
    "axes",
    "apps.core",
    "apps.registry",
    "apps.compliance",
    "apps.operations",
    "apps.maintenance",
    "apps.workboard",
    "apps.geo",
    "apps.dashboard",
    # R0 del informe mensual RPA. Va al final porque **sólo lee**: no define
    # dominio ni lo modifica, así que ninguna app anterior depende de ella.
    "apps.reporting",
    # LV-305: asistente de consulta con IA. PROTOTIPO, apagado por omisión y sólo en demo.
    "apps.assistant",
    # LV-343: ciudad predeterminada del widget del tiempo, por persona.
    "apps.weather",
    # LV-358: sección «Entorno» (tiempo, centelleo GNSS y, después, espacio aéreo). Sin modelos.
    "apps.environment",
    # LV-357: espacio aéreo y aeródromos (catálogo importado, sin datos en git).
    "apps.airspace",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # LV-613: after WhiteNoise (which serves static files already compressed)
    # and before everything that writes the body, so it compresses the result.
    "apps.core.compression.HtmlGZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    # LV-672: before CommonMiddleware, or its slash redirect would answer for /admin.
    "apps.core.admin_access.AdminAccessMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.core.middleware.RequestMetricsMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # LV-624: deja a mano quién hace la petición para las reglas en señales.
    "apps.core.actor.ActorMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # django-axes must sit last so it sees the fully resolved request/user and
    # can turn a locked-out login attempt into its lockout response.
    "axes.middleware.AxesMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.compliance.context_processors.unresolved_alert_count",
                # UX-31: los atajos del rol. Va acá y no en cada vista porque el
                # menú vive en `base.html`, o sea en todas las pantallas.
                "apps.core.context_processors.role_shortcuts",
                # LV-324: el módulo de la barra al que pertenece la pantalla (cabecera y fondo).
                "apps.core.context_processors.nav_module",
                "apps.core.official_links.official_links",
                # LV-381 F1: el menú lateral como datos, con el permiso de cada entrada.
                "apps.core.context_processors.sidebar_menu",
                "apps.assistant.context_processors.assistant_panel",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
DB_ENGINE = config("DB_ENGINE", default="sqlite3")
if DB_ENGINE in {"postgres", "postgresql"}:
    db_options = {}
    db_sslmode = config("DB_SSLMODE", default="")
    if db_sslmode:
        db_options["sslmode"] = db_sslmode
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("DB_NAME"),
            "USER": config("DB_USER"),
            "PASSWORD": config("DB_PASSWORD", default=""),
            "HOST": config("DB_HOST", default="127.0.0.1"),
            "PORT": config("DB_PORT", default="5432"),
            "CONN_MAX_AGE": config("DB_CONN_MAX_AGE", default=60, cast=int),
            "OPTIONS": db_options,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": config("DB_PATH"),
            # SQLite serialises writers. With the nightly jobs and the audit
            # middleware writing on every mutating request, the 5s default
            # timeout produced intermittent "database is locked" that the
            # middleware's except swallowed - audit events were being lost
            # silently. WAL lets readers proceed during a write; NORMAL is the
            # documented safe synchronous level under WAL.
            "OPTIONS": {
                "timeout": 20,
                # LV-403: BEGIN IMMEDIATE takes the write lock at the start of
                # every transaction. With the default (DEFERRED) a transaction
                # that reads and then writes fails at once with "database is
                # locked" when another writer got in between, ignoring
                # busy_timeout, and `select_for_update()` is a no-op on SQLite.
                "transaction_mode": "IMMEDIATE",
                "init_command": (
                    "PRAGMA journal_mode=WAL;"
                    "PRAGMA synchronous=NORMAL;"
                    "PRAGMA busy_timeout=20000;"
                ),
            },
        }
    }
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    # LV-673: the stock rule, plus revoking the API tokens on a password change.
    {"NAME": "apps.core.password_validation.RevokingMinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "es"
LANGUAGES = [
    ("en", _("English")),
    ("es", _("Spanish")),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
# The operation runs in Chile, and this decides what "today" means everywhere:
# expiry counters, the digest, the alert horizon and the report period all read
# it. With UTC the project disagreed with the operator's calendar for four hours
# every evening. Configurable so a deployment elsewhere does not need a patch.
TIME_ZONE = config("TIME_ZONE", default="America/Santiago")
USE_I18N = True
USE_TZ = True
# Contact block printed on the report letterhead (cover footer, print footer of the
# catastro). Every field is optional and has NO default: this repository is public and a
# made-up address printed on a signed document is worse than none (LV-480). Each deployment
# may set the real values in its environment; a field left empty is simply not printed, and
# with all four empty there is no contact block at all.
REPORT_CONTACT_ADDRESS = config("REPORT_CONTACT_ADDRESS", default="")
REPORT_CONTACT_WEB = config("REPORT_CONTACT_WEB", default="")
REPORT_CONTACT_PHONE = config("REPORT_CONTACT_PHONE", default="")
REPORT_CONTACT_EMAIL = config("REPORT_CONTACT_EMAIL", default="")
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = Path(config("DOCUMENTS_DIR", default=str(BASE_DIR / "media")))
DOCUMENTS_ROOT = Path(config("DOCUMENTS_DIR", default=str(BASE_DIR / "media")))
# LV-401: respaldos que se conservan (base y documentos), por cantidad.
BACKUP_KEEP = config("BACKUP_KEEP", default=14, cast=int)
# LV-401: respaldos que se conservan (base y documentos), por cantidad.
BACKUP_KEEP = config("BACKUP_KEEP", default=14, cast=int)
# LV-429: lector de logs DJI. Binario del envoltorio `tools/dji-log-json` (vacío: sin lector) y
# clave de la API de DJI; ambos sólo por entorno. La clave nunca se escribe en logs ni mensajes.
DJI_LOG_PARSER_BIN = config("DJI_LOG_PARSER_BIN", default="")
DJI_API_KEY = config("DJI_API_KEY", default="")
DOCUMENTS_STORAGE_BACKEND = config("DOCUMENTS_STORAGE_BACKEND", default="local")
DOCUMENTS_STORAGE_BUCKET = config("DOCUMENTS_STORAGE_BUCKET", default="")
DOCUMENTS_STORAGE_ENDPOINT_URL = config("DOCUMENTS_STORAGE_ENDPOINT_URL", default="")
DOCUMENTS_STORAGE_REGION = config("DOCUMENTS_STORAGE_REGION", default="")
DOCUMENTS_STORAGE_ACCESS_KEY = config("DOCUMENTS_STORAGE_ACCESS_KEY", default="")
DOCUMENTS_STORAGE_SECRET_KEY = config("DOCUMENTS_STORAGE_SECRET_KEY", default="")
DOCUMENTS_ANTIVIRUS_COMMAND = config("DOCUMENTS_ANTIVIRUS_COMMAND", default="")
# LV-96: seconds to wait for a verdict before treating the scan as failed.
# `clamscan` reloads its whole signature database on every invocation, so a cold
# call takes tens of seconds -- 120 leaves room for that while still bounding the
# worker. A hung scanner with no timeout is a page that never answers, which is
# the least diagnosable failure this path can produce.
DOCUMENTS_ANTIVIRUS_TIMEOUT = config(
    "DOCUMENTS_ANTIVIRUS_TIMEOUT", default=120, cast=int
)

# Upload limits made explicit: Django's defaults are 2.5 MB each and easy to hit
# unknowingly. FILE_UPLOAD_MAX_MEMORY_SIZE only decides when a *file* upload
# spills from memory to a temp file (documents cap at 20 MB in the form, so they
# already stream). DATA_UPLOAD_MAX_MEMORY_SIZE bounds the non-file request body,
# which is what the BLOQUE GEO plan commit uses: a JSON payload capped at 8 MB
# (see docs/dev/geo-editor-plan.md), so the limit is raised to fit it plus headroom.
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024

# Base map providers for the geo editor island (GEO-7). No API keys: OSM streets
# and Esri World Imagery, both raster/XYZ, provider-swappable via config. Names
# are English source labels (proper nouns), shown in the map's layer switcher.
# The tile host list must stay in sync with the CSP img-src in
# apps/core/middleware.py.
#
# LV-239: `"default": True` marca cuál se dibuja al abrir el plan, y es el
# **satélite** por pedido del usuario. El área de un plan es terreno —un tranque,
# una ladera, un rajo—, y sobre el callejero la circunferencia queda flotando en
# blanco: hay que cambiar de capa antes de poder mirar nada, todas las veces.
#
# ⚠️ **La marca es explícita a propósito.** El editor tomaba "el primero de la
# lista", así que la capa inicial dependía del **orden** de este literal: alguien
# que reordene por prolijidad cambia lo que ve el operador al abrir, y nada en
# ninguno de los dos archivos lo dice. El orden se conserva tal cual estaba
# —sólo decide el orden del selector, que es cosmético— y quien manda es la
# marca. Sin ninguna marcada, el editor vuelve a tomar la primera.
GEO_TILE_PROVIDERS = [
    {
        "id": "streets",
        "name": "Streets (OpenStreetMap)",
        "url": "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors",
        "maxZoom": 19,
    },
    {
        "id": "satellite",
        "name": "Satellite (Esri)",
        "url": (
            "https://server.arcgisonline.com/ArcGIS/rest/services/"
            "World_Imagery/MapServer/tile/{z}/{y}/{x}"
        ),
        "attribution": "Esri, Maxar, Earthstar Geographics",
        "maxZoom": 19,
        "default": True,
    },
]

# LV-357: "near" for the airspace screen, in km (the person's decision of 2026-10-20; shown with NM).
AIRSPACE_NEAR_KM = config("AIRSPACE_NEAR_KM", default=10, cast=float)

# LV-361: from how many metres an AIP zone counts as a discrepancy against the Google map. It is
# the person's decision and has none yet: unset, the cross-check shows the measured distance
# with no verdict (`measured`).
AIRSPACE_CROSSCHECK_THRESHOLD_M = config(
    "AIRSPACE_CROSSCHECK_THRESHOLD_M",
    default="",
    cast=lambda value: float(value) if str(value).strip() else None,
)

# R8.1 (ISO 8.1 meteorological review). The project's only outgoing HTTP call.
# LV-353: ON by default (the person's decision of 2026-10-20); WEATHER_ENABLED=False
# restores the zero-outgoing-calls property. The call is server-side only, so the CSP below is
# unaffected (no connect-src exception).
# LV-365 (2026-10-21): the provider is MET Norway by default (NLOD 2.0 / CC BY 4.0, commercial
# use allowed, no key); `open_meteo` stays for a paid plan or a self-hosted server. MET requires a
# User-Agent naming the app and a contact: WEATHER_USER_AGENT comes from the environment only --
# never the (public) repo -- and without it MET is NOT called (the card says "not available").
WEATHER_ENABLED = config("WEATHER_ENABLED", default=True, cast=bool)
WEATHER_PROVIDER = config("WEATHER_PROVIDER", default="met_norway")
WEATHER_USER_AGENT = config("WEATHER_USER_AGENT", default="")
WEATHER_API_URL = config(
    "WEATHER_API_URL",
    default=(
        "https://api.open-meteo.com/v1/forecast"
        if WEATHER_PROVIDER.strip().lower() == "open_meteo"
        else "https://api.met.no/weatherapi/locationforecast/2.0/complete"
    ),
)
# Short on purpose: a slow third party must not hold a gunicorn worker.
WEATHER_TIMEOUT_SECONDS = config("WEATHER_TIMEOUT_SECONDS", default=4, cast=int)
WEATHER_CACHE_SECONDS = config("WEATHER_CACHE_SECONDS", default=3600, cast=int)
# LV-342: informative weather card on the main page. Open-Meteo's free tier is for
# non-commercial use only, so it is NOT the default any more (LV-365): a paid plan or self-hosted
# server (WEATHER_PROVIDER=open_meteo + WEATHER_API_KEY / WEATHER_API_URL) meets the commercial
# licence. MET Norway needs no key. The key comes from the environment only -- never the repo.
WEATHER_API_KEY = config("WEATHER_API_KEY", default="")
WEATHER_GEOCODING_URL = config(
    "WEATHER_GEOCODING_URL", default="https://geocoding-api.open-meteo.com/v1/search"
)
# LV-366: city search is LOCAL first (BCN communes, no network). Nominatim (OpenStreetMap) is OPTIONAL
# and OFF: 1 request/second, cached, no autocomplete, needs WEATHER_USER_AGENT; results must credit
# "(c) OpenStreetMap contributors".
WEATHER_NOMINATIM_ENABLED = config(
    "WEATHER_NOMINATIM_ENABLED", default=False, cast=bool
)
WEATHER_NOMINATIM_URL = config(
    "WEATHER_NOMINATIM_URL", default="https://nominatim.openstreetmap.org/search"
)
WEATHER_PANEL_CACHE_SECONDS = config(
    "WEATHER_PANEL_CACHE_SECONDS", default=1800, cast=int
)
# Demo without Internet: serve bundled sample JSON. Ignored unless DEBUG.
WEATHER_FAKE_FIXTURE = config("WEATHER_FAKE_FIXTURE", default=False, cast=bool)
# LV-354: ISO local time ("2026-10-19T19:30") that pins "now" for the sky scene. Only honoured
# with DEBUG and WEATHER_FAKE_FIXTURE; ignored in production.
WEATHER_FAKE_NOW = config("WEATHER_FAKE_NOW", default="")
# Referential thresholds for informative weather events (NOT flight conditions).
WEATHER_EVENT_WIND_KMH = config("WEATHER_EVENT_WIND_KMH", default=40, cast=float)
WEATHER_EVENT_GUST_KMH = config("WEATHER_EVENT_GUST_KMH", default=60, cast=float)
WEATHER_EVENT_RAIN_MM_24H = config("WEATHER_EVENT_RAIN_MM_24H", default=20, cast=float)
WEATHER_EVENT_VISIBILITY_M = config(
    "WEATHER_EVENT_VISIBILITY_M", default=1000, cast=float
)
WEATHER_EVENT_HEAT_C = config("WEATHER_EVENT_HEAT_C", default=35, cast=float)
WEATHER_EVENT_FROST_C = config("WEATHER_EVENT_FROST_C", default=0, cast=float)

# LV-352: GNSS scintillation card (informative, NO external calls, no data licence). Values come
# from GEOCOM's news item (night, September-April, near midnight, peak 2025, effects until 2028).
# The 21-03 hours are OUR interpretation of "near midnight". Months are numbers, years "from-to".
GNSS_SCINTILLATION_ENABLED = config(
    "GNSS_SCINTILLATION_ENABLED", default=True, cast=bool
)
GNSS_SCINT_MONTHS = config("GNSS_SCINT_MONTHS", default="9,10,11,12,1,2,3,4")
GNSS_SCINT_NIGHT_START = config("GNSS_SCINT_NIGHT_START", default=21, cast=int)
GNSS_SCINT_NIGHT_END = config("GNSS_SCINT_NIGHT_END", default=3, cast=int)
GNSS_SCINT_PEAK_HOUR = config("GNSS_SCINT_PEAK_HOUR", default=0, cast=int)
GNSS_SCINT_YEARS = config("GNSS_SCINT_YEARS", default="2025-2028")
# LV-354: the window starts this many minutes after the forecast sunset (the fixed
# GNSS_SCINT_NIGHT_START hour is the fallback when there is no forecast).
GNSS_SCINT_SUNSET_OFFSET_MIN = config(
    "GNSS_SCINT_SUNSET_OFFSET_MIN", default=60, cast=int
)
GNSS_SCINT_SOURCE_URL = config(
    "GNSS_SCINT_SOURCE_URL",
    default="https://www.geocom.cl/blogs/news/nuevo-portal-de-monitoreo-de-perturbaciones-ionosfericas",
)
GNSS_SCINT_PORTAL_URL = config(
    "GNSS_SCINT_PORTAL_URL", default="https://centelleo.geocom.cl"
)

# X.4b (ADR-0002 phase 2): reading AeroLink's battery inventory. Opt-in for the
# same reason as the weather call -- with no URL configured nothing is fetched
# and the zero-outgoing-calls property holds. Both services live on the same
# VM's internal network, so this is normally a localhost URL and never crosses
# the public internet.
# Debe incluir el prefijo de versión: el cliente sólo concatena
# "/devices/?kind=battery". Ej.: http://127.0.0.1:8081/api/v1
AEROLINK_API_URL = config("AEROLINK_API_URL", default="")
AEROLINK_API_TOKEN = config("AEROLINK_API_TOKEN", default="")
AEROLINK_TIMEOUT_SECONDS = config("AEROLINK_TIMEOUT_SECONDS", default=10, cast=int)

# LV-399: imágenes oficiales (foto del fabricante por modelo de aeronave y banner de los
# sistemas DGAC) que quien administra carga una vez, subiendo el archivo o pegando una URL
# que el servidor descarga. Se guardan en el almacenamiento de documentos (fuera de git) y
# se sirven por una vista propia. Cada lista admite el host y **todos sus subdominios**;
# la descarga exige https, no sigue redirecciones y rechaza IP privadas o locales
# (`apps/core/official_images.py`). Separadas por coma en el entorno.
OFFICIAL_IMAGE_ALLOWED_HOSTS = config(
    "OFFICIAL_IMAGE_ALLOWED_HOSTS",
    default="dji.com,www.dji.com,enterprise.dji.com,dl.djicdn.com,www-cdn.djiits.com",
    cast=lambda value: [h.strip().lower() for h in value.split(",") if h.strip()],
)
OFFICIAL_LINK_IMAGE_ALLOWED_HOSTS = config(
    "OFFICIAL_LINK_IMAGE_ALLOWED_HOSTS",
    default="dgac.gob.cl",
    cast=lambda value: [h.strip().lower() for h in value.split(",") if h.strip()],
)
OFFICIAL_IMAGE_MAX_BYTES = config(
    "OFFICIAL_IMAGE_MAX_BYTES", default=5 * 1024 * 1024, cast=int
)
OFFICIAL_IMAGE_TIMEOUT_SECONDS = config(
    "OFFICIAL_IMAGE_TIMEOUT_SECONDS", default=10, cast=int
)

CSP_REPORT_ONLY = config("CSP_REPORT_ONLY", default=True, cast=bool)
# Where the browser posts CSP violation reports. Defaults to the app's own
# logging endpoint; set empty to omit the report-uri directive entirely.
CSP_REPORT_URI = config("CSP_REPORT_URI", default="/csp-report/")

# Notifications. Only variable *names* live in the repo; hosts, users and
# passwords come from the environment. With no EMAIL_HOST configured the
# console backend is used, so a misconfigured deployment prints the digest
# instead of failing or silently dropping it.
# LV-182: esto era la familia `EMAIL_*`, que **Django 6.1 deprecó entera** en
# favor de `MAILERS` y que 7.0 elimina. Se migró antes de cargar las credenciales
# reales y no después, porque configurarlas sobre la API vieja habría sido
# hacerlo dos veces.
#
# **Los nombres de las variables de entorno NO cambian.** Lo que cambia es cómo
# Django las lee: `/etc/aerocontrol.env` en `p340` sigue sirviendo tal cual, y
# ese archivo es 600 root — un renombre habría exigido editarlo a mano en la VM
# para no perder el correo justo cuando se lo va a encender.
SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
_EMAIL_HOST = config("EMAIL_HOST", default="")
# LV-119: implicit SSL on 465 is a legitimate configuration and there was no
# variable for it. Django rejects TLS and SSL together with a ValueError raised
# *when sending* -- i.e. in production, at night, inside the scheduled job -- so
# TLS stops being the default as soon as someone asks for SSL, rather than
# demanding they also remember to turn TLS off by hand.
_EMAIL_USE_SSL = config("EMAIL_USE_SSL", default=False, cast=bool)
# Con `EMAIL_HOST` vacío, el backend de consola: un despliegue mal configurado
# **imprime** el digest en vez de fallar o de tragárselo en silencio.
_EMAIL_BACKEND = config(
    "EMAIL_BACKEND",
    default=(
        SMTP_BACKEND
        if _EMAIL_HOST
        else "django.core.mail.backends.console.EmailBackend"
    ),
)

# Lo que el entorno dice del servidor SMTP, construido **una vez**. Lo leen dos:
# `MAILERS` para configurar el mailer, y `check_email` para informar qué hay
# cargado.
#
# Que `check_email` lo lea de acá y no de `MAILERS` no es un rodeo: con
# `EMAIL_HOST` vacío el backend es el de consola y `MAILERS` **no lleva
# `OPTIONS`**, así que informar desde ahí diría que la contraseña está vacía
# aunque esté puesta — que es exactamente el caso de "la pegué y me olvidé del
# host", el que el informe existe para distinguir.
MAIL_OPTIONS_FROM_ENV = {
    "host": _EMAIL_HOST,
    "port": config("EMAIL_PORT", default=587, cast=int),
    "username": config("EMAIL_HOST_USER", default=""),
    "password": config("EMAIL_HOST_PASSWORD", default=""),
    "use_ssl": _EMAIL_USE_SSL,
    "use_tls": config("EMAIL_USE_TLS", default=not _EMAIL_USE_SSL, cast=bool),
    "timeout": config("EMAIL_TIMEOUT", default=20, cast=int),
}

# **`OPTIONS` sólo cuando el backend es el de SMTP**, y no es una elegancia:
# `MAILERS` es más estricto que los ajustes viejos, que ignoraban en silencio lo
# que no les correspondía. Pasarle `host`/`port`/`username` al backend de consola
# levanta `InvalidMailer` — y ése es justamente el backend que corre hoy en
# `p340`, así que la traducción ingenua habría hecho reventar los trabajos
# nocturnos en vez de imprimir. Verificado antes de escribir esto.
MAILERS = {"default": {"BACKEND": _EMAIL_BACKEND}}
if _EMAIL_BACKEND == SMTP_BACKEND:
    MAILERS["default"]["OPTIONS"] = MAIL_OPTIONS_FROM_ENV

# `DEFAULT_FROM_EMAIL` **no** está deprecado: no es de los once que Django 6.1
# marcó, y sigue siendo el remitente por defecto.
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="aerocontrol@localhost")
# Absolute base for links inside notification emails (no request available).
SITE_BASE_URL = config("SITE_BASE_URL", default="http://localhost:8000").rstrip("/")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "apps.core.api_tokens.ExpiringTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    # The anon rate exists for one endpoint: /api-token/ accepts unauthenticated
    # username/password pairs, and without a throttle it is an offline password
    # oracle. Authenticated traffic gets a generous ceiling that a human UI
    # never reaches but a runaway script does.
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": config("API_THROTTLE_ANON", default="10/min"),
        "user": config("API_THROTTLE_USER", default="300/min"),
        # Scoped ceiling for the geo commit/restore endpoints (GEO-6): a human
        # editor saves a handful of times a minute; a runaway client does not.
        "geo-commit": config("API_THROTTLE_GEO_COMMIT", default="30/min"),
        # Export (GEO-10) rebuilds and zips the document; tighter than commit.
        "geo-export": config("API_THROTTLE_GEO_EXPORT", default="10/min"),
        # X.3: AeroLink resolving airframes by serial. Generous -- it is a
        # machine consumer that may look up a batch after a connectivity gap --
        # but still a ceiling, so a retry loop on their side cannot saturate
        # the operational app that shares this VM.
        "padron": config("API_THROTTLE_PADRON", default="120/min"),
    },
}
# LV-673: days an API token lasts, counted from its creation (0 = never expires), and
# whether /api-token/ hands tokens out at all. See apps/core/api_tokens.py.
API_TOKEN_MAX_AGE_DAYS = config("API_TOKEN_MAX_AGE_DAYS", default=0, cast=int)
API_TOKEN_ENDPOINT_ENABLED = config(
    "API_TOKEN_ENDPOINT_ENABLED", default=True, cast=bool
)
LOGIN_URL = "/accounts/login/"
# LV-672: who reaches /admin/. "all" (default), "tailnet" (only requests carrying the identity
# header of `tailscale serve`, never Funnel visitors) or "off". Anything else closes it.
# See apps/core/admin_access.py and docs/dev/funnel-public-access.md.
ADMIN_ACCESS = config("ADMIN_ACCESS", default="all").strip().lower()
LOGIN_REDIRECT_URL = "/"


def _service_worker_version():
    """`UX-26`: el nombre de la caché del service worker, distinto por despliegue.

    Cambiarlo es lo que hace que el navegador tire lo guardado. Si no cambia,
    quien instaló la aplicación seguiría viendo sin conexión la pantalla del
    despliegue anterior — para siempre, y sin ninguna señal de que eso pasa.

    ⚠️ **Sale del manifiesto de estáticos y no de un paso que alguien recuerde.**
    La primera versión era una variable de entorno que el despliegue tenía que
    pasar, y ése es exactamente el tipo de paso que `HANDOFF` documenta después de
    que se olvidó: no falla, no avisa, y el síntoma aparece semanas más tarde en
    el teléfono de otra persona. `collectstatic` reescribe `staticfiles.json` en
    **cada** corrida, así que su fecha de modificación cambia justo cuando cambia
    lo que hay para guardar, y ese paso ya es obligatorio en este proyecto
    (`ManifestStaticFilesStorage`: sin él las listas dan 500).

    La variable de entorno se conserva y **gana**, para poder forzar la
    invalidación sin tocar los estáticos. Y sin manifiesto —desarrollo, donde no
    se corre `collectstatic`— cae en `dev`, que es correcto: ahí el worker se
    recarga a mano y una caché estable ayuda más que una que cambia sola.
    """
    override = config("SERVICE_WORKER_VERSION", default="")
    if override:
        return override
    try:
        return str(int((STATIC_ROOT / "staticfiles.json").stat().st_mtime))
    except OSError:
        return "dev"


SERVICE_WORKER_VERSION = _service_worker_version()

# ⛔ `UX-26`: el interruptor de la copia sin conexión, **apagado por defecto**.
#
# Apagado no es prudencia genérica: la primera versión dejó la aplicación en
# `ERR_FAILED` en producción el 2026-09-08. El `cache.put` estaba dentro del
# camino de la respuesta, y al rechazar —una 206, una redirigida, la cuota—
# hacía que `respondWith` rechazara: la red estaba bien y la página no cargaba.
# Peor, se cura solo cuando el navegador vuelve a pedir `/sw.js`, así que un
# worker roto sobrevive a un `git revert`.
#
# Con `False`, `/sw.js` sirve un worker que **se desinstala solo** y borra la
# caché: eso es lo que sana a los navegadores que ya se quedaron con el roto,
# sin pedirle a nadie que abra las herramientas del navegador.
#
# Encenderlo es poner `SERVICE_WORKER_ENABLED=True` en el entorno, y **recién
# después de comprobar en un navegador** que la copia sin conexión hace lo que
# dice. El resto de `UX-26` —instalable, manifiesto, el aviso de datos
# guardados— no depende de esto y sigue funcionando.
SERVICE_WORKER_ENABLED = config("SERVICE_WORKER_ENABLED", default=False, cast=bool)

# B7 (Manual Act. 19, Anexo D, D-3 §I) — la regla de inactividad del operador:
# 6 meses sin volar exigen el repaso (cuestionario anual del RPA) antes de volver
# a operar; 2 años, repetir examen general y limitaciones.
#
# **Apagada por defecto**: depende del banco de preguntas REG-019, que aún no
# está cargado en producción, y de la bitácora digital (`FlightRecord`), que casi
# no se usa por persona; encendida hoy bloquearía a casi todos por falta de
# dato. Condición para encenderla: banco REG-019 cargado **y** bitácora usada por
# persona. Encenderla es poner `INACTIVITY_RULE_ENABLED=True` en el entorno
# (`docs/compliance-setup.md`). Apagada no cambia ninguna pantalla.
INACTIVITY_RULE_ENABLED = config("INACTIVITY_RULE_ENABLED", default=False, cast=bool)

# LV-467 — la sección «Cumplimiento del Manual de Operaciones (Act. 19)» del informe
# mensual, **apagada por defecto**: mide los registros del Manual (REG-016, LVE-002,
# REG-018/019/020) que todavía no se cargan en el servicio, así que hoy saldría casi
# toda en ceros y «Pendiente». Pedido del usuario (2026-12-01): no incorporar aún la
# revisión ni la exigencia del Manual en el servicio.
#
# Apagada, `collect_manual` devuelve `None` y el payload no lleva la llave `manual`
# (el mismo mecanismo de un corte anterior a la Act. 19): la hoja no se dibuja, sus
# indicadores no cuentan como pendientes, la portada no cita el Manual y la hoja de
# flota e incidentes pasa a ser la sección 5. Los informes ya congelados se dibujan
# como se emitieron. Encenderla es poner `REPORT_MANUAL_SECTION_ENABLED=True` en
# `/etc/aerocontrol.env` y reiniciar (`docs/compliance-setup.md`); no toca código.
REPORT_MANUAL_SECTION_ENABLED = config(
    "REPORT_MANUAL_SECTION_ENABLED", default=False, cast=bool
)

# LV-478 — el plan de normalización del informe mensual (diseño 3) va como «Anexo B» **desde
# diciembre de 2026** (`REPORT_PLAN_ANNEX_FROM`, primer período AAAA-MM con la estructura nueva:
# plan al final y secciones renumeradas) y se **retira desde enero de 2027**. Un informe de diseño 3
# de un período anterior (el de noviembre, ya emitido) se dibuja como se emitió: plan como sección 4.
REPORT_PLAN_ANNEX_FROM = "2026-12"
#
# El plan de normalización del informe mensual (diseño 3) va como «Anexo B» y se
# **retira desde enero de 2027**. Decisión del usuario (2026-12-04): el plan de 2026 termina
# en diciembre y, impreso después, sería una hoja entera con «plan concluido».
#
# Es el **último período (AAAA-MM) que imprime el Anexo B**: `"2026-12"` imprime el de
# diciembre y no el de enero. Se compara contra `meta.period` del payload, no contra «hoy»,
# así que reimprimir un informe viejo da siempre el mismo papel. Deliberadamente **no** es
# una variable de entorno: moverla cambia lo que dibujan los informes ya congelados, y eso
# es una decisión de código con su PR.
#
# Condición de cierre: el plan se retira cuando el informe de diciembre de 2026 está
# emitido. Para reponerlo (un plan nuevo en 2027, por ejemplo) se sube esta fecha al último
# mes con plan y se cargan sus fases en «Textos del informe»; no hay que tocar plantillas.
# Sólo afecta al diseño 3: los informes de diseños anteriores se dibujan como se emitieron.
REPORT_PLAN_ANNEX_UNTIL = "2026-12"

# LV-468 — el certificado de inscripción de la aeronave (`aircraft-registration`)
# como motivo de «no operativo» y de bloqueo de «¿Puedo volar?», **apagado por
# defecto**: los certificados todavía no están cargados en la aplicación para casi toda
# la flota (en el informe de noviembre, 9 de 13 drones salían «no operativos» solo por
# eso). Es la regla de «sin dato no se juzga» (LV-439/LV-444).
#
# Apagado, la falta del certificado NO bloquea ni cuenta como no operativo: «¿Puedo
# volar?» y el asistente la muestran como un aviso (el informe no la usa: solo cuenta
# seguro, servicio técnico y daño, `reporting.fleet`). Condición para
# encenderlo: todos los certificados de inscripción cargados. Encenderlo es poner
# `ENFORCE_AIRCRAFT_REGISTRATION=True` en `/etc/aerocontrol.env` y reiniciar
# (`docs/compliance-setup.md`); no toca código. Encendido se comporta como en LV-462.
ENFORCE_AIRCRAFT_REGISTRATION = config(
    "ENFORCE_AIRCRAFT_REGISTRATION", default=False, cast=bool
)

# T1.4 paso 2 — auditoría atómica con la mutación, **apagada por omisión**.
#
# Apagado: el `AuditEvent` se escribe después de la respuesta y, si falla, el
# cambio ya se confirmó (fail-open; el fallo queda en el log y en la marca del
# centro de administración). Encendido: las peticiones que mutan corren en una
# transacción y la auditoría se escribe **antes de confirmarla**; si no se puede,
# se deshace el cambio entero y la persona ve un 503 (fail-closed: ninguna
# mutación sin su entrada, que es lo que pide la trazabilidad).
#
# Es lo que intercepta **todas** las mutaciones, y la lección del service worker es
# que algo así no se despliega encendido. Se enciende con `AUDIT_FAIL_CLOSED=True`
# en el entorno de `p340`, **tras una semana con la marca `audit_write_failed` en
# cero** (el centro de administración la muestra) y midiendo antes con
# `scale_readiness`: en SQLite la transacción retiene al único escritor hasta que
# termina la vista.
AUDIT_FAIL_CLOSED = config("AUDIT_FAIL_CLOSED", default=False, cast=bool)

# LV-305 · Asistente de consulta con IA (NVIDIA). PROTOTIPO: apagado por omisión, **sólo demo**.
#
# El acceso gratuito de NVIDIA (Developer Program) es para prototipos, investigación y pruebas;
# atender a usuarios reales es «producción» y exige licencia. Por eso la pantalla sólo existe con
# `AI_ASSISTANT_ENABLED` **y** (`DEBUG` o `AI_ASSISTANT_ALLOW_PRODUCTION`) (ver
# `apps/assistant/views.py`). La llave va **sólo en el entorno**
# (`NVIDIA_API_KEY`), nunca en el repositorio ni en el chat.
AI_ASSISTANT_ENABLED = config("AI_ASSISTANT_ENABLED", default=False, cast=bool)
# LV-336 · Interruptor de producción: fuera de `DEBUG` el asistente sólo existe con ENABLED **y**
# esta variable, apagada por omisión. Se enciende cuando la licencia de NVIDIA y la llave están en el
# entorno de la VM; el apagado de emergencia es `AI_ASSISTANT_ENABLED=0` + reinicio.
AI_ASSISTANT_ALLOW_PRODUCTION = config(
    "AI_ASSISTANT_ALLOW_PRODUCTION", default=False, cast=bool
)
NVIDIA_API_KEY = config("NVIDIA_API_KEY", default="")
NVIDIA_BASE_URL = config(
    "NVIDIA_BASE_URL", default="https://integrate.api.nvidia.com/v1"
)
# LV-362: la cadena de modelos vive SOLO aquí (el .env.example y la doc remiten a este archivo).
# Primero `NVIDIA_MODEL`; ante un 404/410 (retirado), una respuesta vacía o sólo razonamiento, se pasa al
# siguiente de `NVIDIA_MODEL_FALLBACKS` (lista separada por comas). Todos deben admitir llamadas a funciones
# (`tools`): un modelo que las rechaza se salta. Los ids son del catálogo de build.nvidia.com y cambian;
# `manage.py assistant_probar --models` dice cuáles responden hoy.
NVIDIA_MODEL = config("NVIDIA_MODEL", default="meta/llama-3.3-70b-instruct")
NVIDIA_MODEL_FALLBACKS = config(
    "NVIDIA_MODEL_FALLBACKS",
    default="meta/llama-3.1-70b-instruct,nvidia/llama-3.3-nemotron-super-49b-v1",
)
# Reintentos ante 429 (máx. 2, tope en el cliente) y espera inicial en segundos (se duplica).
AI_ASSISTANT_RETRIES_429 = config("AI_ASSISTANT_RETRIES_429", default=2, cast=int)
AI_ASSISTANT_RETRY_BACKOFF = config(
    "AI_ASSISTANT_RETRY_BACKOFF", default=1.0, cast=float
)
# `LV-346`: botón «Copy answer» del panel. Apagado por omisión: copiar el texto fuera del sistema es
# redistribuirlo, y eso depende de la licencia del proveedor del modelo.
AI_ASSISTANT_ALLOW_COPY = config("AI_ASSISTANT_ALLOW_COPY", default=False, cast=bool)
AI_ASSISTANT_TIMEOUT = config("AI_ASSISTANT_TIMEOUT", default=30, cast=int)
# Preguntas por usuario y por hora. El acceso de prueba de NVIDIA es por créditos limitados
# (1 000 al registrarse), así que un tope evita gastarlos por accidente. 0 = sin tope.
AI_ASSISTANT_MAX_PER_HOUR = config("AI_ASSISTANT_MAX_PER_HOUR", default=30, cast=int)
# Tope global por día (suma de llamadas de todas las personas, contadas en la base); 0 = sin tope.
AI_ASSISTANT_DAILY_CAP = config("AI_ASSISTANT_DAILY_CAP", default=300, cast=int)
# LV-343/LV-353: ciudad por omisión del widget del tiempo para quien aún no eligió una:
# Santiago de Chile. Vaciar WEATHER_DEFAULT_LABEL hace que el widget pida "Elige tu ciudad".
# Latitud/longitud como texto: un valor mal escrito se ignora en vez de impedir que arranque.
WEATHER_DEFAULT_LABEL = config("WEATHER_DEFAULT_LABEL", default="Santiago")
WEATHER_DEFAULT_LAT = config("WEATHER_DEFAULT_LAT", default="-33.4489")
WEATHER_DEFAULT_LON = config("WEATHER_DEFAULT_LON", default="-70.6693")
WEATHER_DEFAULT_TZ = config("WEATHER_DEFAULT_TZ", default="America/Santiago")
# Búsquedas de ciudad por persona y por hora (llaman a un servicio externo). 0 = sin tope.
WEATHER_SEARCH_MAX_PER_HOUR = config(
    "WEATHER_SEARCH_MAX_PER_HOUR", default=60, cast=int
)

# LV-345 · Cliente guionizado (sin servicio ni llave) para demo y pruebas: sólo cuenta con DEBUG;
# fuera de DEBUG se ignora y `check` avisa (apps/assistant/fake_client.py).
AI_ASSISTANT_FAKE = config("AI_ASSISTANT_FAKE", default=False, cast=bool)
LOGOUT_REDIRECT_URL = LOGIN_URL
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
# LV-215: la pantalla propia para el fallo de CSRF, en vez del 403 amarillo de
# Django. Pedido del usuario después de encontrárselo: dejó la página de login
# abierta de un día para otro, la envió con el token de ayer y recibió "Prohibido
# (403) · La verificación CSRF ha fallado" — un mensaje correcto que **no dice qué
# hacer**, en la pantalla de entrada y sobre un caso perfectamente normal.
#
# Sigue siendo un 403 y no se afloja ninguna comprobación: lo que cambia es que la
# página explica que la suya caducó y ofrece el camino de vuelta. El mismo criterio
# con el que `LV-120` trató la rama que no se podía dibujar — el mecanismo estaba
# bien, faltaba que se pudiera leer.
CSRF_FAILURE_VIEW = "apps.core.views.csrf_failure"
SECURE_CONTENT_TYPE_NOSNIFF = True
# V.12 session policy for shared field devices: the cookie dies when the
# browser closes, the server-side session is capped regardless of activity, and
# each request slides the expiry forward so an active user is not logged out
# mid-task. All three are env-tunable for deployments with different needs.
SESSION_EXPIRE_AT_BROWSER_CLOSE = config(
    "SESSION_EXPIRE_AT_BROWSER_CLOSE", default=True, cast=bool
)
SESSION_COOKIE_AGE = config("SESSION_COOKIE_AGE", default=12 * 60 * 60, cast=int)
SESSION_SAVE_EVERY_REQUEST = config(
    "SESSION_SAVE_EVERY_REQUEST", default=True, cast=bool
)

# django-axes: brute-force lockout on the login form. The HTML login had no
# rate limiting (only the DRF /api-token/ endpoint did), which is acceptable
# while the app is reachable only inside the Tailscale tailnet but not once it
# is exposed to the public internet via Tailscale Funnel. All knobs are
# env-tunable so a private-only deployment can loosen or disable it.
AUTHENTICATION_BACKENDS = [
    # AxesStandaloneBackend must come first: it short-circuits a locked-out
    # attempt before the real backend ever checks the password.
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_ENABLED = config("AXES_ENABLED", default=True, cast=bool)
AXES_FAILURE_LIMIT = config("AXES_FAILURE_LIMIT", default=5, cast=int)
AXES_COOLOFF_TIME = timedelta(
    minutes=config("AXES_COOLOFF_MINUTES", default=15, cast=int)
)
AXES_RESET_ON_SUCCESS = True
# Lock on the username alone. The app sits behind the Tailscale serve/funnel
# proxy, so every request arrives from 127.0.0.1 unless X-Forwarded-For is
# trusted; keying the lockout on the client IP would either be meaningless
# (all attempts share the proxy address) or spoofable via a forged header.
# Username-only lockout stops credential brute force reliably; the cooloff and
# an admin reset bound the only downside (a targeted username being held out).
AXES_LOCKOUT_PARAMETERS = ["username"]
# La pantalla de cuenta retenida, con la chapa de la aplicación y la espera real.
# Antes el bloqueo devolvía el 403 pelado de `axes` —un párrafo en inglés, sin
# decir cuánto dura— mientras el formulario decía "probá de nuevo", que es
# exactamente lo que no funciona. Se usa el callable y no `AXES_LOCKOUT_TEMPLATE`
# porque la plantilla necesita el plazo, y ése vive en `AXES_COOLOFF_TIME`:
# escrito a mano se desincroniza el día que alguien cambie el ajuste.
AXES_LOCKOUT_CALLABLE = "apps.core.lockout.lockout_response"

# A quién escribirle cuando alguien no puede entrar. **No hay recuperación de
# contraseña por cuenta propia** —`password_change` exige estar dentro—, así que
# sin esto la pantalla sólo puede decir "pedíselo al administrador" sin nombrarlo.
# Vacío por omisión a propósito: una dirección inventada manda correo a un buzón
# que puede no existir, y quien queda afuera no se entera.
SUPPORT_CONTACT = config("SUPPORT_CONTACT", default="")
# Record the forwarded client address in the access log for forensics even
# though it is not part of the lockout key.
AXES_IPWARE_META_PRECEDENCE_ORDER = ["HTTP_X_FORWARDED_FOR", "REMOTE_ADDR"]
# axes.W006 warns that a lockout key without 'ip_address' is weaker. That is the
# deliberate choice above (username-only): behind the proxy every request shares
# one address, so an IP key would be meaningless, and username-only additionally
# protects a targeted account from a *distributed* brute force that rotates
# source IPs. Silenced so `check --deploy` stays clean; revisit if the app ever
# fronts requests with a trustworthy per-client IP.
SILENCED_SYSTEM_CHECKS = ["axes.W006"]

X_FRAME_OPTIONS = "DENY"
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"
LOG_DIR = Path(config("LOGS_DIR", default=str(BASE_DIR / "logs")))
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "file": {
            "class": "logging.handlers.TimedRotatingFileHandler",
            "filename": str(LOG_DIR / "aero_ops.log"),
            "level": "INFO",
            "formatter": "json",
            "when": "midnight",
            "backupCount": 30,
            "encoding": "utf-8",
        },
        "console": {"class": "logging.StreamHandler", "level": "INFO"},
    },
    "formatters": {
        "json": {"()": "apps.core.middleware.JsonLogFormatter"},
    },
    "loggers": {
        "aerocontrol.request": {
            "handlers": ["file", "console"],
            "level": "INFO",
            "propagate": False,
        },
        "compliance.alerts": {
            "handlers": ["file", "console"],
            "level": "WARNING",
            "propagate": False,
        },
        "aerocontrol.jobs": {
            "handlers": ["file", "console"],
            "level": "INFO",
            "propagate": False,
        },
        "aerocontrol.notifications": {
            "handlers": ["file", "console"],
            "level": "INFO",
            "propagate": False,
        },
    },
    "root": {"handlers": ["file", "console"], "level": "INFO"},
}
