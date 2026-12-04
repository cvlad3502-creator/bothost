"""Редкие вещи и коллекции: сет «Город снега» и легендарный пуховик."""

import time

from telebot import types

import config
import logic
import common

RARE = {
    "rare_aura": {
        "name": "Пуховик «Северное сияние»",
        "price": 950_000, "slot": "coat", "warmth": 4, "kind": "coat",
        "color": (30, 60, 96), "desc": "Легендарный пуховик. Тепло +4, видно на любом морозе.",
        "set": "snow_city",
    },
    "rare_boots": {
        "name": "Унты «Тайга»",
        "price": 420_000, "slot": "boots", "warmth": 3, "kind": "boots",
        "color": (86, 62, 40), "desc": "Настоящие унты из оленя. В них не холодно даже в Заполярье.",
        "set": "snow_city",
    },
    "rare_hat": {
        "name": "Шапка «Морозко»",
        "price": 260_000, "slot": "hat", "warmth": 3, "kind": "hat",
        "color": (196, 196, 210), "desc": "Меховая шапка редкой выделки.",
        "set": "snow_city",
    },
    "rare_gloves": {
        "name": "Перчатки «Ледокол»",
        "price": 180_000, "slot": "mitts", "warmth": 2, "kind": "mitts",
        "color": (44, 74, 116), "desc": "Тепла хватит, чтобы держать ключи на морозе.",
        "set": "snow_city",
    },
}

SETS = {
    "snow_city": {
        "name": "Город снега",
        "items": ["rare_aura", "rare_boots", "rare_hat", "rare_gloves"],
        "bonus_money": 250_000,
        "bonus_xp": 300,
    },
}


def register_rare(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        uid = p["user_id"]
        head = (notice + "\n\n") if notice else ""
        body = head + "🌟 <b>РЕДКИЕ ВЕЩИ</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key, spec in RARE.items():
            own = db.own_clothes(uid, key)
            body += (spec["name"] + " · <b>" + logic.money(spec["price"]) + "</b>"
                     + (" · <i>уже есть</i>\n" if own else "\n"))
            if not own:
                kb.add(btn("📥 Купить " + spec["name"], "rare_buy:" + key))
        body += "\n🧩 <b>Коллекция «Город снега»</b>\n"
        have = sum(1 for k in SETS["snow_city"]["items"] if db.own_clothes(uid, k))
        total = len(SETS["snow_city"]["items"])
        body += ("Собрано: <b>" + str(have) + "/" + str(total) + "</b>\n")
        finished = db.counter(uid, "set_snow_city")
        if finished:
            body += "✅ Набор полный — бонус уже получен в паспорте.\n"
        elif have == total:
            kb.add(btn("🎖 Завершить коллекцию", "rare_set"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "rare")
    def cb_rare(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("rare_buy:"))
    def cb_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        spec = RARE.get(key)
        if not spec:
            return bot.answer_callback_query(c.id, "Нет такой вещи", show_alert=True)
        if db.own_clothes(p["user_id"], key):
            return bot.answer_callback_query(c.id, "Уже есть", show_alert=True)
        if p["balance"] < spec["price"]:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(spec["price"] - p["balance"]),
                show_alert=True)
        db.add_money(p["user_id"], -spec["price"], "редкая вещь: " + key)
        db.add_clothes(p["user_id"], key, spec["slot"])
        db.add_xp(p["user_id"], 25)
        screen(c, db.get_player(p["user_id"]),
               "🌟 Куплено: " + spec["name"])
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "rare_set")
    def cb_set(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        set_spec = SETS["snow_city"]
        have = sum(1 for k in set_spec["items"] if db.own_clothes(uid, k))
        if have < len(set_spec["items"]):
            return bot.answer_callback_query(c.id, "Набор не собран", show_alert=True)
        if db.counter(uid, "set_snow_city"):
            return bot.answer_callback_query(c.id, "Бонус уже выдан", show_alert=True)
        db.set_counter(uid, "set_snow_city", 1)
        db.add_money(uid, set_spec["bonus_money"], "коллекция: Город снега")
        db.add_xp(uid, set_spec["bonus_xp"])
        screen(c, db.get_player(uid),
               "🎖 Коллекция собрана! Бонус " + logic.money(set_spec["bonus_money"]))
        bot.answer_callback_query(c.id)


def apply_rare_to_config():
    """Проверяет, что редкие вещи доступны остальным модулям."""
    return RARE
