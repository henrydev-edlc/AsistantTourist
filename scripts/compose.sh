#!/usr/bin/env bash
# Ensambla el video vertical (1080x1920, 30fps, H.264) a partir de clips + narración.
#
# Uso: scripts/compose.sh <workdir> <duracion_seg|auto> <output.mp4>
#
# Espera en <workdir>:
#   0.mp4, 1.mp4, ...   clips en orden (cualquier cantidad >= 1)
#   narration.mp3       audio
#   narration.srt       captions de Whisper (opcional)
#
# duracion_seg: segundos del video (acepta decimales). Con "auto" se mide
# narration.mp3 con ffprobe y se le suma 1 s, para que la narración nunca se corte.
# Cada clip dura duracion/N: se recorta si es más largo y se repite en bucle si es
# más corto. El audio se rellena con silencio hasta la duración del video.
# -maxrate 2500k: video (~2.5 Mbps) + audio (128k) de 45 s ≈ 15 MB, debajo del límite de 16 MB de WhatsApp.
# Lo usan src/services/video_service.py y las skills generate-video y check-pipeline.
set -euo pipefail

WORKDIR=${1:?Uso: compose.sh <workdir> <duracion> <output.mp4>}
DURATION=${2:?falta duracion}
OUTPUT=${3:?falta output}

mapfile -t CLIPS < <(find "$WORKDIR" -maxdepth 1 -name '[0-9]*.mp4' | sort -V)
N=${#CLIPS[@]}
(( N > 0 )) || { echo "ERROR: no hay clips en $WORKDIR" >&2; exit 1; }
[[ -f "$WORKDIR/narration.mp3" ]] || { echo "ERROR: falta $WORKDIR/narration.mp3" >&2; exit 1; }

if [[ "$DURATION" == "auto" ]]; then
  AUDIO_DUR=$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$WORKDIR/narration.mp3")
  DURATION=$(echo "scale=2; $AUDIO_DUR + 1" | bc -l)
  echo "Duración automática: ${DURATION}s (audio ${AUDIO_DUR}s + 1s)" >&2
fi

CLIP_DUR=$(echo "scale=3; $DURATION / $N" | bc -l)

ARGS=()
FILTER=""
CONCAT=""
for i in "${!CLIPS[@]}"; do
  ARGS+=(-stream_loop -1 -i "${CLIPS[$i]}")
  FILTER+="[$i:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,trim=duration=${CLIP_DUR},setpts=PTS-STARTPTS[v$i];"
  CONCAT+="[v$i]"
done
ARGS+=(-i "$WORKDIR/narration.mp3")

FILTER+="${CONCAT}concat=n=${N}:v=1:a=0[vcat];"
FILTER+="[${N}:a]apad[aout];"
# Estilo de los captions (escala de libass para SRT: 288 de alto), abajo y con contorno.
CAPTION_STYLE="Fontname=DejaVu Sans,Fontsize=14,Bold=1,Outline=2,Shadow=0,Alignment=2,MarginV=40"
if [[ -f "$WORKDIR/narration.srt" ]]; then
  FILTER+="[vcat]subtitles=${WORKDIR}/narration.srt:force_style='${CAPTION_STYLE}'[vout]"
else
  FILTER+="[vcat]null[vout]"
fi

mkdir -p "$(dirname "$OUTPUT")"
ffmpeg -y "${ARGS[@]}" \
  -filter_complex "$FILTER" \
  -map "[vout]" -map "[aout]" \
  -c:v libx264 -preset veryfast -crf "${CRF:-23}" -maxrate 2500k -bufsize 5000k \
  -c:a aac -b:a 128k \
  -t "$DURATION" \
  -movflags +faststart \
  "$OUTPUT"
