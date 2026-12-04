"""RAPTOR PASS: 50 уровней и ежедневные задания.

Опыт пасса растёт за выполненные задания дня. За уровень выдаются
награды: деньги, опыт основного профиля, предметы и донат-бонусы.
"""

import random
import time

from telebot import types

import config
import logic

MAX_LEVEL = 50
DAILY_COUNT = 3
RESET_HOUR = 0


def day_key(ts=None):
    ts = int(ts or time.time())
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def level_cost(level):
    """Сколько опыта нужно, чтобы закрыть уровень."""
    return 60 + level * 40


def level_from_xp(xp):
    """Уровень пасса по опыту."""
    level, need = 1, level_cost(1)
    left = xp
    while level < MAX_LEVEL and left >= need:
        left -= need
        level += 1
        need = level_cost(level)
    return level, left, need


DAILY_TASKS = [
    {"key": "shifts", "name": "Отработать 3 смены", "counter": "shifts", "need": 3},
    {"key": "shop", "name": "Купить 3 товара в магазине", "counter": "shop", "need": 3},
    {"key": "cars", "name": "Заехать в автосалон и купить машину", "counter": "cars", "need": 1},
    {"key": "case", "name": "Открыть 1 кейс", "counter": "cases", "need": 1},
    {"key": "craft", "name": "Заработать 50 000 ₽", "counter": "earned", "need": 50_000},
    {"key": "walk", "name": "Съездить в другой город", "counter": "flights", "need": 1},
]

LEVEL_REWARD = {
    "money": (2_000, 12_000),
    "xp": 5,
}


PREMIUM_PASS_PRICE = 349


def premium_until(uid, db):
    return int(db.counter(uid, "pass_premium_until"))


def is_premium(uid, db):
    return premium_until(uid, db) > int(time.time())


MONTH_NAMES = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]

# Награды пасса меняются каждый месяц. Каждый набор — свой акцент:
# одежда, техника, машины, донат-бонусы. Ключ — номер месяца.
MONTH_SETS = {
    1: {
        "title": "Январь · Зимняя экипировка",
        "item": "puffer",
        "item_name": "пуховик «Амур»",
        "bonus": 2,
        "car": "c_car_low_1_ваз_2107",
        "car_name": "ВАЗ-2107 в гараж",
    },
    2: {
        "title": "Февраль · Северные вещи",
        "item": "ushatka",
        "item_name": "ушанка",
        "bonus": 3,
        "car": "c_car_low_5_лада_гранта",
        "car_name": "Лада Гранта в гараж",
    },
    3: {
        "title": "Март · Весенний гардероб",
        "item": "coat_leather",
        "item_name": "кожаная куртка на меху",
        "bonus": 3,
        "car": "c_car_low_2_ваз_2110",
        "car_name": "ВАЗ-2110 в гараж",
    },
    4: {
        "title": "Апрель · Дорожный сезон",
        "item": "jacket_running",
        "item_name": "спортивная куртка",
        "bonus": 4,
        "car": "c_car_low_7_лада_приора",
        "car_name": "Лада Приора в гараж",
    },
    5: {
        "title": "Май · Отдых и отдых на даче",
        "item": "shirt_summer",
        "item_name": "лёгкая рубашка",
        "bonus": 4,
        "car": "c_car_low_4_ваз_2115",
        "car_name": "ВАЗ-2115 в гараж",
    },
    6: {
        "title": "Июнь · Сезон рыбалки",
        "item": "rain_trench",
        "item_name": "дождевик",
        "bonus": 5,
        "car": "c_car_low_9_лада_ника",
        "car_name": "Лада Нива 4x4 в гараж",
    },
    7: {
        "title": "Июль · Курортный сезон",
        "item": "sneakers_white",
        "item_name": "белые кроссовки",
        "bonus": 5,
        "car": "c_car_low_6_лада_калина",
        "car_name": "Лада Калина в гараж",
    },
    8: {
        "title": "Август · Городской стиль",
        "item": "hood_city",
        "item_name": "худи «Cityscape»",
        "bonus": 6,
        "car": "c_car_mid_1_toyota_camry_xv40",
        "car_name": "Camry XV40 в гараж",
    },
    9: {
        "title": "Сентябрь · Деловой сезон",
        "item": "suit_business",
        "item_name": "деловой костюм",
        "bonus": 6,
        "car": "c_car_low_11_datsun_on_do",
        "car_name": "Datsun on-DO в гараж",
    },
    10: {
        "title": "Октябрь · Техника для дома",
        "item": "sweater_christmas",
        "item_name": "свитер новогодний",
        "bonus": 7,
        "car": "c_car_low_13_renault_logan",
        "car_name": "Renault Logan в гараж",
    },
    11: {
        "title": "Ноябрь · Тёплая экипировка",
        "item": "winter_jacket",
        "item_name": "зимняя куртка",
        "bonus": 7,
        "car": "c_car_low_15_kia_rio",
        "car_name": "Kia Rio в гараж",
    },
    12: {
        "title": "Декабрь · Новогодний сезон",
        "item": "coat_santa",
        "item_name": "шуба Деда Мороза",
        "bonus": 10,
        "car": "c_car_3_lexus_rx_500h",
        "car_name": "Lexus RX 500h в гараж",
    },
}


