# ADR-001: Usar FastAPI

**Fecha:** 2025-11-24
**Estado:** Aceptado

## Contexto

Necesitamos un backend para:
- Recibir webhooks de WhatsApp (async, I/O heavy)
- Orquestar un pipeline de video que tarda 15-30s (no puede bloquear el request)
- Exponer pocos endpoints (webhook, health, auth, locations)
- Equipo: 1 dev
- Deploy en Fly.io (soporta Python natively)

## Opciones

| Opción | Pros | Contras |
|--------|------|---------|
| FastAPI | Async nativo, type hints, docs auto en `/docs`, rápido, ligero | Menos "baterías incluidas" que Django (no hay admin, no hay ORM mágico) |
| Django | ORM potente, admin panel, auth incluido | Sync por default (necesitas channels para async), pesado para una API de 5 endpoints |
| Flask | Simple, ligero | Sin async nativo, sin validación automática, sin docs auto |
| Express (Node) | Ecosistema grande, async nativo | Sin type system, menos estructura, el pipeline de video (FFmpeg) es más incómodo en Node |

## Decisión

**FastAPI** con SQLAlchemy 2.0 (async) y Pydantic v2.

## Consecuencias

- ✅ Webhooks sin bloquear: `async def` nativo
- ✅ El pipeline de video corre en background (`BackgroundTasks`, ver ADR-005) sin bloquear la respuesta del webhook
- ✅ OpenAPI docs automáticas en `/docs` (útil para debuggear endpoints admin)
- ✅ Type hints = autocompletado + validación en runtime
- ⚠️ No hay admin panel → si necesitas ver sesiones/videos, construyes un endpoint simple o usas el CLI
- ⚠️ No hay ORM "mágico" → queries explícitas con SQLAlchemy (pero para pocas tablas, no es problema)
- ⚠️ Depende de `uvicorn` como servidor ASGI (no `gunicorn` como en Flask/Django)

## Revertir

Si en el futuro necesitas admin panel, auth complejo, o un sistema de permisos multi-usuario → migrar a Django. Para este proyecto (1 dev, pocos endpoints, 1 bot), no aplica.