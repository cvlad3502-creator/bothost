"""Конкуренция бизнесов: один магазин на район города.

Города делятся на районы. Тип бизнеса в районе — один владелец.
Занятый район показывает кто держит точку и с какого времени.
"""
import time

from telebot import types

import config
import logic

DISTRICTS = {
    "khabarovsk": ["Центр", "Северный", "Пятая площадка", "Красная Речка"],
    "komsomolsk": ["Ленинский", "Центральный", "Дзёмги"],
    "vladivostok": ["Центр", "Эгершельд", "Чуркин", "Вторая Речка"],
    "blagoveshchensk": ["Центр", "Кузнечная", "Моховая Падь"],
    "yakutsk": ["Центр", "Строителей", "Марха"],
    "magadan": ["Центр", "Моргородок", "Сокол"],
    "birobidzhan": ["Центр", "Биробиджан-II"],
    "nakhodka": ["Центр", "Тихоокеанский", "Мыс Астафьева"],
    "ussuriysk": ["Центр", "Семь ветров", "Баневура"],
    "arkhangelsk": ["Центр", "Пятый район"],
    "kamchatka": ["Центр", "Сероглазка", "Моховая"],
    "yuzhno": ["Центр", "Луговое", "Ново-Александровск"],
}
DEFAULT_DISTRICTS = ["Центр", "Пригород"]

RENT_LOW = 1.5   # надбавка, если в районе всего 1 владелец
RENT_HIGH = 0.6  # надбавка, если район занят конкурентами


def districts(city):
    return DISTRICTS.get(city, DEFAULT_DISTRICTS)


def register_districts(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def holder(city, district, kind):
        row = db.conn.execute(
            "SELECT user_id, at FROM city_district WHERE city = ? AND district = ? AND kind = ?",
            (city, district, kind)).fetchone()
        return dict(row) if row else None

    def take(city, district, kind, uid):
        db.conn.execute(
            "INSERT INTO city_district (city, district, kind, user_id, at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(city, district, kind) DO UPDATE SET user_id = excluded.user_id, "
            "at = excluded.at",
            (city, district, kind, uid, int(time.time())))
        db.conn.commit()

    def screen(c, p, kind='kiosk', district=None):
        city = p["city"]
        spec = config.BUSINESSES.get(kind, {})
        dists = districts(city)
        district = district if district in dists else dists[0]
        kb = types.InlineKeyboardMarkup(row_width=2)
        for b, bs in config.BUSINESSES.items():
            kb.add(btn(("✅ " if b == kind else "") + bs["emoji"] + " " + bs["name"][:16],
                       "dist_biz:" + b + ":" + district))
        kb.add(*(btn(("📍 " if d == district else "") + d, "dist_area:" + kind + ":" + d[:14])
                 for d in dists))
        h = holder(city, district, kind)
        body = (f"🏘 <b>РАЙОНЫ · {config.CITIES.get(city, {}).get('name', city)}</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"{spec.get('emoji', '🏪')} <b>{spec.get('name', kind)}</b> "
                f"· {district}\n\n")
        if h:
            if h["user_id"] == p["user_id"]:
                body += "✅ Твоя точка в этом районе.\nМонополия даёт +50% к выручке."
            else:
                owner = db.get_player(h["user_id"])
                body += ("⛔ Район занят: <b>" + (owner["rp_name"] if owner else "игрок")
                         + "</b>.\nПридётся искать свободное место.")
        else:
            body += ("🟢 Район свободен.\nМожно открыть точку — "
                     + logic.money(spec.get("price", 0)) + ".")
            kb.add(btn("📌 Открыть здесь", f"dist_open:{kind}:{district}"))
        kb.add(btn("‹ Бизнесы", "businesses"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "districts")
    def cb_districts(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("dist_biz:"))
    def cb_biz(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, kind, district = (c.data.split(":") + ["", ""])[:3]
        screen(c, p, kind, district or None)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("dist_area:"))
    def cb_area(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, kind, district = (c.data.split(":") + ["", ""])[:3]
        screen(c, p, kind, district or None)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("dist_open:"))
    def cb_open(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":")
        if len(parts) < 3:
            return bot.answer_callback_query(c.id)
        kind = parts[1]
        district = ":".join(parts[2:])
        spec = config.BUSINESSES.get(kind)
        if not spec:
            return bot.answer_callback_query(c.id, "Нет такого бизнеса", show_alert=True)
        h = holder(p["city"], district, kind)
        if h and h["user_id"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Район уже занят", show_alert=True)
        if p["balance"] < spec["price"]:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(spec["price"]), show_alert=True)
        db.add_money(p["user_id"], -spec["price"], "бизнес в районе " + district)
        db.add_business(p["user_id"], kind, p["city"])
        take(p["city"], district, kind, p["user_id"])
        bot.answer_callback_query(c.id, "Точка открыта!", show_alert=True)
        screen(c, db.get_player(p["user_id"]), kind, district)
