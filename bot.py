"""Телеграм-бот, который открывает мини-приложение с сердцем и цветком.

Нужен только Python 3.8+, ставить ничего не надо.
Настройки лежат в файле .env рядом (пример в .env.example).
Запуск: python3 bot.py
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# ── Тексты бота ──
GREETING = "Открой, это тебе."
HEART_BUTTON = "Сердце"
FLOWER_BUTTON = "Цветок"
MENU_BUTTON = "Открыть"


class ApiError(Exception):
    def __init__(self, code, text, retry_after=None):
        super().__init__(f"{code}: {text}")
        self.code, self.retry_after = code, retry_after


def load_env():
    path = Path(__file__).with_name(".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, eq, value = line.partition("=")
        if eq and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def scene_url(app_url, scene):
    parts = urllib.parse.urlsplit(app_url)
    query = dict(urllib.parse.parse_qsl(parts.query), scene=scene)
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query), path=parts.path or "/"))


class Bot:
    def __init__(self, token, app_url, api="https://api.telegram.org"):
        self.base, self.app_url = f"{api}/bot{token}/", app_url

    def call(self, method, **params):
        request = urllib.request.Request(
            self.base + method, json.dumps(params).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=65) as response:
                return json.load(response)["result"]
        except urllib.error.HTTPError as error:
            try:
                body = json.load(error)
            except ValueError:
                body = {}
            raise ApiError(error.code, body.get("description", error.reason),
                           body.get("parameters", {}).get("retry_after")) from None

    def button(self, text, scene):
        return {"text": text, "web_app": {"url": scene_url(self.app_url, scene)}}

    def setup(self):
        """Меню и команды сохраняются в Telegram и работают, даже когда бот выключен."""
        me = self.call("getMe")
        self.call("deleteWebhook")
        self.call("setMyCommands", commands=[
            {"command": "heart", "description": HEART_BUTTON},
            {"command": "flower", "description": FLOWER_BUTTON},
        ])
        self.call("setChatMenuButton", menu_button={"type": "web_app", **self.button(MENU_BUTTON, "heart")})
        return me["username"]

    def handle(self, update):
        message = update.get("message") or {}
        # Кнопки с приложением Telegram разрешает только в личных чатах
        if message.get("chat", {}).get("type") != "private":
            return
        heart, flower = self.button(HEART_BUTTON, "heart"), self.button(FLOWER_BUTTON, "flower")
        command = (message.get("text") or "").split("@")[0].split(" ")[0]
        rows = {"/heart": [[heart]], "/flower": [[flower]]}.get(command, [[heart, flower]])
        self.call("sendMessage", chat_id=message["chat"]["id"], text=GREETING,
                  reply_markup={"inline_keyboard": rows})

    def run(self):
        offset = 0
        while True:
            try:
                updates = self.call("getUpdates", offset=offset, timeout=50, allowed_updates=["message"])
            except ApiError as error:
                if error.code == 401:
                    raise
                if error.code == 409:
                    print("Бот уже запущен в другом месте. Останови вторую копию.", file=sys.stderr)
                time.sleep(error.retry_after or 5)
                continue
            except (OSError, ValueError) as error:
                print(f"Нет связи с Telegram, пробую снова: {error}", file=sys.stderr)
                time.sleep(5)
                continue
            for update in updates:
                offset = update["update_id"] + 1
                try:
                    self.handle(update)
                except (ApiError, OSError, ValueError) as error:
                    print(f"Не удалось ответить: {error}", file=sys.stderr)


def main():
    load_env()
    token, app_url = os.environ.get("BOT_TOKEN", ""), os.environ.get("APP_URL", "")
    if not token:
        sys.exit("Нет BOT_TOKEN. Возьми токен у @BotFather и впиши в файл .env")
    if not app_url.startswith("https://"):
        sys.exit("В APP_URL нужен адрес страницы, который начинается с https://")
    bot = Bot(token, app_url, os.environ.get("TELEGRAM_API", "https://api.telegram.org"))
    try:
        print(f"Готово: https://t.me/{bot.setup()}", flush=True)
        bot.run()
    except ApiError as error:
        sys.exit("Telegram не принял токен. Проверь BOT_TOKEN в .env" if error.code in (401, 404) else f"Ошибка Telegram: {error}")
    except OSError as error:
        sys.exit(f"Нет связи с Telegram: {error}")
    except KeyboardInterrupt:
        print("\nБот остановлен")


if __name__ == "__main__":
    main()
