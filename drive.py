"""Вождение: права, бак с бензином, АЗС и канистры.

Каждая машина в гараже имеет бак. Бензин тратится на поездку в другой
город — расход зависит от расстояния. Если бак почти пуст, машина едет
на АЗС и заправляется; если пуст совсем — владелец идёт за канистрой.

Без прав на руль садиться нельзя: в бота добавлена автошкола с экзаменом.
"""

import random
import time

from telebot import types

import config
import logic

DRIVING_COST = 15_000
DRIVING_XP = 350
PRACTICE_NEED = 2
FUEL_PRICE = 58
FULL_TANK = 100
LOW_LEVEL = 15
CAN_PRICE = 900
CAN_VOLUME = 20
TRIP_WEAR = 3          # % пробега снимает каждая поездка
PART_PRICE = 2_500     # комплект запчастей
PART_RESTORE = 12      # % прочности за комплект

EXAM_QUESTIONS = [
    ("Что означает красный сигнал светофора?", ["Стоп", "Можно ехать", "Осторожно"],
     "Стоп"),
    ("С какой стороны обгоняют на трассе?", ["Слева", "Справа", "С любой"],
     "Слева"),
    ("Допустимая скорость в городе, км/ч", ["60", "90", "120"], "60"),
    ("Что делают перед поворотом?", ["Включают поворотник", "Тормозят резко",
                                     "Гудят"], "Включают поворотник"),
    ("Знак «Кирпич» означает", ["Въезд запрещён", "Одностороннее", "Парковка"],
     "Въезд запрещён"),
]


def fuel_of(db, uid, car_key):
    return int(db.counter(uid, "fuel_" + car_key))


def set_fuel(db, uid, car_key, value):
    db.set_counter(uid, "fuel_" + car_key, max(0, min(FULL_TANK, int(value))))


def distance_cost(city_a, city_b):
    """Сколько топлива съест дорога."""
    if city_b in config.LONG_HAUL or city_a in config.LONG_HAUL:
        return 45
    return 25



def trip_wear(db, uid, car_key):
    """Износ поездки: чем дороже машина, тем реже ломается."""
    spec = config.CARS_SALON.get(car_key) or {}
    price = spec.get("price", 100_000)
    if price <= 300_000:
        k = 1.4
    elif price <= 1_500_000:
        k = 1.0
    elif price <= 8_000_000:
        k = 0.7
    else:
        k = 0.45
    return max(1, int(round(TRIP_WEAR * k)))


