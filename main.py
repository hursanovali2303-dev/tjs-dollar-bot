
import os
import json
import re
import urllib.request
from html.parser import HTMLParser

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

NBT_URL = "https://www.nbt.tj/ru/kurs/kurs.php"


class RateParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.current_row = None
        self.current_cell = None
        self.all_text = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.current_row = []
        elif tag in ("td", "th") and self.current_row is not None:
            self.current_cell = []

    def handle_data(self, data):
        text = data.strip()
        if text:
            self.all_text.append(text)
            if self.current_cell is not None:
                self.current_cell.append(text)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.current_cell is not None:
            self.current_row.append(" ".join(self.current_cell))
            self.current_cell = None

        elif tag == "tr" and self.current_row is not None:
            self.rows.append(self.current_row)
            self.current_row = None


def get_rate():
    request = urllib.request.Request(
        NBT_URL,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = RateParser()
    parser.feed(html)

    rate = None

    for row in parser.rows:
        if "840" in row and any("Доллар США" in x for x in row):
            try:
                rate = float(row[-1].replace(",", "."))
                break
            except ValueError:
                continue

    if rate is None:
        raise RuntimeError("Не удалось найти USD на сайте НБТ")

    page_text = " ".join(parser.all_text)

    match = re.search(
        r"установил на\s+(\d{2}\.\d{2}\.\d{4})",
        page_text,
        re.IGNORECASE
    )

    date = match.group(1) if match else "Последняя публикация"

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
