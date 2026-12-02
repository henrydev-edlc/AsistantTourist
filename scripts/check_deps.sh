#!/usr/bin/env bash
# Verifica que estén instaladas las herramientas del pipeline y definidas las
# variables de entorno. Solo comprueba presencia; nunca imprime valores.
#
# Uso: bash scripts/check_deps.sh
# Salida: código 0 si todo está, 1 si falta algo.
set -uo pipefail

declare -A INSTALL=(
  [ffmpeg]="sudo apt install ffmpeg"
  [ffprobe]="sudo apt install ffmpeg"
  [whisper]="pip install openai-whisper"
  [edge-tts]="pip install edge-tts"
  [aws]="sudo apt install awscli  (o: pip install awscli)"
  [jq]="sudo apt install jq"
  [bc]="sudo apt install bc"
)
TOOLS=(ffmpeg ffprobe whisper edge-tts aws jq bc)
ENV_VARS=(
  WHATSAPP_TOKEN WHATSAPP_PHONE_ID WHATSAPP_APP_SECRET WHATSAPP_VERIFY_TOKEN
  GEMINI_API_KEY
  R2_BUCKET R2_ACCOUNT_ID R2_PUBLIC_BUCKET R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY
  DATABASE_URL
)

missing=0

echo "Herramientas"
for tool in "${TOOLS[@]}"; do
  if command -v "$tool" >/dev/null 2>&1; then
    printf '  OK       %s\n' "$tool"
  else
    printf '  FALTA    %-10s -> %s\n' "$tool" "${INSTALL[$tool]}"
    missing=$((missing + 1))
  fi
done

echo
echo "Variables de entorno"
for var in "${ENV_VARS[@]}"; do
  if [[ -n "${!var:-}" ]]; then
    printf '  OK       %s\n' "$var"
  else
    printf '  FALTA    %s\n' "$var"
    missing=$((missing + 1))
  fi
done

# Clips de stock: basta con una de las dos.
if [[ -n "${PEXELS_API_KEY:-}" ]]; then
  printf '  OK       %s\n' "PEXELS_API_KEY (clips de Pexels)"
elif [[ -n "${PIXABAY_API_KEY:-}" ]]; then
  printf '  OK       %s\n' "PIXABAY_API_KEY (clips de Pixabay)"
else
  printf '  FALTA    %s\n' "PEXELS_API_KEY o PIXABAY_API_KEY"
  missing=$((missing + 1))
fi

echo
if (( missing > 0 )); then
  echo "Faltan $missing cosas."
  exit 1
fi
echo "Todo en orden."
