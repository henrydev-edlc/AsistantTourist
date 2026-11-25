#!/usr/bin/env bash
# Ensambla el video vertical (1080x1920, 30fps, H.264) a partir de clips + narración.
#
# Uso: scripts/compose.sh <workdir> <duracion_seg> <output.mp4>
#
# Espera en <workdir>:
#   0.mp4, 1.mp4, ...   clips en orden (cualquier cantidad >= 1)
#   narration.mp3       audio
#   narration.ass       captions (opcional)
#
# Cada clip dura duracion/N: se recorta si es más largo y se congela el último
# frame si es más corto. Lo usan src/services/video_service.py y las skills generate-video y check-pipeline.
set -euo pipefail

WORKDIR=${1:?Uso: compose.sh <workdir> <duracion> <output.mp4>}
DURATION=${2:?falta duracion}
OUTPUT=${3:?falta output}

mapfile -t CLIPS < <(find "$WORKDIR" -maxdepth 1 -name '[0-9]*.mp4' | sort -V)
N=${#CLIPS[@]}
(( N > 0 )) || { echo "ERROR: no hay clips en $WORKDIR" >&2; exit 1; }
[[ -f "$WORKDIR/narration.mp3" ]] || { echo "ERROR: falta $WORKDIR/narration.mp3" >&2; exit 1; }

CLIP_DUR=$(echo "scale=3; $DURATION / $N" | bc -l)

ARGS=()
FILTER=""
CONCAT=""
for i in "${!CLIPS[@]}"; do
  ARGS+=(-i "${CLIPS[$i]}")
  FILTER+="[$i:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,tpad=stop_mode=clone:stop_duration=${CLIP_DUR},trim=duration=${CLIP_DUR},setpts=PTS-STARTPTS[v$i];"
  CONCAT+="[v$i]"
done
ARGS+=(-i "$WORKDIR/narration.mp3")

FILTER+="${CONCAT}concat=n=${N}:v=1:a=0[vcat];"
if [[ -f "$WORKDIR/narration.ass" ]]; then
  FILTER+="[vcat]subtitles=${WORKDIR}/narration.ass[vout]"
else
  FILTER+="[vcat]null[vout]"
fi

mkdir -p "$(dirname "$OUTPUT")"
ffmpeg -y "${ARGS[@]}" \
  -filter_complex "$FILTER" \
  -map "[vout]" -map "${N}:a" \
  -c:v libx264 -preset fast -crf "${CRF:-23}" \
  -c:a aac -b:a 128k \
  -t "$DURATION" \
  -movflags +faststart \
  "$OUTPUT"
