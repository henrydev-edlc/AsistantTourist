# ADR-002: Conocimiento de Claude en vez de RAG

**Fecha:** 2026-11-24
**Estado:** Aceptado

## Contexto
El `location-matcher` necesita saber los lugares turísticos de cada estado de México.

## Opciones

| Opción | Pros | Contras |
|--------|------|---------|
| RAG (Supabase + pgvector) | Consistente, controlas la data, keywords_pexels fijas | Tienes que seedear y mantener miles de lugares |
| Web search (Brave API) | Siempre actual, cero mantenimiento | Más lento, resultados menos consistentes |
| Conocimiento de Claude | Cero infraestructura, cero costo extra, instantáneo | Menos control sobre keywords_pexels |

## Decisión
**Conocimiento de Claude** para el MVP.

## Consecuencias
- ✅ Cero setup de base de datos de lugares
- ✅ Funciona para cualquier estado de México sin seedear
- ⚠️ Las `keywords_pexels` las genera Claude (no son fijas)
- ⚠️ Si Claude "alucina" un lugar, no hay DB que lo valide
- Migrar a RAG cuando: necesites ranking propio, keywords fijas, o miles de usuarios

## Nota (2026-11-24)
La base de datos general del proyecto es Supabase Postgres (ver `docs/architecture.md`); guarda los mensajes procesados (`wamid`). Esto no cambia esta decisión: los lugares siguen saliendo del conocimiento de Claude, y si en el futuro se migra a RAG, pgvector puede vivir en la misma instancia.

## Pendiente
`src/` ya tiene `models/location.py` y `routers/locations.py`. Falta documentar para qué sirve esa tabla en el MVP (por ejemplo, lugares curados que tienen prioridad sobre lo que genere Claude, o una caché), porque esta decisión dice que no hay base de datos de lugares.
