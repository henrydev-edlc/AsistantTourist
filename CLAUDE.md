# Asistente Turístico

Bot de WhatsApp bilingüe (español por defecto, inglés si el mensaje es 100% inglés): el usuario escribe un estado o ciudad de México y recibe un video vertical (1080x1920, 35-45 s) con lugares turísticos, narración y captions. También responde "cómo llego a…" con un enlace de Google Maps.

## Pipeline

Cada mensaje de WhatsApp pasa por seis pasos, en orden (detalle en `docs/pipeline.md`, decisión en `docs/decisions/004-llm-agents-vs-code.md`).

**Agentes LLM** (prompts en `.claude/agents/`, cada uno con un wrapper en `src/services/` que valida el JSON):

| Agente | Qué hace | Entrada → salida |
|---|---|---|
| `intent-parser` | Interpreta el mensaje e idioma (`es` por defecto, `en` si es 100% inglés) | texto → `is_tourism, location, type, count, duration, language, intent` (`video` o `route`), `kind` (`greeting`, `farewell` u `other`, si no es turismo) |
| `location-matcher` | Elige los lugares | intent → `places[]` con `short_description` (datos reales) y `keywords_pexels` (inglés, del mismo tipo de lugar que se narra) |
| `script-writer` | Escribe la narración usando solo los datos del matcher, sin cortar ideas | places + language + `target_words`, `max_words`, `words_per_place` → `narration` |
| `route-planner` | Solo con `intent: route` ("cómo llego a…"): extrae la ruta | texto + language → `origin, destination, transport_mode` |

**Código en `src/services/`** (orquestados por `pipeline_service.py`):

| Servicio | Qué hace |
|---|---|
| `video_service.py` | Clips de Pexels (o Pixabay) + Edge TTS (voz según idioma; también da los tiempos de palabra para los captions) + `scripts/compose.sh`; el video dura el audio medido + 1 s, entre 35 y 45 s; sube a R2 después del QC |
| `qc_service.py` | Verifica el MP4 con ffprobe (duración del audio + 1 s ±3s, audio, 1080x1920, ≤16MB) |
| `whatsapp_service.py` | Envía el video por WhatsApp Cloud API con `link` |

Si `intent-parser` devuelve `is_tourism: false`, el pipeline se corta y se responde con un texto fijo ES/EN según `kind`: bienvenida (`greeting`), despedida (`farewell`) o ayuda (`other`). Si devuelve `intent: route`, se llama a `route-planner` y `route_service.py` responde con un enlace de Google Maps (la URL y el texto se arman en código); no se genera video. Si `location-matcher` no devuelve lugares, se responde con `NO_PLACES_REPLY`. Si QC falla o cualquier paso truena antes de responder, se manda un texto de error genérico (`ERROR_REPLY`, ES/EN) y no se envía video. Todos los textos fijos están en `pipeline_service.py` y `route_service.py` (un dict por idioma); `.claude/agents/greeting.md` no lo usa la app.

`scripts/compose.sh <workdir> <duracion|auto> <output.mp4>` ensambla el video (`auto` = audio + 1 s; los clips se repiten en bucle; x264 con `-maxrate 2500k` para que 45 s quepan en 16 MB); lo usan `video_service.py`, `/generate-video` y `/check-pipeline`.

## Docs

`docs/architecture.md` (diagrama y capas), `docs/pipeline.md` (pasos, límites, ramas) y `docs/decisions/` (ADR 001-006).

## Stack

