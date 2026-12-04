"""Дроп подарков: раз в 4 часа на 30 минут город разбрасывает три приза.

Подарок лежит в трёх разных городах, каждый нашёл — свой. Подбирать могут
только жители этого города. Победителю пишет сам бот и через фоновый поток
напоминает тем, кто ещё не искал.
"""

import random
import threading
import time

from telebot import types

import config
import logic

DROP_CITY_ORDER = ("khabarovsk", "vladivostok", "komsomolsk",
                   "blagoveshchensk", "yakutsk", "magadan")


def _now():
    return int(time.time())


def slot_start(ts=None):
    """Начало текущего окна раздачи: 00:00 и далее каждые 4 часа."""
    ts = ts or _now()
    hours = config.DROP_STEP_HOURS
    return ts - (ts % (hours * 3600))


def slot_active(ts=None):
    ts = ts or _now()
    return ts - slot_start(ts) < config.DROP_LENGTH_MIN * 60


def slot_ends_in(ts=None):
    ts = ts or _now()
    return int(slot_start(ts) + config.DROP_LENGTH_MIN * 60 - ts)


def next_slot(ts=None):
    ts = ts or _now()
    return slot_start(ts) + config.DROP_STEP_HOURS * 3600


def roll_prize():
    keys, weights = [], []
    for key, _name, _money, weight, _desc in config.DROP_PRIZES:
        keys.append(key)
        weights.append(weight)
    return random.choices(keys, weights=weights, k=1)[0]


def prize_info(key):
    for row in config.DROP_PRIZES:
        if row[0] == key:
            return {"key": row[0], "name": row[1], "money": row[2],
                    "weight": row[3], "desc": row[4]}
    return {"key": key, "name": key, "money": 0, "weight": 0, "desc": ""}


def pick_cities(city=None, n=3):
    city = city or config.START_CITY
    rest = [c for c in DROP_CITY_ORDER if c != city]
    chosen = [city] + random.sample(rest, n - 1)
    return chosen[:n]


def start_drops(db, ts=None):
    """Заводит три подарка текущего окна, если их ещё нет."""
    ts = ts or _now()
    start = slot_start(ts)
    if db.drop_active(start):
        return db.drop_active(start)
    for i, city in enumerate(pick_cities()):
        db.drop_start(start, city, roll_prize(), ts)
    return db.drop_active(start)


def current_drops(db, ts=None):
    ts = ts or _now()
    if not slot_active(ts):
        return []
    return start_drops(db, ts)


def award(db, bot, user_id, prize_key):
    """Выдаёт приз игроку и возвращает текст выдачи."""
    p = db.get_player(user_id)
    info = prize_info(prize_key)
    if prize_key.startswith("car"):
        # любая машина салона: от самой дешёвой до самой дорогой,
        # но дорогие попадаются реже
        pool = list(config.CARS_SALON.keys())
        if pool:
            weights = []
            for key in pool:
                price = config.CARS_SALON[key].get("price", 100_000)
                if price <= 300_000:
                    weights.append(60)
                elif price <= 1_500_000:
                    weights.append(25)
                elif price <= 8_000_000:
                    weights.append(10)
                elif price <= 40_000_000:
                    weights.append(4)
                else:
                    weights.append(1)
            car_key = random.choices(pool, weights=weights, k=1)[0]
            db.add_car(user_id, car_key)
            spec = config.CARS_SALON[car_key]
            return ("🚗 <b>" + spec["name"] + "</b> · " + spec.get("cls", "авто")
                    + " · " + logic.money(spec.get("price", 0))
                    + "\n<i>Ключи уже у тебя, машина в гараже.</i>")
        return "🚗 Ключи от машины, но гараж пуст."
    if info["money"]:
        db.add_money(user_id, info["money"], "подарок города")
        return "💰 <b>" + info["name"] + "</b> · +" + logic.money(info["money"])
    return "📦 " + info["name"]


