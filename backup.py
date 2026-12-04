"""Автобэкап базы: копия раз в сутки, храним последние 7.

Запускается из run_local.py фоновым потоком. Сделано так, чтобы сбой
бэкапа никогда не ронял бота.
"""

import os
import shutil
import threading
import time

BACKUP_DIR = "backups"
KEEP = 7
STEP = 24 * 3600


def _db_path():
    return os.environ.get("RP_DB", "rp_bot.sqlite3")


def make_backup():
    """Копирует базу в backups/rp_bot-ГГГГММДД-ЧЧММ.sqlite3."""
    src = _db_path()
    if not os.path.exists(src):
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M")
    dst = os.path.join(BACKUP_DIR, "rp_bot-" + stamp + ".sqlite3")
    try:
        shutil.copy2(src, dst)
    except Exception as exc:
        print("Бэкап не удался:", exc)
        return None
    _prune()
    return dst


def _prune():
    """Оставляет KEEP последних копий."""
    try:
        files = sorted(
            f for f in os.listdir(BACKUP_DIR)
            if f.startswith("rp_bot-") and f.endswith(".sqlite3")
        )
        for old in files[:-KEEP]:
            try:
                os.remove(os.path.join(BACKUP_DIR, old))
            except OSError:
                pass
    except OSError:
        pass


def _loop():
    while True:
        make_backup()
        time.sleep(STEP)


def start():
    """Запускает бэкап в фоне: сразу и потом раз в сутки."""
    t = threading.Thread(target=_loop, daemon=True)
    t.start()
    return t
