# Arquitectura

Bot de WhatsApp que responde con un video vertical (1080x1920) de lugares turísticos de México. Es un solo servicio FastAPI en Fly.io y todo el código vive en `src/`.

Detalle de cada paso y sus límites: [`pipeline.md`](pipeline.md). Decisiones: [`decisions/`](decisions/) (ADR 001-005).

## Diagrama

```text
Usuario (WhatsApp)
    │ mensaje
    ▼
Meta WhatsApp Cloud API
    │ POST /webhook
    ▼
┌────────────────────────────────────────────────────────────────────┐
│  FastAPI (Fly.io)                                                  │
│                                                                    │
│  routers/webhook.py                                                │
│    1. valida x-hub-signature-256 ── inválida ──► 401               │
│    2. ¿wamid ya está en Supabase? ── sí ──► 200 y no hace nada     │
│    3. responde 200 y lanza el pipeline con BackgroundTasks         │
│                                                                    │
│  Pipeline (en background)                                          │
│    [1] intent_service ─────────────────────────► Gemini API        │
│         └─ is_tourism: false ──► whatsapp_service (texto) ── fin   │
│    [2] location_matcher_service ───────────────► Gemini API        │
│    [3] script_service ─────────────────────────► Gemini API        │
│    [4] video_service ──► Pexels/Pixabay, TTS + captions, compose.sh│
│    [5] qc_service (ffprobe sobre el MP4 local)                     │
│         └─ falla ──► no se sube ni se envía ── fin                 │
│    [4b] video_service.upload_video ────────────► R2                │
│    [6] whatsapp_service (video por link de R2) ───► Meta API       │
│                                                                    │
│    Estado y errores de cada mensaje ───────────► Supabase          │
└────────────────────────────────────────────────────────────────────┘
    │
    ▼
Usuario recibe el video (WhatsApp lo descarga de R2)
```

## Endpoints

| Método | Ruta | Qué hace |
|---|---|---|
| `GET` | `/webhook` | Verificación de Meta: si `hub.verify_token` coincide con `WHATSAPP_VERIFY_TOKEN`, devuelve `hub.challenge`; si no, 403 |
| `POST` | `/webhook` | Valida la firma (401 si falta o es inválida). Con firma válida responde siempre 200 y procesa en background |
| `GET` | `/health` | `{"status": "ok"}` si la app está viva |
| `GET` | `/health/ready` | Verifica la conexión a Supabase (readiness probe) |

Ninguno lleva auth de usuario: la seguridad del webhook es la firma de Meta (`WHATSAPP_APP_SECRET`). Las convenciones están en `.claude/rules/api-conventions.md`.

## Componentes del pipeline

| # | Componente | Tipo | Modelo | Módulo | Responsabilidad |
|---|---|---|---|---|---|
| 1 | intent-parser | LLM | Haiku | `services/intent_service.py` | Decide si es turismo y extrae `location, type, count, duration, language, intent, kind` |
| 2 | location-matcher | LLM | Sonnet | `services/location_matcher_service.py` | Elige los lugares y sus `keywords_pexels` |
| 3 | script-writer | LLM | Sonnet | `services/script_service.py` | Escribe la narración (35-45 s, en `language`) |
| — | route-planner | LLM | Sonnet | `services/route_service.py` | Solo con `intent: route`: extrae `origin, destination, transport_mode`; la URL de Maps y el texto se arman en código |
| 4 | video | Código | — | `services/video_service.py` | Clips, voz, captions, ensamblado y subida a R2 |
| 5 | qc | Código | — | `services/qc_service.py` | Verifica el MP4 con ffprobe |
| 6 | whatsapp | Código | — | `services/whatsapp_service.py` | Envía el video (`link`) o un texto por la Cloud API |

Los pasos de lenguaje los hace un LLM y los pasos fijos se hacen con código, porque así son más baratos, rápidos y testeables, y las credenciales nunca pasan por un modelo (ADR-004).

Cada agente LLM tiene su prompt en `.claude/agents/<nombre>.md` y un wrapper en `services/` que llama a la API de Gemini, valida el JSON de respuesta y aplica defaults y límites. Los tests prueban el wrapper, no el prompt (`.claude/rules/testing.md`).

## Datos (Supabase Postgres)