def current_month(ts=None):
    ts = int(ts or time.time())
    return int(time.strftime("%m", time.localtime(ts)))


def month_set(ts=None):
    return MONTH_SETS[current_month(ts)]


def next_month_date(ts=None):
    ts = int(ts or time.time())
    lt = time.localtime(ts)
    year, month = lt.tm_year, lt.tm_mon
    if month == 12:
        year, month = year + 1, 1
    else:
        month += 1
    return "01.%02d.%d" % (month, year)

def rewards_for(level, ts=None):
    """Что дают за конкретный уровень обычного пасса — набор месяца."""
    ms = month_set(ts)
    money = LEVEL_REWARD["money"][0] + level * 220
    out = [("money", money, "игровые рубли"), ("xp", 40 + level * 6, "XP")]
    if level % 5 == 0:
        out.append(("item", ms["item"], ms["item_name"]))
    if level % 10 == 0:
        out.append(("bonus", ms["bonus"], "донат-рубли"))
    if level == MAX_LEVEL:
        out.append(("car", ms["car"], ms["car_name"]))
    return out


def premium_rewards_for(level, ts=None):
    """Премиум-лента: дороже обычной и с набором месяца."""
    ms = month_set(ts)
    money = (LEVEL_REWARD["money"][0] + level * 220) * 3
    out = [("money", money, "игровые рубли"), ("xp", (40 + level * 6) * 2, "XP")]
    if level % 3 == 0:
        out.append(("bonus", ms["bonus"], "донат-рубли"))
    if level % 5 == 0:
        out.append(("item", ms["item"], ms["item_name"]))
    if level == MAX_LEVEL:
        out.append(("car", "c_car_3_porsche_panamera", "Porsche Panamera"))
        out.append(("bonus", 500, "донат-рубли"))
    return out


