# Pipeline de generación de video

Flujo desde que llega un mensaje hasta que el usuario recibe el video. Los tiempos son estimados, no medidos.

## Pasos

Antes del paso 1, `routers/webhook.py` valida la firma (`x-hub-signature-256`; 401 si falla), revisa en Supabase si el `wamid` ya se procesó (si sí, responde 200 y no hace nada), registra el mensaje, responde 200 y lanza el pipeline con `BackgroundTasks`.

| # | Paso | Tipo | Módulo en `src/` | Input → Output | Tiempo |
|---|------|------|------------------|----------------|--------|
| 1 | intent-parser | LLM (Haiku) | `services/intent_service.py` | Mensaje → `{is_tourism, location, type, count, duration, reason, language, intent, kind}` | ~0.3s |
| 2 | location-matcher | LLM (Sonnet) | `services/location_matcher_service.py` | Intent → `places[{name, description, category, keywords_pexels}]` | ~2s |
| 3 | script-writer | LLM (Sonnet) | `services/script_service.py` | Lugares + duración + idioma → `{narration, word_count, estimated_duration}` | ~1.5s |
| 4 | Video | Código | `services/video_service.py` | Lugares + narración → MP4 local (`compose_video`) | ~10-20s |
| 5 | QC | Código | `services/qc_service.py` | Ruta MP4 + duración → `{pass, duration, audio_ok, file_size_mb, reason}` | ~0.5s |
| 6 | Envío | Código | `services/video_service.py` + `services/whatsapp_service.py` | MP4 → R2 (`upload_video`) → URL + teléfono (celulares de México sin el 1: `521…` → `52…`) → `wamid` del envío | ~3s |

Tiempo total estimado: 15-30 segundos.

Estado: los módulos existen en `src/services/` y `pipeline_service.py` los orquesta. Los prompts de los pasos 1-3 están en `.claude/agents/`. El QC corre sobre el MP4 local, antes de subirlo a R2.

## Ramas del flujo

- `is_tourism: false` (paso 1): el pipeline se corta y se responde con un texto fijo según `kind` y `language`: `greeting` (bienvenida, qué puede hacer el bot), `farewell` ("gracias", "adiós": despedida) u `other` (ayuda: pide un estado o ciudad). La fila queda `not_tourism`.
- `intent: route` (paso 1, "cómo llego a…"): no se genera video. `route-planner` extrae `origin`, `destination` y `transport_mode`; `route_service.py` arma la URL de Google Maps Directions (`urlencode`, sin `origin` si el usuario no lo dio) y responde con texto en el idioma del usuario (status `sent`). Sin destino: texto pidiendo la ruta de nuevo (status `failed`, error `ruta sin destino`).
- `places` vacío (paso 2): el pipeline se corta y se responde con un texto pidiendo otra ciudad o estado (status `failed`, error `sin lugares`).
- `qc.pass: false` (paso 5): no se envía el video; se responde con `ERROR_REPLY` (status `qc_failed`).
- Fallo en cualquier paso: el webhook ya respondió 200 a Meta, así que el error se registra en el log con contexto y en la fila del mensaje en Supabase, y no se reintenta solo. Si el usuario todavía no recibió nada, se le manda `ERROR_REPLY` en su idioma (si ese envío también falla, solo se registra en el log).
- `sin lugares` y `ruta sin destino` se guardan como status `failed` (con ese texto en `error`) para no agregar valores al enum `message_status`, que requeriría una migración. Para separarlos de errores reales, filtra por `error`.

## Límites

| Parámetro | Valor |
|---|---|
| `count` | 1-5 lugares (default 5); el location-matcher devuelve exactamente `count` |
| `duration` | Meta para el script-writer: 35-45 s (default 35). El MP4 no se corta en este valor |
| `language` | `es` (default, también para mensajes mixtos) o `en` (mensaje 100% en inglés). Decide narración, voz, captions y textos de respuesta |
| Palabras de narración | `duration × palabras/s` de la voz (`es` 2.55, `en` 2.3, medidas): 35 s ≈ 89 (es) / 80 (en). Máximo lo que cabe en 44 s: 112 (es) / 101 (en). Se manda `words_per_place` para que no se pase. Si se pasa: 1 reescritura más corta; hasta +15% se acelera la voz; más que eso se recorta en la última oración completa |
| Tamaño del MP4 | ≤ 16 MB (límite de WhatsApp); si se pasa, re-codificar con `CRF=28` |
| Duración del MP4 | 35-45 s: audio de la narración (medido con ffprobe) + 1 s, mínimo 35 s. Si el audio pasa de 44 s, se regenera con la voz acelerada (hasta +15%) y, si aún no cabe, se recorta la narración. QC ± 3 s sobre ese valor |
| Formato | 1080x1920, 30 fps, H.264, AAC 128 kbps |

## Paso 4 en detalle

```text
4a. Pexels (o Pixabay si no hay `PEXELS_API_KEY`) → 1 clip por lugar (vertical si hay), con keyword de respaldo y clip genérico
4b. Edge TTS (librería edge_tts; es-MX-DaliaNeural para `es`, en-US-ChristopherNeural para `en`) → narration.mp3 + tiempo de cada palabra
    → narration.srt con el texto exacto de la narración (máx. 5 palabras por caption; sin tiempos, se sigue sin captions)
4c. ffprobe mide narration.mp3; si pasa de 44 s, se regenera con la voz acelerada (máx. +15%) o se recorta la narración
    → duración del video = max(audio + 1 s, 35 s)
4d. scripts/compose.sh <workdir> <duración> <output> (x264 veryfast, máx. 2.5 Mbps → ≤ 16 MB en 45 s):
    - cada clip dura duración / N: se recorta si es largo, se repite en bucle si es corto
    - scale + pad a 1080x1920, concat directo (sin crossfade)
    - audio de narration.mp3 rellenado con silencio hasta el final, captions quemados
4e. Subir a R2 → URL pública (`upload_video`, después de pasar el QC del paso 5)
```

Cada petición usa su propio directorio de trabajo (`/tmp/clips/{request_id}`) para que dos videos simultáneos no se pisen, y lo borra al terminar.

## Herramientas de desarrollo

- `/generate-video <location>`: corre el pipeline completo local, sin WhatsApp.
- `/check-pipeline`: prueba Pexels/Pixabay, TTS (audio y captions), FFmpeg y R2 por separado.
- `/test-webhook`: simula un mensaje de WhatsApp contra `/webhook` local.
