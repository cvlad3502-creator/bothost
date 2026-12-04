"""Потребности как у живого человека: голод, жажда, туалет, сон.

Значения 0..100, где 100 — «всё хорошо». Расход идёт по реальному времени:
раз в 20 минут жажда, раз в 30 — голод, раз в 45 — туалет, раз в 40 — сон
(во сне сон восстанавливается, остальное тратится).

Если потребность падает до нуля, игрок получает последствия: теряет силы,
здоровье и деньги (скорая, штраф за антисанитарию).
"""

import time

from telebot import types

import config
import logic

MAX = 100
TICK = 10 * 60

RATES = {
    "hunger": 1.2,
    "thirst": 2.4,
    "toilet": 1.8,
    "rest": 1.6,
}

NEED_KEYS = ("hunger", "thirst", "toilet", "rest")

NEED_LABEL = {
    "hunger": ("🍗 Голод", "Голодный"),
    "thirst": ("💧 Жажда", "Хочу пить"),
    "toilet": ("🚽 Туалет", "Приспичило"),
    "rest": ("😴 Сон", "Не выспался"),
}

FOOD = [
    ("food_pirozhok", "Пирожок с мясом", 250, 18, 0),
    ("food_burger", "Бургер", 650, 30, 2),
    ("food_pizza", "Пицца", 1_200, 45, 0),
    ("food_soup", "Суп с хлебом", 400, 26, 4),
    ("food_lunch", "Обед в столовой", 900, 55, 0),
]

DRINK = [
    ("drink_water", "Бутылка воды", 60, 28),
    ("drink_tea", "Чай с мандарином", 140, 35),
    ("drink_coffee", "Кофе на вынос", 220, 30),
]

SERVICES = [
    ("toilet_fast", "Уборная на улице", 0, 60),
    ("toilet_cafe", "Туалет в кафе", 100, 100),
    ("sleep_nap", "Поспать 2 часа", 0, 35),
    ("sleep_flat", "Сон в квартире", 0, 70),
    ("sleep_house", "Полноценный сон дома", 0, 100),
]


def _now(now=None):
    return int(now or time.time())


def decay(p, key, now=None):
    """Сколько вычесть с последнего пересчёта."""
    now = _now(now)
    last = int(p.get("need_at") or p.get("created_at") or now)
    ticks = max(0, (now - last) / TICK)
    rate = RATES[key]
    if key == "rest":
        asleep = p.get("asleep_until") or 0
        if asleep and now < asleep:
            return 0
    return ticks * rate


def value(p, key, now=None):
    """Текущее значение потребности 0..100."""
    raw = p.get("need_" + key)
    if raw is None:
        return MAX
    return max(0, min(MAX, round(raw - decay(p, key, now))))


def bar(v):
    filled = int(10 * max(0, v) / MAX)
    return "█" * filled + "░" * (10 - filled)


def line(p, now=None):
    parts = []
    for key in NEED_KEYS:
        label = NEED_LABEL[key][0]
        v = value(p, key, now)
        parts.append(label + " " + str(v) + "% " + bar(v))
    return "\n".join(parts)


def status(p, now=None):
    """Короткая строка для главного экрана."""
    h = value(p, "hunger", now)
    t = value(p, "thirst", now)
    s = value(p, "rest", now)
    w = value(p, "toilet", now)
    mood = []
    if h < 25:
        mood.append("🍗 голоден")
    if t < 25:
        mood.append("💧 хочу пить")
    if w < 25:
        mood.append("🚽 приспичило")
    if s < 25:
        mood.append("😴 сонный")
    if not mood:
        return "🍗💧😴 в порядке"
    return " · ".join(mood)


