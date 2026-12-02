
import os
import json
import re
import urllib.request
import xml.etree.ElementTree as ET

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

NBT_URL = "https://www.nbt.tj/ru/kurs/export_xml.php?export=xmlout"


def get_rate():
    request = urllib.request.Request(
        NBT_URL,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)

    values = [
        item.strip()
        for item in root.itertext()
        if item.strip()
    ]

    try:
        index = values.index("USD")
    except ValueError:
        raise RuntimeError("USD отсутствует в данных НБТ")

    numbers = []

    for item in values[index + 1:]:
        cleaned = item.replace(",", ".")
        if re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
            numbers.append(float(cleaned))
        if len(numbers) == 2:
            break

    if len(numbers) < 2:
        raise RuntimeError("Не удалось прочитать курс USD")

    nominal = numbers[0]
    rate = numbers[1] / nominal

    date = root.attrib.get("Date", "Последняя опубликованная дата")

    return (
        "💵 КУРС ДОЛЛАРА США\n\n"
        f"🇺🇸 1 USD = {rate:.4f} TJS\n\n"
        f"📅 Дата курса: {date}\n"
        "🏦 Источник: Национальный банк Таджикистана"
    )


def send_message(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    data = json.dumps({
        "chat_id": CHAT_ID,
        "text": message
    }).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError("Ошибка отправки Telegram")


if __name__ == "__main__":
    message = get_rate()
    send_message(message)
