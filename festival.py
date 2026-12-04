"""Сезонные ивенты: зимняя рыбалка и новогодняя ярмарка.

Работают только в свой сезон (декабрь–февраль). Каждый — мини-игра
на 1 прокрут в 20 минут, с наградой и недельным счётчиком.
"""
import random
import time

from telebot import types

import config
import logic
import crystals

FISH_COOLDOWN = 20 * 60
FAIR_COOLDOWN = 25 * 60

FISH = [
    ("Корюшка", 4_000, 0.34, "🐟"),
    ("Кета", 12_000, 0.24, "🐠"),
    ("Налим", 22_000, 0.16, "🐡"),
    ("Таймень", 55_000, 0.08, "🦈"),
    ("Осётр", 110_000, 0.04, "🦑"),
    ("Старой сапог", 500, 0.14, "🥾"),
]

FAIR = [
    ("Пряник новогодний", 3_000, 0.30),
    ("Ёлочная игрушка", 9_000, 0.24),
    ("Шарф с оленями", 18_000, 0.18),
    ("Горячий глинтвейн", 6_000, 0.16),
    ("Сертификат на лотерею", 45_000, 0.08),
    ("Ничего, только снег", 0, 0.04),
]


def winter(ts=None):
    m = time.gmtime(ts or time.time()).tm_mon
    return m in (12, 1, 2)


def register_festival(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def left(uid, key):
        last = db.counter_at(uid, key)
        return max(0, (FISH_COOLDOWN if key == "fish_at" else FAIR_COOLDOWN)
                   - (int(time.time()) - last)) if last else 0

    def screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        if not winter():
            kb = types.InlineKeyboardMarkup()
            kb.add(btn("‹ В меню", "menu"))
            return send_or_edit(
                c, head + "❄️ <b>Зимние забавы</b>\n\n"
                "Доступны с декабря по февраль: рыбалка на зимних лунках "
                "и ярмарка на главной площади.", kb)
        fish_left = left(p["user_id"], "fish_at")
        fair_left = left(p["user_id"], "fair_at")
        body = (head + "❄️ <b>ЗИМНИЕ ЗАБАВЫ</b>\n━━━━━━━━━━━━━━━━━━\n"
                "🎣 <b>Зимняя рыбалка</b> — лунка на Амуре, "
                "улов случается разный.\n"
                "Уловов: <b>" + str(db.counter(p["user_id"], "fish_n")) + "</b>\n"
                + ("⏳ " + str(int(fish_left // 60) + 1) + " мин до следующей лунки\n\n"
                   if fish_left else "\n")
                + "🎪 <b>Новогодняя ярмарка</b> — призы из лотерейного барабана.\n"
                "Призов: <b>" + str(db.counter(p["user_id"], "fair_n")) + "</b>\n"
                + ("⏳ " + str(int(fair_left // 60) + 1) + " мин до следующего билета\n"
                   if fair_left else ""))
        kb = types.InlineKeyboardMarkup(row_width=1)
        if not fish_left:
            kb.add(btn("🎣 Забросить удочку", "fish_go"))
        if not fair_left:
            kb.add(btn("🎪 Крутить барабан", "fair_go"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "winter_fun")
    def cb_fun(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "fish_go")
    def cb_fish(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if not winter():
            return bot.answer_callback_query(c.id, "Не сезон", show_alert=True)
        if left(p["user_id"], "fish_at"):
            return bot.answer_callback_query(c.id, "Рано, жди", show_alert=True)
        roll = random.random()
        acc = 0
        name, prize, _, emoji = FISH[-1]
        for item in FISH:
            acc += item[2]
            if roll <= acc:
                name, prize, _, emoji = item
                break
        db.set_counter(p["user_id"], "fish_at", int(time.time()))
        db.bump(p["user_id"], "fish_n")
        db.conn.commit()
        if prize:
            db.add_money(p["user_id"], prize, "зимняя рыбалка")
            db.add_xp(p["user_id"], 40)
            crystals.give(db, p["user_id"], 3 if prize >= 55_000 else 1,
                          "зимняя рыбалка")
        bot.answer_callback_query(c.id)
        screen(c, db.get_player(p["user_id"]),
               emoji + " Улов: <b>" + name + "</b>"
               + (" · +" + logic.money(prize) if prize else " · пусто"))

    @bot.callback_query_handler(func=lambda c: c.data == "fair_go")
    def cb_fair(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if not winter():
            return bot.answer_callback_query(c.id, "Не сезон", show_alert=True)
        if left(p["user_id"], "fair_at"):
            return bot.answer_callback_query(c.id, "Рано, жди", show_alert=True)
        roll = random.random()
        acc = 0
        name, prize, _w = FAIR[-1]
        for item in FAIR:
            acc += item[2]
            if roll <= acc:
                name, prize, _w = item
                break
        db.set_counter(p["user_id"], "fair_at", int(time.time()))
        db.bump(p["user_id"], "fair_n")
        db.conn.commit()
        if prize:
            db.add_money(p["user_id"], prize, "новогодняя ярмарка")
        bot.answer_callback_query(c.id)
        screen(c, db.get_player(p["user_id"]),
               "🎪 <b>" + name + "</b>" + (" · +" + logic.money(prize) if prize else ""))
