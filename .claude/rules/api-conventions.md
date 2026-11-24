---
paths:
  - "src/routers/**"
  - "src/schemas/**"
---

## REST

- Plurales para recursos: `/videos`, `/sessions`
- Status codes: 200 (GET), 201 (POST), 204 (DELETE), 404 (no existe), 422 (validación)
- `response_model` siempre definido en el router
- Query params para filtros: `GET /videos?location=Chiapas&limit=5`
- Body para crear: `POST /videos` con `{VideoCreate}`

## Schemas (Pydantic)

- `{Resource}Create` → body de POST (solo campos que el usuario envía)
- `{Resource}Response` → output (con `from_attributes=True`)
- `{Resource}Update` → body de PATCH (todos opcionales). Usa PUT solo si reemplazas el recurso completo.

## Webhook

- Verificar `x-hub-signature-256` antes de procesar: firma inválida o ausente → 401, sin procesar nada
- Firma válida → `POST /webhook` siempre devuelve 200, aunque el pipeline falle después (para que Meta no haga retry)
- El procesamiento es async: responde 200 de inmediato y procesa en background (MVP: `BackgroundTasks` de FastAPI, sin Redis ni cola externa)

## Health

- `GET /health` → `{"status": "ok"}` si la app está viva
- `GET /health/ready` → verifica la DB (para readiness probes)