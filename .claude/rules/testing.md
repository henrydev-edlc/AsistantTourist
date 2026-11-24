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
- Mockear Claude API en tests (no hacer calls reales)
- Mockear Pexels, Edge TTS, FFmpeg en tests unitarios
- Integration tests: sí usan FFmpeg real (marcar con `@pytest.mark.integration`)

## Cobertura mínima

- `services/intent_service.py` (wrapper de `intent-parser`): 100%
- `routers/webhook.py`: 100% (es la puerta de entrada)
- `services/`: > 80%
- `services/video_service.py`: solo integration tests (no unit)

Nota: `services/intent_service.py`, `routers/webhook.py` y `services/video_service.py` aún no existen; son las rutas objetivo.

## Agentes de Claude

- Se testea el wrapper en Python (el código que llama al agente), no el prompt del agente.
- El wrapper se prueba con la respuesta del agente mockeada: JSON válido, JSON inválido o con texto extra, campos faltantes, valores fuera de rango (`count > 5`, `duration` fuera de 15-45) y `is_tourism: false`.
- Aplica igual a los demás agentes (`location-matcher`, `script-writer`, etc.): se valida el parseo y el manejo de errores, no la calidad del texto.   