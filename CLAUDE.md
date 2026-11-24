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

**Código en `src/services/`** (por crear; los borradores de lógica están en `borrador/` hasta pasarlos):

| Servicio | Qué hace |
|---|---|
| `video_service.py` | Clips de Pexels + Edge TTS + Whisper + `scripts/compose.sh` + subida a R2 |
| `qc_service.py` | Verifica el MP4 con ffprobe (duración ±3s, audio, 1080x1920, ≤16MB) |
| `whatsapp_service.py` | Envía el video por WhatsApp Cloud API con `link` |

Si `intent-parser` devuelve `is_tourism: false`, el pipeline se corta y se responde con texto. Si QC falla, no se envía nada.

`scripts/compose.sh <workdir> <duracion> <output.mp4>` ensambla el video; lo usan `video_service.py`, `/generate-video` y `/check-pipeline`.

## Docs

`docs/architecture.md` (diagrama y capas), `docs/pipeline.md` (pasos, límites, ramas) y `docs/decisions/` (ADR 001-005).

## Stack

- Python 3.12, FastAPI, SQLAlchemy 2.0 (async), Pydantic v2, auth JWT
- Estructura: `src/{routers,services,schemas,models,core,utils}`, entrada en `src/main.py`. Todo el código vive en `src/`
- MVP sin Redis: el webhook procesa en background con `BackgroundTasks` de FastAPI
- Deploy en Fly.io: `turismo-bot-staging` y `turismo-bot` (prod)
- Herramientas externas: `ffmpeg`/`ffprobe`, `whisper`, `edge-tts`, `aws` cli, `jq`, `bc`. `bash scripts/check_deps.sh` verifica que estén instaladas y que las env vars existan
- `.mcp.json` vacío a propósito en el MVP: el pipeline llama a las APIs desde Python y no necesita servidores MCP

## Variables de entorno

Deben definirse en `src/config.py`:

`WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_APP_SECRET`, `PEXELS_API_KEY`, `R2_BUCKET`, `R2_ACCOUNT_ID`, `R2_PUBLIC_BUCKET`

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

- `borrador/` tiene `video-composer.md`, `sender.md` y `qc-gate.md` (lógica de los servicios en código); se pasan a `src/` cuando se indique
- Cómo carga `src/` los prompts de `.claude/agents/` y la variable de la API key de Claude en `config.py`
- Qué se responde al usuario si el QC falla
- Para qué sirve la tabla `locations` (ADR-002)
- `src/config.py`, `src/main.py`, `core/exceptions.py` y `docs/` están vacíos
- Sin definir: agentes `db-migration` y `security-auditor`, y skill `add-location`
