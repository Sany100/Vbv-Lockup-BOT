import os
import logging
import requests
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
log = logging.getLogger(__name__)

BIN_API = "https://lookup.binlist.net/{}"

# Countries/regions with an official Apple-operated retail store.
# This is a country-level store-presence indicator, not a card acceptance check.
APPLE_RETAIL_STORE_COUNTRIES = {
    "US", "CN", "GB", "CA", "AU", "FR", "IT", "DE", "ES", "JP",
    "KR", "HK", "IN", "AE", "CH", "NL", "SG", "TR", "SE", "BR",
    "MO", "TW", "MX", "TH", "BE", "AT", "MY",
}


def format_bin_result(bin_number: str, data: dict) -> str:
    scheme = (data.get("scheme") or "UNKNOWN").upper()
    card_type = (data.get("type") or "UNKNOWN").upper()
    brand = (data.get("brand") or "UNKNOWN").upper()
    country = data.get("country") or {}
    bank = data.get("bank") or {}

    country_name = (country.get("name") or "UNKNOWN").upper()
    country_code = (country.get("alpha2") or "??").upper()
    flag = country.get("emoji") or "🌍"
    bank_name = (bank.get("name") or "UNKNOWN").upper()

    apple_store_status = "✅ ✅" if country_code in APPLE_RETAIL_STORE_COUNTRIES else "❌ ❌"
    apple_store_line = "Apple Store ➜ " + apple_store_status

    # Avoid repeating the scheme when the brand already begins with it.
    brand_detail = brand
    if scheme != "UNKNOWN" and brand_detail.startswith(scheme):
        brand_detail = brand_detail[len(scheme):].strip()

    # BIN metadata cannot establish a card's VBV/3-D Secure enrollment or status.
    info_parts = [part for part in (scheme, card_type, brand_detail) if part and part != "UNKNOWN"]
    info = " ".join(info_parts)
    return (
        "━━━━ 💳 BIN ANALYSIS 🌂 ━━━\n"
        f"🍀 BIN ➜ {bin_number}\n"
        f"🍀 VBV Status ➜ ℹ️ UNKNOWN\n"
        f"🍀 Банк ➜ {bank_name}\n"
        f"🌍 Страна ➜ {flag} {country_name}\n"
        f"💳 Info ➜ {info}\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{apple_store_line}\n"
        "━━━━━━━━━━━━━━━━━━━━━━"
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "💳 BIN LOOKUP\\n\\n"
        "Use this command with a 6–8 digit BIN/IIN:\\n"
        "/bin 123456\\n\\n"
        "Example: /bin 123456\\n"
        "This shows public issuer metadata only; it does not verify cards, payments, or 3-D Secure status."
    )


async def bin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text(
            "Please enter a BIN after /bin.\\n"
            "Example: /bin 123456"
        )
        return
    await lookup_bin(update, context.args[0].strip())


async def handle_bin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    value = (update.message.text or "").strip()
    await lookup_bin(update, value)


async def lookup_bin(update: Update, value: str) -> None:
    if not value.isdigit() or not 6 <= len(value) <= 8:
        await update.message.reply_text(
            "Please send a valid 6–8 digit BIN/IIN.\\n"
            "Example: /bin 123456"
        )
        return

    try:
        response = requests.get(
            BIN_API.format(value),
            headers={"Accept-Version": "3"},
            timeout=12,
        )
        if response.status_code == 404:
            await update.message.reply_text("No public BIN metadata found.")
            return
        response.raise_for_status()
        data = response.json()
        await update.message.reply_text(format_bin_result(value, data))
    except requests.RequestException as exc:
        log.warning("BIN metadata request failed: %s", exc)
        await update.message.reply_text(
            "BIN information service is temporarily unavailable. Please try later."
        )
    except ValueError:
        await update.message.reply_text("The BIN information service returned invalid data.")

def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("Set BOT_TOKEN as an environment variable.")

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("bin", bin_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_bin))
    log.info("BIN metadata bot is starting.")
    app.run_polling()


if __name__ == "__main__":
    main()
