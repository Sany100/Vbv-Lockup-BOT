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

BIN_APIS = {
    "BINList.io": "https://binlist.io/lookup/{}/",
    "CardBinCheck": "https://cardbincheck.com/api/bin/{}",
}
API_TIMEOUT = 10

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

    apple_store_status = "✅ Available ✅" if country_code in APPLE_RETAIL_STORE_COUNTRIES else "❌ Not Available ❌"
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


def _clean(value):
    if value is None:
        return ""
    value = str(value).strip()
    return "" if value.lower() in {"", "none", "null", "unknown", "n/a"} else value


def _normalise_provider(name: str, payload: dict):
    """Normalize public BIN metadata from each provider."""
    if not isinstance(payload, dict):
        return None

    if name == "BINList.io":
        if payload.get("success") is not True:
            return None
        country = payload.get("country") or {}
        bank = payload.get("bank") or {}
        number = payload.get("number") or {}
        return {
            "scheme": _clean(payload.get("scheme")),
            "type": _clean(payload.get("type")),
            "brand": _clean(payload.get("category")),
            "bank": _clean(bank.get("name")),
            "country_name": _clean(country.get("name")),
            "country_code": _clean(country.get("alpha2")).upper(),
            "flag": _clean(country.get("emoji")),
            "matched_bin": _clean(number.get("iin")),
        }

    if name == "CardBinCheck":
        if payload.get("success") is not True:
            return None
        data = payload.get("data") or {}
        return {
            "scheme": _clean(data.get("scheme")),
            "type": _clean(data.get("funding")),
            "brand": _clean(data.get("segment")),
            "bank": _clean(data.get("issuer")),
            "country_name": _clean(data.get("country_name")),
            "country_code": _clean(data.get("country_code")).upper(),
            "flag": "",
            "matched_bin": _clean(data.get("bin")),
        }
    return None


def _consensus(records, field):
    values = {}
    for record in records:
        value = _clean(record.get(field))
        if value:
            values.setdefault(value.casefold(), []).append(value)
    if not values:
        return ""
    ranked = sorted(values.values(), key=len, reverse=True)
    # If providers disagree equally, do not guess.
    if len(ranked) > 1 and len(ranked[0]) == len(ranked[1]):
        return ""
    return ranked[0][0]


def fetch_bin_metadata(bin_number: str):
    records = []
    errors = []
    headers = {"User-Agent": "SANY-BIN-Metadata-Bot/1.0"}
    for name, endpoint in BIN_APIS.items():
        try:
            response = requests.get(
                endpoint.format(bin_number),
                headers=headers,
                timeout=API_TIMEOUT,
            )
            if response.status_code == 404:
                continue
            response.raise_for_status()
            record = _normalise_provider(name, response.json())
            if record:
                records.append(record)
        except (requests.RequestException, ValueError) as exc:
            errors.append(name)
            log.warning("%s lookup failed: %s", name, exc)

    if not records:
        if errors:
            raise requests.RequestException("All BIN metadata providers failed.")
        return None

    merged = {
        "scheme": _consensus(records, "scheme") or "UNKNOWN",
        "type": _consensus(records, "type") or "UNKNOWN",
        "brand": _consensus(records, "brand") or "UNKNOWN",
        "country_code": _consensus(records, "country_code") or "??",
    }
    country_name = _consensus(records, "country_name") or "UNKNOWN"
    bank_name = _consensus(records, "bank") or "UNKNOWN"
    flag_values = [r["flag"] for r in records if r.get("flag")]
    merged["country"] = {
        "name": country_name,
        "alpha2": merged["country_code"],
        "emoji": flag_values[0] if flag_values else "🌍",
    }
    merged["bank"] = {"name": bank_name}
    log.info("BIN metadata sources returned records: %d/%d", len(records), len(BIN_APIS))
    return merged


async def lookup_bin(update: Update, value: str) -> None:
    if not value.isdigit() or not 6 <= len(value) <= 8:
        await update.message.reply_text(
            "Please send a valid 6–8 digit BIN/IIN.\\n"
            "Example: /bin 123456"
        )
        return

    try:
        data = fetch_bin_metadata(value)
        if data is None:
            await update.message.reply_text(
                "No public BIN metadata was found in the available sources."
            )
            return
        await update.message.reply_text(format_bin_result(value, data))
    except requests.RequestException:
        await update.message.reply_text(
            "BIN metadata providers are temporarily unavailable. Please try later."
        )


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
