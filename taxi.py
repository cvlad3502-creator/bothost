"""Работа таксистом: заказы НПС и игроков, доставка, вызов такси.

Игрок устраивается таксистом (профессия taxi в салоне работ), садится
на свою машину и берёт заказы из ленты «Заказы». В ленте видно, кто
едет — НПС или живой игрок, куда и сколько платит.

Перемещение: любой может заказать такси — за деньги его подвезёт
действующий таксист с машиной, если он в сети.
"""

import random
import time

from telebot import types

import config
import logic

TAXI_JOB = "taxi"
SHIFT_COOLDOWN = 20 * 60       # перезарядка между заказами
MAX_ACTIVE = 3                 # сколько заказов висит одновременно
FARE_BASE = 350
FARE_PER_KM = 12
DELIVERY_SHARE = 0.6           # за доставку посылки платят долю тарифа

DISTRICTS = [
    "Центр", "Первый речной", "Затон", "Большая", "Амурский бульвар",
    "Красная Речка", "Приморская", "Вокзал", "Краснофлотская", "Сопки",
]

GOODS = [
    "посылка с документами", "коробка с деталями", "пакет из аптеки",
    "ящик мандаринов", "ноутбук в рюкзаке", "цветы",
]

NPC_NAMES = [
    "женщина с сумками", "мужчина в ушанке", "студент с рюкзаком",
    "пара с собакой", "дедушка у подъезда", "девушка с ноутбуком",
    "вахтовик с чемоданом", "рыбак с удочками",
]


def ride_minutes(city, district_a, district_b):
    """Внутри города — коротко, но зависит от расстояния между районами."""
    if district_a == district_b:
        return 6
    return random.randint(8, 18)


def make_order(db, city, player_id=None):
    """Новый заказ. player_id — живой игрок, иначе НПС."""
    kind = "delivery" if random.random() < 0.25 else "ride"
    src = random.choice(DISTRICTS)
    dst = random.choice([d for d in DISTRICTS if d != src])
    km = ride_minutes(city, src, dst)
    price = int(FARE_BASE + FARE_PER_KM * km * random.uniform(0.9, 1.3))
    if kind == "delivery":
        price = int(price * DELIVERY_SHARE) + 100

    if player_id:
        rider = db.get_player(player_id)
        who = "👤 " + (rider["rp_name"] if rider else "игрок")
        pid = player_id
    else:
        who = "🧑 " + random.choice(NPC_NAMES)
        pid = None

    return {
        "id": int(time.time() * 1000) % 1_000_000,
        "kind": kind,
        "who": who,
        "player_id": pid,
        "city": city,
        "from": src,
        "to": dst,
        "km": km,
        "price": price,
        "at": int(time.time()),
    }


def order_line(order):
    icon = "🚕" if order["kind"] == "ride" else "📦"
    what = "поездка" if order["kind"] == "ride" else "доставка"
    return (icon + " <b>" + order["who"] + "</b> · " + what + "\n"
            "     " + order["from"] + " → " + order["to"]
            + " · " + logic.money(order["price"]))


def owns_car(db, uid):
    return bool(db.cars_of(uid))


def is_taxi(db, p):
    return (p.get("career") or p.get("job")) == TAXI_JOB


