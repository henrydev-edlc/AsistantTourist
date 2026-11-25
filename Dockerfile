# Imagen de la API + pipeline de video (FastAPI, FFmpeg, Whisper, Edge TTS, aws cli).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Whisper guarda el modelo en $XDG_CACHE_HOME/whisper; se descarga al construir.
    XDG_CACHE_HOME=/opt/cache

# Herramientas del pipeline. fonts-dejavu-core: fuente para los captions (libass).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg jq bc fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# torch solo CPU antes de whisper: evita bajar las librerías de CUDA (varios GB).
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt awscli \
    && python -c "import whisper; whisper.load_model('tiny')"

COPY alembic.ini ./
COPY alembic ./alembic
COPY scripts ./scripts
COPY src ./src
# core/llm.py lee los system prompts de aquí.
COPY .claude/agents ./.claude/agents

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /tmp/clips && chown app /tmp/clips \
    && chmod -R a+rX /opt/cache
USER app

EXPOSE 8080
# 1 worker: el pipeline corre en BackgroundTasks dentro del mismo proceso (ADR-005).
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*"]
