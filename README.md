# VBV Lockup Bot

A Telegram bot that displays public BIN/IIN issuer metadata (scheme, type, brand, bank, and country).

## Setup

1. Install Python 3.10 or newer.
2. Install dependencies: `pip install -r requirements.txt`.
3. Set your Telegram bot token as an environment variable named `BOT_TOKEN`.
4. Run: `python main.py`.

Send a 6–8 digit BIN/IIN to the bot.

## Important limitation

A BIN/IIN lookup cannot determine whether a particular card is enrolled in or exempt from Visa Secure / Mastercard Identity Check (3-D Secure). The bot therefore displays VBV status as UNKNOWN. It does not test cards, payments, merchant acceptance, or Apple Store transactions.
