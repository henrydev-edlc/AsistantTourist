---
name: review-code
description: "Revisa código del proyecto buscando bugs, vulnerabilidades, y violaciones de estilo. Solo lee y reporta, nunca modifica. Usar antes de hacer commit o merge."
disable-model-invocation: true
allowed-tools: Read, Grep, Glob
model: sonnet
---

## Uso

`/review-code [archivo | directorio | "último commit"]`

Ejemplos:
- `/review-code src/routers/webhook.py`
- `/review-code src/services/`
- `/review-code último commit`

## Pasos

1. **Bugs:** Lógica rota, variables no declaradas, off-by-one, race conditions.
2. **Seguridad:** SQLi, XSS, secrets en código, inputs no validados, auth bypass.
3. **Estilo:** Verificar contra `.claude/rules/code-style.md`. Si no existe, usar convenciones estándar del lenguaje.
4. **Rendimiento:** N+1 queries, loops innecesarios, datos no cacheados.

## Formato de output

```text
Code Review: {archivo/directorio}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🔴 CRÍTICO (n)
- [file:line] Descripción. Fix: sugerencia concreta.

🟡 MEDIO (n)
- [file:line] Descripción. Fix: sugerencia.

🟢 ESTILO (n)
- [file:line] Descripción.

✅ OK (n)
- [file:line] Bien hecho: qué está bien.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Resumen: X críticos, Y medios, Z estilo.
```

## Reglas

- No modifiques ningún archivo.
- No ejecutes comandos ni tests.
- No reportes más de 15 hallazgos (prioriza por severidad).
- Si el código está limpio, di "Sin hallazgos. Código limpio."
- La sugerencia de fix debe ser accionable: "cambia `f"SELECT {x}"` por `SELECT :x` con params", no "considera mejorar la seguridad".

## Restricciones

- Solo revisa código. No revises infraestructura ni CI/CD.
- No reportes cosas en `tests/` o `scripts/`.
- No reportes `http://` en URLs de `localhost`.