def register_taxi(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    ORDERS = {}   # uid -> список заказов

    def refresh(uid, city, count=MAX_ACTIVE):
        got = ORDERS.setdefault(uid, [])
        while len(got) < count:
            got.append(make_order(db, city))
        return got

    def orders_screen(c, p, notice=None):
        if not is_taxi(db, p):
            kb = types.InlineKeyboardMarkup(row_width=1)
            kb.add(btn("💼 Устроиться таксистом", "jobs"))
            kb.add(btn("‹ Назад", "street"))
            return send_or_edit(
                c,
                "🚕 <b>ТАКСИ</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Сначала устройся таксистом — профессия есть в «Работе».\n"
                "<i>Нужны свои права и машина.</i>", kb)
        if not owns_car(db, p["user_id"]):
            kb = types.InlineKeyboardMarkup(row_width=1)
            kb.add(btn("🏢 Автосалоны", "shop"))
            kb.add(btn("‹ Назад", "street"))
            return send_or_edit(
                c,
                "🚕 <b>ТАКСИ</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Таксистом без своей машины не поработаешь.", kb)
        got = refresh(p["user_id"], p["city"])
        last = db.counter_at(p["user_id"], "taxi_take")
        left = 0
        if last:
            left = max(0, SHIFT_COOLDOWN - (int(time.time()) - last))
        kb = types.InlineKeyboardMarkup(row_width=1)
        for o in got:
            kb.add(btn(("🚕 " if o["kind"] == "ride" else "📦 ") + o["to"]
                       + " · " + logic.money(o["price"]), "taxi_take:" + str(o["id"])))
        kb.add(btn("🔄 Обновить ленту", "taxi"))
        kb.add(btn("‹ Назад", "street"))
        head = notice + "\n\n" if notice else ""
        wait = ("⏳ Следующий заказ через " + logic.human_time(left)
                if left else "🟢 Можно брать заказ")
        send_or_edit(
            c,
            head + "🚕 <b>ЗАКАЗЫ · " + config.CITIES.get(p["city"], {}).get("name", "")
            + "</b>\n━━━━━━━━━━━━━━━━━━\n" + wait + "\n\n"
            + "\n\n".join(order_line(o) for o in got)
            + "\n\n<i>Возят НПС и живых игроков. Доставка — тоже заказ.</i>", kb)

    @bot.callback_query_handler(func=lambda c: c.data == "taxi")
    def cb_taxi(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        orders_screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("taxi_take:"))
    def cb_taxi_take(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        oid = int(c.data.split(":", 1)[1])
        got = ORDERS.get(p["user_id"]) or []
        order = next((o for o in got if o["id"] == oid), None)
        if not order:
            return bot.answer_callback_query(c.id, "Заказ уже уехал", show_alert=True)
        last = db.counter_at(p["user_id"], "taxi_take")
        now = int(time.time())
        if last and now - last < SHIFT_COOLDOWN:
            return bot.answer_callback_query(
                c.id, "Сначала докончи предыдущий", show_alert=True)
        if order["kind"] == "ride" and not owns_car(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Нужна машина", show_alert=True)

        # бензин, если едем на своей машине
        amount = order["price"]
        if order["kind"] == "ride":
            car = db.cars_of(p["user_id"])[0]
            fuel = db.counter(p["user_id"], "fuel_" + car)
            if fuel < 3:
                return bot.answer_callback_query(
                    c.id, "Бак почти пуст — на АЗС", show_alert=True)
            db.bump(p["user_id"], "fuel_" + car, -2)

        db.add_money(p["user_id"], amount, "заказ такси")
        db.bump(p["user_id"], "shifts")
        db.bump(p["user_id"], "taxi_done")
        db.set_counter(p["user_id"], "taxi_take", now)
        got.remove(order)
        refresh(p["user_id"], p["city"])
        if order["player_id"]:
            try:
                bot.send_message(order["player_id"],
                                 "🚕 Твоё такси приехало. Водитель — "
                                 + p["rp_name"] + ". Приятной дороги!")
            except Exception:
                pass
        orders_screen(c, db.get_player(p["user_id"]),
                      "✅ Заказ выполнен: " + logic.money(amount)
                      + (" (доставка)" if order["kind"] == "delivery" else ""))
        bot.answer_callback_query(c.id, "Заказ принят")

    # ------------------------------------------------- вызов такси --------
    @bot.callback_query_handler(func=lambda c: c.data == "call_taxi")
    def cb_call_taxi(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        drivers = []
        for d in db.active_players(60):
            if d["city"] != p["city"]:
                continue
            dp = db.get_player(d["user_id"])
            if dp and is_taxi(db, dp) and owns_car(db, dp["user_id"]) \
                    and dp["user_id"] != p["user_id"]:
                drivers.append(dp)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for d in drivers[:5]:
            kb.add(btn("🚕 " + d["rp_name"] + " · " + logic.money(FARE_BASE),
                       "taxi_order:" + str(d["user_id"])))
        if not drivers:
            kb.add(btn("🔄 Обновить", "call_taxi"))
        kb.add(btn("‹ Назад", "cities"))
        send_or_edit(
            c,
            "🚕 <b>ВЫЗВАТЬ ТАКСИ</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Тариф по городу: <b>" + logic.money(FARE_BASE) + "</b>\n\n"
            + ("Водители в сети:\n" + "\n".join(
                "· " + d["rp_name"] for d in drivers[:5])
               if drivers else
               "Сейчас таксистов в сети нет.\n<i>Загляни позже.</i>"),
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("taxi_order:"))
    def cb_taxi_order(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        driver_id = int(c.data.split(":", 1)[1])
        dp = db.get_player(driver_id)
        if not dp:
            return bot.answer_callback_query(c.id, "Водитель недоступен", show_alert=True)
        if p["balance"] < FARE_BASE:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(FARE_BASE), show_alert=True)
        db.add_money(p["user_id"], -FARE_BASE, "вызов такси")
        db.add_money(driver_id, FARE_BASE, "заказ такси от игрока")
        db.bump(driver_id, "taxi_done")
        try:
            bot.send_message(driver_id,
                             "🚕 Новый заказ от игрока <b>" + p["rp_name"]
                             + "</b> в " + config.CITIES.get(p["city"], {}).get("name", "")
                             + ". Оплата: " + logic.money(FARE_BASE) + ".")
        except Exception:
            pass
        bot.answer_callback_query(c.id, "Такси вызвано")
        send_or_edit(
            c,
            "🚕 <b>ТАКСИ ВЫЗВАНО</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Водитель: <b>" + dp["rp_name"] + "</b>\n"
            "Оплата: " + logic.money(FARE_BASE) + " списана.\n\n"
            "<i>Он получил твой заказ.</i>",
            types.InlineKeyboardMarkup().add(btn("‹ В меню", "menu")))
