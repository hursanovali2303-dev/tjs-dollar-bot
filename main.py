
import os
import json
import re
import urllib.request
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
GIST_TOKEN = os.environ["GIST_ACCESS_TOKEN"]
GIST_ID = os.environ["GIST_ID"]

NBT_URL = "https://www.nbt.tj/ru/kurs/kurs.php"
GIST_URL = f"https://api.github.com/gists/{GIST_ID}"
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


# Получение официального курса НБТ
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


# Работа с Telegram
def telegram(method, data=None):
    body = json.dumps(data or {}).encode("utf-8")
    request = urllib.request.Request(
        f"{TELEGRAM_URL}/{method}",
        data=body,
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError(f"Ошибка Telegram: {result}")

    return result["result"]


def send_message(chat_id, message):
    telegram("sendMessage", {
        "chat_id": chat_id,
        "text": message
    })


# Чтение и сохранение подписчиков в Secret Gist
def gist_request(method, data=None):
    headers = {
        "Authorization": f"Bearer {GIST_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "TJS-Dollar-Bot"
    }

    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode("utf-8")

    request = urllib.request.Request(
        GIST_URL,
        data=body,
        headers=headers,
        method=method
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def load_state():
    gist = gist_request("GET")
    content = gist["files"]["subscribers.json"]["content"]
    state = json.loads(content)

    state.setdefault("subscribers", [])
    state.setdefault("last_update_id", 0)
    state.setdefault("last_daily_date", "")

    return state


def save_state(state):
    content = json.dumps(state, ensure_ascii=False, indent=2)

    gist_request("PATCH", {
        "files": {
            "subscribers.json": {
                "content": content
            }
        }
    })


# Обработка команд пользователей
def process_updates(state):
    offset = state["last_update_id"] + 1

    updates = telegram("getUpdates", {
        "offset": offset,
        "timeout": 0,
        "allowed_updates": ["message"]
    })

    subscribers = set(str(x) for x in state["subscribers"])
    changed = False

    for update in updates:
        state["last_update_id"] = update["update_id"]
        changed = True

        message = update.get("message", {})
        chat = message.get("chat", {})

        if chat.get("type") != "private":
            continue

        chat_id = str(chat.get("id"))
        command = message.get("text", "").strip().split()

        if not command:
            continue

        cmd = command[0].split("@")[0].lower()

        if cmd == "/start":
            subscribers.add(chat_id)
            send_message(
                chat_id,
                "✅ Вы подписались на ежедневный курс доллара!\n"
                "Уведомления приходят в 08:00 по Душанбе.\n\n"
                "Команды:\n"
                "/rate — узнать курс сейчас\n"
                "/stop — отменить подписку\n\n"
                + get_rate()
            )

        elif cmd == "/stop":
            subscribers.discard(chat_id)
            send_message(
                chat_id,
                "Вы отписались от ежедневных уведомлений.\n"
                "Чтобы подписаться снова, отправьте /start."
            )

        elif cmd == "/rate":
            send_message(chat_id, get_rate())

    state["subscribers"] = sorted(subscribers)

    if changed:
        save_state(state)


# Ежедневная рассылка
def daily_broadcast(state):
    local_time = datetime.now(timezone.utc) + timedelta(hours=5)

    if local_time.hour < 8:
        return

    today = local_time.strftime("%Y-%m-%d")

    if state["last_daily_date"] == today:
        return

    message = get_rate()

    for chat_id in state["subscribers"]:
        try:
            send_message(chat_id, message)
        except Exception as error:
            print(f"Не удалось отправить {chat_id}: {error}")

    state["last_daily_date"] = today
    save_state(state)

    print(f"Рассылка завершена. Подписчиков: {len(state['subscribers'])}")


if __name__ == "__main__":
    state = load_state()

    process_updates(state)

    # Ежедневная рассылка только при плановом запуске
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        daily_broadcast(state)

    print("Работа бота завершена.")
