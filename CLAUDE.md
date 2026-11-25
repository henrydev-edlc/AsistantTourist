# Asistente Turístico

Bot de WhatsApp: el usuario escribe un estado o ciudad de México y recibe un video vertical (1080x1920) con lugares turísticos, narración en español y captions.

## Pipeline

Cada mensaje de WhatsApp pasa por seis pasos, en orden (detalle en `docs/pipeline.md`, decisión en `docs/decisions/004-llm-agents-vs-code.md`).

**Agentes LLM** (prompts en `.claude/agents/`, cada uno con un wrapper en `src/services/` que valida el JSON):

| Agente | Qué hace | Entrada → salida |
|---|---|---|
| `intent-parser` | Interpreta el mensaje | texto → `is_tourism, location, type, count, duration` |
| `location-matcher` | Elige los lugares | intent → `places[]` con `keywords_pexels` |
| `script-writer` | Escribe la narración (~2.7 palabras/s) | places + duration → `narration` |

**Código en `src/services/`** (orquestados por `pipeline_service.py`):

| Servicio | Qué hace |
|---|---|
| `video_service.py` | Clips de Pexels + Edge TTS + Whisper + `scripts/compose.sh`; sube a R2 después del QC |
| `qc_service.py` | Verifica el MP4 con ffprobe (duración ±3s, audio, 1080x1920, ≤16MB) |
| `whatsapp_service.py` | Envía el video por WhatsApp Cloud API con `link` |

Si `intent-parser` devuelve `is_tourism: false`, el pipeline se corta y se responde con texto. Si QC falla, no se envía nada.

`scripts/compose.sh <workdir> <duracion> <output.mp4>` ensambla el video; lo usan `video_service.py`, `/generate-video` y `/check-pipeline`.

## Docs

`docs/architecture.md` (diagrama y capas), `docs/pipeline.md` (pasos, límites, ramas) y `docs/decisions/` (ADR 001-005).

## Stack

- Python 3.12, FastAPI, SQLAlchemy 2.0 (async) sobre Supabase Postgres, Pydantic v2
- Sin auth de usuario en el MVP: el webhook se protege con la firma de Meta. Auth JWT, usuarios y admin quedan fuera del MVP
- Estructura: `src/{routers,services,schemas,models,core,utils}`, entrada en `src/main.py`. Todo el código vive en `src/`
- MVP sin Redis: el webhook procesa en background con `BackgroundTasks` de FastAPI
- Migraciones con Alembic (`alembic/` y `alembic.ini` en la raíz; leen `DATABASE_URL`): `alembic upgrade head` para aplicar y `alembic revision --autogenerate -m "..."` al cambiar un model
- `core/llm.py` lee los prompts de `.claude/agents/<nombre>.md` (sin frontmatter) como system prompt
- Dependencias en `requirements.txt` (app) y `requirements-dev.txt` (pytest, ruff); la config de ruff y pytest está en `pyproject.toml`. Plantilla de variables en `.env.example`
- Deploy en Fly.io con `Dockerfile` y `fly.toml` (app por defecto: `turismo-bot-staging`; prod con `--app turismo-bot`). Secretos con `fly secrets set`; `alembic upgrade head` corre como `release_command`
- Herramientas externas: `ffmpeg`/`ffprobe`, `whisper`, `edge-tts`, `aws` cli, `jq`, `bc`. `bash scripts/check_deps.sh` verifica que estén instaladas y que las env vars existan
- `.mcp.json` vacío a propósito en el MVP: el pipeline llama a las APIs desde Python y no necesita servidores MCP

## Variables de entorno

Deben definirse en `src/config.py`:

`WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `ANTHROPIC_API_KEY`, `PEXELS_API_KEY`, `R2_BUCKET`, `R2_ACCOUNT_ID`, `R2_PUBLIC_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `DATABASE_URL`

Nunca imprimas ni commitees sus valores.

## Skills (`.claude/skills/`)

- `/generate-video <location> [count] [duration]`: genera un video local, sin WhatsApp
- `/check-pipeline [keyword] [duration]`: prueba cada paso del pipeline y dice dónde falla
- `/test-webhook [mensaje]`: simula un mensaje de WhatsApp contra `/webhook` local
- `/create-endpoint <METHOD> <ruta> <descripción>`: boilerplate de un endpoint
- `/review-code [archivo]`: revisión de solo lectura
- `/deploy [staging|prod]`: tests, lint, build, deploy y health check (prod pide confirmación)

## Reglas

Las convenciones están en `.claude/rules/` (`code-style.md`, `api-conventions.md`, `testing.md`). No las dupliques aquí.

## Pendiente por decidir

- Qué se responde al usuario si el QC falla
- Para qué sirve la tabla `locations` (ADR-002)
- Agentes `db-migration` y `security-auditor` y skill `add-location`: se borraron; se crean cuando se definan
