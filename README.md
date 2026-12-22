# AsistenteTurístico (AsistantTourist)

Bot de WhatsApp sobre turismo en México. Escribes el nombre de un estado o ciudad y recibe un **video vertical** (1080x1920, de 35 a 45 segundos) con lugares turísticos, narración en voz y subtítulos. También responde preguntas como "cómo llego a…" con un enlace de Google Maps.

Responde en español por defecto, y en inglés solo si el mensaje está 100% en inglés.

## Cómo funciona

El webhook valida la firma de Meta, descarta mensajes repetidos por `wamid`, responde `200` de inmediato y procesa el mensaje en segundo plano.


<img width="768" height="633" alt="Captura desde 2026-12-20 18-14-38" src="https://github.com/user-attachments/assets/516a23d5-a215-4090-a946-31ac00af1d2b" />

## Stack

| Área | Tecnología |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2 |
| Base de datos | Supabase (Postgres), SQLAlchemy 2.0 async, Alembic |
| LLM | Gemini (`google-genai`), modelo `gemini-3.5-flash-lite` en los cuatro agentes |
| Video | Clips de Pexels (o Pixabay si no hay key de Pexels), Edge TTS y FFmpeg |
| Almacenamiento | Cloudflare R2 (MP4 públicos) |
| Mensajería | WhatsApp Cloud API (Meta) |
| Deploy | Docker y Fly.io |

El MVP no usa Redis (el procesamiento va con BackgroundTasks) ni autenticación de usuarios.

## Estructura del proyecto

```
AsistantTourist/
├── CLAUDE.md          # Contexto del proyecto para Claude Code
├── .claude/
│   ├── agents/        # Prompts de los agentes LLM que usa la app
│   ├── rules/         # Convenciones de código, API y tests
│   └── skills/        # Workflows reutilizables
├── alembic/           # Migraciones de base de datos
├── docs/              # Arquitectura, pipeline y decisiones (ADR 001-006)
├── scripts/           # compose.sh (FFmpeg) y utilidades
├── src/
│   ├── main.py        # Entrada de la app FastAPI
│   ├── config.py      # Variables de entorno y límites
│   ├── core/          # Cliente de Gemini (llm.py), base de datos, seguridad
│   ├── models/        # Tablas SQLAlchemy
│   ├── schemas/       # Modelos Pydantic
│   ├── routers/       # Endpoints HTTP
│   ├── services/      # Lógica de negocio (pipeline_service.py orquesta todo)
│   └── utils/
├── Dockerfile
├── fly.toml
└── pyproject.toml
```

### Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| `GET` / `POST` | `/webhook` | Verificación y recepción de mensajes de Meta |
| `GET` | `/health` | Estado de la app |
| `GET` | `/health/ready` | Estado de las dependencias |
| `GET` | `/locations` | Lugares turísticos |

## Instalación

Requisitos: Python 3.12 y FFmpeg (la imagen de Docker ya lo incluye).

python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

### Variables de entorno

Crea un archivo `.env` en la raíz. **Nunca lo subas a git.**

## WhatsApp Cloud API (Meta)
WHATSAPP_TOKEN=
WHATSAPP_PHONE_ID=
WHATSAPP_APP_SECRET=
WHATSAPP_VERIFY_TOKEN=

## LLM
GEMINI_API_KEY=

## Clips de video
PEXELS_API_KEY=
PIXABAY_API_KEY=

## Cloudflare R2
R2_BUCKET=
R2_ACCOUNT_ID=
R2_PUBLIC_BUCKET=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=

## Supabase Postgres (driver asyncpg)
## postgresql+asyncpg://usuario:password@host:5432/postgres
DATABASE_URL = " "

| Servicio | Dónde conseguir la llave |
|---|---|
| Meta (WhatsApp) | [developers.facebook.com/apps](https://developers.facebook.com/apps) |
| Gemini | [aistudio.google.com](https://aistudio.google.com/) |
| Pexels | [pexels.com/api](https://www.pexels.com/api/) |
| Pixabay | [pixabay.com/api/docs](https://pixabay.com/api/docs/) |
| Cloudflare R2 | [dash.cloudflare.com](https://dash.cloudflare.com/) |
| Supabase | [supabase.com](https://supabase.com/) |

### Base de datos
.venv/bin/alembic upgrade head
Para las migraciones usa la conexión directa de Supabase (puerto 5432), no el pooler.

## Uso

### Servidor local
uvicorn src.main:app --reload

Para recibir mensajes de WhatsApp en local necesitas exponer el puerto con un túnel (por ejemplo, cloudflared tunnel --url http://localhost:8080) y poner esa URL más /webhook como Callback URL en la configuración de WhatsApp de Meta.

### Docker
docker build -t turismo-bot .
docker run --rm -p 8080:8080 --env-file .env turismo-bot

### Probar con whatsApp
1.  En Meta, crea una app tipo Business y agrega el producto WhatsApp.
2.  Registra tu celular como destinatario de prueba.
3.  Configura el webhook con tu URL y el mismo verify token del `.env`, y suscríbete al campo `messages`.
4.  Manda "Chiapas" al número de prueba. El video tarda de uno a dos minutos.

> **Números de México:** WhatsApp entrega el número como `521XXXXXXXXXX`, pero la lista de destinatarios de prueba lo guarda como `52XXXXXXXXXX`. Si el bot no contesta y ves el error `131030`, revisa esa diferencia.

### Test
pytest                    # unitarios (sin llamar a servicios reales)
pytest -m integration     # con FFmpeg real

Los tests de base de datos necesitan TEST_DATABASE_URL apuntando a un Postgres desechable (nunca Supabase). Sin esa variable se omiten.

### Deploy

El deploy va a staging por defecto; producción requiere confirmación.

fly apps create turismo-bot-staging
fly secrets set WHATSAPP_TOKEN=... GEMINI_API_KEY=...   # todas las variables del .env
fly deploy

Las llaves se cargan con fly secrets, nunca en fly.toml ni en git. La app necesita que Fly espere a que terminen los videos en curso antes de apagar la máquina (kill_timeout) y tiene el auto-stop desactivado para no cortar videos a la mitad.

### Convenciones
- Nunca mostrar ni commitear valores de .env.
- Todo texto que recibe el usuario debe existir en español e inglés.
- Los tests unitarios no llaman a servicios reales.
- Ante dudas, manda el código: docs/architecture.md tiene partes atrasadas.
