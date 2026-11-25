# ADR-005: Sin Redis en el MVP; procesamiento con BackgroundTasks

**Fecha:** 2026-11-24
**Estado:** Aceptado

## Contexto
El webhook de Meta exige respuesta rápida, pero el pipeline tarda 15-30 s. Hay que procesar en segundo plano.

## Opciones

| Opción | Pros | Contras |
|--------|------|---------|
| Redis + cola de tareas | Reintentos, persistencia, escala | Otro servicio que operar y pagar |
| `BackgroundTasks` de FastAPI | Cero infraestructura, ya viene con FastAPI | Si el proceso se reinicia, las tareas en curso se pierden; sin reintentos |

## Decisión
Sin Redis en el MVP. El webhook valida la firma, responde 200 y lanza el pipeline con `BackgroundTasks`. `/health/ready` verifica solo la base de datos.

## Consecuencias
- ✅ Una pieza menos que desplegar
- ⚠️ Un deploy o reinicio en Fly.io puede cortar un video a medias; el usuario no recibe respuesta. Se mitiga con `kill_timeout = 300s` en `fly.toml` (uvicorn espera a las tareas en curso al apagar)
- ⚠️ Meta reenvía el webhook si no recibe 200 a tiempo: conviene deduplicar por el id del mensaje (`wamid`) para no generar dos videos
- Migrar a cola cuando: haya volumen real, se necesiten reintentos o los reinicios corten videos con frecuencia
