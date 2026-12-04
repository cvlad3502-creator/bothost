"""Сезонные события: ярмарка, аукцион редких машин, гонка по Амуру.

Событие идёт по расписанию, меняется каждые 6 часов и даёт разовую награду.
"""

import random
import time

from telebot import types

import config
import logic
import common

EVENT_STEP = 6 * 3600

EVENTS = {
    "fair": {
        "name": "Зимняя ярмарка",
        "emoji": "🎪",
        "desc": "Лотки с мандаринами и мёдом. Можно купить редкий подарок со скидкой.",
        "action": "Купить подарок",
    },
    "race": {
        "name": "Гонка по Амуру",
        "emoji": "🏁",
        "desc": "Заезд по льду от набережной. Взнос 50 000 ₽, победитель забирает банк.",
        "action": "Выехать на лёд",
        "fee": 50_000,
    },
    "rare_car": {
        "name": "Аукцион редких машин",
        "emoji": "🚘",
        "desc": "Государственный аукцион: одна машина, ставки от 1 000 000 ₽.",
        "action": "Участвовать",
    },
    "lottery": {
        "name": "Рождественская лотерея",
        "emoji": "🎟",
        "desc": "Билет 10 000 ₽. Главный приз — 500 000 ₽.",
        "action": "Купить билет",
        "fee": 10_000,
    },
}

EVENT_ORDER = ["fair", "race", "rare_car", "lottery"]


def current_event(now=None):
    now = int(now or time.time())
    idx = (now // EVENT_STEP) % len(EVENT_ORDER)
    key = EVENT_ORDER[idx]
    ends = (now // EVENT_STEP + 1) * EVENT_STEP
    return key, ends


def is_done(db, uid, key, slot):
    return db.counter(uid, "evt_" + key + "_" + str(slot)) > 0


def mark_done(db, uid, key, slot):
    db.set_counter(uid, "evt_" + key + "_" + str(slot), 1)


def register_events(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        key, ends = current_event()
        ev = EVENTS.get(key)
        if not ev:
            return bot.answer_callback_query(
                c.id, "Событие уже закончилось", show_alert=True)
        slot = int(ends // EVENT_STEP)
        left = max(0, ends - int(time.time()))
        done = is_done(db, p["user_id"], key, slot)
        head = (notice + "\n\n") if notice else ""
        body = (head + ev["emoji"] + " <b>" + ev["name"] + "</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                + ev["desc"] + "\n\n"
                "⏳ До конца: <b>" + logic.human_time(left) + "</b>\n")
        if done:
            body += "\n✅ Ты уже участвовал в этом событии. Ждём следующее."
        else:
            body += "\n💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>"
        kb = types.InlineKeyboardMarkup(row_width=1)
        if not done:
            kb.add(btn(ev["action"], "evt_take"))
        kb.add(btn("📅 Все события", "events_all"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "events")
    def cb_events(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "events_all")
    def cb_all(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key in EVENT_ORDER:
            ev = EVENTS[key]
            kb.add(btn(ev["emoji"] + " " + ev["name"], "evt_info:" + key))
        kb.add(btn("‹ Событие", "events"))
        send_or_edit(
            c,
            "📅 <b>События</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Сезонные события меняются каждые 6 часов.",
            kb,
        )
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("evt_info:"))
    def cb_info(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        ev = EVENTS.get(key)
        if not ev:
            return bot.answer_callback_query(
                c.id, "Событие уже закончилось", show_alert=True)
        now_key, ends = current_event()
        status = "сейчас идёт" if now_key == key else "не сейчас"
        kb = types.InlineKeyboardMarkup()
        kb.add(btn("‹ События", "events"))
        send_or_edit(
            c,
            ev["emoji"] + " <b>" + ev["name"] + "</b>\n━━━━━━━━━━━━━━━━━━\n"
            + ev["desc"] + "\n\nСтатус: <b>" + status + "</b>",
            kb,
        )
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "evt_take")
    def cb_take(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key, ends = current_event()
        slot = int(ends // EVENT_STEP)
        if is_done(db, p["user_id"], key, slot):
            return bot.answer_callback_query(c.id, "Ты уже участвовал", show_alert=True)

        ev = EVENTS[key]
        fee = ev.get("fee", 0)
        if fee and p["balance"] < fee:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(fee) + " на вход", show_alert=True)

        rnd = random.Random(p["user_id"] * 7919 + slot)
        notice = None

        if key == "fair":
            price = int(config.CLOTHES.get("puffer", {}).get("price", 8000) * 0.5)
            if p["balance"] >= price and not db.own_clothes(p["user_id"], "puffer"):
                db.add_money(p["user_id"], -price, "ярмарка: пуховик")
                db.add_clothes(p["user_id"], "puffer", "coat")
                notice = ("🎁 Куплен пуховик «Амур» со скидкой за " + logic.money(price))
            else:
                bonus = rnd.choice([15000, 20000, 30000])
                db.add_money(p["user_id"], bonus, "ярмарка: подарок")
                notice = "🎁 Сувенир на память и " + logic.money(bonus)

        elif key == "race":
            db.add_money(p["user_id"], -fee, "гонка: взнос")
            win = rnd.random()
            if win < 0.45:
                prize = int(fee * 2.4)
                db.add_money(p["user_id"], prize, "гонка: приз")
                notice = ("🏁 Первое место! Приз: <b>" + logic.money(prize) + "</b>")
            elif win < 0.7:
                prize = fee
                db.add_money(p["user_id"], prize, "гонка: второй")
                notice = "🥈 Второе место, взнос вернулся."
            else:
                notice = "❌ Приехал последним. Взнос сгорел."

        elif key == "rare_car":
            cars = list(config.CARS_SALON)
            car = rnd.choice(cars)
            spec = config.CARS_SALON[car]
            price = int(spec["price"] * 0.75)
            if p["balance"] >= price and car not in db.cars_of(p["user_id"]):
                db.add_money(p["user_id"], -price, "аукцион редких: " + car)
                db.add_car(p["user_id"], car)
                notice = ("🚘 Взял на аукционе: <b>" + spec["name"] + "</b> за "
                          + logic.money(price))
            else:
                notice = "💰 Лот тебе не по деньгам или уже есть — фото с торгов."

        elif key == "lottery":
            db.add_money(p["user_id"], -fee, "лотерея: билет")
            roll = rnd.random()
            if roll < 0.02:
                prize = 500_000
                db.add_money(p["user_id"], prize, "лотерея: джекпот")
                notice = "🎉 Джекпот! <b>" + logic.money(prize) + "</b>"
            elif roll < 0.2:
                prize = fee * 3
                db.add_money(p["user_id"], prize, "лотерея: выигрыш")
                notice = "🎟 Билет выиграл <b>" + logic.money(prize) + "</b>"
            else:
                notice = "🎟 Пусто. В лотерее счастье не всегда."

        mark_done(db, p["user_id"], key, slot)
        db.add_xp(p["user_id"], 10)
        screen(c, db.get_player(p["user_id"]), notice)
        bot.answer_callback_query(c.id)