def register_pass(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def xp_of(uid):
        return db.counter(uid, "pass_xp")

    def today(uid):
        return db.counter(uid, "pass_day_at")

    def ensure_day(uid):
        """Сбрасывает счётчики заданий при смене даты."""
        stamp = int(db.counter(uid, "pass_stamp"))
        now_day = int(time.strftime("%Y%m%d", time.localtime()))
        if stamp != now_day:
            db.set_counter(uid, "pass_stamp", now_day)
            db.set_counter(uid, "pass_done_today", 0)
            db.set_counter(uid, "pass_progress", 0)

    def daily_list(uid):
        seed = int(day_key().replace("-", "")) + uid % 97
        rnd = random.Random(seed)
        return rnd.sample(DAILY_TASKS, min(DAILY_COUNT, len(DAILY_TASKS)))

    def progress_of(uid, task):
        return db.counter(uid, "pass_cnt_" + task["key"])

    def pay_rewards(uid, level, items, tag):
        got = []
        for item in items:
            kind = item[0]
            if kind == "money":
                db.add_money(uid, int(item[1]), "RAPTOR PASS (" + tag + "): уровень " + str(level))
                got.append("💰 " + logic.money(item[1]))
            elif kind == "xp":
                db.add_xp(uid, int(item[1]))
                got.append("⭐ +" + str(item[1]) + " XP")
            elif kind == "item":
                db.add_item(uid, item[1], 3)
                got.append("📦 " + item[2])
            elif kind == "bonus":
                db.bump(uid, "don_balance", int(item[1]))
                got.append("💎 +" + str(item[1]) + " ₽ донат")
            elif kind == "car":
                db.add_car(uid, item[1])
                got.append("🚗 " + item[2])
        return got

    def award_level(uid, level):
        """Обычная лента: базовая. Премиум-лента: только оплатившим."""
        got = pay_rewards(uid, level, rewards_for(level), "обычный")
        if is_premium(uid, db):
            got += pay_rewards(uid, level, premium_rewards_for(level), "премиум")
        return got

    def check_levels(uid):
        """Выдаёт награды за все закрытые уровни."""
        earned = xp_of(uid)
        level, left, need = level_from_xp(earned)
        claimed = db.counter(uid, "pass_level_claimed")
        notes = []
        while claimed < level:
            claimed += 1
            notes.extend(award_level(uid, claimed))
        if claimed != db.counter(uid, "pass_level_claimed"):
            db.set_counter(uid, "pass_level_claimed", claimed)
        # купил премиум позже — догоняем пропущенные премиум-уровни
        if is_premium(uid, db):
            pclaimed = db.counter(uid, "pass_premium_claimed")
            while pclaimed < claimed:
                pclaimed += 1
                notes.extend(pay_rewards(uid, pclaimed, premium_rewards_for(pclaimed),
                                         "премиум"))
            if pclaimed != db.counter(uid, "pass_premium_claimed"):
                db.set_counter(uid, "pass_premium_claimed", pclaimed)
        return notes

    def screen(c, p, notice=None):
        uid = p["user_id"]
        ensure_day(uid)
        notes = check_levels(uid)
        xp = xp_of(uid)
        level, left, need = level_from_xp(xp)
        prem = is_premium(uid, db)
        head = (notice + "\n\n") if notice else ""
        if notes:
            head += "🎁 Награды за уровни:\n" + "\n".join(notes) + "\n\n"
        feed = ("💎 <b>Премиум-лента активна</b> до "
                + time.strftime("%d.%m.%Y", time.localtime(premium_until(uid, db)))
                if prem else
                "🔓 Премиум-лента: закрыта · <b>" + str(PREMIUM_PASS_PRICE)
                + " ₽ с донат-баланса</b>")
        ms = month_set()
        feed += ("\n🎁 Награды месяца: <b>" + ms["title"] + "</b>"
                 "\n    поднимут " + ms["item_name"] + " и " + ms["car_name"]
                 + "\n    смена наград: " + next_month_date())

        body = (head + "🎟 <b>RAPTOR PASS</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Уровень: <b>" + str(level) + "/" + str(MAX_LEVEL) + "</b>\n"
                "Опыт пасса: <b>" + str(left) + "/" + str(need) + "</b>\n"
                "["
                + "█" * int(10 * left / max(1, need))
                + "░" * (10 - int(10 * left / max(1, need)))
                + "]\n"
                + feed + "\n\n"
                "📅 <b>Задания дня:</b>\n")
        kb = types.InlineKeyboardMarkup(row_width=1)
        for task in daily_list(uid):
            have = progress_of(uid, task)
            mark = "✅" if have >= task["need"] else "▫️"
            body += (mark + " " + task["name"] + " · <b>" + str(min(have, task["need"]))
                     + "/" + str(task["need"]) + "</b>\n")
        body += ("\n<i>За каждое выполненное задание — опыт пасса. "
                 "Обычный пасс приносит деньги и опыт, премиум — втрое-впятеро больше.</i>")
        kb.add(btn("📋 Проверить задания", "pass_check"))
        kb.add(btn("🏆 Награды обычного", "pass_rewards"))
        kb.add(btn("💎 Награды премиум" + ("" if prem else " 🔒"), "pass_prem_rewards"))
        if not prem:
            kb.add(btn("🔓 Купить премиум · " + str(PREMIUM_PASS_PRICE) + " ₽", "pass_buy"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "pass_buy")
    def cb_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        if is_premium(uid, db):
            return bot.answer_callback_query(c.id, "Премиум уже куплен", show_alert=True)
        bal = db.counter(uid, "don_balance")
        if bal < PREMIUM_PASS_PRICE:
            return bot.answer_callback_query(
                c.id, "Нужно " + str(PREMIUM_PASS_PRICE) + " ₽ донат, у тебя "
                + str(bal) + " ₽", show_alert=True)
        kb = types.InlineKeyboardMarkup(row_width=2)
        for days, price in ((30, PREMIUM_PASS_PRICE), (180, PREMIUM_PASS_PRICE * 5)):
            kb.add(btn(str(days) + " дней · " + str(price) + " ₽", "pass_buy:" + str(days)))
        kb.add(btn("‹ RAPTOR PASS", "pass"))
        send_or_edit(c, "💎 <b>Премиум-лента RAPTOR</b>\n━━━━━━━━━━━━━━━━━━\n"
                     "Донат-баланс: <b>" + str(bal) + " ₽</b>\n\n"
                     "• деньги за уровень ×3\n"
                     "• опыт ×2\n"
                     "• награды премиум-ленты сразу за все пройденные уровни\n"
                     "• на 50 уровне — Porsche Panamera в гараж\n\n"
                     "<i>30 дней — 349 ₽, 180 дней — 1745 ₽.</i>", kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("pass_buy:"))
    def cb_buy_days(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        days = int(c.data.split(":", 1)[1])
        price = PREMIUM_PASS_PRICE * (5 if days == 180 else 1)
        uid = p["user_id"]
        if is_premium(uid, db):
            return bot.answer_callback_query(c.id, "Премиум уже куплен", show_alert=True)
        if db.counter(uid, "don_balance") < price:
            return bot.answer_callback_query(c.id, "Не хватает донат-баланса", show_alert=True)
        db.set_don_balance(uid, db.counter(uid, "don_balance") - price,
                           "покупка премиум-пасса на " + str(days) + " дн.")
        db.set_counter(uid, "pass_premium_until", int(time.time()) + days * 86_400)
        db.set_counter(uid, "pass_premium_claimed", 0)
        screen(c, db.get_player(uid), "💎 Премиум-лента открыта на " + str(days) + " дней!")

    @bot.callback_query_handler(func=lambda c: c.data == "pass_prem_rewards")
    def cb_prem_rewards(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        level, left, need = level_from_xp(xp_of(p["user_id"]))
        prem = is_premium(p["user_id"], db)
        body = ("💎 <b>Награды премиум-ленты</b>\n━━━━━━━━━━━━━━━━━━\n"
                + ("Лента активна.\n\n" if prem else
                   "Лента закрыта — награды начнут выдаваться после покупки.\n\n"))
        for lvl in range(max(1, level - 2), min(MAX_LEVEL, level + 8) + 1):
            mark = "✅" if lvl <= level else "▫️"
            parts = []
            for it in premium_rewards_for(lvl):
                if it[0] == "money":
                    parts.append("💰 " + logic.money(it[1]))
                elif it[0] == "xp":
                    parts.append("⭐ " + str(it[1]) + " XP")
                elif it[0] == "item":
                    parts.append("📦 " + it[2])
                elif it[0] == "bonus":
                    parts.append("💎 " + str(it[1]) + " ₽")
                elif it[0] == "car":
                    parts.append("🚗 " + it[2])
            body += (mark + " <b>Ур. " + str(lvl) + "</b> — " + ", ".join(parts) + "\n")
        kb = types.InlineKeyboardMarkup()
        kb.add(btn("‹ RAPTOR PASS", "pass"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "pass")
    def cb_pass(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "pass_check")
    def cb_check(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        ensure_day(uid)
        done = 0
        got_xp = 0
        for task in daily_list(uid):
            have = db.counter(uid, task["counter"])
            mark_key = "pass_mark_" + task["key"] + "_" + day_key()
            if have >= task["need"] and not db.counter(uid, mark_key):
                db.set_counter(uid, mark_key, 1)
                db.bump(uid, "pass_xp", 30)
                got_xp += 30
                done += 1
        notice = ("✅ Выполнено заданий: " + str(done) + " · +" + str(got_xp)
                  + " опыта пасса" if done else
                  "Пока ничего нового. Просто займись делами в городе.")
        screen(c, db.get_player(uid), notice)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "pass_rewards")
    def cb_rewards(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        level, left, need = level_from_xp(xp_of(p["user_id"]))
        body = "🏆 <b>Награды за уровни</b>\n━━━━━━━━━━━━━━━━━━\n"
        for lvl in range(max(1, level - 2), min(MAX_LEVEL, level + 8) + 1):
            mark = "✅" if lvl <= level else "▫️"
            items = rewards_for(lvl)
            parts = []
            for it in items:
                if it[0] == "money":
                    parts.append("💰 " + logic.money(it[1]))
                elif it[0] == "xp":
                    parts.append("⭐ " + str(it[1]) + " XP")
                elif it[0] == "item":
                    parts.append("📦 " + it[2])
                elif it[0] == "bonus":
                    parts.append("💎 " + str(it[1]) + " ₽")
                elif it[0] == "car":
                    parts.append("🚗 " + it[2])
            body += (mark + " <b>Ур. " + str(lvl) + "</b> — " + ", ".join(parts) + "\n")
        kb = types.InlineKeyboardMarkup()
        kb.add(btn("‹ RAPTOR PASS", "pass"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)
