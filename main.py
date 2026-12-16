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
APPLE_RETAIL_STORE_COUNTRIES = {
    "US", "CN", "GB", "CA", "AU", "FR", "IT", "DE", "ES", "JP",
    "KR", "HK", "IN", "AE", "CH", "NL", "SG", "TR", "SE", "BR",
    "MO", " ElevatedButton", "MX", "TH", "BE", "AT", "MY",
}

def get_vbv_status(bin_number: str, data: dict) -> str:
    """
    Logic to determine VBV status. 
    Since standard BIN APIs don't return VBV, this is where 
    the specific provider logic for VBV check would go.
    """
    # Placeholder for VBV Logic: In a real scenario, you would call a 
    # specific VBV check API here. For this implementation:
    # If the API provided a 'vbv' field, we would use it.
    vbv_value = data.get("vbv", "UNKNOWN") 
    
    if vbv_value == "YES":
        return "❌ VBV ❌"
    elif vbv_value == "NO":
        return "✅ Non-VBV ✅"
    else:
        # Defaulting to UNKNOWN if not found in API response
        return "ℹ️ UNKNOWN"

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

    # Updated VBV Status logic
    vbv_status = get_vbv_status(bin_number, data)

    apple_store_status = "✅ Available ✅" if country_code in APPLE_RETAIL_STORE_COUNTRIES else "❌ Not-Available ❌"
    apple_store_line = "Apple Store ➜ " + apple_store_status

    brand_detail = brand
    if scheme != "UNKNOWN" and brand_detail.startswith(scheme):
        brand_detail = brand_detail[len(scheme):].strip()

    info_parts = [part for part in (scheme, card_type, brand_detail) if part and part != "UNKNOWN"]
    info = " ".join(info_parts)
    
    return (
        "━━━━ 💳 BIN ANALYSIS 🌂 ━━━\n"
        
        f"🍀 BIN ➜ {bin_number}\n"
        f"🍀 VBV Status ➜ {vbv_status}\n"
        f"🍀 Банк ➜ {bank_name}\n"
        f"🌍 Страна ➜ {flag} {country_name}\n"
        f"💳 Info ➜ {info}\n"
        
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{apple_store_line}\n"
        "━━━━━━━━━━━━━━━━━━━━━━"
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "💳 BIN LOOKUP\n\n"
        "Use this command with a 6–8 digit BIN/IIN:\n"
        "/bin 123456\n\n"
        "Example: /bin 123456\n"
        "This shows public issuer metadata only; it does not verify cards, payments, or 3-D Secure status."
    )

async def bin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text(
            "Please enter a BIN after /bin.\n"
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
            "vbv": _clean(payload.get("vbv")), # Mapping VBV if available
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
            "vbv": _clean(data.get("vbv")), # Mapping VBV if available
        }
    return None

def _first_value(records, *fields):
    for record in records:
        for field in fields:
            value = _clean(record.get(field))
            if value:
                return value
    return ""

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
            payload = response.json()
            record = _normalise_provider(name, payload)
            if record:
                records.append(record)
        except (requests.RequestException, ValueError) as exc:
            errors.append(name)
            log.warning("%s lookup failed: %s", name, exc)

    if not records:
        if errors:
            raise requests.RequestException("All BIN metadata providers failed.")
        return None

    scheme = _first_value(records, "scheme") or "UNKNOWN"
    card_type = _first_value(records, "type") or "UNKNOWN"
    brand = _first_value(records, "brand") or "UNKNOWN"
    country_code = _first_value(records, "country_code").upper() or "??"
    country_name = _first_value(records, "country_name") or "UNKNOWN"
    bank_name = _first_value(records, "bank") or "UNKNOWN"
    flag = _first_value(records, "flag")
    vbv = _first_value(records, "vbv")

    if not flag and len(country_code) == 2 and country_code.isalpha():
        flag = chr(127397 + ord(country_code[0])) + chr(127397 + ord(country_code[1]))
    if not flag:
        flag = "🌍"

    return {
        "scheme": scheme,
        "type": card_type,
        "brand": brand,
        "country": {
            "name": country_name,
            "alpha2": country_code,
            "emoji": flag,
        },
        "bank": {"name": bank_name},
        "vbv": vbv, # Pass VBV value to format function
    }

async def lookup_bin(update: Update, value: str) -> None:
    if not value.isdigit() or not 6 <= len(value) <= 8:
        await update.message.reply_text(
            "Please send a valid 6–8 digit BIN/IIN.\n"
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
        # For demonstration, you can set token here or in environment
        # token = "YOUR_BOT_TOKEN"
        raise RuntimeError("Set BOT_TOKEN as an environment variable.")

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("bin", bin_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_bin))
    log.info("BIN metadata bot is starting.")
    app.run_polling()

if __name__ == "__main__":
    main()
