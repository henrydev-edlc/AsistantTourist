---
paths:
  - "src/**"
---

## Python / FastAPI

- snake_case para funciones y variables
- PascalCase para clases
- UPPER_CASE para constantes
- Type hints obligatorios en todas las funciones
- Línea: máx 100 caracteres
- Indentación: 4 espacios

## Estructura

- Routers delgados: solo parsean params y llaman a services/
- Services no importan `fastapi.Request` ni `Depends`
- Models (SQLAlchemy) ≠ Schemas (Pydantic)
- Un archivo por recurso: `routers/locations.py`, `services/location_service.py`, `schemas/location.py`

## Errores

- Nunca catch vacío
- Usar `core/exceptions.py` para errores custom
- Los services lanzan esas excepciones (no `HTTPException`); los routers (o un handler global en `main.py`) las traducen a status HTTP
- Siempre log con contexto: `logger.error(f"Falló Pexels para {keyword}: {e}")`

## Naming

- Descriptivo, sin abreviaturas
- Verbos para funciones: `get_top_by_state()`, no `top()`
- Booleanos con prefijo: `is_tourism`, `has_audio`   