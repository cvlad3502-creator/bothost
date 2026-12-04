"""Квестовая линия по городам: Хабаровск → Владивосток → Магадан.

Каждый город открывается, когда предыдущий пройден. Прохождение даёт
награды и разблокирует следующую точку карты.
"""

import time

from telebot import types

import config
import logic
import common

ROUTE = [
    {
        "city": "khabarovsk", "name": "Хабаровск",
        "title": "Первая зима", "need": "shifts_3",
        "desc": "Отработай три смены — город должен тебя узнать.",
        "money": 50_000, "xp": 120,
    },
    {
        "city": "komsomolsk", "name": "Комсомольск-на-Амуре",
        "title": "Заводы", "need": "shifts_6",
        "desc": "Шесть смен на производстве. Здесь ценят упорных.",
        "money": 120_000, "xp": 200,
    },
    {
        "city": "vladivostok", "name": "Владивосток",
        "title": "Порт", "need": "biz_1",
        "desc": "Заведи своё дело — порт любит тех, кто рискует.",
        "money": 400_000, "xp": 400,
    },
    {
        "city": "magadan", "name": "Магадан",
        "title": "Край земли", "need": "million",
        "desc": "Собери миллион и дойди до края карты.",
        "money": 1_500_000, "xp": 800,
    },
]


def progress(db, p, need):
    uid = p["user_id"]
    shifts = db.counter(uid, "shifts")
    if need == "million":
        return (p["balance"] >= 1_000_000, min(p["balance"], 1_000_000), 1_000_000)
    if need == "biz_1":
        have = len(db.businesses_of(uid))
        return (have >= 1, have, 1)
    if need.startswith("shifts_"):
        target = int(need.split("_")[1])
        return (shifts >= target, min(shifts, target), target)
    return (False, 0, 1)


def register_route(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def passed(db, uid, idx):
        return db.counter(uid, "route_" + str(idx)) > 0

    def screen(c, p, notice=None):
        uid = p["user_id"]
        head = (notice + "\n\n") if notice else ""
        body = head + "🗺 <b>ПУТЬ ПО ДАЛЬНЕМУ ВОСТОКУ</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=1)
        open_next = True
        for idx, step in enumerate(ROUTE):
            done = passed(db, uid, idx)
            if done:
                body += ("✅ " + step["name"] + " · <i>" + step["title"] + "</i>\n")
                continue
            if not open_next:
                body += ("🔒 " + step["name"] + " · <i>закрыто</i>\n")
                continue
            ok, have, target = progress(db, p, step["need"])
            body += ("📍 <b>" + step["name"] + "</b> · <i>" + step["title"] + "</i>\n"
                     "     " + step["desc"] + "\n"
                     "     прогресс: <b>" + str(have) + "/" + str(target) + "</b>\n")
            if ok:
                kb.add(btn("✅ Пройти этап · " + step["name"],
                           "route_go:" + str(idx)))
            open_next = False
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "route")
    def cb_route(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("route_go:"))
    def cb_go(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        idx = int(c.data.split(":", 1)[1])
        step = ROUTE[idx]
        if passed(db, p["user_id"], idx):
            return bot.answer_callback_query(c.id, "Этап уже пройден", show_alert=True)
        ok, have, target = progress(db, p, step["need"])
        if not ok:
            return bot.answer_callback_query(c.id, "Условия ещё не выполнены",
                                             show_alert=True)
        db.set_counter(p["user_id"], "route_" + str(idx), 1)
        db.add_money(p["user_id"], step["money"], "квест: путь")
        db.add_xp(p["user_id"], step["xp"])
        if idx == 0:
            db.set_counter(p["user_id"], "city_unlock_vladivostok", 1)
        notice = ("🎉 Этап «" + step["title"] + "» пройден. Награда: <b>"
                  + logic.money(step["money"]) + "</b>")
        screen(c, db.get_player(p["user_id"]), notice)
        bot.answer_callback_query(c.id, "Этап пройден")
