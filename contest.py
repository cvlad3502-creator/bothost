"""Конкурс недели: победитель по доходу за неделю и публичный топ.

Считается по weekly-счётчикам store. Один конкурс = одна неделя
(season.week_key). Итоги объявляет админ командой /week_end,
но и без неё топ виден в любой момент.
"""

import threading
import time

from telebot import types

import logic
import season

PRIZE = 5_000_000
PRIZE_XP = 2_000

# места 1-3: (деньги, опыт)
PRIZES = [
    (5_000_000, 2_000),
    (2_500_000, 1_000),
    (1_000_000, 500),
]


def top(db, limit=10):
    """Лучшие по доходу за неделю."""
    try:
        return db.top_week("week_earned", limit)
    except Exception:
        return []


def announce(db, bot):
    """Собирает текст итогов недели. Возвращает (текст, победитель) или None."""
    rows = top(db, 3)
    if not rows:
        return None, None
    winner = rows[0]
    lines = []
    for i, r in enumerate(rows, 1):
        name = r.get("rp_name") or r.get("username") or "игрок"
        lines.append(str(i) + ". <b>" + name + "</b> — "
                     + logic.money(int(r.get("week_earned") or 0)))
    lines2 = []
    for i, r in enumerate(rows, 1):
        name = r.get("rp_name") or r.get("username") or "игрок"
        money, xp = PRIZES[i - 1] if i <= len(PRIZES) else (0, 0)
        lines2.append(
            ("🥇" if i == 1 else "🥈" if i == 2 else "🥉") + " <b>" + name
            + "</b> — " + logic.money(int(r.get("week_earned") or 0))
            + "\n     🎁 " + logic.money(money) + " и +" + str(xp) + " XP")
    text = ("🏆 <b>ИТОГИ НЕДЕЛИ</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            + "\n".join(lines2)
            + "\n\n<i>Призы: 5 000 000 / 2 500 000 / 1 000 000 ₽ "
              "за первое, второе и третье место.</i>")
    return text, winner


def register_contest(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    @bot.callback_query_handler(func=lambda c: c.data == "contest")
    def cb_contest(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rows = top(db, 10)
        if rows:
            lines = []
            for i, r in enumerate(rows, 1):
                name = r.get("rp_name") or r.get("username") or "игрок"
                mark = " 👈" if r.get("user_id") == p["user_id"] else ""
                lines.append(str(i) + ". " + name + " — "
                             + logic.money(int(r.get("week_earned") or 0)) + mark)
        else:
            lines = ["Пока никто ничего не заработал."]
        left = season.week_left()
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("🏆 Рейтинги", "lead"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(
            c,
            "🏁 <b>КОНКУРС НЕДЕЛИ</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Приз: <b>" + logic.money(PRIZE) + "</b> и +" + str(PRIZE_XP)
            + " XP лучшему по доходу.\n"
            "До итогов: <b>" + logic.human_time(left) + "</b>\n\n"
            + "\n".join(lines),
            kb)
        bot.answer_callback_query(c.id)

    @bot.message_handler(commands=["week_end"])
    def cmd_week_end(m):
        if m.from_user.id not in getattr(__import__("bot"), "ADMIN_IDS", set()):
            return
        text = close_week(db, bot, notify_admins=False)
        if not text:
            return bot.send_message(m.chat.id, "За неделю никто не заработал.")
        _mark_week(db, season.week_key())
        bot.send_message(m.chat.id, text)

# ------------------------------------------------------- автоитоги ------
CHECK_STEP = 30 * 60          # раз в полчаса проверяем, не кончилась ли неделя
ADMIN_KEY = "week_report_admin"


def _last_week(db):
    return db.counter(0, ADMIN_KEY)


def _mark_week(db, key):
    db.set_counter(0, ADMIN_KEY, int(key))


def close_week(db, bot, notify_admins=True):
    """Подводит итог недели: платит победителю и пишет админам.

    Возвращает текст итогов или None, если доходов не было.
    """
    text, winner = announce(db, bot)
    if not text:
        return None
    rows = top(db, len(PRIZES))
    for i, r in enumerate(rows):
        money, xp = PRIZES[i]
        uid = r.get("user_id")
        db.add_money(uid, money, "приз конкурса недели · место " + str(i + 1))
        db.add_xp(uid, xp)
        place = {1: "🥇 Первое место", 2: "🥈 Второе место",
                 3: "🥉 Третье место"}.get(i + 1, "🏅 Место в топе")
        try:
            bot.send_message(
                uid,
                "🏆 <b>" + place + " в конкурсе недели!</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Начислено: <b>" + logic.money(money) + "</b> и +"
                + str(xp) + " XP.\n"
                "<i>Новая неделя уже началась — держи темп.</i>")
        except Exception:
            pass
    if winner:
        if notify_admins:
            report = ("📊 <b>Итоги недели</b>\n──────────────────\n"
                      + text)
            for admin in _admins():
                try:
                    bot.send_message(admin, report)
                except Exception:
                    pass
    return text


def _admins():
    try:
        import bot as bot_mod
        return list(getattr(bot_mod, "ADMIN_IDS", ()) or ())
    except Exception:
        return []


def auto_worker(db, bot):
    """Фоновый поток: нашел смену недели — подвёл итоги."""
    while True:
        try:
            key = season.week_key()
            last = _last_week(db)
            if last and last < key:
                close_week(db, bot)
                _mark_week(db, key)
            elif not last:
                _mark_week(db, key)
        except Exception:
            pass
        time.sleep(CHECK_STEP)


def start_auto(db, bot):
    """Запускает автоитоги в фоне."""
    t = threading.Thread(target=auto_worker, args=(db, bot), daemon=True)
    t.start()
    return t
