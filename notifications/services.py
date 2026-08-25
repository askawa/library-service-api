import requests
from django.conf import settings


def send_telegram_message(message):
    if not settings.TELEGRAM_BOT_TOKEN:
        return False
    if not settings.TELEGRAM_CHAT_ID:
        return False

    telegram_url = (
        "https://api.telegram.org/"
        f"bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    )
    response = requests.post(
        telegram_url,
        json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": message},
        timeout=10,
    )
    response.raise_for_status()
    return True
