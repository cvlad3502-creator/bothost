"""Хозяйство игрока: майнинг-ферма и гараж.

Ферма даёт деньги сама, пока у тебя есть жильё. Машины albo стоят в гараже
(сохраняются), albo на улице — тогда детали изнашиваются и кузов гниёт.
"""

import random
import time

from telebot import types

import config
import drive
import logic

FARM_RATE = {
    "tech_pc_rig": 90_000,
    "tech_pc_jumbo": 210_000,
}

PARTS = ("engine", "brakes", "suspension", "filter")
PART_NAMES = {
    "engine": "двигатель",
    "brakes": "тормоза",
    "suspension": "подвеска",
    "filter": "фильтр",
}

RUST_PER_HOUR = 0.5
STREET_WEAR_PER_HOUR = 0.8


def farm_summary(db, uid):
    """Сколько ферм у игрока и сколько они дают в сутки."""
    rigs = db.counter(uid, "tech_tech_pc_rig")
    jumbos = db.counter(uid, "tech_tech_pc_jumbo")
    daily = rigs * FARM_RATE["tech_pc_rig"] + jumbos * FARM_RATE["tech_pc_jumbo"]
    return rigs, jumbos, daily


def register_home(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    def farm_screen(c, p, notice=None):
        homes = logic.housing_state(db, p)
        head = (notice + "\n\n") if notice else ""
        if not homes:
            text = (head + "⛏ <b>Майнинг-ферма</b>\n━━━━━━━━━━━━━━━━━━\n"
                    "Ферме нужно помещение: купи или сними жильё, "
                    "потом вернись.")
            kb = types.InlineKeyboardMarkup(row_width=1)
            kb.add(btn("🏠 Жильё", "housing"), btn("← В меню", "menu"))
            send_or_edit(c, text, kb)
            return bot.answer_callback_query(c.id)

        rigs, jumbos, daily = farm_summary(db, p["user_id"])
        last = db.counter(p["user_id"], "farm_paid_at")
        now = int(time.time())
        hours = min(24, max(0, (now - last) // 3600)) if last else 0
        earned = 0
        if daily and hours:
            earned = int(daily * hours / 24)
            db.add_money(p["user_id"], earned, "майнинг-ферма")
            db.bump(p["user_id"], "farm_paid_at")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if not daily:
            kb.add(btn("💻 Купить ферму в магазине", "tech"))
        kb.add(btn("🧰 Состояние оборудования", "farm_state"))
        kb.add(btn("← В меню", "menu"))
        text = (
            head + "⛏ <b>МАЙНИНГ-ФЕРМА</b>\n━━━━━━━━━━━━━━━━━━\n"
            + ("🖥 Ферм на 6 карт: <b>" + str(rigs) + "</b>\n" if rigs else "")
            + ("⛏ Ферм на 12 карт: <b>" + str(jumbos) + "</b>\n" if jumbos else "")
            + "💰 Доход: <b>" + logic.money(daily) + "</b> в сутки\n"
        )
        if earned:
            text += "💵 Набежало с прошлого визита: <b>+" + logic.money(earned) + "</b>\n"
        if not daily:
            text += "\n<i>Пока фермы нет. Купи её в магазине техники.</i>"
        else:
            text += "\n<i>Деньги копятся, пока ферма работает.</i>"
        send_or_edit(c, text + "\n\n💳 Кошелёк: <b>" + logic.money(db.get_player(p["user_id"])["balance"]) + "</b>", kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "farm")
    def cb_farm(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        farm_screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data == "farm_state")
    def cb_farm_state(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rigs, jumbos, _ = farm_summary(db, p["user_id"])
        if not rigs and not jumbos:
            return bot.answer_callback_query(c.id, "Фермы нет", show_alert=True)
        wear = db.counter(p["user_id"], "farm_wear")
        lines = []
        for i in range(1, rigs + 1):
            lines.append("🖥 Ферма №" + str(i) + " · износ " + str(wear) + "%")
        for i in range(1, jumbos + 1):
            lines.append("⛏ Ферма на 12 карт №" + str(i) + " · износ " + str(wear) + "%")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if wear and p["balance"] >= 50_000:
            kb.add(btn("🔧 Чистка за 50 000 ₽", "farm_clean"))
        kb.add(btn("‹ Ферма", "farm"))
        send_or_edit(c, "🧰 <b>Состояние оборудования</b>\n━━━━━━━━━━━━━━━━━━\n"
                     + "\n".join(lines) +
                     "\n\n<i>Износ растёт каждые сутки работы. Чистка сбрасывает его.</i>", kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "farm_clean")
    def cb_farm_clean(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if p["balance"] < 50_000:
            return bot.answer_callback_query(c.id, "Нужно 50 000 ₽", show_alert=True)
        db.add_money(p["user_id"], -50_000, "чистка фермы")
        db.bump(p["user_id"], "farm_wear", -db.counter(p["user_id"], "farm_wear"))
        farm_screen(c, db.get_player(p["user_id"]), "✅ Оборудование почищено.")

    # ---------------------------------------------------------- гараж -----
    def car_state(db, uid, car_key):
        wear = db.counter(uid, "wear_" + car_key)
        rust = db.counter(uid, "rust_" + car_key)
        return max(0, 100 - wear), max(0, 100 - rust)

    def garage_screen(c, p, idx=0, notice=None):
        cars = db.cars_of(p["user_id"])
        head = (notice + "\n\n") if notice else ""
        if not cars:
            if logic.housing_state(db, p):
                hint = "Пока пусто. Купи машину в автосалоне."
            else:
                hint = ("Гаража нет: не куплено жильё. Сначала жильё, "
                        "потом машина — иначе держать её негде.")
            text = (head + "🚗 <b>ГАРАЖ</b>\n━━━━━━━━━━━━━━━━━━\n" + hint)
            kb = types.InlineKeyboardMarkup(row_width=1)
            kb.add(btn("🏢 Автосалоны", "shop"), btn("← В меню", "menu"))
            return send_or_edit(c, text, kb)
        idx = max(0, min(idx, len(cars) - 1))
        car_key = cars[idx]
        cond, body = car_state(db, p["user_id"], car_key)
        # гараж — это свойство жилья, а не отдельная кнопка
        homes = logic.housing_state(db, p)
        has_home = bool(homes)
        in_garage = has_home and db.counter(p["user_id"], "garage_" + car_key) > 0
        kb = types.InlineKeyboardMarkup(row_width=3)
        kb.row(btn("◀", "garage:" + str(idx - 1)),
               btn("🚗 " + str(idx + 1) + "/" + str(len(cars)), "noop"),
               btn("▶", "garage:" + str(idx + 1)))
        if in_garage:
            kb.row(btn("🅿️ Выставить на улицу", "garage_out:" + car_key))
        elif has_home:
            kb.row(btn("🏠 Убрать в гараж", "garage_in:" + car_key))
        else:
            kb.row(btn("🔑 Купить жильё с гаражом", "housing"))
        if cond < 100 or body < 100:
            kb.row(btn("🔧 Ремонт (10 000 ₽)", "car_repair:" + car_key))
        kb.row(btn("🛠 Запчасти · " + logic.money(drive.PART_PRICE),
                   "car_parts:" + car_key),
               btn("🧰 СТО", "sto:" + car_key))
        kb.row(btn("🎨 Стайлинг", "style:" + car_key),
               btn("🔧 Техцентр", "tuning:" + car_key))
        kb.row(btn("💸 Продать машину",
                   "car_sell:" + car_key))
        kb.row(btn("← В меню", "menu"))
        fuel = int(db.counter(p["user_id"], "fuel_" + car_key))
        title = config.CARS_SALON.get(car_key, {}).get("name", car_key)
        if fuel <= 0:
            fuel_line = "🛢 Бак: <b>пусто</b> — машина не поедет"
        elif fuel < 15:
            fuel_line = ("🛢 Бак: <b>" + str(fuel) + "/100</b> — почти пусто, "
                         "нужна АЗС")
        else:
            fuel_line = "🛢 Бак: <b>" + str(fuel) + "/100</b>"
        kb.row(btn("🛢 На АЗС", "gas"))
        text = (
            head + "🚗 <b>ГАРАЖ</b>\n━━━━━━━━━━━━━━━━━━\n"
            + "<b>" + title + "</b>\n\n"
            + "🔩 Детали: <b>" + str(cond) + "%</b>\n"
            + "🦠 Кузов: <b>" + str(body) + "%</b>\n"
            + "⚙️ Сила: <b>" + str(drive.power_of(db, p["user_id"], car_key)) + " л.с.</b>\n"
            + "🎨 Цвет: " + drive.paint_name(db, p["user_id"], car_key) + "\n"
            + fuel_line + "\n"
            + ("🏠 Хранится в гараже — не изнашивается." if in_garage
               else ("🚦 На улице: гниёт и изнашивается." if has_home
                     else "🚦 Жилья нет — держать машину негде. Она гниёт и изнашивается."))
        )
        send_or_edit(c, text, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "garage")
    def cb_garage(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        garage_screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("garage:"))
    def cb_garage_page(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        garage_screen(c, p, int(c.data.split(":", 1)[1]))
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("garage_in:"))
    def cb_garage_in(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if not logic.housing_state(db, p):
            return bot.answer_callback_query(
                c.id, "Нет жилья — машину негде хранить", show_alert=True)
        db.bump(p["user_id"], "garage_" + key, 1)
        cars = db.cars_of(p["user_id"])
        garage_screen(c, p, cars.index(key) if key in cars else 0,
                      "🏠 Машина в гараже. Теперь она не изнашивается.")
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("garage_out:"))
    def cb_garage_out(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        db.bump(p["user_id"], "garage_" + key, -db.counter(p["user_id"], "garage_" + key))
        cars = db.cars_of(p["user_id"])
        garage_screen(c, p, cars.index(key) if key in cars else 0,
                      "🚦 Машина на улице. Кузов начнёт гнить.")
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("car_repair:"))
    def cb_car_repair(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if p["balance"] < 10_000:
            return bot.answer_callback_query(c.id, "Нужно 10 000 ₽", show_alert=True)
        db.add_money(p["user_id"], -10_000, "ремонт машины")
        wear = db.counter(p["user_id"], "wear_" + key)
        rust = db.counter(p["user_id"], "rust_" + key)
        db.bump(p["user_id"], "wear_" + key, -min(wear, 40))
        db.bump(p["user_id"], "rust_" + key, -min(rust, 40))
        cars = db.cars_of(p["user_id"])
        garage_screen(c, db.get_player(p["user_id"]),
                      cars.index(key) if key in cars else 0, "🔧 Ремонт сделан.")
        bot.answer_callback_query(c.id)



    def my_shop_discount(p, kind):
        """Владелец своего сервиса работает по себестоимости."""
        for b in db.businesses_of(p["user_id"]):
            if b["kind"] == kind:
                return 0.0
        return 1.0

    # --------------------------------------------------- запчасти/СТО -----
    @bot.callback_query_handler(func=lambda c: c.data.startswith("car_parts:"))
    def cb_car_parts(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        price = int(drive.PART_PRICE * my_shop_discount(p, "sto_shop"))
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(price), show_alert=True)
        wear = db.counter(p["user_id"], "wear_" + key)
        if wear <= 0:
            return bot.answer_callback_query(
                c.id, "Детали в порядке — менять нечего", show_alert=True)
        db.add_money(p["user_id"], -price, "запчасти")
        db.bump(p["user_id"], "wear_" + key, -min(wear, drive.PART_RESTORE))
        cars = db.cars_of(p["user_id"])
        garage_screen(c, db.get_player(p["user_id"]),
                      cars.index(key) if key in cars else 0,
                      "🛠 Детали заменены на "
                      + str(drive.PART_RESTORE) + "% за " + logic.money(price) + ".")
        bot.answer_callback_query(c.id, "Детали заменены")

    # ---------------------------------------------------- продажа --------
    @bot.callback_query_handler(func=lambda c: c.data.startswith("car_sell:"))
    def cb_car_sell(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if key not in db.cars_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Машины уже нет",
                                             show_alert=True)
        spec = config.CARS_SALON.get(key) or {}
        price = max(1, int(spec.get("price", 100_000) * 0.5))
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("✅ Да, продать за " + logic.money(price),
                   "car_sell_yes:" + key))
        kb.add(btn("‹ Передумал", "garage"))
        send_or_edit(
            c,
            "💸 <b>ПРОДАТЬ МАШИНУ</b>\n━━━━━━━━━━━━━━━━━━\n"
            + spec.get("name", key) + "\n\n"
            "Тебе вернут <b>" + logic.money(price) + "</b> — половину "
            "цены салона.\n"
            "<i>Машина уйдёт навсегда вместе с бензином и ремонтом.</i>",
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("car_sell_yes:"))
    def cb_car_sell_yes(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if key not in db.cars_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Машины уже нет",
                                             show_alert=True)
        spec = config.CARS_SALON.get(key) or {}
        price = max(1, int(spec.get("price", 100_000) * 0.5))
        db.sell_car(p["user_id"], key)
        db.add_money(p["user_id"], price, "продажа машины")
        garage_screen(c, db.get_player(p["user_id"]), 0,
                      "💸 Продано: " + spec.get("name", key)
                      + " · +" + logic.money(price))
        bot.answer_callback_query(c.id, "Продано")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("sto:"))
    def cb_sto(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        cond, body = drive.car_health(db, p["user_id"], key)
        wear = db.counter(p["user_id"], "wear_" + key)
        rust = db.counter(p["user_id"], "rust_" + key)
        price_full = int((wear + rust) * 300 * my_shop_discount(p, "sto_shop"))
        text = ("🧰 <b>СТО · диагностика</b>\n━━━━━━━━━━━━━━━━━━\n"
                "🚗 " + config.CARS_SALON.get(key, {}).get("name", key) + "\n\n"
                "🔩 Детали: <b>" + str(cond) + "%</b>\n"
                "🦠 Кузов: <b>" + str(body) + "%</b>\n"
                "⚙️ Мощность: <b>" + str(drive.power_of(db, p["user_id"], key))
                + " л.с.</b>\n"
                "🎨 Краска: " + drive.paint_name(db, p["user_id"], key) + "\n\n"
                "Заключение: " + drive.diag(cond, body) + "\n"
                + ("Полный ремонт стоит <b>" + logic.money(price_full) + "</b>."
                   if wear + rust else "Ремонт не требуется."))
        kb = types.InlineKeyboardMarkup(row_width=1)
        if wear + rust:
            kb.add(btn("🔧 Полный ремонт · " + logic.money(price_full), "sto_fix:" + key))
        kb.add(btn("‹ Гараж", "garage"))
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("sto_fix:"))
    def cb_sto_fix(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        wear = db.counter(p["user_id"], "wear_" + key)
        rust = db.counter(p["user_id"], "rust_" + key)
        price = int((wear + rust) * 300 * my_shop_discount(p, "sto_shop"))
        if not price:
            return bot.answer_callback_query(c.id, "Ремонт не нужен", show_alert=True)
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(price), show_alert=True)
        db.add_money(p["user_id"], -price, "ремонт на СТО")
        db.bump(p["user_id"], "wear_" + key, -wear)
        db.bump(p["user_id"], "rust_" + key, -rust)
        cb_sto(c)

    # ----------------------------------------------------- стайлинг --------
    @bot.callback_query_handler(func=lambda c: c.data.startswith("style:"))
    def cb_style(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        kb = types.InlineKeyboardMarkup(row_width=2)
        price = int(config.CARS_SALON.get(key, {}).get("price", 100_000) * 0.02)
        price = max(5_000, min(price, 200_000))
        price = int(price * my_shop_discount(p, "paint_shop"))
        current = drive.paint_of(db, p["user_id"], key)
        for code, title, emoji in drive.PAINTS:
            mark = " ✅" if code == current else ""
            kb.add(btn(emoji + " " + title + mark, "paint:" + key + ":" + code))
        kb.add(btn("‹ Гараж", "garage"))
        send_or_edit(
            c,
            "🎨 <b>СТАЙЛИНГ-ЦЕНТР</b>\n━━━━━━━━━━━━━━━━━━\n"
            "🚗 " + config.CARS_SALON.get(key, {}).get("name", key) + "\n"
            "Сейчас: " + drive.paint_name(db, p["user_id"], key) + "\n\n"
            "Смена цвета: <b>" + logic.money(price) + "</b>\n"
            "<i>Краска не влияет на скорость — только на внешний вид.</i>",
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("paint:"))
    def cb_paint(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3:
            return bot.answer_callback_query(
                c.id, "Выбери цвет заново", show_alert=True)
        key, code = parts[1], parts[2]
        price = int(config.CARS_SALON.get(key, {}).get("price", 100_000) * 0.02)
        price = max(5_000, min(price, 200_000))
        price = int(price * my_shop_discount(p, "paint_shop"))
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(price), show_alert=True)
        db.add_money(p["user_id"], -price, "покраска")
        db.set_counter(p["user_id"], "paint_" + key, code)
        cb_style(c)

    # ------------------------------------------------------- техцентр -----
    @bot.callback_query_handler(func=lambda c: c.data.startswith("tuning:"))
    def cb_tuning(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        stage = db.counter(p["user_id"], "tune_" + key)
        cost = int(drive.tune_cost(key, stage) * my_shop_discount(p, "tuning_shop"))
        cap = drive.tune_cap(db, p["user_id"], key)
        text = ("🔧 <b>ТЕХЦЕНТР</b>\n━━━━━━━━━━━━━━━━━━\n"
                "🚗 " + config.CARS_SALON.get(key, {}).get("name", key) + "\n"
                "⚙️ Мощность: <b>" + str(drive.power_of(db, p["user_id"], key))
                + " л.с.</b> (база "
                + str(config.CARS_SALON.get(key, {}).get("top", 150) // 2) + ")\n"
                "📈 Ступень: <b>" + str(stage) + "</b>\n\n")
        if stage >= cap:
            text += ("Дальше эту машину не тянет: тюнинг упирается в кузов. "
                     "Нужна модель классом выше.")
        else:
            text += ("Следующая ступень: <b>+" + str(drive.TUNE_POWER)
                     + " л.с.</b> за <b>" + logic.money(cost) + "</b>\n"
                     "Мощность даёт надёжность в гонках и скорость на трассе.")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if stage < cap:
            kb.add(btn("🔧 Прокачать мощи · " + logic.money(cost), "tune_up:" + key))
        kb.add(btn("‹ Гараж", "garage"))
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("tune_up:"))
    def cb_tune_up(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        stage = db.counter(p["user_id"], "tune_" + key)
        cap = drive.tune_cap(db, p["user_id"], key)
        if stage >= cap:
            return bot.answer_callback_query(c.id, "Предел тюнинга", show_alert=True)
        cost = int(drive.tune_cost(key, stage) * my_shop_discount(p, "tuning_shop"))
        if p["balance"] < cost:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(cost), show_alert=True)
        db.add_money(p["user_id"], -cost, "тюнинг")
        db.bump(p["user_id"], "tune_" + key, 1)
        cb_tuning(c)


def car_tick(db, uid, hour_steps=1):
    """Износ и ржавчина за час, пока машина стоит на улице."""
    cars = db.cars_of(uid)
    for key in cars:
        if db.counter(uid, "garage_" + key) > 0:
            continue
        db.bump(uid, "wear_" + key, int(STREET_WEAR_PER_HOUR * hour_steps))
        db.bump(uid, "rust_" + key, int(RUST_PER_HOUR * hour_steps))
