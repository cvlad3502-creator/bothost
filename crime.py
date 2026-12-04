"""Криминал и полиция: налёты на маршруты, угоны, штрафы.

Игрок может «пойти на дело» — рискнуть и попробовать забрать чужое.
Сотрудник полиции может патрулировать: патруль снижает шанс угона
и приносит жалование. Штрафы идут в кассу города.
"""

import random
import time

from telebot import types

import config
import logic
import common

COOLDOWN = 20 * 60
MIN_STEAL = 100_000


def is_cop(db, uid):
    org = db.org_of(uid)
    return bool(org and org["org"] == "police")


def has_police(city):
    return True


def register_crime(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        uid = p["user_id"]
        cd = db.counter(uid, "crime_at")
        left = max(0, COOLDOWN - (int(time.time()) - cd)) if cd else 0
        cop = is_cop(db, uid)
        heats = db.counter(uid, "heat")
        head = (notice + "\n\n") if notice else ""
        body = head + "🕶 <b>КРИМИНАЛ</b>\n━━━━━━━━━━━━━━━━━━\n"
        body += ("Город не спит: маршруты, склады, чужие машины. "
                 "Рискуешь — можешь забрать чужое, а можешь получить штраф.\n\n")
        body += "🔥 Уровень розыска: <b>" + str(heats) + "/5</b>\n"
        body += ("👮 Ты на службе в полиции — дела запрещены.\n" if cop else "")
        left_t = max(0, int(time.time()) - cd) if cd else 10 ** 9
        if cd and left > 0:
            body += "⏳ Отдых после дела: " + logic.human_time(left)
        kb = types.InlineKeyboardMarkup(row_width=1)
        if not cop and (not cd or left <= 0):
            kb.add(btn("💰 Обчистить маршрут", "crime_route"))
            kb.add(btn("🚗 Угнать машину", "crime_car"))
        if not cop:
            kb.add(btn("🛒 Чёрный рынок", "blackmarket"))
            kb.add(btn("🏭 Серый цех", "graylab"))
            kb.add(btn("🧹 Отмыться · 100 000 ₽", "crime_clean"))
        if cop:
            kb.add(btn("🚨 Патруль", "crime_patrol"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    def bm_screen(c, p, notice=None):
        heats = db.counter(p["user_id"], "heat")
        goods = []
        for key in ("pyat", "tek", "avito"):
            for g in config.shop_goods(key):
                gkey, name, price, energy, desc, emoji = g
                goods.append((gkey, name, int(price * 0.6), emoji))
        head = (notice + "\n\n") if notice else ""
        body = (head + "🛒 <b>Чёрный рынок</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Всё в полцены, документов не спрашивают.\n"
                "🔥 Розыск: <b>" + str(heats) + "/5</b> — "
                "чем выше, тем больше шанс, что накроют.\n")
        kb = types.InlineKeyboardMarkup(row_width=2)
        for gkey, name, price, emoji in goods[:8]:
            kb.add(btn(emoji + " " + str(name)[:16] + " · " + logic.money(price),
                       "bm_buy:" + gkey))
        kb.add(btn("‹ Криминал", "crime"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "blackmarket")
    def cb_bm(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if is_cop(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Полиции сюда нельзя", show_alert=True)
        bm_screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("bm_buy:"))
    def cb_bm_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if is_cop(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Полиции сюда нельзя", show_alert=True)
        gkey = c.data.split(":", 1)[1]
        found = None
        for key in ("pyat", "tek", "avito"):
            for g in config.shop_goods(key):
                if g[0] == gkey:
                    found = g
                    break
        if not found:
            return bot.answer_callback_query(c.id, "Товара нет", show_alert=True)
        gkey, name, price, energy, desc, emoji = found
        price = int(price * 0.6)
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(price - p["balance"]), show_alert=True)
        heats = db.counter(p["user_id"], "heat")
        if random.random() < 0.10 + heats * 0.05:
            fine = min(int(price * 1.5), p["balance"])
            db.add_money(p["user_id"], -fine, "облавы на рынке")
            db.bump(p["user_id"], "heat", 1)
            return bm_screen(c, db.get_player(p["user_id"]),
                             "🚨 Облава! Товар изъят, штраф <b>"
                             + logic.money(fine) + "</b>")
        db.add_money(p["user_id"], -price, "чёрный рынок: " + str(name))
        db.add_item(p["user_id"], gkey)
        bm_screen(c, db.get_player(p["user_id"]),
                  "✅ Взял тихо: " + str(name) + " за <b>"
                  + logic.money(price) + "</b>")

    @bot.callback_query_handler(func=lambda c: c.data == "crime")
    def cb_crime(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    def finish(c, p, notice):
        db.set_counter(p["user_id"], "crime_at", int(time.time()))
        screen(c, db.get_player(p["user_id"]), notice)

    @bot.callback_query_handler(func=lambda c: c.data == "crime_route")
    def cb_route(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if is_cop(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Полиции нельзя", show_alert=True)
        heat = db.counter(p["user_id"], "heat")
        rnd = random.Random(int(time.time()) + p["user_id"])
        chance = max(0.15, 0.62 - heat * 0.09)
        if rnd.random() < chance:
            haul = rnd.choice((40_000, 70_000, 110_000, 160_000))
            db.add_money(p["user_id"], haul, "криминал: маршрут")
            db.bump(p["user_id"], "heat", 1)
            notice = "💸 Взял чужой маршрут: <b>+" + logic.money(haul) + "</b>"
        else:
            fine = rnd.choice((25_000, 60_000, 90_000))
            fine = min(fine, p["balance"])
            db.add_money(p["user_id"], -fine, "штраф")
            db.set_counter(p["user_id"], "heat", 0)
            notice = "🚨 Полиция накрыла. Штраф <b>" + logic.money(fine) + "</b>"
        finish(c, p, notice)

    @bot.callback_query_handler(func=lambda c: c.data == "crime_car")
    def cb_car(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if is_cop(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Полиции нельзя", show_alert=True)
        others = [r["user_id"] for r in db.players_in_city(p["city"]) != []
                  and db.all_players() if r["city"] == p["city"]
                  and r["user_id"] != p["user_id"]]
        targets = [uid for uid in others if db.cars_of(uid)]
        rnd = random.Random(int(time.time()) * 7 + p["user_id"])
        heat = db.counter(p["user_id"], "heat")
        chance = max(0.1, 0.45 - heat * 0.07)
        if targets and rnd.random() < chance:
            victim = rnd.choice(targets)
            cars = db.cars_of(victim)
            car = rnd.choice(cars)
            db.move_car(victim, p["user_id"], car)
            db.bump(p["user_id"], "heat", 2)
            notice = ("🚗 Угнал " + trade_car_name(car) + " у ID " + str(victim)
                      + ". Держись подальше.")
            try:
                bot.send_message(victim, "🚨 У тебя угнали " + trade_car_name(car) + "!")
            except Exception:
                pass
        else:
            fine = rnd.choice((40_000, 80_000, 120_000))
            fine = min(fine, p["balance"])
            db.add_money(p["user_id"], -fine, "штраф")
            db.set_counter(p["user_id"], "heat", 0)
            notice = ("🚨 Патруль перехватил. Штраф <b>" + logic.money(fine) + "</b>")
        finish(c, p, notice)

    @bot.callback_query_handler(func=lambda c: c.data == "crime_clean")
    def cb_clean(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        cost = 100_000
        if p["balance"] < cost:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(p["user_id"], -cost, "отмывание: услуги")
        db.set_counter(p["user_id"], "heat", 0)
        screen(c, db.get_player(p["user_id"]),
               "🧹 Розыск снят. Услуга стоила " + logic.money(cost))
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "crime_patrol")
    def cb_patrol(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if not is_cop(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Только для полиции", show_alert=True)
        last = db.counter(p["user_id"], "patrol_at")
        if int(time.time()) - last < 3600:
            return bot.answer_callback_query(
                c.id, "Смена уже была: " + logic.human_time(3600 - (int(time.time()) - last)),
                show_alert=True)
        rnd = random.Random(int(time.time()) + p["user_id"])
        caught = rnd.random() < 0.55
        pay = rnd.choice((25_000, 35_000, 50_000))
        db.add_money(p["user_id"], pay, "жалование полиции")
        db.set_counter(p["user_id"], "patrol_at", int(time.time()))
        db.add_xp(p["user_id"], 10)
        notice = ("🚨 Смена: поймал нарушителя, премия <b>" + logic.money(pay) + "</b>"
                  if caught else "🚨 Смена прошла тихо. Оплата " + logic.money(pay))
        finish(c, p, notice)


    # ---------------------------------------------------- серый цех ------
    LAB_LEVELS = [
        (0, "Пустое помещение", 0, 0),
        (1, "Самогонный аппарат", 180_000, 22_000),
        (2, "Подпольный цех", 650_000, 70_000),
        (3, "Лаборатория химикатов", 2_400_000, 210_000),
    ]
    PARTS = [
        ("chem", "Реагент", 4_500, 9_000),
        ("copper", "Медные трубки", 3_200, 6_400),
        ("glass", "Колбы и посуда", 2_600, 5_200),
    ]

    def lab_level(p):
        return db.counter(p["user_id"], "graylab_level")

    def lab_screen(c, p, notice=None):
        lvl = lab_level(p)
        head = (notice + "\n\n") if notice else ""
        heats = db.counter(p["user_id"], "heat")
        rows = []
        for n, name, price, income in LAB_LEVELS:
            mark = "✅" if n <= lvl else ("🛠" if n == lvl + 1 else "▫️")
            rows.append(mark + " <b>" + name + "</b> · "
                        + (logic.money(price) if price else "бесплатно")
                        + ("  · " + logic.money(income) + "/сутки" if income else ""))
        produce = 0
        if lvl:
            produce = LAB_LEVELS[lvl][3]
        kb = types.InlineKeyboardMarkup(row_width=1)
        nxt = lvl + 1
        if nxt < len(LAB_LEVELS):
            name, price = LAB_LEVELS[nxt][1], LAB_LEVELS[nxt][2]
            kb.add(btn("🏭 Открыть · " + name + " · " + logic.money(price),
                       "lab_open"))
        if lvl:
            kb.add(btn("⚗️ Запустить партию", "lab_produce"))
            kb.add(btn("📦 Сбыть партию", "lab_sell"))
        kb.add(btn("‹ Криминал", "crime"))
        send_or_edit(
            c,
            head + "🏭 <b>СЕРЫЙ ЦЕХ</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Подпольное производство: реагенты, аппаратура, партии товара. "
            "Прибыльно — и очень заметно.\n\n"
            "📦 Партий в запасе: <b>" + str(db.counter(p["user_id"], "lab_stock"))
            + "</b>\n"
            "💵 Партия сдаётся за <b>" + logic.money(produce * 3) + "</b>\n"
            "🔥 Розыск: <b>" + str(heats) + "/5</b> — с ним накроют чаще\n\n"
            + "\n".join(rows),
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "graylab")
    def cb_lab(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if is_cop(db, p["user_id"]):
            return bot.answer_callback_query(
                c.id, "Полиции сюда нельзя", show_alert=True)
        lab_screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data == "lab_open")
    def cb_lab_open(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        lvl = lab_level(p)
        nxt = lvl + 1
        if nxt >= len(LAB_LEVELS):
            return bot.answer_callback_query(c.id, "Уже максимум", show_alert=True)
        name, price = LAB_LEVELS[nxt][1], LAB_LEVELS[nxt][2]
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(price), show_alert=True)
        db.add_money(p["user_id"], -price, "серый цех: " + name)
        db.set_counter(p["user_id"], "graylab_level", nxt)
        db.bump(p["user_id"], "heat", 1)
        lab_screen(c, db.get_player(p["user_id"]), "🏭 Открыто: " + name)

    @bot.callback_query_handler(func=lambda c: c.data == "lab_produce")
    def cb_lab_produce(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        lvl = lab_level(p)
        if not lvl:
            return bot.answer_callback_query(c.id, "Сначала открой цех", show_alert=True)
        last = db.counter_at(p["user_id"], "lab_at")
        if last and int(time.time()) - last < 45 * 60:
            return bot.answer_callback_query(
                c.id, "Аппаратура остывает", show_alert=True)
        heat = db.counter(p["user_id"], "heat")
        rnd = random.Random(int(time.time()) + p["user_id"])
        bust = rnd.random() < min(0.55, 0.12 + heat * 0.07)
        if bust:
            fine = lvl * 120_000
            db.add_money(p["user_id"], -fine, "полиция накрыла цех")
            db.bump(p["user_id"], "heat", 1)
            return lab_screen(
                c, db.get_player(p["user_id"]),
                "🚨 <b>Накрыли!</b> Приехали с проверкой, партию изъяли, "
                "штраф " + logic.money(fine) + ".")
        db.bump(p["user_id"], "lab_stock", lvl)
        db.set_counter(p["user_id"], "lab_at", int(time.time()))
        lab_screen(c, db.get_player(p["user_id"]),
                   "⚗️ Партия готова: +" + str(lvl) + " в запас.")

    @bot.callback_query_handler(func=lambda c: c.data == "lab_sell")
    def cb_lab_sell(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        stock = db.counter(p["user_id"], "lab_stock")
        if stock <= 0:
            return bot.answer_callback_query(c.id, "Партий нет", show_alert=True)
        lvl = lab_level(p) or 1
        income = LAB_LEVELS[lvl][3] * 3
        total = int(stock * income)
        db.set_counter(p["user_id"], "lab_stock", 0)
        db.add_money(p["user_id"], total, "сбыт партии")
        db.bump(p["user_id"], "heat", 1)
        lab_screen(c, db.get_player(p["user_id"]),
                   "💰 Партия сбыта: +" + logic.money(total) + ", розыск вырос.")

    # серый цех приносит проценты от продажи на чёрном рынке
    for key, name, price, mark in PARTS:
        db.set_counter(0, "lab_goods_" + key, price)



def trade_car_name(key):
    try:
        import trade
        return trade.car_name(key)
    except Exception:
        return key
