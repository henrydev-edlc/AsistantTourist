# ADR-006: Gemini Flash como LLM de los agentes

**Fecha:** 2026-12-01
**Estado:** Aceptado

## Contexto
Los 3 agentes LLM (`intent-parser`, `location-matcher`, `script-writer`) usaban la API de Claude. Se decidió usar Gemini Flash. El modelo que se pidió primero, `gemini-1.5-flash`, ya no se puede usar porque Google retiró la familia 1.5 en septiembre de 2025 y la API responde 404.

## Opciones

| Opción | Pros | Contras |
|--------|------|---------|
| Solo Gemini (`google-genai`) | Un SDK y una API key; `core/llm.py` sigue simple | Se pierde el fallback automático de Claude |
| Gemini y Claude, elegibles por env var | Se puede volver atrás sin tocar código | Dos clientes y el doble de tests que mantener |

## Decisión
Solo Gemini, con `gemini-3.5-flash-lite` como modelo por defecto en `MATCHER_MODEL` y `SCRIPT_MODEL`, y `gemini-3.5-flash` en `INTENT_MODEL` (`flash-lite` descartaba como no turísticos mensajes como "Cancun" o "Chiapas") (se cambia por env var).

**Actualización 2026-12-08:** `INTENT_MODEL` pasa a `gemini-3.5-flash-lite`. La capa gratuita de `flash` solo permite 20 peticiones al día, y con el prompt actual de `intent-parser` (más reglas y ejemplos) `flash-lite` clasificó bien 13 de 13 mensajes de prueba, incluidos "Cancun" y "Comitán" sueltos. `core/llm.py` mantiene la firma de `call_agent`, así los wrappers de `services/` no cambian:

- El prompt de `.claude/agents/<nombre>.md` se pasa como `system_instruction`.
- Se usa `response_mime_type="application/json"`; `parse_json_object` se queda como red de seguridad.
- `effort` se traduce a `thinking_level`: `low`→MINIMAL, `medium`→LOW y `high`→MEDIUM (`thinking_budget` da 400 en `gemini-3.5-flash-lite`).
- `google-genai` no tiene timeout ni reintentos por defecto (Anthropic sí). Se configuran 60 s por intento y 3 intentos, que reintentan 408, 429 y 5xx.
- `edge-tts` trae `aiohttp` y `google-genai` lo usa para async, así que los errores de red pueden venir de `httpx` o de `aiohttp`. Los dos se traducen a `ExternalServiceError`.
- Si el prompt o la respuesta vienen bloqueados (`SAFETY`, `PROHIBITED_CONTENT`, etc.) o cortados por `MAX_TOKENS`, se lanza `AgentResponseError`. Los errores HTTP y de red lanzan `ExternalServiceError`.

## Consecuencias
- ✅ Costo por mensaje menor
- ⚠️ En Gemini, `max_output_tokens` incluye los tokens de thinking: si `script-writer` se queda sin tokens, hay que subir `max_tokens` o bajar el nivel de thinking
- ⚠️ Cambian las respuestas del modelo: hay que revisar la duración de la narración (~2.7 palabras/s) y la calidad de las `keywords_pexels` con `/check-pipeline`
- ADR-002 sigue igual, pero ahora el "conocimiento del modelo" es el de Gemini