def apply_trip_wear(db, uid, car_key):
    """Снимает прочность и кузов после поездки. Возвращает % износа."""
    wear = trip_wear(db, uid, car_key)
    db.bump(uid, "wear_" + car_key, wear)
    db.bump(uid, "rust_" + car_key, max(1, wear // 2))
    return wear


def car_health(db, uid, car_key):
    """(детали, кузов) в процентах."""
    wear = db.counter(uid, "wear_" + car_key)
    rust = db.counter(uid, "rust_" + car_key)
    return max(0, 100 - wear), max(0, 100 - rust)


def has_license(db, uid):
    return db.counter(uid, "license") > 0


def best_car(db, uid):
    cars = db.cars_of(uid)
    if not cars:
        return None
    top = [(config.CARS_SALON.get(k, {}).get("top", 150), k) for k in cars]
    top.sort(reverse=True)
    return top[0][1]


def register_drive(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def car_title(key):
        spec = config.CARS_SALON.get(key)
        return spec["name"] if spec else key

    def choose_car(p):
        cars = db.cars_of(p["user_id"])
        if not cars:
            return None
        out = []
        for k in cars:
            if fuel_of(db, p["user_id"], k) <= 0:
                out.append((0, k))
            else:
                out.append((fuel_of(db, p["user_id"], k), k))
        out.sort(reverse=True)
        return out[0][1]

    def refuel_screen(c, p, car_key, notice=None):
        uid = p["user_id"]
        fuel = fuel_of(db, uid, car_key)
        head = (notice + "\n\n") if notice else ""
        need = FULL_TANK - fuel
        price = need * FUEL_PRICE // 100 * 100
        if need <= 0:
            tail = "Бак полный — можно ехать."
        else:
            tail = ("Долить до полного: <b>"
                    + logic.money(max(price, FUEL_PRICE)) + "</b>")
        body = (head + "⛽ <b>АЗС «Дальний Восток»</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "🚗 " + car_title(car_key) + "\n"
                "🛢 В баке: <b>" + str(fuel) + " / " + str(FULL_TANK) + "</b>\n"
                "💰 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n\n"
                + tail)
        kb = types.InlineKeyboardMarkup(row_width=2)
        if need > 0:
            kb.add(btn("⛽ Долить до полного", "fuel_fill:" + car_key))
            kb.add(btn("💧 50 л · " + logic.money(50 * FUEL_PRICE // 100 * 100),
                       "fuel_part:" + car_key))
        kb.add(btn("🛢 Купить канистру · " + logic.money(CAN_PRICE),
                   "fuel_can:" + car_key))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "gas")
    def cb_gas(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        cars = db.cars_of(p["user_id"])
        if not cars:
            return bot.answer_callback_query(
                c.id, "Нет машины — купи в автосалоне", show_alert=True)
        if len(cars) > 1:
            kb = types.InlineKeyboardMarkup(row_width=1)
            lines = []
            for ck in cars:
                spec = config.CARS_SALON.get(ck) or {}
                f = fuel_of(db, p["user_id"], ck)
                lines.append(spec.get("emoji", "🚗") + " " + spec.get("name", ck)
                             + " · бак <b>" + str(f) + "/" + str(FULL_TANK) + "</b>")
                kb.add(btn(spec.get("emoji", "🚗") + " " + spec.get("name", ck)
                           + " · " + str(f) + "/100", "gascar:" + ck))
            kb.add(btn("‹ В меню", "menu"))
            return send_or_edit(
                c,
                "⛽ <b>АЗС · какую машину заправить?</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                + "\n".join(lines)
                + "\n\n<i>Выбери машину — дальше покажу цену и пойло.</i>",
                kb)
        refuel_screen(c, p, cars[0])

    @bot.callback_query_handler(func=lambda c: c.data.startswith("gascar:"))
    def cb_gas_car(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        car_key = c.data.split(":", 1)[1]
        if car_key not in db.cars_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Этой машины уже нет",
                                             show_alert=True)
        refuel_screen(c, p, car_key)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fuel_fill:"))
    def cb_fill(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        car_key = c.data.split(":", 1)[1]
        fuel = fuel_of(db, p["user_id"], car_key)
        need = FULL_TANK - fuel
        price = int(need * FUEL_PRICE * 0.7)
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(p["user_id"], -price, "заправка на АЗС")
        set_fuel(db, p["user_id"], car_key, FULL_TANK)
        refuel_screen(c, db.get_player(p["user_id"]), car_key,
                      "⛽ Бак полный — списано " + logic.money(price))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fuel_part:"))
    def cb_part(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        car_key = c.data.split(":", 1)[1]
        price = int(50 * FUEL_PRICE * 0.7)
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(p["user_id"], -price, "заправка 50 л")
        set_fuel(db, p["user_id"], car_key, fuel_of(db, p["user_id"], car_key) + 50)
        refuel_screen(c, db.get_player(p["user_id"]), car_key,
                      "💧 Залито 50 л — " + logic.money(price))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fuel_can:"))
    def cb_can(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        car_key = c.data.split(":", 1)[1]
        if p["balance"] < CAN_PRICE:
            return bot.answer_callback_query(
                c.id, "Канистра стоит " + logic.money(CAN_PRICE), show_alert=True)
        db.add_money(p["user_id"], -CAN_PRICE, "канистра бензина")
        set_fuel(db, p["user_id"], car_key, fuel_of(db, p["user_id"], car_key) + CAN_VOLUME)
        refuel_screen(c, db.get_player(p["user_id"]), car_key,
                      "🛢 Канистра куплена и залита: +" + str(CAN_VOLUME) + " л")

    # ------------------------------------------------------- автошкола ----
    def school_screen(c, p, notice=None):
        uid = p["user_id"]
        head = (notice + "\n\n") if notice else ""
        lic = has_license(db, uid)
        practice = db.counter(uid, "driving_practice")
        body = (head + "🚦 <b>АВТОШКОЛА</b>\n"
                "━━━━━━━━━━━━━━━━━━\n")
        if lic:
            body += ("✅ Права есть. Можно садиться за руль.\n"
                     "Номер: <b>КР-" + str(uid % 1_000_000).zfill(6) + "</b>")
        else:
            body += ("❌ Прав нет. Без них за руль нельзя.\n\n"
                     "📚 Теория: <b>" + str(min(practice, PRACTICE_NEED))
                     + "/" + str(PRACTICE_NEED) + "</b> занятий\n"
                     "💳 Курс автошколы: <b>" + logic.money(DRIVING_COST)
                     + "</b>\n"
                     "⭐ Опыт за права: +" + str(DRIVING_XP) + " XP")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if not lic:
            if practice < PRACTICE_NEED:
                kb.add(btn("📚 Занятие теории · " + logic.money(4_000),
                           "drive_lesson"))
            else:
                kb.add(btn("🎓 Сдать экзамен", "drive_exam"))
        kb.add(btn("🚗 Машины в гараже", "garage"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "driving")
    def cb_driving(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        school_screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data == "drive_lesson")
    def cb_lesson(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if has_license(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Права уже есть", show_alert=True)
        price = 4_000
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(p["user_id"], -price, "занятие в автошколе")
        db.bump(p["user_id"], "driving_practice", 1)
        school_screen(c, db.get_player(p["user_id"]),
                      "📚 Занятие пройдено: " + logic.money(price))

    @bot.callback_query_handler(func=lambda c: c.data == "drive_exam")
    def cb_exam(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if has_license(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Права уже есть", show_alert=True)
        if db.counter(p["user_id"], "driving_practice") < PRACTICE_NEED:
            return bot.answer_callback_query(c.id, "Нужно пройти теорию", show_alert=True)
        price = 8_000
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Экзамен стоит "
                                            + logic.money(price), show_alert=True)
        q_text, options, right = random.choice(EXAM_QUESTIONS)
        EXAM[q_text] = right
        kb = types.InlineKeyboardMarkup(row_width=1)
        for opt in options:
            kb.add(btn(opt, "exam_ans:" + opt))
        kb.add(btn("‹ Автошкола", "driving"))
        send_or_edit(c, "🎓 <b>Экзамен в автошколе</b>\n"
                     "━━━━━━━━━━━━━━━━━━\n"
                     "Вопрос: <b>" + q_text + "</b>\n\n"
                     "Стоимость: " + logic.money(price), kb)
        bot.answer_callback_query(c.id)

    EXAM = {}

    @bot.callback_query_handler(func=lambda c: c.data.startswith("exam_ans:"))
    def cb_exam_ans(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        answer = c.data.split(":", 1)[1]
        right = list(EXAM.values())[-1] if EXAM else None
        if answer == right:
            if p["balance"] < 8_000:
                return bot.answer_callback_query(c.id, "Не хватает на экзамен",
                                                 show_alert=True)
            db.add_money(p["user_id"], -8_000, "экзамен в автошколе")
            db.set_counter(p["user_id"], "license", int(time.time()))
            db.add_xp(p["user_id"], DRIVING_XP)
            db.bump(p["user_id"], "achievements_license", 1)
            school_screen(c, db.get_player(p["user_id"]),
                          "🎓 Права получены! Можно садиться за руль.")
        else:
            school_screen(c, db.get_player(p["user_id"]),
                          "❌ Неправильный ответ: " + answer + ". Загляни в теорию.")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("can_buy:"))
    def cb_can_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        car_key = c.data.split(":", 1)[1]
        if p["balance"] < CAN_PRICE:
            return bot.answer_callback_query(c.id, "Нет денег на канистру",
                                             show_alert=True)
        db.add_money(p["user_id"], -CAN_PRICE, "канистра бензина")
        set_fuel(db, p["user_id"], car_key, fuel_of(db, p["user_id"], car_key) + CAN_VOLUME)
        bot.answer_callback_query(c.id, "Канистра залита")
        refuel_screen(c, db.get_player(p["user_id"]), car_key,
                      "🛢 Канистра куплена и залита")


# ------------------------------------------------------- стайлинг/техцентр --
PAINTS = [
    ("red", "Алая", "🔴"),
    ("black", "Чёрная", "⚫"),
    ("white", "Белая", "⚪"),
    ("blue", "Синяя", "🔵"),
    ("green", "Зелёная", "🟢"),
    ("yellow", "Жёлтая", "🟡"),
    ("gray", "Графит", "⚙️"),
    ("cyan", "Бирюза", "💠"),
]

TUNE_POWER = 25       # л.с. за ступень
TUNE_CAP_BASE = 4     # сколько ступеней для дешёвых машин


def paint_of(db, uid, car_key):
    code = db.counter(uid, "paint_" + car_key)
    if not code:
        return "gray"
    for c, _t, _e in PAINTS:
        if c == code:
            return code
    return "gray"


def paint_name(db, uid, car_key):
    code = paint_of(db, uid, car_key)
    for c, title, emoji in PAINTS:
        if c == code:
            return emoji + " " + title
    return "⚙️ Графит"


def tune_cap(db, uid, car_key):
    """Сколько ступеней тюнинга выдержит машина."""
    price = (config.CARS_SALON.get(car_key) or {}).get("price", 100_000)
    if price <= 300_000:
        return TUNE_CAP_BASE
    if price <= 1_500_000:
        return TUNE_CAP_BASE + 2
    if price <= 8_000_000:
        return TUNE_CAP_BASE + 4
    return TUNE_CAP_BASE + 6


def tune_cost(car_key, stage):
    """Цена следующей ступени — дороже с каждой."""
    price = (config.CARS_SALON.get(car_key) or {}).get("price", 100_000)
    base = max(20_000, int(price * 0.03))
    return int(base * (1 + stage * 0.55) // 100 * 100)


def base_power(car_key):
    """Стандартная мощность из паспорта салона."""
    top = (config.CARS_SALON.get(car_key) or {}).get("top", 150)
    return int(top / 2)


def power_of(db, uid, car_key):
    """Мощность в л.с. с учётом тюнинга."""
    return base_power(car_key) + db.counter(uid, "tune_" + car_key) * TUNE_POWER


def diag(cond, body):
    """Заключение СТО по процентам прочности."""
    worst = min(cond, body)
    if worst >= 90:
        return "🟢 Машина в порядке, чинить нечего."
    if worst >= 70:
        return "🟡 Небольшая усталость — можно пока кататься."
    if worst >= 40:
        return "🟠 Износилась: детали и кузов просятся на ремонт."
    if worst >= 15:
        return "🔴 Серьёзный износ, нужен полный ремонт."
    return "⛔ На грани — ехать рискованно."

