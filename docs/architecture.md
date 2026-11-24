# Arquitectura

Bot de WhatsApp que responde con un video vertical de lugares turísticos de México. Un solo servicio FastAPI en Fly.io; todo el código vive en `src/`.

## Diagrama

```text
Usuario (WhatsApp)
    │
    ▼
Meta WhatsApp Cloud API ── POST /webhook
    │
    ▼
┌──────────────────────────────────────────────────────────┐
│  FastAPI (Fly.io)                                        │
│                                                          │
│  routers/webhook.py     valida firma, responde 200       │
│       │                 y procesa en background          │
│       ▼                                                  │
│  ── LLM (API de Claude) ──────────────────────────────   │
│  services/intent_service.py            intent-parser     │
│  services/location_matcher_service.py  location-matcher  │
│  services/script_service.py            script-writer     │
│  ── Código ───────────────────────────────────────────   │
│  services/video_service.py   Pexels + Edge TTS +         │
│                              Whisper + FFmpeg + R2       │
│  services/qc_service.py      ffprobe                     │
│  services/whatsapp_service.py  Meta API (envío)          │
└──────────────────────────────────────────────────────────┘
    │
    ▼
Usuario recibe el video en WhatsApp
```

## Dos tipos de componentes

| Tipo | Componentes | Por qué |
|---|---|---|
| **LLM** (3) | intent-parser, location-matcher, script-writer | Tareas de lenguaje: interpretar, elegir lugares, escribir |
| **Código** (3) | video, qc, whatsapp | Pasos fijos y deterministas; con código son más baratos, rápidos y testeables (ver ADR-004) |

Cada agente LLM tiene su prompt en `.claude/agents/<nombre>.md` y un wrapper en `services/` que llama a la API, valida el JSON de respuesta y aplica defaults y límites. Los tests prueban el wrapper, no el prompt (`.claude/rules/testing.md`).

## Capas de `src/`

```text
src/
├── main.py          app FastAPI, registro de routers
├── config.py        variables de entorno
├── dependencies.py  get_current_user, etc.
├── routers/         HTTP delgado (health, auth, locations; webhook por crear)
├── services/        lógica de negocio y wrappers de agentes
├── schemas/         Pydantic (request/response)
├── models/          SQLAlchemy
├── core/            database, security, exceptions
└── utils/
```

Las convenciones de cada capa están en `.claude/rules/`.

## Servicios externos

| Servicio | Uso | Credencial |
|---|---|---|
| Meta WhatsApp Cloud API | Recibir mensajes y enviar el video | `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_APP_SECRET` |
| API de Claude | Los 3 agentes LLM | pendiente en `config.py` |
| Pexels | Clips de stock | `PEXELS_API_KEY` |
| Cloudflare R2 | Hospeda el MP4 (WhatsApp lo descarga por URL) | `R2_BUCKET`, `R2_ACCOUNT_ID`, `R2_PUBLIC_BUCKET` |
| Edge TTS | Voz de la narración | ninguna |

## Fuera del MVP

Redis y cola externa (ADR-005), RAG de lugares (ADR-002), TTS premium (ADR-003).
