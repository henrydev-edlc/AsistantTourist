---
name: check-pipeline
description: "Ejecuta el pipeline de video paso a paso con un lugar de prueba y reporta dónde falla. No envía nada a WhatsApp. Usar cuando algo se rompa en la generación de video o antes de hacer un deploy."
disable-model-invocation: true
allowed-tools: Bash, Read
---

## Uso

`/check-pipeline [keyword] [duration]`

Ejemplos:
- `/check-pipeline` → usa "palenque ruins" y 35s por defecto
- `/check-pipeline waterfall 15` → usa "waterfall" y 15s

## Pasos (ejecutar en orden, detenerse en el primero que falle)

### Paso 0: Dependencias

```bash
bash scripts/check_deps.sh
```

- ❌ Si falta alguna herramienta → "Dependencias: falta {herramienta}. Instala con: {comando}". Reportar y parar.
- ❌ Si faltan `PEXELS_API_KEY` y `PIXABAY_API_KEY` → "Dependencias: falta PEXELS_API_KEY o PIXABAY_API_KEY". Reportar y parar.
- ⚠️ Si solo faltan `GEMINI_API_KEY`, `DATABASE_URL` o variables de WhatsApp o R2 → avisar y continuar (este check no usa Gemini, la DB ni WhatsApp, y R2 es opcional).

### Paso 1: Clips de stock (Pexels o Pixabay)

Si hay `PEXELS_API_KEY`:

```bash
mkdir -p /tmp/check
curl -s "https://api.pexels.com/videos/search?query={keyword}&orientation=portrait&per_page=1&size=small" \
  -H "Authorization: ${PEXELS_API_KEY}" | jq -r '.videos[0].video_files[0].link // empty'
```

Si no hay `PEXELS_API_KEY`, usa Pixabay (prefiere un resultado vertical, `height >= width`):

```bash
curl -s "https://pixabay.com/api/videos/?key=${PIXABAY_API_KEY}&q={keyword}&per_page=20&safesearch=true" \
  | jq -r '[.hits[].videos.medium | select(.url != "")] | (map(select(.height >= .width)) + .)[0].url // empty'
```

Si devuelve una URL, descárgala para usarla en el paso 4:

```bash
curl -sL -o /tmp/check/0.mp4 "{url}"
```

-   ✅ Si devuelve una URL → reportar "{Pexels|Pixabay}: OK (url: ...)"

-   ❌ Si devuelve 401 (Pexels) o 400 "Invalid API key" (Pixabay) → "{proveedor}: API key inválida"

-   ❌ Si devuelve 429 → "{proveedor}: rate limit exceeded"

-   ❌ Si `videos` (Pexels) o `hits` (Pixabay) está vacío → "{proveedor}: sin resultados para '{keyword}'"

### Paso 2: Edge TTS

```bash
edge-tts --voice "es-MX-DaliaNeural" --text "Bienvenido a Chiapas. Primero, Palenque. Luego, San Cristóbal. Y para cerrar, Misolha." --write-media /tmp/check/narration.mp3
```

-   ✅ Si el archivo existe y pesa > 10KB → "TTS: OK ({size}KB)"

-   ❌ Si no existe o pesa 0 → "TTS: Edge TTS no generó audio"

-   ❌ Si `edge-tts` no está instalado → "TTS: edge-tts no encontrado. Instala con: pip install edge-tts"

### Paso 3: Captions (Edge TTS)

El pipeline arma los captions con los tiempos de palabra de Edge TTS (texto exacto, sin Whisper). Aquí basta con el SRT por oración del CLI:

```bash
edge-tts --voice "es-MX-DaliaNeural" --text "Bienvenido a Chiapas. Primero, Palenque." --write-media /tmp/check/narration.mp3 --write-subtitles /tmp/check/narration.srt
```

-   ✅ Si `narration.srt` existe y no está vacío → "Captions: OK"

-   ❌ Si no existe → "Captions: Edge TTS no devolvió subtítulos"

### Paso 4: FFmpeg

Usa el mismo script que el pipeline real, con 1 clip (`/tmp/check/0.mp4`) para que sea rápido:

```bash
bash scripts/compose.sh /tmp/check auto /tmp/check/output.mp4
```

-   ✅ Si `output.mp4` existe y pesa > 1MB → "FFmpeg: OK ({size}MB)"

-   ❌ Si falla → "FFmpeg: {stderr\_line\_1}". Reportar la primera línea de error.

### Paso 5: R2 (opcional, solo si las credenciales existen)

```bash
AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY" \
aws s3 cp /tmp/check/output.mp4 s3://${R2_BUCKET}/test/check.mp4 \
  --endpoint-url https://${R2_ACCOUNT_ID}.r2.cloudflarestorage.com --region auto
```

-   ✅ Si el comando termina con código 0 → "R2: OK"

-   ⚠️ Si falta alguna de `R2_BUCKET`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID` o `R2_SECRET_ACCESS_KEY` → "R2: skip (no hay credenciales)"

-   ❌ Si falla con credenciales → "R2: {error}"

## Output

Reportar en este formato:

```text
Pipeline Check: {keyword} / {duration}s
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Pexels:    ✅ OK (https://videos.pexels.com/...)
TTS:       ✅ OK (24KB)
Captions:  ✅ OK
FFmpeg:    ✅ OK (3.2MB)
R2:        ⚠️ Skip (no hay credenciales)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Resultado: 4/5 pasos OK. Pipeline listo.
```

Si algo falla:

```text
Pipeline Check: waterfall / 15s
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Pexels:    ✅ OK (https://videos.pexels.com/...)
TTS:       ❌ FALLÓ: edge-tts no encontrado
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Resultado: 1/5 pasos OK. Detenido en TTS.
Fix: pip install edge-tts
```

## Limpieza

```bash
rm -rf /tmp/check/
```

## Restricciones

-   No envíes nada a WhatsApp.

-   No subas a R2 si no hay credenciales configuradas.

-   Si un paso falla, no continúes con los siguientes. Reporta y para.

-   No modifiques código. Solo ejecuta y reporta.