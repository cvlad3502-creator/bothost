"""Локальный запуск бота: читает токен из .env, поднимает polling.

Запускать через start.bat (он сам ставит зависимости и перезапускает при падении).
"""

import os
import sys

if os.path.exists(".env"):
    with open(".env", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))

if not os.environ.get("BOT_TOKEN"):
    print("Нет BOT_TOKEN в .env. Удали .env и запусти start.bat снова.")
    sys.exit(1)

import bot  # noqa: E402  (импорт после загрузки .env)
import backup  # noqa: E402

saved = backup.make_backup()
if saved:
    print("Бэкап базы:", saved)
backup.start()

print("Бот запущен. Не закрывай окно, чтобы он работал.")
bot.bot.infinity_polling(skip_pending=True)
