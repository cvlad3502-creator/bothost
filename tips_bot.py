"""Второй бот — только для чатов: пишет инструкции, ничего больше.

Отдельный процесс, отдельный токен (TIPS_BOT_TOKEN). Работает с той же
базой, поэтому список чатов общий с основным ботом.

Запуск:
    python tips_bot.py

Токен взять у @BotFather: /newbot → создать второго бота → вставить в .env
как TIPS_BOT_TOKEN.
"""

import os
import sys
import time

if os.path.exists(".env"):
    with open(".env", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))

TOKEN = os.environ.get("TIPS_BOT_TOKEN", "").strip()
if not TOKEN:
    print("Нет TIPS_BOT_TOKEN в .env.")
    print("Создай второго бота у @BotFather (/newbot) и впиши токен:")
    print("  TIPS_BOT_TOKEN=123456:AA...")
    sys.exit(1)

import telebot
from telebot import types

import groups
from store import Store

bot = telebot.TeleBot(TOKEN, parse_mode="HTML", threaded=False)
db = Store(os.environ.get("RP_DB", "rp_bot.sqlite3"))

MAIN_BOT = (os.environ.get("TIPS_BOT_USERNAME", "")
            or os.environ.get("BOT_USERNAME", "")).strip().lstrip("@")


def linked_button():
    if not MAIN_BOT:
        return None
    return types.InlineKeyboardMarkup().add(
        types.InlineKeyboardButton("🦅 Открыть игру", url="https://t.me/" + MAIN_BOT))


@bot.my_chat_member_handler()
def on_my_member(upd):
    """Добавили в чат — запомнили и поздоровались."""
    try:
        chat = upd.chat
        status = upd.new_chat_member.status
    except Exception:
        return
    if chat.type not in ("group", "supergroup"):
        return
    if status not in ("member", "administrator", "creator"):
        return
    groups.remember(db, chat.id, chat.title)
    bot.send_message(
        chat.id,
        "📖 <b>Привет! Я бот-инструктор «Дальнего Востока».</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Буду раз в 10 минут присылать короткую подсказку по игре: "
        "куда нажать, что где лежит.\n\n"
        "⚙️ <b>Команды:</b>\n"
        "· /tips — подсказку сейчас\n"
        "· /tips_off — выключить\n"
        "· /tips_on — включить\n\n"
        "<i>Игра другая бот — кнопка ниже.</i>",
        reply_markup=linked_button())


@bot.message_handler(commands=["start", "help"])
def cmd_start(m):
    groups.remember(db, m.chat.id, m.chat.title)
    bot.send_message(
        m.chat.id,
        "📖 <b>Бот-инструктор</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Рассказываю, как устроена игра «Дальний Восток».\n\n"
        "/tips — подсказка сейчас\n"
        "/tips_off — выключить\n"
        "/tips_on — включить",
        reply_markup=linked_button())


@bot.message_handler(commands=["tips"])
def cmd_tips(m):
    groups.remember(db, m.chat.id, m.chat.title)
    bot.send_message(m.chat.id, groups.pick(int(time.time() // 60)))


@bot.message_handler(commands=["tips_off"])
def cmd_off(m):
    groups.forget(db, m.chat.id)
    bot.send_message(m.chat.id, "🔕 Подсказки выключены. Включить: /tips_on")


@bot.message_handler(commands=["tips_on"])
def cmd_on(m):
    groups.forget(db, m.chat.id)
    groups.remember(db, m.chat.id, m.chat.title)
    bot.send_message(m.chat.id, "🔔 Подсказки включены, раз в 10 минут.")


import threading  # noqa: E402

print("Бот-инструктор запущен. Пишет подсказки только в группы. "
      "Ctrl+C для остановки.")

stale = groups.stop_all(db)
if stale:
    print("Убрал подсказки из личных чатов:", stale)


def loop():
    groups.worker(bot, db, True)


threading.Thread(target=loop, daemon=True).start()
groups.worker(bot, db, False)
time.sleep(2)
bot.infinity_polling(skip_pending=True)
