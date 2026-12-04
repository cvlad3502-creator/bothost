"""Точка входа для хостинга: запускает основного бота.

Пишет каждый шаг в stdout сразу (flush=True), чтобы в логах BotHost
было видно, где именно процесс падает.
"""

import os
import sys
import traceback

sys.stdout.reconfigure(line_buffering=True) if hasattr(
    sys.stdout, "reconfigure") else None


def say(*parts):
    print(*parts, flush=True)


say("[1/6] старт main.py")
say("python:", sys.version.split()[0])
say("папка:", os.getcwd())
try:
    say("файлы рядом:", len(os.listdir(".")))
except Exception as exc:
    say("файлы рядом: ошибка", exc)

say("[2/6] читаю .env")
here = os.path.dirname(os.path.abspath(__file__))
for path in (os.path.join(os.getcwd(), ".env"), os.path.join(here, ".env")):
    if not os.path.exists(path):
        say("  нет файла:", path)
        continue
    say("  читаю:", path)
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(),
                                  val.strip().strip('"').strip("'"))
    break

token = os.environ.get("BOT_TOKEN", "")
say("  BOT_TOKEN:", (token[:10] + "..." ) if token else "НЕТ")
say("  ADMIN_IDS:", os.environ.get("ADMIN_IDS", "НЕТ"))
say("  CHANNEL_ID:", os.environ.get("CHANNEL_ID", "НЕТ"))

if not token:
    say("[!] Нет BOT_TOKEN — выхожу")
    sys.exit(1)

os.environ.setdefault("RP_DB", "rp_bot.sqlite3")
say("[3/6] база:", os.path.abspath(os.environ["RP_DB"]))

say("[4/6] импортирую модули")
try:
    import bot
    say("  bot.py загружен")
    import backup
    say("  backup.py загружен")
except Exception:
    say("[!] ОШИБКА импорта:")
    traceback.print_exc()
    sys.stdout.flush()
    sys.exit(1)

say("[5/6] бэкап базы")
try:
    saved = backup.make_backup()
    if saved:
        say("  бэкап:", saved)
    backup.start()
    say("  автобэкап запущен")
except Exception:
    say("  бэкап не удался (продолжаю)")
    traceback.print_exc()

say("[6/6] запускаю polling")
say("Бот запущен на хостинге. Ctrl+C для остановки.")
try:
    bot.bot.infinity_polling(skip_pending=True, timeout=30,
                             long_polling_timeout=25)
except Exception:
    say("[!] polling упал:")
    traceback.print_exc()
    sys.stdout.flush()
    sys.exit(1)
