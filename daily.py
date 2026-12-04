"""Ежедневный вход: бонус за первый заход в сутки, растёт с серией.

Считаем по дальневосточной дате. Пропустил день — серия сгорает.
"""

import datetime

from telebot import types

import logic

BASE_MONEY = 5_000
BASE_XP = 30
MAX_STREAK = 14


def _today(now=None):
    return logic.dv_now(now).date()


def streak_of(db, uid):
    key = "daily_key"
    last = db.counter(uid, key)
    streak = db.counter(uid, "daily_streak")
    if not last:
        return 0
    last_date = datetime.date.fromtimestamp(last)
    delta = (_today() - last_date).days
    if delta > 1:
        return 0
    return streak


def claim(db, uid, now=None):
    """Пытается выдать бонус. Возвращает (сумма, xp, серия) или None."""
    t = logic.dv_now(now)
    today = t.date()
    last = db.counter(uid, "daily_key")
    if last:
        last_date = datetime.date.fromtimestamp(last)
        if last_date == today:
            return None
        prev_streak = db.counter(uid, "daily_streak")
        streak = prev_streak + 1 if (today - last_date).days == 1 else 1
    else:
        streak = 1
    streak = min(streak, MAX_STREAK)

    money = BASE_MONEY + BASE_MONEY * (streak - 1) // 3
    xp = BASE_XP + 10 * (streak - 1)
    db.add_money(uid, money, "ежедневный вход")
    db.add_xp(uid, xp)
    db.set_counter(uid, "daily_key", int(t.timestamp()))
    db.set_counter(uid, "daily_streak", streak)
    return money, xp, streak


def daily_line(db, uid):
    """Строка в меню: забрал уже или сколько ждать."""
    today = _today()
    last = db.counter(uid, "daily_key")
    streak = db.counter(uid, "daily_streak")
    if not last:
        return "🎁 <b>Ежедневный вход</b> — бонус ждёт"
    last_date = datetime.date.fromtimestamp(last)
    if last_date == today:
        return "✅ Вход получен · серия " + str(streak)
    return "🎁 <b>Ежедневный вход</b> — бонус ждёт · серия была " + str(streak)


def register_daily(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    @bot.callback_query_handler(func=lambda c: c.data == "daily")
    def cb_daily(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        got = claim(db, p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("‹ В меню", "menu"))
        if got:
            money, xp, streak = got
            text = (
                "🎁 <b>БОНУС ЗА ВХОД</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Серия: <b>" + str(streak) + "</b> дней подряд\n"
                "Начислено: <b>" + logic.money(money) + "</b> и <b>+"
                + str(xp) + " XP</b>\n\n"
                + ("<i>Дальше будет больше: серия растёт до "
                   + str(MAX_STREAK) + " дней.</i>"
                   if streak < MAX_STREAK else
                   "<i>Максимальная серия! Держи так каждый день.</i>")
            )
        else:
            text = ("🎁 <b>БОНУС ЗА ВХОД</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    "Сегодня уже получен. Серия: <b>"
                    + str(db.counter(p["user_id"], "daily_streak"))
                    + "</b> дней.\n<i>Возвращайся завтра.</i>")
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id, "Бонус начислен" if got else "Уже получен")
