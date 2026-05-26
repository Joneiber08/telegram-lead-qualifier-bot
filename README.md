# Bot de Telegram para calificación de leads

Este proyecto es un agente en Python que recibe leads por Telegram, los analiza con Gemini según un ICP definido y guarda el resultado en Google Sheets.

## Flujo

1. El usuario envía un lead en texto libre al bot de Telegram.
2. El bot analiza el lead con Gemini.
3. El agente decide si el lead está cualificado o no.
4. El resultado se guarda en Google Sheets.
5. El bot responde en el mismo chat con la decisión y el motivo.

## ICP utilizado

- Empresa de servicios o consultoría.
- Mínimo 5 empleados.
- España o Latinoamérica.
- Interés en automatización o inteligencia artificial.

## Variables de entorno

Copia `.env.example` como `.env` y completa tus credenciales:

```env
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash
GOOGLE_SHEET_ID=your_google_sheet_id
GOOGLE_OAUTH_CLIENT_FILE=google-oauth-client.json