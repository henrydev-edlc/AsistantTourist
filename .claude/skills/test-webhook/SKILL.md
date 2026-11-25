---
name: test-webhook
description: "Simula un payload de WhatsApp Cloud API y lo inyecta al endpoint /webhook local. Verifica que el pipeline completo (intent → matcher → script → video → QC) se ejecuta sin errores. No envía nada a WhatsApp real. Usar para debuggear el flujo completo sin necesidad de que alguien escriba en WhatsApp."
disable-model-invocation: true
allowed-tools: Bash, Read
model: haiku
---

## Uso

`/test-webhook [mensaje]`

Ejemplos:
- `/test-webhook` → usa "¿Qué lugares me recomiendas en Chiapas?" por defecto
- `/test-webhook "Dame 3 playas en Oaxaca"`
- `/test-webhook "hola"` → debe detectar que no es query turística y responder con texto

## Pasos

### 1. Verificar que la app está corriendo

```bash
curl -s http://localhost:8000/health   
```

- ✅ Si devuelve {"status": "ok"} → continuar
- ❌ Si connection refused → "App no está corriendo. Inicia con: uvicorn src.main:app --reload"

### 2. Construir payload de Meta

```json
{
  "object": "whatsapp_business_account",
  "entry": [
    {
      "id": "123456789",
      "changes": [
        {
          "field": "messages",
          "value": {
            "messaging_product": "whatsapp",
            "metadata": {
              "display_phone_number": "15551234567",
              "phone_number_id": "1234567890"
            },
            "contacts": [
              {
                "profile": { "name": "Test User" },
                "wa_id": "5215512345678"
              }
            ],
            "messages": [
              {
                "from": "5215512345678",
                "id": "wamid.TEST{timestamp}",
                "timestamp": "1700000000",
                "type": "text",
                "text": { "body": "{mensaje}" }
              }
            ]
          }
        }
      ]
    }
  ]
}   
```

`{timestamp}` = `$(date +%s%N)`: cada corrida necesita un `wamid` distinto, porque el webhook ignora los `wamid` ya procesados (deduplicación en Supabase).

### 3. Inyectar al webhook
```bash
El webhook siempre valida `X-Hub-Signature-256`, así que firma el payload con `WHATSAPP_APP_SECRET` (el de desarrollo):

```bash
SIG=$(printf '%s' "$PAYLOAD" | openssl dgst -sha256 -hmac "$WHATSAPP_APP_SECRET" | sed 's/^.* //')
curl -s -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: sha256=$SIG" \
  -d "$PAYLOAD"
```

- ✅ Si devuelve 200 → continuar
- ❌ Si devuelve 401 → la firma no coincide. Revisa que la app y este comando usen el mismo `WHATSAPP_APP_SECRET`. No desactives la validación.
- ❌ Si devuelve otro 4xx/5xx → "Webhook rechazó el payload: {status} {body}"

### 4. Esperar y verificar resultado
Esperar 30s (el pipeline tarda ~15-30s):
```bash
sleep 30   
```

Luego verificar en los logs de la app y en la fila del mensaje en Supabase (por su `wamid`):

- ¿Se generó un video? → la fila tiene la URL de R2
- ¿El QC pasó? → estado de la fila y logs
- ¿Se intentó enviar? → logs (sin token real de WhatsApp el envío falla; eso es esperado)

### 5. Reportar
```text
Webhook Test: "¿Qué lugares me recomiendas en Chiapas?"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Health:      ✅ OK
Webhook:     ✅ 200 (payload aceptado)
Intent:      ✅ {location: "Chiapas", type: "general"}
Matcher:     ✅ 5 lugares encontrados
Script:      ✅ 68 palabras
Video:       ✅ https://{R2_PUBLIC_BUCKET}/videos/... (4.2MB)
QC:          ✅ pass
Sender:      ⚠️ Skip (no hay token real de WhatsApp)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Resultado: Pipeline OK. Solo falta conectar WhatsApp real.   
```

Mensaje no turístico (`/test-webhook "hola"`):

```text
Webhook Test: "hola"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Health:      ✅ OK
Webhook:     ✅ 200
Intent:      ✅ is_tourism: false
Response:    ✅ Texto: "¡Hola! Escríbeme un estado y te genero un video turístico."
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Resultado: OK. Correctamente detectó que no es query turística.   
```

## Restricciones

- No envíes nada a WhatsApp real: corre la app local sin un `WHATSAPP_TOKEN` válido.

- No modifiques código.

- Si la app no está corriendo, no la inicies tú. Reporta y para.

- Máximo 1 test por ejecución.