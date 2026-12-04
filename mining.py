"""Майнинг биткоина: ферма копит BTC, курс меняется, биржа продаёт.

Технику покупают в магазине «Техника» (фермы на 6 и 12 карт).
Каждая ферма даёт хешрейт; за время в сети копится биткоин.
Курс ходит по синусоиде дня — продавать лучше на пике.
"""

import math
import random
import time

from telebot import types

import logic

RIG_HASH = {"tech_pc_rig": 60, "tech_pc_jumbo": 150}   # условные TH/s
BTC_PER_HASH_DAY = 0.000015                            # сколько BTC даёт TH/s в сутки
WALLET_CAP_DAYS = 3                                    # больше трёх суток не копится


def hash_of(db, uid):
    total = 0
    for key, h in RIG_HASH.items():
        total += db.counter(uid, "tech_" + key) * h
    return total


def rate(now=None):
    """Курс BTC в рублях. Плавает по синусоиде с суточным периодом."""
    now = now or time.time()
    day = now % 86400
    base = 4_500_000
    swing = 1 + 0.35 * math.sin(day / 86400 * 2 * math.pi)
    noise = 1 + 0.04 * math.sin(now / 600 * 2 * math.pi)
    return int(base * swing * noise)


def rate_change(now=None):
    """Насколько курс выше/ниже чем был час назад, в процентах."""
    now = now or time.time()
    a = rate(now)
    b = rate(now - 3600)
    return round((a - b) / b * 100, 1)


def mine(db, uid, now=None):
    """Считает намайненное и добавляет в кошелёк. Возвращает (BTC, часы)."""
    now = int(now or time.time())
    h = hash_of(db, uid)
    if not h:
        return 0.0, 0
    last = db.counter_at(uid, "mine_paid") or db.counter(uid, "mine_paid")
    if not last:
        db.set_counter(uid, "mine_paid", now)
        return 0.0, 0
    hours = min(24 * WALLET_CAP_DAYS, max(0, (now - last) // 3600))
    if hours <= 0:
        return 0.0, 0
    got = h * BTC_PER_HASH_DAY * hours
    # кошелёк храним в «микро-биткоинах» (1e6 = 1 BTC), чтобы счётчик был целым
    prev = db.counter(uid, "btc_micro")
    db.set_counter(uid, "btc_micro", int(prev + got * 1_000_000))
    db.bump(uid, "mine_paid", hours * 3600)
    return got, hours


def btc_of(db, uid):
    return db.counter(uid, "btc_micro") / 1_000_000


def register_mining(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        uid = p["user_id"]
        got, hours = mine(db, uid)
        h = hash_of(db, uid)
        btc = btc_of(db, uid)
        r = rate()
        change = rate_change()
        head = (notice + "\n\n") if notice else ""
        arrow = "📈" if change >= 0 else "📉"
        kb = types.InlineKeyboardMarkup(row_width=1)
        if btc > 0:
            kb.add(btn("💵 Продать всё · ≈" + logic.money(int(btc * r)), "btc_sell"))
        if not h:
            kb.add(btn("💻 Купить ферму", "tech"))
        kb.add(btn("🔄 Обновить", "mining"))
        kb.add(btn("‹ Ещё", "more"))
        send_or_edit(
            c,
            head + "⛏ <b>БИТКОИН</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🖥 Хешрейт: <b>" + str(h) + " TH/s</b>\n"
            "🪙 Кошелёк: <b>" + ("%.6f" % btc) + " BTC</b>\n"
            "     ≈ " + logic.money(int(btc * r)) + "\n"
            "💱 Курс: <b>" + logic.money(r) + "</b> " + arrow + " "
            + str(change) + "% за час\n\n"
            + ("💵 Начислено за визит: +" + ("%.6f" % got) + " BTC за "
               + str(hours) + " ч\n" if got else "")
            + "<i>Кошелёк копится до трёх суток. Продавай на пике курса.</i>",
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "mining")
    def cb_mining(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data == "btc_sell")
    def cb_sell(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        mine(db, p["user_id"])
        btc = btc_of(p["user_id"])
        if btc <= 0:
            return bot.answer_callback_query(c.id, "Нечего продавать", show_alert=True)
        r = rate()
        money = int(btc * r)
        db.set_counter(p["user_id"], "btc_micro", 0)
        db.add_money(p["user_id"], money, "продажа биткоина")
        db.bump(p["user_id"], "btc_sold")
        screen(c, db.get_player(p["user_id"]),
               "💵 Продал " + ("%.6f" % btc) + " BTC по "
               + logic.money(r) + " → <b>+" + logic.money(money) + "</b>")