SQLAlchemy 2.0 async sobre Supabase Postgres, conexión por `DATABASE_URL` (driver `asyncpg`). Las tablas se crean y cambian con migraciones de Alembic (`alembic/`).

| Tabla | Para qué |
|---|---|
| `messages` (`models/message.py`) | Una fila por `wamid` (único). Si Meta reenvía el webhook, no se generan dos videos (ADR-005). Además sirve de log de peticiones: teléfono, texto, estado del pipeline, URL del video, error y timestamps |
| `locations` | Existe `models/location.py`, pero su uso en el MVP está por decidir (ADR-002) |

## Capas de `src/`

```text
src/
├── main.py                 app FastAPI, routers, handler global de excepciones
├── config.py               settings (pydantic-settings) con todas las env vars
├── dependencies.py         get_db (sesión async por request)
├── routers/                HTTP delgado
│   ├── webhook.py          GET/POST /webhook
│   ├── health.py           /health y /health/ready
│   ├── locations.py        depende de la decisión sobre la tabla locations
│   └── auth.py             fuera del MVP
├── services/               lógica de negocio (sin FastAPI)
│   ├── pipeline_service.py          orquesta los pasos 1-6 y actualiza el mensaje
│   ├── message_service.py           dedup por wamid, alta y estado del mensaje
│   ├── intent_service.py            wrapper de intent-parser
│   ├── location_matcher_service.py  wrapper de location-matcher
│   ├── script_service.py            wrapper de script-writer
│   ├── route_service.py             wrapper de route-planner + URL de Google Maps
│   ├── video_service.py             Pexels/Pixabay, Edge TTS (audio + captions), compose.sh, R2
│   ├── qc_service.py                ffprobe
│   ├── whatsapp_service.py          envío de video y texto
│   ├── location_service.py
│   └── user_service.py              fuera del MVP
├── schemas/                Pydantic
│   ├── webhook.py          payload de Meta
│   ├── agents.py           salidas de los 3 agentes: Intent, Places, Script
│   ├── location.py
│   └── user.py             fuera del MVP
├── models/                 SQLAlchemy
│   ├── base.py
│   ├── message.py          tabla messages: mensajes procesados, wamid único
│   ├── location.py
│   └── user.py             fuera del MVP
├── core/
│   ├── database.py         engine y sesión async (asyncpg → Supabase)
│   ├── security.py         verificación de x-hub-signature-256 (HMAC con WHATSAPP_APP_SECRET)
│   ├── llm.py              cliente de Gemini; carga los prompts de .claude/agents/
│   └── exceptions.py       excepciones de dominio
├── utils/
│   ├── pagination.py
│   ├── process.py          corre ffmpeg, ffprobe y aws sin bloquear
│   └── text.py             recorte por oraciones y captions SRT
└── tests/                  pytest (unitarios, DB con TEST_DATABASE_URL, integration)
    ├── conftest.py
    ├── unit/               mocks de Gemini, Pexels/Pixabay, WhatsApp, R2 y FFmpeg
    ├── db/                 Postgres desechable (TEST_DATABASE_URL); se saltan sin ella
    └── integration/        FFmpeg real, @pytest.mark.integration

alembic/                    migraciones (0001: messages y locations), con alembic.ini en la raíz
```

Cómo se conectan las capas:

- `routers/webhook.py`: `core/security` valida la firma → `message_service` revisa y registra el `wamid` → `BackgroundTasks` corre `pipeline_service.run(message_id)`.
- `pipeline_service`: llama a los 6 services en orden, guarda estado y error en la fila del mensaje y corta en las ramas sin video (`is_tourism: false`, `intent: route`, sin lugares, QC falla) y, si algo truena antes de responder, manda `ERROR_REPLY`.
- Wrappers LLM: `core/llm` lee `.claude/agents/<nombre>.md`, quita el frontmatter, lo usa como system prompt, llama a Gemini y el wrapper valida la respuesta contra `schemas/agents.py`.

Las convenciones de cada capa están en `.claude/rules/`.

## Scripts

| Script | Uso |
|---|---|
| `scripts/compose.sh <workdir> <duracion\|auto> <output.mp4>` | Ensambla el video con FFmpeg. Lo llaman `video_service.py` y las skills `/generate-video` y `/check-pipeline` |
| `scripts/check_deps.sh` | Comprueba que estén las herramientas y las variables de entorno (nunca imprime valores) |

