"""Раптор Донат: витрина доната, баланс в рублях и разделы.

Пользователь видит свой баланс доната, статус и разделы витрины.
Пополнение — перевод на аккаунт команды; администратор начисляет вручную
зачисляет администратор.

Наборы выдаются за донат-баланс: деньги, техника, машины, одежда,
аренда жилья, XP и услуги. Всё, что не имеет прямой механики в игре
(военный билет, права, Deagle, RAPTOR PASS), выдаётся как запись
в инвентаре и отражается в паспорте.
"""

import time

from telebot import types

import config
import logic

PAY_HANDLE = "@cusyhe"
STATUSES = [
    (0, "нет"),
    (500, "🥉 Бронза"),
    (2_000, "🥈 Серебро"),
    (5_000, "🥇 Золото"),
    (15_000, "💎 Алмаз"),
    (50_000, "👑 Легенда"),
]

SECTIONS = {
    "sets": ("Наборы", "🛍"),
    "currency": ("Валюта", "💵"),
    "other": ("Прочее", "📦"),
    "services": ("Услуги", "🔶"),
    "custom": ("Кастом", "🛠"),
    "accounts": ("Аккаунты", "💎"),
}

SECTION_DESC = {
    "sets": "Готовые наборы: деньги, техника, машины, одежда и услуги.",
    "currency": "Пакеты игровой валюты на любой вкус.",
    "other": "Всё, что не вошло в другие разделы.",
    "services": "Услуги: ускорения, снятие ограничений, помощь.",
    "custom": "Индивидуальные заказы под тебя.",
    "accounts": "Аккаунты и статусы.",
}

# ------------------------------------------------- товары разделов ------
# У каждого товара: id, цена, эмодзи и действие при выдаче.
DON_PRODUCTS = {
    "currency": [
        {"key": "cash_1m", "name": "1 000 000 игровых рублей", "price": 149,
         "emoji": "💰", "items": [("money", 1_000_000, "игровые рубли")]},
        {"key": "cash_5m", "name": "5 000 000 игровых рублей", "price": 659,
         "emoji": "💰", "items": [("money", 5_000_000, "игровые рубли")]},
        {"key": "cash_10m", "name": "10 000 000 игровых рублей", "price": 1_299,
         "emoji": "💰", "items": [("money", 10_000_000, "игровые рубли")]},
    ],
    "other": [
        {"key": "military", "name": "Военный билет", "price": 199, "emoji": "📄",
         "items": [("doc", "military", "Военный билет")]},
        {"key": "weapon_license", "name": "Лицензия на оружие", "price": 190, "emoji": "📄",
         "items": [("doc", "weapon", "Лицензия на оружие")]},
        {"key": "rights_b", "name": "Водительские права «B»", "price": 99, "emoji": "📄",
         "items": [("doc", "rights_b", "Водительские права категории B")]},
        {"key": "diploma", "name": "Диплом любого образования", "price": 199, "emoji": "📄",
         "items": [("doc", "diploma", "Диплом")]},
        {"key": "medcard", "name": "Медицинская карта", "price": 99, "emoji": "📄",
         "items": [("doc", "medcard", "Медицинская карта")]},
        {"key": "level", "name": "+1 уровень", "price": 59, "emoji": "⭐",
         "items": [("level", 1, "уровень")]},
        {"key": "family", "name": "Своя семья", "price": 99, "emoji": "👨‍👩‍👧",
         "items": [("family", 0, "Своя семья")]},
    ],
    "custom": [
        {"key": "sim", "name": "Кастомная SIM-карта", "price": 299, "emoji": "📶",
         "items": [("custom_sim", 0, "Кастомная SIM-карта")]},
        {"key": "car", "name": "Кастомная машина", "price": 999, "emoji": "🚗",
         "items": [("custom_car", 0, "Кастомная машина")]},
        {"key": "things", "name": "Кастомные вещи", "price": 999, "emoji": "👕",
         "items": [("custom_things", 0, "Кастомные вещи")]},
        {"key": "goscar", "name": "Эксклюзивные госномера", "price": 399, "emoji": "🔢",
         "items": [("custom_number", 0, "Эксклюзивные госномера")]},
    ],
    "accounts": [
        {"key": "vip", "name": "VIP аккаунт · 30 дней", "price": 199, "emoji": "⏳",
         "items": [("sub", "vip", 30)]},
        {"key": "premium", "name": "Premium аккаунт · 30 дней", "price": 299, "emoji": "⭐",
         "items": [("sub", "premium", 30)]},
        {"key": "pass", "name": "RAPTOR PASS · Premium (×3)", "price": 299, "emoji": "🎟",
         "items": [("sub", "calibr", 30)]},
        {"key": "platinum", "name": "Platinum аккаунт · 30 дней", "price": 499, "emoji": "💎",
         "items": [("sub", "platinum", 30)]},
    ],
}


