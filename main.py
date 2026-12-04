"""Точка входа для хостинга (BotHost и подобных): запускает основного бота.

Токен берётся из переменных окружения или из файла .env.
База по умолчанию живёт в текущей папке — на хостинге положите её рядом
или задайте RP_DB.
"""

import os
import sys


def load_env():
    """Читает .env вручную: на хостинге файла может не быть."""
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(os.getcwd(), ".env"),
                 os.path.join(here, ".env")):
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                os.environ.setdefault(key.strip(),
                                      val.strip().strip('"').strip("'"))
        break


load_env()

if not os.environ.get("BOT_TOKEN"):
    print("Нет BOT_TOKEN: задай переменную окружения или файл .env")
    sys.exit(1)

os.environ.setdefault("RP_DB", "rp_bot.sqlite3")

print("База:", os.path.abspath(os.environ["RP_DB"]))

import bot  # noqa: E402
import backup  # noqa: E402

saved = backup.make_backup()
if saved:
    print("Бэкап базы:", saved)
backup.start()

print("Бот запущен на хостинге. Ctrl+C для остановки.")
bot.bot.infinity_polling(skip_pending=True,
                         timeout=30,
                         long_polling_timeout=25)
