import os

from ai_kids_bot.factory import CSV_FILE_PATH, ContentFactory

if __name__ == "__main__":
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN") or ""
    ContentFactory(CSV_FILE_PATH, bot_token).run()