def find_product(key):
    for rows in DON_PRODUCTS.values():
        for prod in rows:
            if prod["key"] == key:
                return prod
    return None


# ключи для выдачи (technique/машины/одежда), rent_days — аренда квартиры
DON_SETS = {
    "novice": {
        "name": "Набор новичка",
        "price": 149,
        "emoji": "🎁",
        "items": [
            ("money", 250_000, "игровые рубли"),
            ("tech", "tech_galaxy_a54", "Samsung Galaxy A54"),
            ("tech", "tech_sim_tbank", "SIM-карта"),
            ("food", "burger", 3, "бургеры"),
            ("food", "pizza", 2, "пиццы"),
            ("rent", 3, "аренда квартиры на 3 дня"),
            ("cloth", "hood_bunker", "Футболка «Бункер»"),
            ("xp", 2_500, "XP"),
        ],
    },
    "advanced": {
        "name": "Набор продвинутый",
        "price": 399,
        "emoji": "🎁",
        "items": [
            ("money", 650_000, "игровые рубли"),
            ("tech", "tech_iphone_15pro", "iPhone 15 Pro"),
            ("car", "c_car_low_1_ваз_2107", "ВАЗ-2107 в гараж"),
            ("doc", "military", "Военный билет и лицензия на оружие"),
            ("rent", 14, "аренда квартиры на 14 дней"),
            ("xp", 10_000, "XP"),
            ("bank", 200_000, "на банковский счёт"),
        ],
    },
    "millionaire": {
        "name": "Набор миллионер",
        "price": 899,
        "emoji": "🎁",
        "items": [
            ("money", 3_000_000, "игровые рубли"),
            ("tech", "tech_iphone_18pm", "iPhone 18 Pro Max"),
            ("car", "c_car_mid_1_toyota_camry_xv40", "Toyota Camry XV70 в гараж"),
            ("rent", 30, "аренда квартиры на 30 дней"),
            ("bank", 1_000_000, "на банковский счёт"),
            ("loan_clear", 0, "погашение кредита"),
            ("doc", "military", "Военный билет и лицензия на оружие"),
            ("xp", 25_000, "XP"),
        ],
    },
    "exclusive": {
        "name": "Набор эксклюзив",
        "price": 1_499,
        "emoji": "🎁",
        "items": [
            ("money", 7_000_000, "игровые рубли"),
            ("tech", "tech_iphone_18pm", "iPhone 18 Pro Max"),
            ("car", "c_car_legend_6_bmw_m5_f90", "BMW M5 E60 в гараж"),
            ("bank", 600_000, "на банковский счёт"),
            ("loan_clear", 0, "погашение кредита"),
            ("doc", "military", "Военный билет и лицензия на оружие"),
            ("item", "deagle", "Deagle без лимита патронов на 30 дней"),
            ("xp", 40_000, "XP"),
            ("custom_number", 0, "кастомный номер из 5 или 8 цифр"),
        ],
    },
    "emperor": {
        "name": "Набор Император · FULL",
        "price": 6_000,
        "emoji": "🎁",
        "items": [
            ("money", 100_000_000, "игровые рубли"),
            ("bank", 10_000_000, "на банковский счёт"),
            ("car", "c_car_28_bugatti_chiron", "Bugatti Chiron в гараж"),
            ("tech", "tech_iphone_18pm", "iPhone 18 Pro Max"),
            ("tech", "tech_sim_tbank", "уникальная SIM"),
            ("doc", "all", "полный пакет документов"),
            ("item", "platinum", "Platinum на 30 дней"),
            ("item", "calibr_pass", "RAPTOR PASS ×3 на 30 дней"),
            ("item", "deagle", "Deagle без лимита патронов на 30 дней"),
            ("rent", 365, "аренда квартиры на 365 дней"),
            ("loan_clear", 0, "полное погашение кредита"),
            ("xp", 100_000, "XP"),
            ("wardrobe", 0, "полный гардероб"),
            ("food_set", 0, "набор еды и расходников"),
        ],
    },
}

