import os
import re
import getpass
import requests
import telebot

# ==================================
# SANY BIN INFO BOT
# Google Colab compatible
# ==================================

BOT_TOKEN = os.getenv("BOT_TOKEN") or getpass.getpass("Enter Telegram Bot Token: ")
if not BOT_TOKEN.strip():
    raise ValueError("BOT_TOKEN is required.")

bot = telebot.TeleBot(BOT_TOKEN.strip())
BIN_API_URL = "https://lookup.binlist.net/{}"


def get_bin_info(bin_number: str) -> str:
    try:
        response = requests.get(
            BIN_API_URL.format(bin_number),
            headers={"Accept-Version": "3"},
            timeout=15,
        )

        if response.status_code == 429:
            return "⚠️ BIN API rate limit reached. কিছুক্ষণ পরে আবার চেষ্টা করো।"

        if response.status_code == 404:
            return "❌ এই BIN-এর তথ্য পাওয়া যায়নি।"

        response.raise_for_status()
        data = response.json()

        bank = data.get("bank") or {}
        country = data.get("country") or {}

        bank_name = bank.get("name") or "UNKNOWN"
        country_name = (country.get("name") or "UNKNOWN").upper()
        country_flag = country.get("emoji") or "🌍"

        # Show only fields returned by the BIN database.
        info_parts = []
        for value in (
            data.get("scheme"),
            data.get("type"),
            data.get("brand"),
        ):
            if value:
                value = str(value).strip().upper()
                if value and value not in info_parts:
                    info_parts.append(value)

        card_info = " ".join(info_parts) if info_parts else "UNKNOWN"

        return (
            "━━━━ 💳 BIN ANALYSIS 🌂 ━━━\n\n"
            f"🍀 BIN ➜ {bin_number}\n"
            "🍀 VBV Status ➜ ℹ️ UNKNOWN\n"
            f"🍀 Банк ➜ {bank_name}\n"
            f"🌍 Страна ➜ {country_flag} {country_name}\n"
            f"💳 Info ➜ {card_info}\n\n"
            "━━━━━━━━━━━━━━━━━━━━━"
        )

    except requests.exceptions.Timeout:
        return "⏳ BIN API timeout. আবার চেষ্টা করো।"
    except requests.exceptions.RequestException:
        return "❌ BIN API connection error. পরে আবার চেষ্টা করো।"
    except (ValueError, TypeError):
        return "❌ BIN API থেকে সঠিক তথ্য পাওয়া যায়নি।"


@bot.message_handler(commands=["start", "help"])
def start(message):
    bot.reply_to(
        message,
        "💳 SANY BIN INFO BOT\n\n"
        "একটি 6-8 digit BIN পাঠাও।\n"
        "উদাহরণ: 406073\n\n"
        "সম্পূর্ণ কার্ড নম্বর, মেয়াদ বা CVV পাঠাবে না।",
    )


@bot.message_handler(func=lambda message: bool(message.text))
def handle_bin(message):
    bin_number = message.text.strip()

    if not re.fullmatch(r"\d{6,8}", bin_number):
        bot.reply_to(message, "❌ শুধু 6-8 digit BIN পাঠাও। উদাহরণ: 406073")
        return

    bot.send_chat_action(message.chat.id, "typing")
    bot.reply_to(message, get_bin_info(bin_number))


if __name__ == "__main__":
    print("✅ SANY BIN INFO BOT is running...")
    bot.infinity_polling(
        skip_pending=True,
        timeout=30,
        long_polling_timeout=30,
    )
