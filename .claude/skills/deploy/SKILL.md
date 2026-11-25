---
name: deploy
description: "Deploya la aplicación a staging o producción: corre tests, verifica build, sube a Fly.io y verifica health check. Usar cuando quieras hacer deploy a staging o producción."
disable-model-invocation: true
allowed-tools: Bash, Read
model: sonnet
---

## Uso

`/deploy [staging | prod]`

- `/deploy staging` → sube a la app de staging
- `/deploy prod` → sube a la app de producción (pide confirmación)

Si no se especifica, asume `staging`.

## Pasos (ejecutar en orden, detenerse en el primero que falle)

### 0. Archivos de deploy

Verificar que existan `Dockerfile` y `fly.toml` en la raíz.

-   ❌ Si falta alguno → "Deploy cancelado. Falta {archivo}; todavía no está configurado el deploy."

### 1. Tests

```bash
pytest src/tests/ -x --tb=short
```

-   ✅ Si pasan → continuar

-   ❌ Si fallan → "Deploy cancelado. Tests fallando: {test\_name}. Fix antes de deployar."

### 2. Lint

```bash
ruff check src/
```

-   ✅ Si pasa → continuar

-   ❌ Si hay errores → "Deploy cancelado. Lint errors: {output}. Corre `ruff check --fix` y reintenta."

### 3. Build (verificar que no hay errores de import)

```bash
python -c "from src.main import app; print('OK: app carga sin errores')"
```

-   ✅ Si imprime "OK" → continuar

-   ❌ Si hay ImportError/SyntaxError → "Deploy cancelado. Error de import: {error}"

### 4. Deploy

**Staging:**

```bash
fly deploy --remote-only --app turismo-bot-staging
```

**Prod:**

```bash
fly deploy --remote-only --app turismo-bot
```

-   Si es `prod`, antes del deploy preguntar: "¿Confirmas deploy a producción? (y/n)"

-   ✅ Si Fly.io devuelve "Deployment complete" → continuar

-   ❌ Si falla → "Deploy falló: {stderr}"

### 5. Health check

Esperar 10s y luego:

```bash
curl -s https://{app}.fly.dev/health
```

-   Staging: `https://turismo-bot-staging.fly.dev/health`

-   Prod: `https://turismo-bot.fly.dev/health`

-   ✅ Si devuelve `{"status": "ok"}` → continuar

-   ❌ Si devuelve 502/503 → "App no responde. Verificar logs: `fly logs`"

-   ❌ Si timeout → "Health check timeout. Reintentar en 15s (1 vez)."

### 6. Verificar webhook (solo staging)

```bash
curl -s -X POST https://{app}.fly.dev/webhook \
  -H "Content-Type: application/json" \
  -d '{"object": "test"}'
```

-   ✅ Si devuelve 200 o 401 (signature invalid) → OK (el endpoint responde)

-   ❌ Si devuelve 500 → "Webhook roto. Verificar logs."

## Output

```text
Deploy: staging
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Tests:     ✅ 42 passed
Lint:      ✅ 0 errors
Build:     ✅ OK
Fly.io:    ✅ Deployment complete (v47)
Health:    ✅ {"status": "ok"}
Webhook:   ✅ 200
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✅ Deploy exitoso: https://turismo-bot-staging.fly.dev
```

Si algo falla:

```text
Deploy: prod
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Tests:     ✅ 42 passed
Lint:      ❌ 2 errors: src/routers/videos.py:14, src/services/session_service.py:8
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
❌ Deploy cancelado en Lint.
Fix: ruff check --fix src/
```

## Restricciones

-   No hagas deploy a `prod` sin confirmación explícita del usuario.

-   No ejecutes migraciones de DB durante el deploy. Las corre Fly con el `release_command` (`alembic upgrade head`) definido en `fly.toml`.

-   No reinicies workers manualmente. Fly.io lo hace solo.

-   Si el health check falla, no reintentes más de 1 vez. Reporta y para.

-   No modifiques código durante el deploy. Si algo falla, reporta el fix pero no lo ejecutes.