def register_needs(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def persist(p, now=None):
        """Списывает накопившийся расход в базу — вызывать перед действием."""
        uid = p["user_id"]
        now = _now(now)
        fresh = {}
        for key in NEED_KEYS:
            v = value(p, key, now)
            fresh[key] = v
            db.set_counter(uid, "need_" + key, v)
        db.set_counter(uid, "need_at", now)
        return fresh

    def apply_penalty(p, fresh):
        """Последствия нулевых потребностей: силы, здоровье, деньги."""
        uid = p["user_id"]
        notes = []
        if fresh["hunger"] <= 0:
            db.set_energy(uid, max(0, logic.energy_now(p) - 10))
            notes.append("🍗 Голод: −10 сил")
        if fresh["thirst"] <= 0:
            health = max(10, p.get("health", 100) - 5)
            db.set_health(uid, health)
            notes.append("💧 Жажда: −5 здоровья")
        if fresh["toilet"] <= 0:
            fee = min(2_000, p["balance"])
            if fee > 0:
                db.add_money(uid, -fee, "штраф за антисанитарию")
                notes.append("🚽 Туалет: штраф " + logic.money(fee))
        if fresh["rest"] <= 0:
            db.set_energy(uid, max(0, logic.energy_now(p) - 15))
            notes.append("😴 Сон: −15 сил")
        return notes

    def screen(c, p, notice=None):
        uid = p["user_id"]
        fresh = persist(p)
        head = (notice + "\n\n") if notice else ""
        warn = apply_penalty(p, fresh)
        if warn:
            head += "⚠️ " + "\n⚠️ ".join(warn) + "\n\n"
        p = db.get_player(uid)
        kb = types.InlineKeyboardMarkup(row_width=2)
        body = (head + "🍔 <b>Потребности</b>\n"
                "━━━━━━━━━━━━━━━━━━\n")
        for key in NEED_KEYS:
            label = NEED_LABEL[key][0]
            v = fresh[key]
            mark = "❌" if v < 15 else ("⚠️" if v < 45 else "✅")
            body += mark + " " + label + " <b>" + str(v) + "%</b> " + bar(v) + "\n"
        body += ("\n💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n"
                 "⚡️ Силы: " + str(logic.energy_now(p)) + "%\n"
                 "❤️ Здоровье: " + str(p.get("health", 100)) + "%")
        kb.add(btn("🍗 Поесть", "need_food"), btn("💧 Попить", "need_drink"))
        kb.add(btn("🚽 Туалет", "need_toilet"), btn("😴 Поспать", "need_sleep"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "needs")
    def cb_needs(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data == "need_food")
    def cb_food(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        fresh = persist(p)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key, name, price, fill, energy in FOOD:
            kb.add(btn(name + " · " + (logic.money(price) if price else "бесплатно")
                       + " · +" + str(fill) + "🍗", "eat:" + key))
        kb.add(btn("‹ Потребности", "needs"))
        body = ("🍗 <b>Еда</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Голод: <b>" + str(fresh["hunger"]) + "%</b> " + bar(fresh["hunger"])
                + "\n\n<i>Еда ещё и прибавляет сил.</i>")
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("eat:"))
    def cb_eat(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        item = next((f for f in FOOD if f[0] == key), None)
        if not item:
            return bot.answer_callback_query(c.id, "Нет такой еды", show_alert=True)
        _, name, price, fill, energy = item
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        fresh = persist(p)
        if price:
            db.add_money(p["user_id"], -price, "еда: " + name)
        cur = dict(p)
        cur["need_hunger"] = fresh["hunger"]
        db.set_counter(p["user_id"], "need_hunger", min(MAX, fresh["hunger"] + fill))
        if energy:
            db.set_energy(p["user_id"], min(
                logic.ENERGY_MAX, logic.energy_now(p) + energy))
        db.bump(p["user_id"], "nutrition", 1)
        screen(c, db.get_player(p["user_id"]),
               "🍗 " + name + " — голод +" + str(fill) + "%")

    @bot.callback_query_handler(func=lambda c: c.data == "need_drink")
    def cb_drink(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        fresh = persist(p)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key, name, price, fill in DRINK:
            kb.add(btn(name + " · " + logic.money(price) + " · +" + str(fill) + "💧",
                       "drink:" + key))
        kb.add(btn("‹ Потребности", "needs"))
        body = ("💧 <b>Питьё</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Жажда: <b>" + str(fresh["thirst"]) + "%</b> " + bar(fresh["thirst"]))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("drink:"))
    def cb_drink_item(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        item = next((d for d in DRINK if d[0] == key), None)
        if not item:
            return bot.answer_callback_query(c.id, "Нет такого", show_alert=True)
        _, name, price, fill = item
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        fresh = persist(p)
        if price:
            db.add_money(p["user_id"], -price, "питьё: " + name)
        db.set_counter(p["user_id"], "need_thirst", min(MAX, fresh["thirst"] + fill))
        screen(c, db.get_player(p["user_id"]),
               "💧 " + name + " — жажда +" + str(fill) + "%")

    @bot.callback_query_handler(func=lambda c: c.data == "need_toilet")
    def cb_toilet(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        fresh = persist(p)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key, name, price, fill in SERVICES:
            if not key.startswith("toilet"):
                continue
            kb.add(btn(name + " · " + (logic.money(price) if price else "бесплатно"),
                       "svc:" + key))
        kb.add(btn("‹ Потребности", "needs"))
        body = ("🚽 <b>Туалет</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Настроение: <b>" + str(fresh["toilet"]) + "%</b> "
                + bar(fresh["toilet"]))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "need_sleep")
    def cb_sleep(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        fresh = persist(p)
        homes = logic.housing_state(db, p)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key, name, price, fill in SERVICES:
            if not key.startswith("sleep"):
                continue
            note = ""
            if key == "sleep_house" and not homes:
                note = " · нужно жильё"
            if key == "sleep_flat" and not homes:
                note = " · нужно жильё"
            kb.add(btn(name + " +" + str(fill) + "😴" + note, "svc:" + key))
        kb.add(btn("‹ Потребности", "needs"))
        body = ("😴 <b>Сон</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Бодрость: <b>" + str(fresh["rest"]) + "%</b> " + bar(fresh["rest"])
                + "\n\n<i>Спать дома выгоднее: +70, а в доме — +100.</i>")
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("svc:"))
    def cb_svc(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        item = next((s for s in SERVICES if s[0] == key), None)
        if not item:
            return bot.answer_callback_query(c.id, "Нет услуги", show_alert=True)
        _, name, price, fill = item
        if key.startswith("sleep") and key != "sleep_nap":
            if not logic.housing_state(db, p):
                return bot.answer_callback_query(
                    c.id, "Нужно жильё — ищи в «Города» → «Жильё»", show_alert=True)
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        fresh = persist(p)
        if price:
            db.add_money(p["user_id"], -price, name)
        if key.startswith("toilet"):
            db.set_counter(p["user_id"], "need_toilet", min(MAX, fresh["toilet"] + fill))
        else:
            db.set_counter(p["user_id"], "need_rest", min(MAX, fresh["rest"] + fill))
            if key == "sleep_nap":
                left = logic.energy_now(p)
                db.set_energy(p["user_id"], min(logic.ENERGY_MAX, left + 40))
        screen(c, db.get_player(p["user_id"]), "✅ " + name)
