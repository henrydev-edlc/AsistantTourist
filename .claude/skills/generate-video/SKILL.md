---
name: generate-video
description: "Ejecuta el pipeline completo de generación de video localmente con un lugar específico. No envía nada a WhatsApp. Produce un MP4 en /tmp/output/ que puedes abrir y verificar. Usar para probar el flujo completo sin necesidad de WhatsApp ni webhook."
disable-model-invocation: true
allowed-tools: Bash, Read
model: haiku
---

## Uso

`/generate-video <location> [count] [duration]`

Ejemplos:
- `/generate-video Chiapas` → 5 lugares, 35s
- `/generate-video Oaxaca 3 15` → 3 lugares, 15s
- `/generate-video Yucatán 4 30` → 4 lugares, 30s

## Pasos (ejecutar en orden)

### 1. Crear directorio de trabajo

```bash
mkdir -p /tmp/output /tmp/generate/clips   
```
### 2. Obtener lugares (usar conocimiento del LLM)

Con la location, count y type (default: general), selecciona los lugares. Para cada uno genera:

- name
- description (1 frase, máx 15 palabras)
- keywords_pexels (2-3 keywords en inglés)


### 3. Escribir narración
Con los lugares y la duración, escribe la narración en español (~2.55 palabras/segundo en español, ~2.3 en inglés: 35 s ≈ 89 palabras, máximo ~112 para no pasar de 45 s). Tono: guía turístico, entusiasta pero natural. Solo datos de los lugares elegidos.

### 4. Descargar clips (Pexels o Pixabay)
Para cada lugar, en orden, con `i` = 0, 1, 2... Si hay `PEXELS_API_KEY`:

```bash
curl -s "https://api.pexels.com/videos/search?query={keyword}&orientation=portrait&per_page=1&size=small" \
  -H "Authorization: ${PEXELS_API_KEY}" | jq -r '.videos[0].video_files[0].link // empty'
```

Si no hay `PEXELS_API_KEY`, usa Pixabay (prefiere un resultado vertical, `height >= width`):

```bash
curl -s "https://pixabay.com/api/videos/?key=${PIXABAY_API_KEY}&q={keyword}&per_page=20&safesearch=true" \
  | jq -r '[.hits[].videos.medium | select(.url != "")] | (map(select(.height >= .width)) + .)[0].url // empty'
```

Si devuelve una URL, descárgala:

```bash
curl -sL -o /tmp/generate/clips/{i}.mp4 "{url}"
```

Fallback: si una keyword no da resultados, prueba la siguiente keyword del lugar; si ninguna funciona, usa "travel mexico". Numera los clips de forma consecutiva (0, 1, 2...) sin huecos.

### 5. Generar audio (Edge TTS)
```bash
edge-tts --voice "es-MX-DaliaNeural" --text "{narration}" --write-media /tmp/generate/clips/narration.mp3 --write-subtitles /tmp/generate/clips/narration.srt
```

Si la location vino en inglés (100% inglés), narra en inglés con `--voice "en-US-ChristopherNeural"`.

### 6. Captions

`--write-subtitles` ya generó `narration.srt` con el texto exacto (por oración). El pipeline real usa los tiempos de cada palabra para captions de máx. 5 palabras.

### 7. Ensamblar video (FFmpeg)
`{slug}` = la location en minúsculas, sin acentos y con espacios como `_` (ej. "San Luis Potosí" → `san_luis_potosi`).

```bash
bash scripts/compose.sh /tmp/generate/clips auto /tmp/output/{slug}.mp4
```

El script detecta cuántos clips hay (`0.mp4`, `1.mp4`, ...), así que funciona con cualquier `count`. Con `auto`, el video dura lo que el audio + 1 s (igual que en el pipeline): `{duration}` es solo la meta de la narración.

### 8. Verificar (QC rápido)
```bash
ffprobe -v error -show_entries format=duration -of csv=p=0 /tmp/generate/clips/narration.mp3
ffprobe -v error -show_entries format=duration -of csv=p=0 /tmp/output/{slug}.mp4
```

✅ Si el video dura entre 35 y 45 s y está a ±3 s del audio + 1 s → OK
❌ Si no → reportar el problema

### 9. Reportar
```text
Video generado: /tmp/output/chiapas.mp4
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Lugares:   Palenque, San Cristóbal, Agua Azul, Misolha, Tuxtla
Duración:  35.1s
Tamaño:    4.8MB
Clips:     5/5 descargados
TTS:       OK (24.2s de audio)
Captions:  OK
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✅ Video listo. Ábrelo con: xdg-open /tmp/output/chiapas.mp4
```

### 10. Limpieza (opcional)
```bash
rm -rf /tmp/generate/clips/
```

Mantener solo el video final en /tmp/output/.

## Restricciones
- No envíes nada a WhatsApp.
- No subas a R2.
- No modifiques código.
- Si Pexels/Pixabay falla para un clip, usa el fallback. No abortes todo el pipeline.
- Si Edge TTS falla, aborta y reporta.
- El video SIEMPRE es 1080x1920 (vertical).  