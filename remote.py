"""Удалённая работа: телефон и ноутбук превращаются в доход.

Без техники — только офлайн-смены. С телефоном открывается фриланс,
с ноутбуком — программирование и дизайн, доход выше и не тратит дорогу.
"""

import time

from telebot import types

import config
import logic

PHONES = ("tech_redmi_13", "tech_poco_x6", "tech_iphone_15", "tech_iphone_16pm",
          "tech_galaxy_a54", "tech_iphone_15pro", "tech_iphone_18pm")
LAPTOPS = ("tech_laptop_base",)

JOBS = {
    "phone": {
        "name": "Фриланс с телефона",
        "pay": 1_800,
        "cooldown": 3 * 3600,
        "xp": 90,
        "need": "Смартфон",
    },
    "laptop": {
        "name": "Работа за ноутбуком",
        "pay": 4_500,
        "cooldown": 4 * 3600,
        "xp": 180,
        "need": "Ноутбук",
    },
}


def _has(db, uid, keys):
    inv = db.conn.execute(
        "SELECT item FROM inventory WHERE user_id = ?", (uid,)
    ).fetchall()
    items = {r["item"] for r in inv}
    return any(k in items for k in keys)


def _best_device(uid, db):
    if _has(db, uid, LAPTOPS):
        return "laptop"
    if _has(db, uid, PHONES):
        return "phone"
    return None


def register_remote(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        uid = p["user_id"]
        dev = _best_device(uid, db)
        head = (notice + "\n\n") if notice else ""
        body = head + "💻 <b>Удалённая работа</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=1)
        if not dev:
            body += ("У тебя нет техники — удалёнка недоступна.\n\n"
                     "📱 Смартфон открывает фриланс, 💻 ноутбук — "
                     "программирование и дизайн.")
            kb.add(btn("🛒 Магазин техники", "tech"))
        for key, job in JOBS.items():
            if key == "laptop" and dev != "laptop":
                continue
            if key == "phone":
                body += ("\n📱 <b>" + job["name"] + "</b>\n"
                         "Оплата: " + logic.money(job["pay"]) + " · "
                         + str(job["cooldown"] // 3600) + " ч\n")
            else:
                body += ("\n💻 <b>" + job["name"] + "</b>\n"
                         "Оплата: " + logic.money(job["pay"]) + " · "
                         + str(job["cooldown"] // 3600) + " ч\n")
            last = db.counter(uid, "remote_" + key)
            left = job["cooldown"] - (int(time.time()) - last)
            if last and left > 0:
                body += "⏳ Отдых: " + logic.human_time(left) + "\n"
            else:
                body += "✅ Готово к работе\n"
            kb.add(btn("▶️ " + job["name"], "remote_do:" + key))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "remote")
    def cb_remote(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("remote_do:"))
    def cb_do(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        key = c.data.split(":", 1)[1]
        job = JOBS.get(key)
        if not job:
            return bot.answer_callback_query(c.id, "Нет такой работы", show_alert=True)
        dev = _best_device(uid, db)
        if not dev:
            return bot.answer_callback_query(
                c.id, "Нужен смартфон или ноутбук", show_alert=True)
        if key == "laptop" and dev != "laptop":
            return bot.answer_callback_query(c.id, "Нужен ноутбук", show_alert=True)
        last = db.counter(uid, "remote_" + key)
        left = job["cooldown"] - (int(time.time()) - last)
        if last and left > 0:
            return bot.answer_callback_query(
                c.id, "Отдых ещё " + logic.human_time(left), show_alert=True)
        if logic.energy_now(p) < 10:
            return bot.answer_callback_query(
                c.id, "Нет энергии", show_alert=True)
        db.touch(uid, energy=max(0, int(p.get("energy") or 100) - 10))
        db.add_money(uid, job["pay"], "удалённая работа: " + job["name"])
        db.add_xp(uid, job["xp"])
        db.set_counter(uid, "remote_" + key, int(time.time()))
        db.bump(uid, "shifts", 1)
        screen(c, db.get_player(uid),
               "✅ Готово. Оплата: <b>" + logic.money(job["pay"]) + "</b>, +"
               + str(job["xp"]) + " XP")
