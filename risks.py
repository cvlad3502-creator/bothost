"""Беды и риски: пожар в бизнесе, поломка в дороге, кража на улице.

События случаются с шансом и только если у игрока есть чем рисковать.
Каждое можно пережить деньгами (ремонт, страховка) или потерять.
Всё пишется в журнал, чтобы игрок видел причину.
"""

import random
import time

from telebot import types

import config
import logic

FIRE_CHANCE = 0.04          # 4% в сутки на каждый бизнес
BREAKDOWN_CHANCE = 0.18     # 18% на каждую поездку на своей машине
THEFT_CHANCE = 0.05         # 5% на изношенную машину на улице

FIRE_LOSS_PCT = 0.25        # пожар забирает четверть стоимости бизнеса
THEFT_REPAIR = 12_000       # бюджет восстановления после кражи


def fire(db, uid):
    """Сгорел бизнес — часть стоимости уходит, сам бизнес остаётся.

    Возвращает строку про пожар или None.
    """
    biz = db.businesses_of(uid)
    if not biz:
        return None
    if random.random() > FIRE_CHANCE:
        return None
    item = random.choice(biz)
    spec = config.BUSINESSES.get(item["kind"]) or {}
    loss = int(spec.get("price", 0) * FIRE_LOSS_PCT)
    if loss <= 0:
        return None
    if db.counter(uid, "insure_biz_" + item["kind"]) > 0:
        db.bump(uid, "insure_biz_" + item["kind"], -1)
        return ("🔥 <b>Пожар!</b> Сгорел склад «" + spec.get("name", "бизнеса")
                + "». Страховка покрыла всё: " + logic.money(loss)
                + " сохранено.")
    db.add_money(uid, -loss, "пожар в бизнесе")
    return ("🔥 <b>Пожар!</b> В «" + spec.get("name", "бизнесе")
            + "» выгорел склад. Потери: −" + logic.money(loss) + ".")


def breakdown(db, uid, car_key):
    """Поломка в дороге. Возвращает текст или None."""
    if db.counter(uid, "insure_car_" + car_key) > 0:
        db.bump(uid, "insure_car_" + car_key, -1)
        return ("🛠 <b>Поломка!</b> Коробка захрустела на подъёме. "
                "Страховка на машину сработала — эвакуатор бесплатно.")
    if random.random() > BREAKDOWN_CHANCE:
        return None
    repair = 9_000
    db.add_money(uid, -repair, "поломка в дороге")
    db.bump(uid, "wear_" + car_key, 8)
    return ("🛠 <b>Поломка в дороге!</b> Ремонт на месте: −"
            + logic.money(repair) + ", износ +8%.")


def theft(db, uid, car_key):
    """Кража с изношенной машины. Только если она стоит на улице."""
    if db.counter(uid, "garage_" + car_key) > 0:
        return None
    wear = db.counter(uid, "wear_" + car_key)
    if wear < 40:
        return None
    if random.random() > THEFT_CHANCE:
        return None
    db.add_money(uid, -THEFT_REPAIR, "кража из машины")
    return ("🕶 <b>Кража!</b> Ночью вскрыли машину, вынесли всё из бардачка. "
            "−" + logic.money(THEFT_REPAIR) + ".")


# --------------------------------------------------------- страховка -----
INSURANCE = {
    "car": {"name": "Страховка машины", "price": 15_000,
            "desc": "Покрывает поломку в дороге и эвакуатор."},
    "biz": {"name": "Страховка бизнеса", "price": 45_000,
            "desc": "Погашает потери от пожара."},
}


def buy_insurance(db, uid, kind, car_key=None):
    """Покупает полис. Для машины — на конкретную."""
    spec = INSURANCE.get(kind)
    if not spec:
        return False, "Нет такого полиса."
    key = "insure_" + kind + ("_" + car_key if kind == "car" and car_key else
                              "_" + "all")
    db.set_counter(uid, key, 1)
    return True, spec["name"] + " оформлена."


def register_risks(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    @bot.callback_query_handler(func=lambda c: c.data == "insurance")
    def cb_insurance(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        cars = db.cars_of(p["user_id"])
        biz = db.businesses_of(p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        lines = []
        for kind, spec in INSURANCE.items():
            lines.append(spec["name"] + " — " + logic.money(spec["price"])
                         + "\n     <i>" + spec["desc"] + "</i>")
        if not cars and not biz:
            hint = "Сначала нужно, что страховать."
        elif not cars:
            hint = "Есть только бизнесы: страховка машины не нужна."
        else:
            hint = ""
            for k in cars:
                name = (config.CARS_SALON.get(k) or {}).get("name", k)
                kb.add(btn("🚗 " + name + " · " + logic.money(INSURANCE["car"]["price"]),
                           "ins_car:" + k))
        if biz:
            kb.add(btn("🏢 Бизнес · " + logic.money(INSURANCE["biz"]["price"]),
                       "ins_biz"))
        kb.add(btn("‹ Назад", "street"))
        send_or_edit(
            c,
            "🛡 <b>СТРАХОВКА</b>\n━━━━━━━━━━━━━━━━━━\n"
            + "\n\n".join(lines) + ("\n\n" + hint if hint else "")
            + "\n\n<i>Полис срабатывает один раз и сгорает.</i>",
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("ins_car:"))
    def cb_ins_car(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        price = INSURANCE["car"]["price"]
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(price), show_alert=True)
        db.add_money(p["user_id"], -price, "страховка машины")
        db.set_counter(p["user_id"], "insure_car_" + key, 1)
        bot.answer_callback_query(c.id, "Полис оформлен")
        cb_insurance(c)

    @bot.callback_query_handler(func=lambda c: c.data == "ins_biz")
    def cb_ins_biz(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        price = INSURANCE["biz"]["price"]
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(price), show_alert=True)
        db.add_money(p["user_id"], -price, "страховка бизнеса")
        for b in db.businesses_of(p["user_id"]):
            db.set_counter(p["user_id"], "insure_biz_" + b["kind"], 1)
        bot.answer_callback_query(c.id, "Полисы оформлены")
        cb_insurance(c)
