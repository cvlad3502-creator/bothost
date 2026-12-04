"""Новые разделы: транспорт, квесты, инвентарь, одежда, магазин 24/7.

Каждый раздел — отдельная функция register_*(), которая вешает свои
обработчики на уже существующего бота. bot.py только вызывает их.
"""

import random
import time

from telebot import types

import config
import logic
import drive
import scenes

ROADS = {}


def _kb(rows):
    kb = types.InlineKeyboardMarkup(row_width=1)
    for label, data in rows:
        kb.add(types.InlineKeyboardButton(label, callback_data=data))
    return kb


# ============================================================= транспорт ==
def register_transport(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    """Перелёт/переезд: список городов, билет, мини-игра «повтори маршрут»."""

    @bot.callback_query_handler(func=lambda c: c.data == "transport")
    def cb_transport(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kb = types.InlineKeyboardMarkup(row_width=1)
        lines = []
        for key in logic.open_cities(wave_limit=3):
            city = config.CITIES[key]
            if key == p["city"]:
                lines.append(city["emoji"] + " <b>" + city["name"] + "</b>  · ты здесь")
                continue
            price = logic.transport_price("bus", p["city"], key)
            kinds = logic.transports_for(p["city"], key)
            lines.append(
                city["emoji"] + " <b>" + city["name"] + "</b> — "
                + city["motto"] + "\n     от " + logic.money(
                    min(logic.transport_price(k, p["city"], key) for k in kinds))
                + " · " + ", ".join(config.TRANSPORT[k]["emoji"] for k in kinds)
            )
            kb.add(btn(city["emoji"] + " " + city["name"], "city:" + key))
        kb.add(btn("← В меню", "menu"))
        ok, left = logic.can_fly(p)
        wait = ("⏳ Следующая поездка через " + logic.human_time(left)) if not ok else "🟢 Дорога открыта"
        text = (
            "🚏 <b>ТРАНСПОРТ</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "📍 Ты сейчас: " + config.CITIES[p["city"]]["emoji"] + " <b>"
            + config.CITIES[p["city"]]["name"] + "</b>\n"
            "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n"
            + wait + "\n\n"
            + "\n".join(lines)
            + "\n\n<i>Выбери город — покажем рейсы и цены.</i>"
        )
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("city:"))
    def cb_city(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        city = config.CITIES.get(key)
        if not city:
            return bot.answer_callback_query(c.id, "Нет такого города", show_alert=True)
        kb = types.InlineKeyboardMarkup(row_width=1)
        if key != p["city"]:
            kb.add(btn("🚏 Выбрать рейс", "travel:" + key))
        kb.add(btn("‹ Транспорт", "transport"))
        ok, left = logic.can_fly(p)
        road = ("⏳ Отправление будет доступно через " + logic.human_time(left)
                if not ok else "🟢 Дорога открыта")
        fun = [e["name"] for e in config.ENTERTAINMENT.values() if e.get("city") == key]
        text = (
            city["emoji"] + " <b>" + city["name"] + "</b> — " + city["motto"] + "\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            + city["desc"] + "\n\n"
            "👥 Игроков в городе: " + str(db.count_in_city(key)) + "\n"
            + road
        )
        if fun:
            text += "\n\n🎉 Здесь можно: " + ", ".join(fun[:3])
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("travel:"))
    def cb_travel(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        kinds = logic.transports_for(p["city"], key)
        kb = types.InlineKeyboardMarkup(row_width=2)
        lines = []
        for k in kinds:
            t = config.TRANSPORT[k]
            price = logic.transport_price(k, p["city"], key)
            mins = logic.transport_minutes(k, p["city"], key)
            cash = " ✅" if p["balance"] >= price else ""
            lines.append(
                t["emoji"] + " <b>" + t["name"] + "</b> — " + logic.money(price)
                + ", ~" + str(mins) + " мин" + cash + "\n    <i>" + t["desc"] + "</i>"
            )
            kb.add(btn(t["emoji"] + " " + t["name"] + " · " + logic.money(price),
                       "ride:" + key + ":" + k))
        kb.add(btn("🚕 Заказать такси по городу", "call_taxi"))
        kb.add(btn("‹ Назад", "city:" + key))
        send_or_edit(
            c,
            "🧭 <b>" + config.CITIES[p["city"]]["name"] + " → " + config.CITIES[key]["name"] + "</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n" + "\n\n".join(lines)
            + "\n\n💳 Баланс: <b>" + logic.money(p["balance"]) + "</b>",
            kb,
        )
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("ride:"))
    def cb_ride(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3:
            return bot.answer_callback_query(
                c.id, "Выбери маршрут заново", show_alert=True)
        key, kind = parts[1], parts[2]
        ok, reason = logic.travel_check(p, key, kind)
        if not ok:
            return bot.answer_callback_query(c.id, reason, show_alert=True)
        worn = [None, 0]
        break_text = ""
        if kind == "car":
            if not drive.has_license(db, p["user_id"]):
                return bot.answer_callback_query(
                    c.id, "Нет прав — сначала автошкола", show_alert=True)
            # выбор машины: показываем гараж, игрок сам решает на чём ехать
            cars = db.cars_of(p["user_id"])
            if len(cars) > 1 and not c.data.startswith("cargo:"):
                need_km = drive.distance_cost(p["city"], key)
                kb = types.InlineKeyboardMarkup(row_width=1)
                lines = []
                for ck in cars:
                    spec = config.CARS_SALON.get(ck) or {}
                    f = drive.fuel_of(db, p["user_id"], ck)
                    cond, _body = drive.car_health(db, p["user_id"], ck)
                    ok = "✅" if f >= need_km else "⛽"
                    lines.append(ok + " " + spec.get("name", ck) + " · бак "
                                 + str(f) + " л · детали " + str(cond) + "%")
                    kb.add(btn(spec.get("emoji", "🚗") + " " + spec.get("name", ck)
                               + " · " + str(f) + " л",
                               "cargo:" + key + ":" + ck))
                kb.add(btn("‹ Назад", "travel:" + key))
                return send_or_edit(
                    c,
                    "🚗 <b>На какой машине едем?</b>\n"
                    "━━━━━━━━━━━━━━━━━━━\n"
                    + config.CITIES[p["city"]]["name"] + " → "
                    + config.CITIES[key]["name"] + "\n"
                    "Нужно топлива: <b>" + str(need_km) + " л</b>\n\n"
                    + "\n".join(lines)
                    + "\n\n<i>Выбери машину — бак и износ считаются для неё.</i>",
                    kb)
            car_key = drive.best_car(db, p["user_id"])
            if car_key:
                fuel = drive.fuel_of(db, p["user_id"], car_key)
                need = drive.distance_cost(p["city"], key)
                if fuel <= 0:
                    kb = types.InlineKeyboardMarkup().add(
                        btn("🛢 Купить канистру · " + logic.money(drive.CAN_PRICE),
                            "can_buy:" + car_key)).add(btn("‹ Назад", "travel:" + key))
                    return send_or_edit(
                        c,
                        "⛽ <b>Бак пуст</b>\n━━━━━━━━━━━━━━━━━━\n"
                        "Машина не едет. До АЗС пешком и канистра за "
                        + logic.money(drive.CAN_PRICE) + " — потом заправка.",
                        kb)
                if fuel < need:
                    kb = types.InlineKeyboardMarkup().add(
                        btn("⛽ На АЗС", "gas")).add(btn("‹ Назад", "travel:" + key))
                    return send_or_edit(
                        c,
                        "⛽ <b>Топлива не хватит</b>\n━━━━━━━━━━━━━━━━━━\n"
                        "В баке " + str(fuel) + " л, на дорогу нужно " + str(need)
                        + " л.\nЗеезжай на АЗС и заправься.", kb)
                drive.set_fuel(db, p["user_id"], car_key, fuel - need)
                # своей машиной билет не покупаем: бензин + износ запчастей
                wear = drive.apply_trip_wear(db, p["user_id"], car_key)
                try:
                    import risks
                    mishap = risks.breakdown(db, p["user_id"], car_key)
                    if mishap:
                        break_text = mishap
                except Exception:
                    pass
                worn[0] = car_key
                worn[1] = wear
                price = 0
            else:
                price = logic.transport_price(kind, p["city"], key)
        else:
            price = logic.transport_price(kind, p["city"], key)
        t = config.TRANSPORT[kind]
        now = int(time.time())
        ROADS[c.from_user.id] = {
            "from": p["city"], "to": key, "kind": kind,
            "price": price, "at": now, "ready": now + config.TRIP_MINUTES * 60,
            "chat": c.message.chat.id, "mid": c.message.message_id,
        }
        left = config.TRIP_MINUTES * 60
        send_or_edit(
            c,
            t["emoji"] + " <b>" + t["name"] + "</b> · " + config.CITIES[p["city"]]["name"]
            + " → " + config.CITIES[key]["name"] + "\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            + ("💰 Топливо: −" + str(drive.distance_cost(p["city"], key)) + " л"
               " · 🛠 Износ: −" + str(worn[1]) + "%\n"
               if worn[0] else
               "💰 Билет: " + logic.money(price) + "\n")
            + (break_text + "\n" if break_text else "")
            + "\n🕐 В пути: <b>" + logic.human_time(left) + "</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "⏱ <b>00:0" + str(left // 60) + ":" + str(left % 60).zfill(2) + "</b>"
            "\n<i>Дорога идёт сама. Обновляется каждую секунду.</i>",
            road_kb(btn, left),
        )
        bot.answer_callback_query(c.id, "Дорога началась")
        start_timer(bot, db, c.from_user.id)

    def arrive(c, uid, st):
        """Прибытие: списываем билет, переносим город, гасим таймер."""
        p = db.get_player(uid)
        if not p:
            return
        if st["price"]:
            db.add_money(uid, -st["price"], "билет")
        db.set_city(uid, st["to"])
        db.set_job(uid, None)
        db.bump(uid, "cities")
        ROADS.pop(uid, None)
        try:
            bot.edit_message_text(
                "🎉 <b>Ты в " + config.CITIES[st["to"]]["name"] + "</b>\n"
                "━━━━━━━━━━━━━━━━━━━\n"
                + config.CITIES[st["to"]]["desc"] + "\n\n"
                + ("💰 Списано за билет: " + logic.money(st["price"]) + "\n"
                   if st["price"] else "💰 Дорога обошлась только топливом.\n")
                + "\n<i>Работа сброшена: ищи новую в этом городе.</i>",
                st["chat"], st["mid"],
                reply_markup=types.InlineKeyboardMarkup().add(
                    btn("🚪 Выйти", "menu")))
        except Exception:
            pass

    def tick(uid):
        """Разыгрывает один шаг таймера: перерисовывает или завершает."""
        st = ROADS.get(uid)
        if not st:
            return False
        left = route_left(st)
        if left <= 0:
            arrive(None, uid, st)
            return False
        try:
            bot.edit_message_text(
                "🚧 <b>В дороге</b>\n"
                "━━━━━━━━━━━━━━━━━━━\n"
                + config.CITIES[st["from"]]["name"] + " → "
                + config.CITIES[st["to"]]["name"] + "\n"
                + route_bar(left) + "\n"
                + "⏱ <b>" + route_clock(left) + "</b>\n"
                + "🕐 Осталось в пути: <b>" + logic.human_time(left) + "</b>\n"
                "━━━━━━━━━━━━━━━━━━━\n"
                "⛽ " + str(db.counter(uid, "fuel_" + st["kind"])) + " · "
                + "💳 " + logic.money(db.get_player(uid)["balance"]),
                st["chat"], st["mid"], reply_markup=road_kb(btn, left))
        except Exception:
            pass
        return True

    def timer_loop(uid):
        """Фоновый поток: обновлять сообщение раз в секунду."""
        while True:
            time.sleep(1)
            if not tick(uid):
                return

    def start_timer(c_bot, c_db, uid):
        """Запускает таймер на 5 минут без мини-игры."""
        import threading
        threading.Thread(target=timer_loop, args=(uid,), daemon=True).start()

    @bot.callback_query_handler(func=lambda c: c.data.startswith("cargo:"))
    def cb_car_go(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3:
            return bot.answer_callback_query(
                c.id, "Выбери машину заново", show_alert=True)
        key, car_key = parts[1], parts[2]
        ok, reason = logic.travel_check(p, key, "car")
        if not ok:
            return bot.answer_callback_query(c.id, reason, show_alert=True)
        if car_key not in db.cars_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Этой машины уже нет",
                                             show_alert=True)
        fuel = drive.fuel_of(db, p["user_id"], car_key)
        need = drive.distance_cost(p["city"], key)
        if fuel < need:
            kb = types.InlineKeyboardMarkup().add(
                btn("⛽ На АЗС", "gas")).add(btn("‹ Назад", "travel:" + key))
            return send_or_edit(
                c,
                "⛽ <b>Топлива не хватит</b>\n━━━━━━━━━━━━━━━━━━\n"
                "В баке " + str(fuel) + " л, на дорогу нужно " + str(need)
                + " л.\nЗоезжай на АЗС и заправься.", kb)
        drive.set_fuel(db, p["user_id"], car_key, fuel - need)
        wear = drive.apply_trip_wear(db, p["user_id"], car_key)
        break_text = ""
        try:
            import risks
            mishap = risks.breakdown(db, p["user_id"], car_key)
            if mishap:
                break_text = mishap
        except Exception:
            pass
        spec = config.CARS_SALON.get(car_key) or {}
        now = int(time.time())
        ROADS[c.from_user.id] = {
            "from": p["city"], "to": key, "kind": "car", "price": 0,
            "at": now, "ready": now + config.TRIP_MINUTES * 60,
            "chat": c.message.chat.id, "mid": c.message.message_id,
        }
        left = config.TRIP_MINUTES * 60
        send_or_edit(
            c,
            "🚗 <b>" + spec.get("name", car_key) + "</b> · "
            + config.CITIES[p["city"]]["name"] + " → " + config.CITIES[key]["name"] + "\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "💰 Топливо: −" + str(need) + " л · 🛠 Износ: −" + str(wear) + "%\n"
            + (break_text + "\n" if break_text else "")
            + "\n⏱ <b>00:0" + str(left // 60) + ":" + str(left % 60).zfill(2) + "</b>"
            "\n<i>Дорога идёт сама. Обновляется каждую секунду.</i>",
            road_kb(btn, left))
        bot.answer_callback_query(c.id, "Поехали")
        start_timer(bot, db, c.from_user.id)

    @bot.callback_query_handler(func=lambda c: c.data == "road_cancel")
    def cb_road_cancel(c):
        ROADS.pop(c.from_user.id, None)
        send_or_edit(c, "Поездка отменена, деньги не списаны.",
                     types.InlineKeyboardMarkup().add(btn("← В меню", "menu")))
        bot.answer_callback_query(c.id)

def road_kb(btn, left=0):
    """Клавиатура дороги: только отмена, никаких поворотов."""
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(btn("❌ Отменить поездку", "road_cancel"))
    return kb


def route_left(road, now=None):
    """Сколько секунд осталось до прибытия."""
    now = int(now or time.time())
    return max(0, int(road["ready"]) - now)


def route_clock(left):
    """Строка вида 00:04:37."""
    m, s2 = divmod(max(0, int(left)), 60)
    return "00:" + str(m).zfill(2) + ":" + str(s2).zfill(2)


def route_bar(left, total=None):
    """Полоска прогресса из 10 клеток."""
    total = total or max(1, config.TRIP_MINUTES * 60)
    done = 10 - int(round(10 * max(0, left) / total))
    done = max(0, min(10, done))
    return "▰" * done + "▱" * (10 - done)


def st_text(st, head):
    return (
        "🚧 <b>Дорога</b> · шаг " + str(st["step"]) + " из " + str(len(st["seq"])) + "\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        + head + "\n"
        + "Ошибок: " + str(st["mistakes"]) + "\n"
    )


# ================================================================ квесты ==
def quest_progress(db, p, q):
    check = q["check"]
    counter_keys = ("shifts", "fun", "shop", "wear", "cases")
    for key_name in counter_keys:
        if check.startswith(key_name + "_"):
            n = int(check.split("_")[1])
            return min(n, db.counter(p["user_id"], key_name))
    if check.startswith("cars_"):
        return min(int(check.split("_")[1]), len(db.cars_of(p["user_id"])))
    return 0


def claim_quests(db, p):
    """Забирает выполненные и ещё не оплаченные квесты. Возвращает список."""
    done = set(db.done_quests(p["user_id"]))
    gained = []
    for key, q in config.QUESTS.items():
        if key in done:
            continue
        need = q.get("need", 1)
        if quest_progress(db, p, q) >= need:
            db.mark_quest(p["user_id"], key)
            db.add_money(p["user_id"], q["money"], "награда за квест: " + key)
            db.add_xp(p["user_id"], q["xp"])
            gained.append((key, q))
    return gained


def register_quests(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    @bot.callback_query_handler(func=lambda c: c.data == "quests")
    def cb_quests(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        gained = claim_quests(db, p)
        p = db.get_player(p["user_id"])
        reward = ""
        if gained:
            reward = "🎁 <b>Награды получены:</b>\n" + "\n".join(
                "     ✅ " + q["title"] + " → " + logic.money(q["money"]) + ", +" + str(q["xp"]) + " XP"
                for _, q in gained
            ) + "\n\n"
        done = set(db.done_quests(p["user_id"]))
        story = []
        daily = []
        for key, q in config.QUESTS.items():
            line = quest_line(db, p, key, q, key in done)
            (story if q.get("story") else daily).append(line)
        text = (
            reward
            + "📜 <b>КВЕСТЫ</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            + config.QUEST_STORY_INTRO + "\n\n"
            + "<b>Сюжет</b>\n" + "\n".join(story)
            + "\n\n<b>Дополнительные задания</b>\n" + "\n".join(daily)
        )
        kb = types.InlineKeyboardMarkup().add(btn("🔄 Проверить", "quests"))
        kb.add(btn("← В меню", "menu"))
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    def quest_line(db, p, key, q, is_done):
        need = q.get("need", 1)
        have = quest_progress(db, p, q)
        if is_done:
            head = "✅"
            tail = "выполнено"
        else:
            head = "▫️"
            tail = str(have) + "/" + str(need)
        return (
            head + " <b>" + q["title"] + "</b> — " + tail + "\n"
            "     " + q["desc"] + "\n"
            "     🏆 " + logic.money(q["money"]) + " · +" + str(q["xp"]) + " XP"
        )


# ============================================================ бизнес ======
# Склад бизнеса: владелец закупает товар и продаёт с наценкой.
BIZ_GOODS = {
    "kiosk_shop": [
        ("mandarins", "Ящик мандаринов", 900, 1_700),
        ("juice", "Сок и вода", 600, 1_150),
        ("sweets", "Конфеты и печенье", 700, 1_300),
    ],
    "coffee": [
        ("beans", "Килограмм зерна", 1_900, 3_400),
        ("syrup", "Сиропы и молоко", 1_200, 2_200),
        ("cups", "Стаканы и крышки", 800, 1_500),
    ],
    "autoservice": [
        ("oil", "Масло и фильтры", 3_400, 6_200),
        ("tyres", "Комплект шин", 7_500, 12_500),
        ("tools", "Подъёмник и инструмент", 5_000, 9_000),
    ],
    "mall_shop": [
        ("clothes", "Партия одежды", 5_500, 9_800),
        ("toys", "Новогодние игрушки", 3_800, 7_200),
        ("gifts", "Подарочные наборы", 4_600, 8_400),
    ],
}


def biz_stock(db, uid, kind):
    return {key: db.counter(uid, "stock_" + kind + "_" + key) for key, *_ in BIZ_GOODS[kind]}


def biz_sold(db, uid, kind):
    return db.counter(uid, "sold_" + kind)


# ============================================================= инвентарь ==
def item_price(key):
    """Ориентировочная цена предмета: из магазина, иначе из запчастей, иначе базовая."""
    for rows in config.SHOP_GOODS.values():
        for t in rows:
            if t[0] == key:
                return int(t[2])
    part = config.PARTS.get(key)
    if part:
        return int(part.get("price", 0))
    spec = config.INVENTORY_ITEMS.get(key, {})
    if spec.get("price"):
        return int(spec["price"])
    return 500


def sell_price(key):
    """Скупка берёт предмет за 50% цены."""
    return max(50, item_price(key) // 2)


def inventory_rows(db, uid):
    seen, order = set(), []
    for row in db.inventory_of(uid):
        if row["item"] not in seen:
            seen.add(row["item"])
            order.append(row["item"])
    return order


def inventory_text(db, p):
    items = inventory_rows(db, p["user_id"])
    if not items:
        body = "<i>Пусто. Загляни в магазин 24/7.</i>"
    else:
        body = "\n".join(
            "[" + str(i) + "] " + config.INVENTORY_ITEMS.get(k, {}).get("name", k)
            for i, k in enumerate(items, 1)
        )
    return (
        "🎒 <b>ИНВЕНТАРЬ</b>\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        "📦 Место: <b>" + str(len(items)) + "/" + str(config.INVENTORY_SIZE) + "</b>"
        "   ⚡️ " + str(logic.energy_now(p)) + "%\n\n"
        + body
        + "\n\n<i>Команда: использовать 1 — номер берётся в квадратных скобках.</i>"
    )


def register_inventory(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    @bot.callback_query_handler(func=lambda c: c.data == "inv")
    def cb_inv(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kb = types.InlineKeyboardMarkup().add(btn("🛒 В магазин", "shop"))
        kb.add(btn("💰 Скупка · 50%", "sellar"), btn("← В меню", "menu"))
        send_or_edit(c, inventory_text(db, p), kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "sellar")
    def cb_sellar(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        items = inventory_rows(db, p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        body = "💰 <b>СКУПКА</b>\n━━━━━━━━━━━━━━━━━━\n"
        if not items:
            body += "Продавать нечего."
        for k in items:
            name = config.INVENTORY_ITEMS.get(k, {}).get("name", k)
            kb.add(btn(name + " → " + logic.money(sell_price(k)), "sell:" + k))
        body += ("<i>Берём всё, даже ненужное: 50% от цены.</i>" if items
                 else "")
        kb.add(btn("‹ Инвентарь", "inv"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("sell:"))
    def cb_sell(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        rows = db.inventory_of(p["user_id"])
        row = next((r for r in rows if r["item"] == key), None)
        if not row:
            return bot.answer_callback_query(c.id, "Этого предмета нет", show_alert=True)
        db.conn.execute("DELETE FROM inventory WHERE user_id = ? AND item = ?",
                        (p["user_id"], key))
        db.conn.commit()
        money = sell_price(key)
        db.add_money(p["user_id"], money, "скупка: " + key)
        name = config.INVENTORY_ITEMS.get(key, {}).get("name", key)
        bot.answer_callback_query(c.id, "Продано: " + logic.money(money))
        items = inventory_rows(db, db.get_player(p["user_id"])["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        body = ("💰 <b>СКУПКА</b>\n━━━━━━━━━━━━━━━━━━\n"
                "✅ " + name + " → " + logic.money(money) + "\n\n")
        for k in items:
            nm = config.INVENTORY_ITEMS.get(k, {}).get("name", k)
            kb.add(btn(nm + " → " + logic.money(sell_price(k)), "sell:" + k))
        if not items:
            body += "Инвентарь пуст."
        kb.add(btn("‹ Инвентарь", "inv"))
        send_or_edit(c, body, kb)

    @bot.message_handler(func=lambda m: (m.text or "").lower().strip().startswith("использовать"))
    def use_item_message(m):
        p = db.get_player(m.from_user.id)
        if not p:
            return bot.send_message(m.chat.id, "Сначала /start")
        parts = (m.text or "").split()
        if len(parts) < 2 or not parts[1].isdigit():
            return bot.send_message(m.chat.id, "Формат: использовать 1")
        num = int(parts[1])
        items = inventory_rows(db, p["user_id"])
        if num < 1 or num > len(items):
            return bot.send_message(
                m.chat.id, "Нет предмета с таким номером. Открой «🧥 Инвентарь».")
        key = items[num - 1]
        spec = config.INVENTORY_ITEMS.get(key, {})
        energy = spec.get("energy", 0)
        if energy:
            new = min(logic.ENERGY_MAX, logic.energy_now(p) + energy)
            db.touch(p["user_id"], energy=new)
        db.use_item(p["user_id"], num)
        p = db.get_player(p["user_id"])
        bot.send_message(
            m.chat.id,
            "✅ Использовано: <b>" + spec.get("name", key) + "</b>\n"
            + spec.get("desc", "") + "\n\n"
            + ("⚡️ Силы: +" + str(energy) + " → " + str(logic.energy_now(p)) + "%\n"
               if energy else "")
            + "🎒 В сумке осталось: " + str(len(inventory_rows(db, p["user_id"]))),
        )


# ================================================================= одежда ==
SLOT_RU = {
    "coat": "верхняя одежда", "suit": "костюм", "sweater": "свитер",
    "scarf": "шея", "hat": "голова", "mitts": "руки", "boots": "обувь",
}


def dressed_ids(db, uid):
    return db.worn_items(uid)


def register_clothes(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    @bot.callback_query_handler(func=lambda c: c.data == "wear_shop")
    def cb_wear_shop(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key, it in config.CLOTHES.items():
            own = db.own_clothes(p["user_id"], key)
            mark = " · у тебя" if own else " · " + logic.money(it["price"])
            kb.add(btn(it["name"] + mark, "wear:" + key))
        worn = db.worn_items(p["user_id"])
        kb.add(btn("← В меню", "menu"))
        text = (
            "🧥 <b>МАГАЗИН ОДЕЖДЫ</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "Оденься по-северному: вещи видно на паспорте.\n\n"
            + ("Надето: <b>" + ", ".join(config.CLOTHES[k]["name"] for k in worn) + "</b>\n\n"
               if worn else "Надето: пока ничего\n\n")
            + "Выбери вещь — покажем, как она выглядит."
        )
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("wear:"))
    def cb_wear(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        it = config.CLOTHES.get(key)
        if not it:
            return bot.answer_callback_query(c.id, "Нет такой вещи", show_alert=True)
        own = db.own_clothes(p["user_id"], key)
        worn = key in db.worn_items(p["user_id"])
        kb = types.InlineKeyboardMarkup()
        if not own:
            kb.add(btn("🛍 Купить · " + logic.money(it["price"]), "buycloth:" + key))
        elif worn:
            kb.add(btn("🙈 Снять", "takeoff:" + key))
        else:
            kb.add(btn("✅ Надеть", "puton:" + key))
        kb.add(btn("‹ Гардероб", "wear_shop"))
        caption = (
            "🧥 <b>" + it["name"] + "</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            + it["desc"] + "\n\n"
            + "📌 Куда надевается: " + SLOT_RU.get(it["slot"], it["slot"]) + "\n"
            + "🔥 Тепло: " + str(it["warmth"]) + "/3\n"
            + ("🛍 Цена: " + logic.money(it["price"]) if not own else
               ("✅ Надето" if worn else "🎒 В гардеробе"))
        )
        show_photo(c, bot, scenes.clothes_image(key), caption, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buycloth:"))
    def cb_buy_cloth(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        it = config.CLOTHES[key]
        if db.own_clothes(p["user_id"], key):
            return bot.answer_callback_query(c.id, "Уже куплено", show_alert=True)
        if p["balance"] < it["price"]:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(it["price"] - p["balance"]), show_alert=True)
        db.add_money(p["user_id"], -it["price"], "одежда: " + key)
        db.add_clothes(p["user_id"], key, it["slot"])
        db.bump(p["user_id"], "wear")
        db.add_xp(p["user_id"], 5)
        bot.answer_callback_query(c.id, "Куплено: " + it["name"])
        return cb_wear(c)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("puton:"))
    def cb_puton(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1].split(":")[-1]
        it = config.CLOTHES.get(key)
        if not it:
            return bot.answer_callback_query(
                c.id, "Этой вещи нет в гардеробе", show_alert=True)
        db.wear_clothes(p["user_id"], key, it["slot"])
        bot.answer_callback_query(c.id, "Надето: " + it["name"])
        return cb_wear(c)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("takeoff:"))
    def cb_takeoff(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        db.take_off(p["user_id"], key)
        bot.answer_callback_query(c.id, "Снято")
        return cb_wear(c)


# ================================================================ магазин ==
def register_shop(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    @bot.callback_query_handler(func=lambda c: c.data == "shop")
    def cb_shop(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        city = config.CITIES[p["city"]]
        kb = types.InlineKeyboardMarkup(row_width=2)
        for key, it in config.SHOP.items():
            kb.add(btn(it["emoji"] + " " + it["name"] + " · " + logic.money(it["price"]),
                       "shop:" + key))
        kb.add(btn("🧥 Одежда", "wear_shop"))
        kb.add(btn("🎒 Инвентарь", "inv"))
        kb.add(btn("← В меню", "menu"))
        text = (
            "🛒 <b>МАГАЗИН 24/7</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            + city["emoji"] + " " + city["name"] + " · открыто круглосуточно\n"
            "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>"
            "   ⚡️ " + str(logic.energy_now(p)) + "%\n\n"
            "Купленное падает в инвентарь — обратно в силы через «использовать N»."
        )
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("shop:"))
    def cb_buy_shop(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        item = config.SHOP.get(key)
        if not item:
            return bot.answer_callback_query(c.id, "Нет такого товара", show_alert=True)
        if p["balance"] < item["price"]:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(item["price"] - p["balance"]), show_alert=True)
        db.add_money(p["user_id"], -item["price"], "магазин: " + key)
        item_key = config.SHOP_TO_ITEM.get(key)
        if item_key:
            db.add_item(p["user_id"], item_key)
        db.bump(p["user_id"], "shop")
        bot.answer_callback_query(c.id, "Куплено: " + item["name"])
        return cb_shop(c)


def show_photo(c, bot, buf, caption, kb):
    """Заменяет текст сообщения на фото, иначе шлёт новое."""
    try:
        bot.edit_message_media(
            types.InputMediaPhoto(buf, caption=caption, parse_mode="HTML"),
            c.message.chat.id, c.message.message_id, reply_markup=kb,
        )
    except Exception:
        try:
            bot.delete_message(c.message.chat.id, c.message.message_id)
        except Exception:
            pass
        buf.seek(0)
        bot.send_photo(c.message.chat.id, buf, caption=caption, reply_markup=kb)


# =============================================================== событие ==
def greet_story(btn):
    """Сообщение после регистрации: куда идти по сюжету."""
    kb = types.InlineKeyboardMarkup()
    kb.add(btn("📜 Начать сюжет", "quests"))
    kb.add(btn("🏙 Осмотреться", "menu"))
    return kb

# ================================================================= кейсы ==
CASE_RARITY = {
    "common": ("Обычная", "⚪"),
    "rare": ("Редкая", "🔵"),
    "epic": ("Эпическая", "🟣"),
    "legend": ("Легендарная", "🟡"),
}

CASE_LOOT = {
    # городские кейсы на деньги и мелочи
    "money": [
        (40, "money", None, 400, 1500),
        (20, "money", None, 2000, 5000),
        (6, "money", None, 7000, 14000),
        (14, "xp", None, 20, 60),
        (10, "item", "coffee", 1, 1),
        (6, "item", "pirozhki", 1, 1),
        (4, "item", "vitamins", 1, 1),
    ],
    # одежда из театра, клуба, рыбалки
    "clothes": [
        (34, "money", None, 500, 2500),
        (12, "xp", None, 15, 50),
        (12, "clothes", "scarf", 1, 1),
        (10, "clothes", "mittens", 1, 1),
        (8, "clothes", "ushatka", 1, 1),
        (6, "clothes", "boots", 1, 1),
        (4, "clothes", "sweater", 1, 1),
        (2, "clothes", "coat", 1, 1),
        (2, "clothes", "fancy", 1, 1),
        (2, "clothes", "puffer", 1, 1),
        (8, "item", "vitamins", 1, 1),
    ],
    # заводские инструменты и запчасти
    "tool": [
        (30, "money", None, 400, 1800),
        (16, "item", "flashlight", 1, 1),
        (14, "item", "thermos", 1, 1),
        (10, "part", "spark_plug", 1, 1),
        (8, "part", "filter", 1, 1),
        (8, "part", "tyre", 1, 1),
        (8, "part", "battery", 1, 1),
        (6, "part", "radio", 1, 1),
    ],
    # ключи от машины
    "car": [
        (26, "money", None, 1500, 6000),
        (14, "part", "battery", 1, 1),
        (14, "part", "tyre", 1, 1),
        (12, "part", "filter", 1, 1),
        (10, "part", "spark_plug", 1, 1),
        (8, "part", "radio", 1, 1),
        (7, "car", "lada", 1, 1),
        (5, "car", "van", 1, 1),
        (4, "car", "suv", 1, 1),
    ],
    # простой ежедневный
    "auto": [
        (28, "money", None, 6_000, 45_000),
        (16, "part", "filter", 1, 2),
        (14, "part", "brakes", 1, 2),
        (12, "part", "suspension", 1, 2),
        (10, "part", "engine", 1, 1),
        (6, "car", "car_low", 1, 1),
        (7, "car", "car_mid", 1, 1),
        (5, "car", "car", 1, 1),
        (2, "xp", None, 60, 150),
    ],
    # утиль со свалки: почти ничего, но дёшево
    "auto_junk": [
        (40, "money", None, 2_000, 9_000),
        (18, "part", "spark_plug", 1, 2),
        (14, "part", "filter", 1, 2),
        (12, "part", "battery", 1, 1),
        (8, "part", "tyre", 1, 1),
        (5, "car", "car_low", 1, 1),
        (3, "xp", None, 30, 80),
    ],
    # гаражный: запчасти и первые машины
    "auto_basic": [
        (26, "money", None, 8_000, 30_000),
        (16, "part", "brakes", 1, 2),
        (14, "part", "suspension", 1, 2),
        (12, "part", "filter", 1, 2),
        (10, "car", "car_low", 1, 1),
        (9, "car", "car_mid", 1, 1),
        (7, "part", "engine", 1, 1),
        (4, "xp", None, 80, 200),
        (2, "car", "car", 1, 1),
    ],
    # дилерский: уверенная машина
    "auto_shop": [
        (24, "money", None, 15_000, 55_000),
        (14, "part", "engine", 1, 1),
        (12, "part", "suspension", 1, 2),
        (11, "car", "car_mid", 1, 1),
        (9, "car", "car", 1, 1),
        (8, "part", "brakes", 1, 2),
        (8, "xp", None, 120, 300),
        (7, "car", "car_low", 1, 1),
        (5, "car", "car_legend", 1, 1),
        (2, "bonus", None, 2, 2),
    ],
    # премиум: машины дорогие, шанс на легенду выше
    "auto_premium": [
        (20, "money", None, 40_000, 140_000),
        (16, "car", "car", 1, 1),
        (12, "car", "car_mid", 1, 1),
        (10, "car", "car_legend", 1, 1),
        (10, "part", "engine", 1, 2),
        (8, "xp", None, 200, 500),
        (8, "bonus", None, 3, 5),
        (6, "car", "car_low", 1, 1),
        (5, "clothes", "suit_business", 1, 1),
        (3, "car", "car_premium_roll", 1, 1),
        (2, "car", "car_elite_roll", 1, 1),
    ],
    # суперкей: только премиум и легенды
    "auto_super": [
        (24, "money", None, 150_000, 600_000),
        (18, "car", "car_elite_roll", 1, 1),
        (17, "car", "car_premium_roll", 1, 1),
        (15, "car", "car_legend", 1, 1),
        (10, "bonus", None, 8, 15),
        (8, "car", "car", 1, 1),
        (4, "xp", None, 500, 1200),
        (4, "car", "car_legend_roll", 1, 1),
    ],
    "any": [
        (36, "money", None, 300, 1400),
        (16, "xp", None, 20, 70),
        (14, "item", "coffee", 1, 1),
        (10, "item", "pirozhki", 1, 1),
        (8, "item", "vitamins", 1, 1),
        (6, "clothes", "scarf", 1, 1),
        (5, "clothes", "mittens", 1, 1),
        (3, "clothes", "ushatka", 1, 1),
        (1, "part", "filter", 1, 1),
        (1, "clothes", "puffer", 1, 1),
    ],
}


def roll_case(loot="any"):
    table = CASE_LOOT.get(loot) or CASE_LOOT["any"]
    total = sum(row[0] for row in table)
    pick = random.uniform(0, total)
    acc = 0
    for weight, kind, key, lo, hi in table:
        acc += weight
        if pick <= acc:
            return kind, key, random.randint(lo, hi)
    weight, kind, key, lo, hi = table[0]
    return kind, key, random.randint(lo, hi)


def clock(seconds):
    """«5 ч 12 мин» из секунд."""
    seconds = max(0, int(seconds))
    h, m = seconds // 3600, (seconds % 3600) // 60
    if h:
        return str(h) + " ч " + str(m) + " мин"
    return str(max(1, m)) + " мин"


def case_cooldown_left(p, key, case, now=None):
    """Сколько секунд осталось до следующего открытия (0 — можно)."""
    period = case.get("cooldown") or 0
    if not period:
        return 0
    now = int(now or time.time())
    last = db_counter_last(p, key)
    if last <= 0:
        return 0
    return max(0, period - (now - last))


def db_counter_last(p, key):
    """Время (unix) последнего открытия кейса с кулдауном; 0 — ни разу."""
    row = STORE_REF.get("db")
    if row is None:
        return 0
    return int(row.counter(p["user_id"], "case_" + key))


STORE_REF = {}


def register_cases(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    STORE_REF["db"] = db

    def city_cases(city):
        return [(k, case) for k, case in config.CASES.items()
                if case.get("city") in (None, city)]

    @bot.callback_query_handler(func=lambda c: c.data == "cases")
    def cb_cases(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kb = types.InlineKeyboardMarkup(row_width=1)
        lines = []
        for key, case in city_cases(p["city"]):
            price = "бесплатно" if not case["price"] else logic.money(case["price"])
            if case.get("cooldown"):
                left = case_cooldown_left(p, key, case)
                if left:
                    price = "ещё " + clock(left)
            kb.add(btn(case["emoji"] + " " + case["name"] + " · " + price, "opencase:" + key))
            lines.append(
                case["emoji"] + " <b>" + case["name"] + "</b> — " + price + "\n"
                "     <i>" + case["desc"] + "</i>"
            )
        kb.add(btn("← В меню", "menu"))
        city = config.CITIES.get(p["city"], {})
        text = (
            "🎁 <b>КЕЙСЫ · " + city["name"] + "</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n\n"
            + "\n".join(lines)
            + "\n\n<i>В каждом городе свои кейсы. Внутри — деньги, вещи, "
            "запчасти и шанс на машину.</i>"
        )
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    def roll_car_key(tag):
        """Машина из пула нужного класса — по ключу-подсказке."""
        pools = {
            "car_low": "c_car_low_",
            "car_mid": "c_car_mid_",
            "car": "c_car_",
            "car_premium_roll": "c_car_",
            "car_elite_roll": "c_car_",
            "car_legend": "c_car_legend_",
            "car_legend_roll": "c_car_legend_",
        }
        prefix = pools.get(tag, "")
        if not prefix:
            return tag
        pool = [k for k in config.CARS_SALON if k.startswith(prefix)
                and not k.startswith("c_car_low_") and not k.startswith("c_car_mid_")
                and not k.startswith("c_car_legend_")] if tag in (
                    "car", "car_premium_roll", "car_elite_roll") else [
                    k for k in config.CARS_SALON if k.startswith(prefix)]
        if tag == "car_premium_roll":
            pool = [k for k in pool if config.CARS_SALON[k]["price"] >= 10_000_000]
        if tag == "car_elite_roll":
            pool = [k for k in pool if config.CARS_SALON[k]["price"] >= 30_000_000]
        if not pool:
            return tag
        return random.choice(pool)

    def give_prize(p, kind, key, amount):
        uid = p["user_id"]
        if kind == "money":
            db.add_money(uid, amount, "кейс")
            return "💰 " + logic.money(amount), "common"
        if kind == "xp":
            db.add_xp(uid, amount)
            return "📊 +" + str(amount) + " XP", "rare"
        if kind == "item":
            db.add_item(uid, key)
            spec = config.INVENTORY_ITEMS.get(key, {})
            return "📦 " + spec.get("name", key), "common"
        if kind == "part":
            db.add_item(uid, key)
            spec = config.PARTS.get(key, {})
            return "🔧 " + spec.get("name", key) + " (запчасть)", "rare"
        if kind == "car":
            key = roll_car_key(key)
            spec = config.CARS.get(key, {})
            db.add_car(uid, key)
            db.add_xp(uid, 40)
            rarity = "legend" if key.startswith("c_car_legend") else "epic"
            if key.startswith("c_car_low"):
                rarity = "rare"
            return "🚗 <b>" + spec.get("name", key) + "</b> — твоя!", rarity
        if kind == "clothes":
            spec = config.CLOTHES.get(key, {})
            if db.own_clothes(uid, key):
                db.add_money(uid, 1_500, "кейс: дубликат одежды")
                return "🔁 " + spec.get("name", key) + " (было) → 1 500 ₽", "rare"
            db.add_clothes(uid, key, spec.get("slot", "coat"))
            db.bump(uid, "wear")
            rarity = "legend" if key == "puffer" else (
                "epic" if key in ("ushatka", "boots", "fancy") else "rare")
            return "🧥 " + spec.get("name", key), rarity
        return "—", "common"

    def open_case(c, p, case_key, free=False):
        case = config.CASES.get(case_key)
        if not case:
            return bot.answer_callback_query(
                c.id, "Кейс недоступен", show_alert=True)
        if case.get("city") not in (None, p["city"]):
            return bot.answer_callback_query(c.id, "Этот кейс из другого города", show_alert=True)
        if case.get("cooldown"):
            left = case_cooldown_left(p, case_key, case)
            if left:
                return bot.answer_callback_query(
                    c.id, "Следующий раз через " + clock(left), show_alert=True)
        if not free and p["balance"] < case["price"]:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(case["price"] - p["balance"]), show_alert=True)
        if not free:
            db.add_money(p["user_id"], -case["price"], "кейс: " + case_key)
        db.bump(p["user_id"], "cases")
        if case.get("cooldown"):
            db.set_counter(p["user_id"], "case_" + case_key, int(time.time()))
        lines = []
        order = {"common": 0, "rare": 1, "epic": 2, "legend": 3}
        best = "common"
        for _ in range(case["rolls"]):
            kind, key, amount = roll_case(case["loot"])
            label, rarity = give_prize(p, kind, key, amount)
            if order[rarity] > order[best]:
                best = rarity
            lines.append(CASE_RARITY[rarity][1] + " " + label)
        title, emoji = CASE_RARITY[best]
        p = db.get_player(p["user_id"])
        send_or_edit(
            c,
            case["emoji"] + " <b>" + case["name"] + "</b> — открыт!\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            + "\n".join(lines)
            + "\n\n🏆 Лучшее: " + emoji + " <b>" + title + "</b>\n"
            + "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>",
            types.InlineKeyboardMarkup().add(btn("🎁 Кейсы города", "cases")),
        )
        bot.answer_callback_query(c.id, title + " находка!")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("opencase:"))
    def cb_open(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        open_case(c, p, c.data.split(":", 1)[1])

    @bot.callback_query_handler(func=lambda c: c.data == "freecase")
    def cb_free(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        today = int((time.time() + 10 * 3600) // 86400)
        if db.counter(p["user_id"], "freecase_day") == today:
            return bot.answer_callback_query(
                c.id, "Бесплатный кейс уже открыт сегодня.", show_alert=True)
        db.bump(p["user_id"], "freecase_day")
        open_case(c, p, "daily", free=True)


# =============================================================== событие ==
def greet_story(btn):
    """Сообщение после регистрации: куда идти по сюжету."""
    kb = types.InlineKeyboardMarkup()
    kb.add(btn("📜 Начать сюжет", "quests"))
    kb.add(btn("🏙 Осмотреться", "menu"))
    return kb

# ================================================================= кейсы ==