def notify_all(bot, db, text):
    for p in db.all_players():
        try:
            bot.send_message(p["user_id"], text, parse_mode="HTML")
        except Exception:
            pass


def _drop_text(runs):
    lines = ["🎁 <b>ПОДАРОК ГОРОДА</b>",
             "━━━━━━━━━━━━━━━━━━",
             "Три подарка разложены по разным городам.",
             "Найти может только тот, кто сейчас в этом городе.",
             ""]
    for r in runs:
        left = slot_ends_in()
        state = "· нашли ✅" if r.get("found_at") else "· лежит"
        lines.append(config.CITIES[r["city"]]["emoji"] + " "
                     + config.CITIES[r["city"]]["name"]
                     + " · до конца раздачи " + str(max(0, left) // 60) + " мин "
                     + state)
    return "\n".join(lines)


def _drop_kb(runs, city, btn):
    """Кнопка поиска под подарком, если он в твоём городе."""
    kb = types.InlineKeyboardMarkup(row_width=1)
    for r in runs:
        if r["city"] == city and not r.get("found_at"):
            kb.add(btn("🔎 Искать в " + config.CITIES[r["city"]]["name"],
                       "drop_find:" + str(r["id"])))
    kb.add(btn("🏙 В меню", "menu"))
    return kb


def register_drops(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    lock = threading.Lock()

    def announce():
        runs = current_drops(db)
        if not runs:
            return
        text = _drop_text(runs) + "\n\n<i>Пиши «найти» в личке бота.</i>"
        notify_all(bot, db, text)

    def remeind_finders():
        """Напоминает тем, кто ещё не искал в свою очередь."""
        runs = current_drops(db)
        if not runs:
            return
        for p in db.all_players():
            for r in runs:
                if r["city"] != p["city"] or r["found_at"]:
                    continue
                if db.drop_claimed(r["id"], p["user_id"]):
                    continue
                try:
                    bot.send_message(
                        p["user_id"],
                        "🎁 В " + config.CITIES[r["city"]]["name"]
                        + " ещё лежит подарок. Осталось "
                        + str(max(0, slot_ends_in()) // 60)
                        + " мин раздачи.\nОтправь «найти» и ищи.",
                        parse_mode="HTML")
                except Exception:
                    pass

    @bot.callback_query_handler(func=lambda c: c.data == "drops")
    def cb_drops(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        runs = current_drops(db)
        kb = types.InlineKeyboardMarkup(row_width=1)
        if not runs:
            text = ("🎁 <b>Дроп подарков</b>\n━━━━━━━━━━━━━━━━━━\n"
                    "Сейчас раздачи нет.\n"
                    "Следующая начнётся в " + logic.dv_stamp(next_slot())[:5]
                    + " и продлится " + str(config.DROP_LENGTH_MIN) + " мин.")
        else:
            text = _drop_text(runs)
            for r in runs:
                if r["city"] == p["city"]:
                    if r["found_at"]:
                        text += "\n\nПодарок в твоём городе уже нашли."
                    else:
                        kb.add(btn("🔎 Искать в " + config.CITIES[r["city"]]["name"],
                                   "drop_find:" + str(r["id"])))
                else:
                    text += "\n<i>Не твой город — туда ещё лететь.</i>"
        kb.add(btn("‹ События", "events"), btn("← В меню", "menu"))
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("drop_find:"))
    def cb_drop_find(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        with lock:
            runs = current_drops(db)
            run = next((r for r in runs if str(r["id"]) == c.data.split(":", 1)[1]), None)
            if not run:
                return bot.answer_callback_query(c.id, "Раздача уже закончилась",
                                                 show_alert=True)
            if run["city"] != p["city"]:
                return bot.answer_callback_query(c.id, "Подарок в другом городе",
                                                 show_alert=True)
            if run["found_at"]:
                return bot.answer_callback_query(c.id, "Уже нашли", show_alert=True)
            if db.drop_claimed(run["id"], p["user_id"]):
                return bot.answer_callback_query(c.id, "Ты уже искал", show_alert=True)
            # один подарок из города раз в 30 минут
            last = db.counter_at(p["user_id"], "drop_take_" + p["city"])
            if last and _now() - last < 30 * 60:
                left = (30 * 60 - (_now() - last)) // 60 + 1
                return bot.answer_callback_query(
                    c.id, "Из этого города уже брал подарок. Ещё " + str(left) + " мин.",
                    show_alert=True)

            db.drop_claim(run["id"], p["user_id"], p["city"], _now())
            db.drop_find(run["id"], _now())
            db.set_counter(p["user_id"], "drop_take_" + p["city"], _now())
            award_text = award(db, bot, p["user_id"], run["prize"])
            db.add_xp(p["user_id"], 15)
        text = ("🎉 <b>НАШЁЛ!</b>\n━━━━━━━━━━━━━━━━━━\n"
                + award_text + "\n\n<i>Город оставил подарок и он твой.</i>")
        send_or_edit(c, text + "\n\n" + _drop_text(current_drops(db)),
                     types.InlineKeyboardMarkup().add(
                         btn("‹ События", "events"), btn("← В меню", "menu")))
        bot.answer_callback_query(c.id, "Подарок твой!")

    def loop():
        last_slot = 0
        while True:
            try:
                ts = _now()
                st = slot_start(ts)
                if slot_active(ts) and st != last_slot:
                    start_drops(db, ts)
                    announce()
                    last_slot = st
                if slot_active(ts) and ts % 300 < 30:
                    remeind_finders()
            except Exception:
                pass
            time.sleep(30)

    threading.Thread(target=loop, daemon=True).start()
    @bot.message_handler(func=lambda m: (m.text or "").strip().lower().startswith("найти"))
    def msg_find(m):
        if m.chat.type != "private":
            return
        p = db.get_player(m.from_user.id)
        if not p:
            return bot.send_message(
                m.chat.id, "Сначала зарегистрируйся: /start")
        with lock:
            runs = current_drops(db)
            mine = [r for r in runs if r["city"] == p["city"]]
            if not mine:
                cities = ", ".join(config.CITIES[r["city"]]["name"] for r in runs)
                tip = ("Сейчас подарки в: " + cities) if runs else \
                      "Сейчас раздача не идёт — загляни позже."
                return bot.send_message(
                    m.chat.id,
                    "🎁 <b>Подарок города</b>\n━━━━━━━━━━━━━━━━━━\n"
                    + "Ты сейчас в " + config.CITIES[p["city"]]["name"] + ".\n"
                    + tip + "\n\nЧтобы искать, надо быть в том же городе.",
                    parse_mode="HTML", reply_markup=_drop_kb(runs, p["city"], btn))
            run = mine[0]
            if run["found_at"]:
                return bot.send_message(m.chat.id, "🎁 Подарок в твоём городе уже нашли.")
            if db.drop_claimed(run["id"], p["user_id"]):
                return bot.send_message(m.chat.id, "🎁 Ты уже искал в этом городе.")
            last = db.counter_at(p["user_id"], "drop_take_" + p["city"])
            if last and _now() - last < 30 * 60:
                left = (30 * 60 - (_now() - last)) // 60 + 1
                return bot.send_message(
                    m.chat.id,
                    "⏳ Из " + config.CITIES[p["city"]]["name"]
                    + " подарок уже брал. Ещё " + str(left) + " мин.")
            db.drop_claim(run["id"], p["user_id"], p["city"], _now())
            db.drop_find(run["id"], _now())
            db.set_counter(p["user_id"], "drop_take_" + p["city"], _now())
            award_text = award(db, bot, p["user_id"], run["prize"])
            db.add_xp(p["user_id"], 15)
        bot.send_message(
            m.chat.id,
            "🎉 <b>НАШЁЛ!</b>\n━━━━━━━━━━━━━━━━━━\n" + award_text
            + "\n\n<i>Город оставил подарок и он твой.</i>",
            parse_mode="HTML")

    return announce, remeind_finders


DROP_OPEN = {}
