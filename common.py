"""Общие помощники для новых систем: награды, проверка города, даты."""

import time

import config
import logic


def today():
    return int(time.time() // 86400)


def day_of(ts=None):
    ts = ts or int(time.time())
    return int(ts // 86400)


def city_name(key):
    return config.CITIES.get(key, {}).get("name", key)


def city_sort_key(key):
    return config.CITIES.get(key, {}).get("wave", 9)


def money(amount):
    return logic.money(amount)


def clamp(value, lo, hi):
    return max(lo, min(hi, value))


def give(db, uid, amount, reason):
    """Начисляет деньги, чтобы одна точка вела все награды."""
    db.add_money(uid, int(amount), reason)


def notify(bot, uid, text, kb=None):
    """Молча отправляет уведомление игроку — не ломает основной экран."""
    try:
        bot.send_message(uid, text, reply_markup=kb)
    except Exception:
        pass


def percent(price, pct):
    return max(1, int(price * pct))


COOLDOWN_SHORT = 5 * 60
COOLDOWN_HOUR = 3600
COOLDOWN_DAY = 86400
