import os
import json
import logging
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from google import genai
import gspread

from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, ContextTypes, filters


load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID")
GOOGLE_OAUTH_CLIENT_FILE = os.getenv(
    "GOOGLE_OAUTH_CLIENT_FILE",
    "google-oauth-client.json",
)

if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError("Falta TELEGRAM_BOT_TOKEN en .env")

if not GEMINI_API_KEY:
    raise RuntimeError("Falta GEMINI_API_KEY en .env")

if not GOOGLE_SHEET_ID:
    raise RuntimeError("Falta GOOGLE_SHEET_ID en .env")

if not os.path.exists(GOOGLE_OAUTH_CLIENT_FILE):
    raise RuntimeError(
        f"No encuentro el archivo {GOOGLE_OAUTH_CLIENT_FILE}. "
        "Debe estar en la misma carpeta que main.py"
    )


gemini_client = genai.Client(api_key=GEMINI_API_KEY)


def get_sheet():
    gc = gspread.oauth(
        credentials_filename=GOOGLE_OAUTH_CLIENT_FILE,
        authorized_user_filename="authorized_user.json",
    )

    spreadsheet = gc.open_by_key(GOOGLE_SHEET_ID)
    return spreadsheet.sheet1


def extract_json_from_text(text: str) -> dict:
    text = text.strip()

    if text.startswith("```json"):
        text = text.replace("```json", "", 1).strip()

    if text.startswith("```"):
        text = text.replace("```", "", 1).strip()

    if text.endswith("```"):
        text = text[:-3].strip()

    return json.loads(text)


def analyze_lead_with_llm(lead_text: str) -> dict:
    prompt = f"""
Eres un analista de leads B2B.

Debes decidir si un lead encaja con este ICP:

- Empresa de servicios o consultoría.
- Mínimo 5 empleados.
- Ubicación: España o Latinoamérica.
- Tiene interés explícito o probable en automatización o IA.

Devuelve SOLO JSON válido, sin markdown, sin explicaciones adicionales, con esta estructura:

{{
  "decision": "cualificado" o "no cualificado",
  "reason": "explicación breve en español, máximo 3 líneas",
  "confidence": número entre 0 y 1
}}

Reglas:
- Si faltan datos importantes pero el texto sugiere buen encaje, puedes marcar "cualificado" con baja/media confianza.
- Si claramente no cumple empleados, sector, ubicación o interés, marca "no cualificado".
- No inventes datos.
- Sé claro, práctico y breve.

Lead recibido:
{lead_text}
"""

    response = gemini_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
    )

    raw_text = response.text.strip()

    try:
        data = extract_json_from_text(raw_text)
    except Exception:
        logging.exception("Gemini no devolvió JSON válido: %s", raw_text)
        return {
            "decision": "no cualificado",
            "reason": "No se pudo analizar el lead de forma fiable. Requiere revisión manual.",
            "confidence": 0,
        }

    decision = str(data.get("decision", "")).lower().strip()

    if decision not in ["cualificado", "no cualificado"]:
        decision = "no cualificado"

    reason = str(data.get("reason", "")).strip()
    if not reason:
        reason = "No se obtuvo un motivo claro del análisis."

    try:
        confidence = float(data.get("confidence", 0))
    except ValueError:
        confidence = 0

    return {
        "decision": decision,
        "reason": reason,
        "confidence": confidence,
    }


def log_lead_to_sheet(lead_text: str, decision: str, reason: str):
    sheet = get_sheet()

    now = datetime.now(ZoneInfo("Europe/Madrid")).strftime("%Y-%m-%d %H:%M:%S")

    sheet.append_row(
        [
            now,
            lead_text,
            decision,
            reason,
        ],
        value_input_option="USER_ENTERED",
    )


async def handle_lead(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    lead_text = update.message.text.strip()

    if not lead_text:
        await update.message.reply_text("Envíame los datos del lead en texto libre.")
        return

    await update.message.reply_text("Analizando lead...")

    try:
        analysis = await asyncio.to_thread(analyze_lead_with_llm, lead_text)

        decision = analysis["decision"]
        reason = analysis["reason"]
        confidence = analysis["confidence"]

        await asyncio.to_thread(
            log_lead_to_sheet,
            lead_text,
            decision,
            reason,
        )

        emoji = "✅" if decision == "cualificado" else "❌"

        reply = (
            f"{emoji} Lead {decision.upper()}\n\n"
            f"Motivo: {reason}\n"
            f"Confianza: {confidence}"
        )

        await update.message.reply_text(reply)

    except Exception:
        logging.exception("Error procesando lead")

        await update.message.reply_text(
            "Hubo un error procesando el lead. "
            "Revisa los logs, credenciales o conexión con Google Sheets/Gemini."
        )


def main():
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_lead)
    )

    logging.info("Bot iniciado")
    app.run_polling()


if __name__ == "__main__":
    main()