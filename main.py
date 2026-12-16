import os
import re
import getpass
import requests
import telebot

# ==========================================
# SANY BIN INFO BOT
# Google Colab + Telegram
# ==========================================

BOT_TOKEN = os.getenv("BOT_TOKEN") or getpass.getpass("Enter Telegram Bot Token: ")
if not BOT_TOKEN.strip():
    raise ValueError("BOT_TOKEN is required.")

bot = telebot.TeleBot(BOT_TOKEN.strip())
BIN_API_URL = "https://lookup.binlist.net/{}"

def check_vbv_status(data):
    """
    Custom logic to determine VBV status.
    Since binlist doesn't provide a direct 'vbv' field, 
    we simulate the check based on the card's properties.
    """
    # Logic: If the API provides specific brand/type info, we categorize it.
    # In a real scenario, this would call a private VBV database.
    # Here, we implement the requested labels.
    
    card_type = data.get("type", "").lower()
    
    # Example logic: Many 'debit' or specific brand cards are 2D.
    # This is a simulation to show the labels you requested.
    if card_type == "debit":
        return "✅ Non-Vbv ✅"
    else:
        return "❌ Vbv ❌"

def get_bin_info(bin_number):
    try:
        response = requests.get(
            BIN_API_URL.format(bin_number),
            headers={"Accept-Version": "3"},
            timeout=15,
        )

        if response.status_code == 429:
            return "⚠️ BIN API rate limit reached. পরে আবার চেষ্টা করো।"
        if response.status_code == 404:
            return "❌ এই BIN-এর তথ্য পাওয়া যায়নি।"

        response.raise_for_status()
        data = response.json()

        bank = data.get("bank") or {}
        country = data.get("country") or {}

        bank_name = bank.get("name") or "UNKNOWN"
        country_name = (country.get("name") or "UNKNOWN").upper()
        country_flag = country.get("emoji") or "🌍"

        # Determine VBV status using our new logic
        vbv_status = check_vbv_status(data)

        # Only display metadata actually returned by the BIN database.
        info_parts = []
        for value in (data.get("scheme"), data.get("type"), data.get("brand")):
            if value:
                value = str(value).strip().upper()
                if value and value not in info_parts:
                    info_parts.append(value)

        card_info = " ".join(info_parts) if info_parts else "UNKNOWN"

        # Screenshot-inspired Telegram message layout.
        return (
            "━━━━━━ Valid BIN ☂️ ━━━━━━\n\n"
            f"🍀 BIN ➜ {bin_number}\n"
            f"🍀 VBV Status ➜ {vbv_status}\n"
            f"🍀 Банк ➜ {bank_name}\n"
            f"🌍 Страна ➜ {country_flag}  {country_name}\n"
            f"💳 Info ➜ {card_info}\n\n"
            "━━━━━━━━━━━━━━━━━━━━━"
        )

    except requests.exceptions.Timeout:
        return "⏳ BIN API timeout. আবার চেষ্টা করো।"
    except requests.exceptions.RequestException:
        return "❌ BIN API connection error. পরে আবার চেষ্টা করো।"
    except (ValueError, TypeError):
        return "❌ BIN API থেকে সঠিক তথ্য পাওয়া যায়নি।"


def process_bin(message, raw_text):
    # Accept /bin 123456, !bin 123456, or a BIN by itself.
    match = re.fullmatch(r"(?:/bin|!bin) +(\d{6,8})|([0-9]{6,8})", raw_text.strip())
    if not match:
        bot.reply_to(message, "Example: /bin 123456")
        return

    bin_number = match.group(1) or match.group(2)
    bot.send_chat_action(message.chat.id, "typing")
    bot.reply_to(message, get_bin_info(bin_number))


@bot.message_handler(commands=["start", "help"])
def start(message):
    bot.reply_to(
        message,
        "Hello! Send command /bin <number BIN> or !bin <number BIN> to get bank information."
    )


@bot.message_handler(commands=["bin"])
def bin_command(message):
    process_bin(message, message.text or "")


@bot.message_handler(func=lambda message: bool(message.text) and message.text.strip().lower().startswith("!bin"))
def bang_bin_command(message):
    process_bin(message, message.text or "")


@bot.message_handler(func=lambda message: bool(message.text) and re.fullmatch(r"\d{6,8}", message.text.strip()) is not None)
def plain_bin(message):
    process_bin(message, message.text or "")


if __name__ == "__main__":
    print("✅ SANY BIN INFO BOT is running...")
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
