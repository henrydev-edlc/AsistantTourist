# Pipeline de generación de video

Flujo desde que llega un mensaje hasta que el usuario recibe el video. Los tiempos son estimados, no medidos.

## Pasos

Antes del paso 1, `routers/webhook.py` valida la firma (`x-hub-signature-256`; 401 si falla), revisa en Supabase si el `wamid` ya se procesó (si sí, responde 200 y no hace nada), registra el mensaje, responde 200 y lanza el pipeline con `BackgroundTasks`.

| # | Paso | Tipo | Módulo en `src/` | Input → Output | Tiempo |
|---|------|------|------------------|----------------|--------|
| 1 | intent-parser | LLM (Haiku) | `services/intent_service.py` | Mensaje → `{is_tourism, location, type, count, duration, reason, language}` | ~0.3s |
| 2 | location-matcher | LLM (Sonnet) | `services/location_matcher_service.py` | Intent → `places[{name, description, category, keywords_pexels}]` | ~2s |
| 3 | script-writer | LLM (Sonnet) | `services/script_service.py` | Lugares + duración + idioma → `{narration, word_count, estimated_duration}` | ~1.5s |
| 4 | Video | Código | `services/video_service.py` | Lugares + narración → MP4 local (`compose_video`) | ~10-20s |
| 5 | QC | Código | `services/qc_service.py` | Ruta MP4 + duración → `{pass, duration, audio_ok, file_size_mb, reason}` | ~0.5s |
| 6 | Envío | Código | `services/video_service.py` + `services/whatsapp_service.py` | MP4 → R2 (`upload_video`) → URL + teléfono (celulares de México sin el 1: `521…` → `52…`) → `wamid` del envío | ~3s |

Tiempo total estimado: 15-30 segundos.

Estado: los módulos existen en `src/services/` y `pipeline_service.py` los orquesta. Los prompts de los pasos 1-3 están en `.claude/agents/`. El QC corre sobre el MP4 local, antes de subirlo a R2.

## Ramas del flujo

- `is_tourism: false` (paso 1): el pipeline se corta y se responde con un texto corto pidiendo un estado o ciudad.
- `intent: route` (paso 1, "cómo llego a…"): no se genera video. `route-planner` extrae `origin`, `destination` y `transport_mode`; `route_service.py` arma la URL de Google Maps Directions (`urlencode`, sin `origin` si el usuario no lo dio) y responde con texto en el idioma del usuario (status `sent`). Sin destino: texto pidiendo la ruta de nuevo (status `failed`, error `ruta sin destino`).
- `places` vacío (paso 2): el pipeline se corta y se responde con un texto pidiendo otra ciudad o estado (status `failed`, error `sin lugares`).
- `qc.pass: false` (paso 5): no se envía el video. Qué se le responde al usuario está por definir.
- Fallo en cualquier paso: el webhook ya respondió 200 a Meta, así que el error se registra en el log con contexto y en la fila del mensaje en Supabase, y no se reintenta solo.

## Límites

| Parámetro | Valor |
|---|---|
| `count` | 1-5 lugares (default 5); el location-matcher devuelve exactamente `count` |
| `duration` | Meta para el script-writer: 15-45 s (default 35). El MP4 no se corta en este valor |
| `language` | `es` (default, también para mensajes mixtos) o `en` (mensaje 100% en inglés). Decide narración, voz, captions y textos de respuesta |
| Palabras de narración | `duration × 2.7` (35 s ≈ 95 palabras) como meta; se permite pasarse para cerrar la idea, hasta ~45 s |
| Tamaño del MP4 | ≤ 16 MB (límite de WhatsApp); si se pasa, re-codificar con `CRF=28` |
| Duración del MP4 | Audio de la narración (medido con ffprobe) + 1 s; QC ± 3 s sobre ese valor |
| Formato | 1080x1920, 30 fps, H.264, AAC 128 kbps |

## Paso 4 en detalle

```text
4a. Pexels (o Pixabay si no hay `PEXELS_API_KEY`) → 1 clip por lugar (vertical si hay), con keyword de respaldo y clip genérico
4b. Edge TTS (es-MX-DaliaNeural para `es`, en-US-ChristopherNeural para `en`) → narration.mp3
4c. ffprobe mide narration.mp3 → duración del video = audio + 1 s
4d. Whisper (tiny, `--language` según `language`) → narration.srt (captions, máx. 5 palabras; si falla, se sigue sin ellos)
4e. scripts/compose.sh <workdir> <audio+1> <output>:
    - cada clip dura duración / N: se recorta si es largo, se repite en bucle si es corto
    - scale + pad a 1080x1920, concat directo (sin crossfade)
    - audio de narration.mp3 rellenado con silencio hasta el final, captions quemados
4f. Subir a R2 → URL pública (`upload_video`, después de pasar el QC del paso 5)
```

Cada petición usa su propio directorio de trabajo (`/tmp/clips/{request_id}`) para que dos videos simultáneos no se pisen, y lo borra al terminar.

## Herramientas de desarrollo

- `/generate-video <location>`: corre el pipeline completo local, sin WhatsApp.
- `/check-pipeline`: prueba Pexels/Pixabay, TTS, Whisper, FFmpeg y R2 por separado.
- `/test-webhook`: simula un mensaje de WhatsApp contra `/webhook` local.
