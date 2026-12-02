
import json
import os
import urllib.request
import urllib.parse
from datetime import datetime

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

NBT_URL = "https://nbt.tj/ru/kurs/rate_export.php?period=week&currency=840"

def get_rate():
    request = urllib.request.Request(
        NBT_URL,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("success"):
        raise RuntimeError("NBT не вернул успешный ответ")

    records = result.get("data", [])

    if isinstance(records, dict):
        records = [records]

    records = [
        item for item in records
        if str(item.get("Code")) == "840"
    ]

    if not records:
        raise RuntimeError("Курс USD не найден")

    def parse_date(item):
        value = item.get("Date", "")
        for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                pass
        return datetime.min

    records.sort(key=parse_date, reverse=True)

    latest = records[0]
    rate = float(latest["Rate"]) / float(latest.get("Nominal", 1))

    message = (
        "💵 КУРС ДОЛЛАРА США\n\n"
        f"🇺🇸 1 USD = {rate:.4f} TJS\n\n"
        f"📅 Дата курса: {latest['Date']}\n"
        "🏦 Источник: Национальный банк Таджикистана"
    )

    if len(records) > 1:
        previous = float(records[1]["Rate"]) / float(
            records[1].get("Nominal", 1)
        )
        difference = rate - previous

        if difference > 0:
            change = f"📈 Изменение: +{difference:.4f} TJS"
        elif difference < 0:
            change = f"📉 Изменение: {difference:.4f} TJS"
        else:
            change = "➖ Изменений нет"

        message += f"\n{change}"

    return message


def send_message(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message
    }).encode()

    request = urllib.request.Request(url, data=data)

    with urllib.request.urlopen(request, timeout=20) as response:
        result = json.loads(response.read().decode())

    if not result.get("ok"):
        raise RuntimeError("Telegram не принял сообщение")


if __name__ == "__main__":
    send_message(get_rate())
