---
paths:
  - "src/tests/**"
---

## Framework

- pytest + pytest-asyncio
- Nombres: `test_{módulo}_{escenario}_{resultado}`
  - Ej: `test_webhook_invalid_signature_returns_401`
  - Ej: `test_intent_parser_detects_tourism_query`

## Estructura (AAA)

- Arrange: setup de datos/mocks
- Act: llamar la función/endpoint
- Assert: verificar el resultado

## Reglas

- Un assert lógico por test (puedes tener varios asserts, pero probando una cosa)
- Tests independientes: no dependen del orden
- Mockear la API de Gemini en tests (no hacer calls reales)
- Mockear Pexels, Edge TTS, FFmpeg en tests unitarios
- Integration tests: sí usan FFmpeg real (marcar con `@pytest.mark.integration`)

## Cobertura mínima

- `services/intent_service.py` (wrapper de `intent-parser`): 100%
- `routers/webhook.py`: 100% (es la puerta de entrada)
- `services/`: > 80%
- `services/video_service.py`: solo integration tests (no unit)

Medir con `pytest --cov=src --cov-report=term-missing`.

## Cómo correrlos

- `pytest`: unitarios. `conftest.py` fija env vars falsas antes de importar `src`, así nunca se usa el `.env` real
- Tests de DB (`db_session`, `db_client`): usan `TEST_DATABASE_URL`, un Postgres desechable (nunca Supabase). Sin ella se saltan:
  `docker run -d --rm --name pg-test -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:16`
  `TEST_DATABASE_URL=postgresql+asyncpg://postgres:test@localhost:55432/postgres pytest`
- `pytest -m integration`: FFmpeg real con medios sintéticos; se salta si falta `ffmpeg`

## Agentes LLM

- Se testea el wrapper en Python (el código que llama al agente), no el prompt del agente.
- El wrapper se prueba con la respuesta del agente mockeada: JSON válido, JSON inválido o con texto extra, campos faltantes, valores fuera de rango (`count > 5`, `duration` fuera de 15-45) y `is_tourism: false`.
- Aplica igual a los demás agentes (`location-matcher`, `script-writer`, etc.): se valida el parseo y el manejo de errores, no la calidad del texto.   