- Python 3.12, FastAPI, SQLAlchemy 2.0 (async) sobre Supabase Postgres, Pydantic v2
- Sin auth de usuario en el MVP: el webhook se protege con la firma de Meta. Auth JWT, usuarios y admin quedan fuera del MVP
- Estructura: `src/{routers,services,schemas,models,core,utils}`, entrada en `src/main.py`. Todo el código vive en `src/`
- MVP sin Redis: el webhook procesa en background con `BackgroundTasks` de FastAPI
- Migraciones con Alembic (`alembic/` y `alembic.ini` en la raíz; leen `DATABASE_URL`): `alembic upgrade head` para aplicar y `alembic revision --autogenerate -m "..."` al cambiar un model
- LLM: Gemini vía `google-genai` (ADR-006). `core/llm.py` usa los prompts de `.claude/agents/<nombre>.md` (sin frontmatter) como system prompt y pide JSON. Modelo por defecto `gemini-3.5-flash-lite` para los cuatro agentes (`INTENT_MODEL`, `MATCHER_MODEL`, `SCRIPT_MODEL`, `ROUTE_MODEL`). El intent usaba `gemini-3.5-flash` porque `flash-lite` clasificaba mal "Cancún", pero con el prompt actual `flash-lite` acertó 13/13 mensajes de prueba (2026-12-08) y `flash` gratuito solo da 20 peticiones al día; `effort` se traduce a `thinking_level` (low MINIMAL, medium LOW, high MEDIUM). Timeout de 60 s por intento y 3 intentos (408/429/5xx). El frontmatter `model:` de los agentes es solo para Claude Code; no lo usa la app
- Setup local: `python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt` (el `.venv` actual es 3.13 y también funciona). Tests con `pytest` (el `pythonpath` está en `pyproject.toml`)
- Dependencias en `requirements.txt` (app) y `requirements-dev.txt` (pytest, ruff); la config de ruff y pytest está en `pyproject.toml`. Variables en `.env` (no se commitea; la lista está en `src/config.py`). `.env` solo se lee al arrancar: `--reload` no lo vigila, hay que reiniciar uvicorn
- Deploy en Fly.io con `Dockerfile` y `fly.toml` (app por defecto: `turismo-bot-staging`; prod con `--app turismo-bot`). Secretos con `fly secrets set`; `alembic upgrade head` corre como `release_command`
- Herramientas externas: `ffmpeg`/`ffprobe`, `edge-tts`, `aws` cli, `jq`, `bc` (Whisper ya no se usa: los captions salen de Edge TTS; sigue en `requirements.txt` y el `Dockerfile` hasta quitarlo). `bash scripts/check_deps.sh` verifica que estén instaladas y que las env vars existan
- Duración: `intent.duration` es solo la meta (35-45 s). El video dura el audio de Edge TTS medido con ffprobe + 1 s, mínimo 35 s; si el audio pasa de 44 s se acelera la voz hasta +15% y, si aún no cabe, se recorta la narración en la última oración completa. Palabras por segundo medidas: `es` 2.55, `en` 2.3 (`WORDS_PER_SECOND` en `src/config.py`)
- Captions: salen de los tiempos de palabra de Edge TTS (`src/utils/text.py`), con el texto exacto de la narración. Voces en `TTS_VOICE_ES` (Dalia) y `TTS_VOICE_EN` (Christopher)
- Probar con WhatsApp real en local: uvicorn + `cloudflared tunnel --url http://localhost:8000` (la URL cambia en cada arranque) y ponerla en Meta como `https://<url>/webhook` con el mismo `WHATSAPP_VERIFY_TOKEN`. El `WHATSAPP_TOKEN` temporal de Meta vence a las 24 h (401 "Authentication Error"); para uno permanente hay que usar un System User
- Tests: `pytest` (unitarios) y `pytest -m integration` (FFmpeg real). `video_service.py` solo lleva tests de integración (`src/tests/integration/`); la lógica pura de texto y captions está en `src/utils/text.py`, con tests unitarios
- `.mcp.json` vacío a propósito en el MVP: el pipeline llama a las APIs desde Python y no necesita servidores MCP

## Variables de entorno

Deben definirse en `src/config.py`:

`WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `GEMINI_API_KEY`, `PEXELS_API_KEY` y/o `PIXABAY_API_KEY`, `R2_BUCKET`, `R2_ACCOUNT_ID`, `R2_PUBLIC_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `DATABASE_URL`

Opcionales (tienen valor por defecto en `src/config.py`): `INTENT_MODEL`, `MATCHER_MODEL`, `SCRIPT_MODEL`, `ROUTE_MODEL`, `TTS_VOICE_ES`, `TTS_VOICE_EN`, `WORK_DIR`.

De `PEXELS_API_KEY` y `PIXABAY_API_KEY` basta con una: si hay key de Pexels, se usa Pexels. Si no, se usa Pixabay (Pexels pausó la emisión de keys nuevas). Pixabay no filtra por orientación, así que se elige el primer resultado vertical y, si no hay ninguno, el horizontal va con franjas. El campo `keywords_pexels` conserva su nombre y sirve para los dos.

Nunca imprimas ni commitees sus valores.

## Skills (`.claude/skills/`)

- `/generate-video <location> [count] [duration]`: genera un video local, sin WhatsApp (`duration` es la meta; el video dura el audio + 1 s)
- `/check-pipeline [keyword] [duration]`: prueba cada paso del pipeline y dice dónde falla
- `/test-webhook [mensaje]`: simula un mensaje de WhatsApp contra `/webhook` local
- `/create-endpoint <METHOD> <ruta> <descripción>`: boilerplate de un endpoint
- `/review-code [archivo]`: revisión de solo lectura
- `/deploy [staging|prod]`: tests, lint, build, deploy y health check (prod pide confirmación)

## Reglas

Las convenciones están en `.claude/rules/` (`code-style.md`, `api-conventions.md`, `testing.md`). No las dupliques aquí.

## Pendiente por decidir

- Para qué sirve la tabla `locations` (ADR-002)
- Cuota de Gemini: la capa gratuita de `gemini-3.5-flash-lite` permite 15 peticiones por minuto (cada video gasta 3-4, ~4 videos/min; si se pasa, el usuario recibe `ERROR_REPLY`). Para más volumen hay que activar facturación
- `flash-lite` (script-writer) todavía agrega algún detalle que no viene del matcher; con facturación activa, probar `SCRIPT_MODEL=gemini-3.5-flash`
- Fly.io: el deploy a staging del 2026-12-08 falló porque la cuenta de prueba ($1) permite 3 máquinas y ya hay 3 (2 en staging y 1 en prod, todas apagadas). Hace falta agregar tarjeta (Pay As You Go) o borrar una máquina de staging
- Quitar Whisper de `requirements.txt`, `Dockerfile` (torch CPU y modelo `tiny`) y `scripts/check_deps.sh`: ya no se usa
- Rutas sin origen: el enlace de Maps omite `origin` y se asume que la app de Maps usa la ubicación actual (sin verificar en un celular). Alternativa: guardar la ubicación que el usuario comparte por WhatsApp
- Agentes `db-migration` y `security-auditor` y skill `add-location`: se borraron; se crean cuando se definan