## Servicios externos y credenciales

| Servicio | Uso | Variables |
|---|---|---|
| Meta WhatsApp Cloud API | Recibir mensajes, verificar el webhook y enviar video o texto | `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN` |
| API de Gemini | Los 3 agentes LLM | `GEMINI_API_KEY` |
| Pexels | Clips de stock (preferido) | `PEXELS_API_KEY` |
| Pixabay | Clips de stock si no hay key de Pexels | `PIXABAY_API_KEY` |
| Cloudflare R2 | Hospeda el MP4 (WhatsApp lo descarga por URL) | `R2_BUCKET`, `R2_ACCOUNT_ID`, `R2_PUBLIC_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` |
| Supabase | Base de datos Postgres | `DATABASE_URL` |
| Edge TTS | Voz de la narración (`es-MX-DaliaNeural` o `en-US-ChristopherNeural`) | ninguna |

Todas se leen en `src/config.py` y nunca se imprimen ni se commitean.

**Herramientas locales** (deben estar en la imagen): `ffmpeg`, `ffprobe`, `edge-tts`, `aws` cli (para subir a R2), `jq` y `bc`. Whisper ya no se usa (los captions salen de Edge TTS), pero sigue en la imagen hasta quitarlo.

## Despliegue y ejecución

- **Fly.io**: `turismo-bot-staging` y `turismo-bot` (prod), con la skill `/deploy`.
- **Imagen** (`Dockerfile`): Python 3.12 slim, las herramientas locales, torch solo CPU, el modelo `tiny` de Whisper ya descargado y `.claude/agents/` (de ahí `core/llm.py` lee los prompts). Corre como usuario sin privilegios con 1 worker de uvicorn. `.dockerignore` deja fuera `.env`, `.venv`, `src/tests/` y `docs/`.
- **`fly.toml`**: la app por defecto es `turismo-bot-staging`; prod solo con `--app turismo-bot`. Región `dfw`, `shared-cpu-2x` con 2 GB, health check en `/health`. `auto_stop_machines = "off"` y `min_machines_running = 1`, porque el pipeline sigue en background después de responder 200 y Fly apagaría la máquina a la mitad. `kill_timeout = 300s` para que un deploy espere a los videos en curso.
- **Secretos**: las variables de `.env` (lista en `src/config.py`) se cargan con `fly secrets set` en cada app; nunca en `fly.toml`.
- **Migraciones**: `alembic upgrade head` como `release_command` de Fly, que corre antes de cada deploy.
- **Procesamiento**: `BackgroundTasks` en el mismo proceso que la API (ADR-005). Cada video usa `/tmp/clips/{request_id}` y lo borra al terminar.
- **Recursos**: los videos simultáneos compiten por CPU y RAM (FFmpeg) en la misma máquina.
- **Reinicios**: al apagar, uvicorn espera los videos en curso hasta 300 s (`kill_timeout`). Un video que tarde más, o una caída de la máquina, se corta y el usuario no recibe respuesta (ADR-005).

## Errores y logs

- Los services lanzan excepciones de `core/exceptions.py`, nunca `HTTPException`. Los routers o el handler global de `main.py` las traducen a status HTTP.
- Como el webhook ya respondió 200, un fallo en el pipeline se registra en el log con contexto y en la fila del mensaje en Supabase, y no se reintenta.
- Nunca se loguean tokens, llaves ni el contenido de las variables de entorno.

## Pendiente por decidir

- Para qué sirve la tabla `locations` (ADR-002).
- Límite de videos simultáneos por máquina.
- Cuánto tiempo se guardan los MP4 en R2 (regla de borrado del bucket).
- Dockerfile (debe copiar `.claude/agents/`), `fly.toml` (con el `release_command` de Alembic) y tamaño de la VM en Fly.

## Fuera del MVP

- Redis y cola externa (ADR-005)
- RAG de lugares (ADR-002)
- TTS premium (ADR-003)
- Auth JWT, usuarios y panel de admin (`routers/auth.py`, `models/user.py`, `schemas/user.py`, `services/user_service.py`)
