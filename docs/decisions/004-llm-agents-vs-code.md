# ADR-004: Agentes LLM solo para tareas de lenguaje; el resto, código

**Fecha:** 2026-11-24
**Estado:** Aceptado

## Contexto
El pipeline tiene seis pasos. Había que decidir cuáles los hace un LLM y cuáles son código normal en `src/`.

## Opciones

| Opción | Pros | Contras |
|--------|------|---------|
| Los seis pasos como agentes LLM | Uniforme, rápido de prototipar | Cada paso cuesta tokens y latencia, puede variar entre corridas, el token de WhatsApp pasaría por el modelo, difícil de testear |
| Solo los pasos de lenguaje como LLM, el resto código | Determinista, barato, testeable con pytest | Más código que escribir |

## Decisión
- **LLM (3):** `intent-parser`, `location-matcher`, `script-writer`. Interpretan, eligen y escriben.
- **Código (3):** `video`, `qc` y `whatsapp`. Ejecutan pasos fijos (`curl`, `ffmpeg`, `ffprobe`, subir a R2, llamar a Meta).

## Consecuencias
- ✅ Los pasos 4-6 se testean con pytest normal (`services/video_service.py` con integration tests)
- ✅ Las credenciales de Meta, Pexels y R2 viven en `config.py` y nunca pasan por un modelo
- ✅ Menor costo y latencia por mensaje
- ⚠️ Los tres agentes LLM necesitan un wrapper en Python que valide el JSON y aplique límites (se testea el wrapper, no el prompt)
- ⚠️ La lógica y los límites de los antiguos agentes `video-composer`, `sender` y `qc-gate` se pasaron a `video_service.py`, `whatsapp_service.py` y `qc_service.py` (los borradores siguen en el historial de git)