# название услуги для инвентаря (документы, подписки)
SERVICE_ITEMS = {
    "military": "Военный билет и лицензия на оружие",
    "platinum": "Platinum на 30 дней",
    "calibr_pass": "RAPTOR PASS ×3 на 30 дней",
    "deagle": "Deagle без лимита патронов на 30 дней",
}


def status_of(balance):
    title = STATUSES[0][1]
    for threshold, name in STATUSES:
        if balance >= threshold:
            title = name
    return title


def register_donat(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def balance_of(uid):
        return db.counter(uid, "don_balance")

    def history_block(uid):
        rows = db.don_log_recent(5)
        mine = [r for r in rows if r["user_id"] == uid]
        if not mine:
            return ""
        out = "📜 <b>Последние операции:</b>\n"
        for r in mine:
            sign = "+" if r["amount"] > 0 else "−"
            out += (sign + logic.money(abs(r["amount"])) + " · "
                    + str(r["reason"])[:28] + "\n")
        return out + "\n"

    def main_screen(c, p, notice=None):
        uid = p["user_id"]
        bal = balance_of(uid)
        head = (notice + "\n\n") if notice else ""
        body = (head + "🎁 <b>Раптор Донат</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "💰 Ваш баланс: <b>" + logic.money(bal) + "</b>\n"
                "💠 Статус: <b>" + status_of(bal) + "</b>\n\n"
                + history_block(uid)
                + "▎ <i>Оплата: переведи нужную сумму " + PAY_HANDLE + ". "
                "После перевода администратор зачислит твой баланс.</i>\n\n"
                "Выберите раздел. Все цены указаны в реальных рублях и "
                "списываются только с этого баланса.\n\n")
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(btn("✨ Открыть витрину доната", "don_shop"))
        for key, (name, emoji) in SECTIONS.items():
            kb.add(btn(emoji + " " + name, "don_sec:" + key))
        kb.add(btn("🔄 Обновить баланс", "don_refresh"),
               btn("⬅️ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "donat")
    def cb_donat(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        main_screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "don_shop")
    def cb_shop(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        bal = balance_of(p["user_id"])
        body = ("✨ <b>Витрина доната</b>\n━━━━━━━━━━━━━━━━━━\n"
                "💰 Баланс: <b>" + logic.money(bal) + "</b>\n\n"
                "Выбери категорию — внутри увидишь товары и цены.\n")
        kb = types.InlineKeyboardMarkup(row_width=2)
        for key, (name, emoji) in SECTIONS.items():
            kb.add(btn(emoji + " " + name, "don_sec:" + key))
        kb.add(btn("⬅️ Назад", "donat"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("don_sec:"))
    def cb_section(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        name, emoji = SECTIONS.get(key, ("Раздел", "📦"))
        bal = balance_of(p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        if key == "sets":
            body = (emoji + " <b>Наборы</b>\n━━━━━━━━━━━━━━━━━━\n"
                    "💰 Баланс: <b>" + logic.money(bal) + "</b>\n\n"
                    "Выбери набор, чтобы увидеть состав и цену.\n")
            for k, s in DON_SETS.items():
                body += "• " + s["name"] + " — <b>" + logic.money(s["price"]) + "</b>\n"
                kb.add(btn(s["name"] + " · " + logic.money(s["price"]),
                           "don_set:" + k))
        else:
            body = (emoji + " <b>" + name + "</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n" + SECTION_DESC.get(key, "") + "\n\n"
                    "💰 Баланс: <b>" + logic.money(bal) + "</b>\n\n"
                    "Выбери товар — выдача сразу после оплаты.")
        for prod in DON_PRODUCTS.get(key, []):
            kb.add(btn(prod["emoji"] + " " + prod["name"] + " · "
                       + logic.money(prod["price"]),
                       "don_prd:" + prod["key"]))
        kb.add(btn("⬅️ Витрина", "don_shop"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    def describe_set(key):
        s = DON_SETS[key]
        lines = []
        for it in s["items"]:
            kind = it[0]
            if kind == "food":
                lines.append("🍔 " + str(it[2]) + " × " + it[3])
            elif kind == "xp":
                lines.append("⭐ +" + logic.money(it[1]) + " XP")
            elif kind == "money":
                lines.append("💰 " + logic.money(it[1]) + " игровых")
            elif kind == "car":
                car = config.CARS_SALON.get(it[1], {})
                lines.append("🚗 " + it[2] + " (" + car.get("name", it[1]) + ")")
            elif kind == "tech":
                lines.append("📱 " + it[2])
            elif kind == "cloth":
                spec = config.CLOTHES.get(it[1], {})
                lines.append("👕 " + spec.get("name", it[2]))
            elif kind == "rent":
                lines.append("🏠 " + it[2])
            elif kind == "bank":
                lines.append("🏦 +" + logic.money(it[1]) + " на счёт")
            elif kind == "loan_clear":
                lines.append("✅ " + str(it[2] if len(it) > 2 else it[1]))
            elif kind == "doc":
                lines.append("📄 " + it[2])
            elif kind == "item":
                lines.append("🔫 " + it[2])
            elif kind == "level":
                lines.append("⭐ +1 уровень")
            elif kind == "family":
                lines.append("👨‍👩‍👧 Своя семья")
            elif kind == "custom_sim":
                lines.append("📶 Кастомная SIM-карта")
            elif kind == "custom_car":
                lines.append("🚗 Кастомная машина")
            elif kind == "custom_things":
                lines.append("👕 Кастомные вещи")
            elif kind == "sub":
                lines.append("⏳ Подписка: " + str(it[1]) + " на " + str(it[2]) + " дн.")
            elif kind == "custom_number":
                lines.append("🔢 " + str(it[1]))
            elif kind == "wardrobe":
                lines.append("🎽 " + str(it[1]))
            elif kind == "food_set":
                lines.append("🎒 " + str(it[1]))
        return "\n".join(lines)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("don_set:"))
    def cb_set(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        s = DON_SETS.get(key)
        if not s:
            return bot.answer_callback_query(c.id, "Нет такого набора", show_alert=True)
        bal = balance_of(p["user_id"])
        body = (s["emoji"] + " <b>" + s["name"] + "</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "💳 Цена: <b>" + logic.money(s["price"]) + "</b>\n\n"
                "Внутри:\n" + describe_set(key) + "\n\n"
                "💰 Твой баланс: <b>" + logic.money(bal) + "</b>")
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("✅ Купить за " + logic.money(s["price"]),
                   "don_buy:" + key))
        kb.add(btn("⬅️ Наборы", "don_sec:sets"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("don_buy:"))
    def cb_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        s = DON_SETS.get(key)
        if not s:
            return bot.answer_callback_query(c.id, "Нет такого набора", show_alert=True)
        uid = p["user_id"]
        bal = balance_of(uid)
        if bal < s["price"]:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(s["price"] - bal) + " на балансе",
                show_alert=True)
        db.set_don_balance(uid, -s["price"], "покупка: " + s["name"])
        grant_set(db, uid, s["items"])
        db.set_counter(uid, "don_last_set", int(time.time()))
        main_screen(c, db.get_player(uid),
                    "🎉 <b>" + s["name"] + "</b> выдан полностью.\n"
                    "Списано: " + logic.money(s["price"]))
        bot.answer_callback_query(c.id, "Набор выдан")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("don_prd:"))
    def cb_product(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        prod = find_product(key)
        if not prod:
            return bot.answer_callback_query(c.id, "Нет такого товара", show_alert=True)
        bal = balance_of(p["user_id"])
        body = (prod["emoji"] + " <b>" + prod["name"] + "</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "💳 Цена: <b>" + logic.money(prod["price"]) + "</b>\n\n"
                "💰 Твой баланс: <b>" + logic.money(bal) + "</b>\n\n"
                "<i>Выдаётся сразу после покупки.</i>")
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("✅ Купить за " + logic.money(prod["price"]),
                   "don_prbuy:" + key))
        kb.add(btn("⬅️ К донату", "donat"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("don_prbuy:"))
    def cb_product_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        prod = find_product(key)
        if not prod:
            return bot.answer_callback_query(c.id, "Нет такого товара", show_alert=True)
        uid = p["user_id"]
        bal = balance_of(uid)
        if bal < prod["price"]:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(prod["price"] - bal) + " ₽",
                show_alert=True)
        db.set_don_balance(uid, -prod["price"], "покупка: " + prod["name"])
        grant_set(db, uid, prod["items"])
        main_screen(c, db.get_player(uid),
                    "✅ <b>" + prod["name"] + "</b> выдан.\nСписано: "
                    + logic.money(prod["price"]))
        bot.answer_callback_query(c.id, "Готово")

    @bot.callback_query_handler(func=lambda c: c.data == "don_refresh")
    def cb_refresh(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        main_screen(c, db.get_player(p["user_id"]),
                    "🔄 Баланс обновлён: <b>"
                    + logic.money(balance_of(p["user_id"])) + "</b>")
        bot.answer_callback_query(c.id, "Обновлено")


def grant_set(db, uid, items):
    """Выдаёт всё содержимое набора игроку."""
    city = (db.get_player(uid) or {}).get("city") or config.START_CITY
    now = int(time.time())
    for it in items:
        kind = it[0]
        if kind == "money":
            db.add_money(uid, int(it[1]), "донат-набор")
        elif kind == "bank":
            db.add_money(uid, int(it[1]), "донат-набор: на счёт")
        elif kind == "xp":
            db.add_xp(uid, int(it[1]))
        elif kind == "tech":
            db.add_item(uid, it[1])
        elif kind == "food":
            db.add_item(uid, it[1], int(it[2]))
        elif kind == "car":
            db.add_car(uid, it[1], now)
        elif kind == "cloth":
            spec = config.CLOTHES.get(it[1], {})
            db.add_clothes(uid, it[1], spec.get("slot", "coat"), now)
        elif kind == "rent":
            db.add_housing(uid, "studio", city, "rented", now)
            db.set_counter(uid, "rent_until_studio", now + int(it[1]) * 86400)
        elif kind == "loan_clear":
            db.loan_default(uid)
        elif kind == "doc":
            if it[1] == "all":
                for k in ("military", "license", "rights", "diploma", "medcard"):
                    db.add_item(uid, "doc_" + k)
                    db.set_counter(uid, "doc_" + k, 1)
            else:
                db.add_item(uid, "doc_" + str(it[1]))
                db.set_counter(uid, "doc_" + str(it[1]), 1)
        elif kind == "item":
            db.add_item(uid, str(it[1]))
            db.set_counter(uid, "don_" + str(it[1]), now + 30 * 86400)
            db.bump(uid, "don_services")
        elif kind == "level":
            db.add_xp(uid, 250)
        elif kind == "family":
            db.set_counter(uid, "family", 1)
        elif kind == "custom_sim":
            db.add_item(uid, "tech_sim_tbank")
            db.set_counter(uid, "custom_sim", 1)
        elif kind == "custom_car":
            db.set_counter(uid, "custom_car", 1)
        elif kind == "custom_things":
            db.set_counter(uid, "custom_things", 1)
        elif kind == "sub":
            db.set_counter(uid, "sub_" + str(it[1]), now + int(it[2]) * 86400)
            db.bump(uid, "don_services")
        elif kind == "custom_number":
            db.set_counter(uid, "custom_number_allowed", 1)
        elif kind == "wardrobe":
            for ck, spec in config.CLOTHES.items():
                db.add_clothes(uid, ck, spec.get("slot", "coat"), now)
        elif kind == "food_set":
            for fk in ("burger", "pizza", "coffee", "tea"):
                db.add_item(uid, fk, 3)
            for mk in ("vitamins", "thermos", "flashlight"):
                if mk in config.INVENTORY_ITEMS:
                    db.add_item(uid, mk, 1)


def add_balance(db, raw, amount):
    """Начисление донат-баланса: ID или ник игрока."""
    player = db.find_player(raw)
    if not player:
        return None
    db.set_don_balance(player["user_id"], int(amount),
                       "начисление администратором")
    return player
