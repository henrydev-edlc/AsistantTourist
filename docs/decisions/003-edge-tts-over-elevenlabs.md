# ADR-003: Edge TTS en vez de ElevenLabs

**Fecha:** 2025-11-24
**Estado:** Aceptado

## Contexto
Necesitamos TTS en español (MX) para la narración del video.

## Opciones

| Opción | Pros | Contras |
|--------|------|---------|
| Edge TTS (Microsoft) | Gratis, sin API key, sin límite real, `pip install edge-tts` | Calidad "bueno" (no premium) |
| ElevenLabs | Calidad premium, voces muy naturales | $6/mo mínimo, API key, 10K chars free |

## Decisión
**Edge TTS** para el MVP. Migrar a ElevenLabs cuando el producto esté en producción con usuarios reales.

## Consecuencias
- ✅ $0 de costo
- ✅ Sin API key que gestionar
- ⚠️ La voz `es-MX-DaliaNeural` es buena pero no indistinguible de humana
- Migración: cambiar el paso de TTS dentro de `services/video_service.py`. No cambia el resto del pipeline.