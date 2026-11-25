---
name: create-endpoint
description: "Genera el boilerplate completo para un nuevo endpoint REST: router, service, schema, y model (si aplica). Sigue la estructura del proyecto. Usar cuando necesites un endpoint nuevo."
disable-model-invocation: true
allowed-tools: Read, Write, Grep, Glob
model: sonnet
---

## Uso

`/create-endpoint <METHOD> <ruta> <descripción>`

Ejemplos:
- `/create-endpoint GET /locations "Lista de lugares por estado"`
- `/create-endpoint POST /locations "Crea un nuevo lugar"`
- `/create-endpoint DELETE /locations/{id} "Elimina un lugar"`

## Stack

- Python 3.12, FastAPI, SQLAlchemy 2.0 (async), Pydantic v2
- DB: Supabase Postgres, sesión con `get_db` desde `core/database.py`
- Auth: ninguna en el MVP (no hay usuarios; JWT queda fuera del MVP, ver `docs/architecture.md`). No agregues `get_current_user` ni headers de auth

## Estructura del proyecto (respetar siempre)
src/
├── routers/ → Endpoint HTTP (delgado)
├── services/ → Lógica de negocio
├── schemas/ → Pydantic (request/response)
└── models/ → SQLAlchemy (tabla)


## Reglas

1. **Router** (`src/routers/{resource}.py`):
   - Solo parsea params, inyecta deps, llama al service.
   - No hace queries. No tiene lógica.
   - `response_model` siempre definido.
   - Status codes: 200 (GET), 201 (POST), 204 (DELETE), 404 si no existe.
   - Traduce las excepciones del service (`core/exceptions.py`) a `HTTPException`, salvo que `main.py` ya tenga un handler global.

2. **Service** (`src/services/{resource}_service.py`):
   - Recibe `db: AsyncSession` como primer parámetro.
   - No importa `fastapi.Request` ni `Depends`.
   - `await db.execute(...)` siempre (async).
   - Lanza excepciones de `core/exceptions.py` (ej. `NotFoundError`), no `HTTPException`. Si la excepción que necesitas no existe, avisa al usuario en vez de modificar `core/`.

3. **Schema** (`src/schemas/{resource}.py`):
   - `{Resource}Create` (body de POST)
   - `{Resource}Response` (output, con `from_attributes=True`)
   - `{Resource}Update` (body de PATCH, todos opcionales)

4. **Model** (`src/models/{resource}.py`) — solo si la tabla no existe:
   - Heredar de `Base` en `models/base.py`.
   - `__tablename__` en plural.
   - Type hints con `Mapped` y `mapped_column`.

5. **Registro en `main.py`**:
   - Agregar `app.include_router({resource}_router, prefix="/{resource}")`.

## Formato de output

1. Una línea: "Creo endpoint GET /locations en 4 archivos."
2. Código de `src/schemas/{resource}.py`
3. Código de `src/models/{resource}.py` (si aplica)
4. Código de `src/services/{resource}_service.py`
5. Código de `src/routers/{resource}.py`
6. Diff de `src/main.py` (solo la línea agregada)
7. Ejemplo cURL:
   ```bash
   curl -X GET "http://localhost:8000/locations?state=Chiapas"
   ```

## Restricciones

-   No crees migraciones de DB. Solo el model.

-   No modifiques `core/` ni `config.py`.

-   No agregues dependencias nuevas al `requirements.txt` sin avisar.

-   Si el resource ya existe en `routers/`, agrega el endpoint al archivo existente (no crees uno nuevo).

-   No escribas tests (eso es otra tarea).