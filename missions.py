"""Миссии города: короткие дела на пару минут.

Каждый день доступно три задания. Выполнил — получил деньги и опыт,
и пошёл дальше. Простая замена «сиди и жди таймер».
"""

import random
import time

from telebot import types

import config
import logic

COOLDOWN = 40 * 60
MISSIONS = [
    {"key": "delivery", "name": "Отнести посылку", "pay": (6_000, 12_000), "xp": 120,
     "text": "Клиент ждёт на другом конце города, а курьер заболел."},
    {"key": "helper", "name": "Помочь на складе", "pay": (7_500, 14_000), "xp": 140,
     "text": "Разгрузить фуру за смену — руки отваливаются, но платят сразу."},
    {"key": "labour", "name": "Подменить смену", "pay": (9_000, 16_000), "xp": 160,
     "text": "Кто-то не вышел, а тебе предложили его часы."},
    {"key": "ad", "name": "Раздать листовки", "pay": (4_000, 9_000), "xp": 90,
     "text": "Мороз, листовки и прохожие, которые не хотят брать."},
    {"key": "find", "name": "Найти пропажу", "pay": (10_000, 18_000), "xp": 180,
     "text": "Хозяин потерял сумку — обещает награду за находку."},
]

_pending = {}


def day_seed(uid, ts=None):
    ts = int(ts or time.time())
    return int(time.strftime("%Y%m%d", time.localtime(ts))) + uid % 31


def register_missions(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def daily(uid):
        rnd = random.Random(day_seed(uid))
        return rnd.sample(MISSIONS, 3)

    def screen(c, p, notice=None):
        uid = p["user_id"]
        last = db.counter(uid, "mission_at")
        left = max(0, COOLDOWN - (int(time.time()) - last)) if last else 0
        head = (notice + "\n\n") if notice else ""
        body = (head + "📍 <b>Миссии города</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Три дела на сегодня. Одно выполнение — один отдых "
                + str(COOLDOWN // 60) + " минут.\n\n")
        kb = types.InlineKeyboardMarkup(row_width=1)
        done_today = set()
        stamp = db.counter(uid, "mission_day")
        today = day_seed(uid)
        for m in daily(uid):
            done_key = "m_" + str(today) + "_" + m["key"]
            if db.counter(uid, done_key):
                body += "✅ " + m["name"] + "\n"
                done_today.add(m["key"])
                continue
            lo, hi = m["pay"]
            body += ("▫️ <b>" + m["name"] + "</b> · "
                     + logic.money(lo) + "…" + logic.money(hi) + "\n")
            if left <= 0:
                kb.add(btn("▶️ " + m["name"], "mission_go:" + m["key"]))
        if left > 0:
            body += "\n⏳ Отдых: " + logic.human_time(left)
        if len(done_today) == 3:
            body += "\n🎉 Все три миссии на сегодня закрыты."
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "missions")
    def cb_missions(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("mission_go:"))
    def cb_go(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        key = c.data.split(":", 1)[1]
        mission = next((m for m in MISSIONS if m["key"] == key), None)
        if not mission:
            return bot.answer_callback_query(c.id, "Нет такой миссии", show_alert=True)
        last = db.counter(uid, "mission_at")
        left = COOLDOWN - (int(time.time()) - last) if last else 0
        if left > 0:
            return bot.answer_callback_query(
                c.id, "Отдых " + logic.human_time(left), show_alert=True)
        today = day_seed(uid)
        done_key = "m_" + str(today) + "_" + key
        if db.counter(uid, done_key):
            return bot.answer_callback_query(c.id, "Уже сделано", show_alert=True)
        lo, hi = mission["pay"]
        pay = random.randint(lo, hi)
        db.bump_week(p["user_id"], "missions_week", 1)
        db.add_money(uid, pay, "миссия: " + mission["name"])
        db.add_xp(uid, mission["xp"])
        db.bump(uid, "shifts", 1)
        db.counter(uid, done_key) or db.set_counter(uid, done_key, 1)
        db.set_counter(uid, "mission_at", int(time.time()))
        screen(c, db.get_player(uid),
               "✅ <b>" + mission["name"] + "</b>\n"
               + mission["text"] + "\n\n"
               "💰 +" + logic.money(pay) + " · ⭐ +" + str(mission["xp"]) + " XP")
