"""Выручка: суточные поступления от бизнесов и купленных магазинов.

Каждый день владения приносит фиксированную сумму. Все поступления
пишутся в журнал денег одной причиной «выручка · название», из него
и строится нумерованный список: 1. 15 000 000 ₽ · 2. 400 000 000 ₽ ...
"""

import time

from telebot import types

import config
import logic

REASON = "выручка · "
MAX_DAYS = 7


def business_daily(db, user_id, kind):
    """Сколько приносит бизнес в сутки с учётом улучшений."""
    spec = config.BUSINESSES.get(kind) or {}
    bonus = 0.0
    for up, up_spec in config.BIZ_UPGRADES.items():
        lvl = db.counter(user_id, "up_" + kind + "_" + up)
        lvl = min(lvl, len(up_spec["levels"]) - 1)
        bonus += up_spec["bonus"][lvl]
    return int(spec.get("income", 0) * (1 + bonus))


def shop_daily(db, user_id, key):
    """Сколько приносит купленный магазин в сутки с учётом улучшений."""
    price = config.SHOP_PRICE.get(key, 0)
    bonus = 0.0
    for up, up_spec in config.SHOP_UPGRADES.items():
        lvl = db.counter(user_id, "shopup_" + key + "_" + up)
        lvl = min(lvl, len(up_spec["levels"]) - 1)
        bonus += up_spec["bonus"][lvl]
    return int(price * config.SHOP_INCOME * (1 + bonus))


def accrue(db, user_id, now=None):
    """Начисляет выручку за прошедшие сутки. Возвращает список начислений."""
    now = now or int(time.time())
    got = []
    for biz in db.businesses_of(user_id):
        kind = biz["kind"]
        spec = config.BUSINESSES.get(kind)
        if not spec:
            continue
        last = biz.get("last_payout") or biz.get("bought_at") or now
        days = (now - last) // 86400
        if days <= 0:
            continue
        days = min(days, MAX_DAYS)
        amount = business_daily(db, user_id, kind) * days
        db.add_money(user_id, amount, REASON + spec["name"], now)
        db.set_business_payout(user_id, kind, (biz.get("city") or ""), last + days * 86400)
        got.append((spec["name"], amount, days))
    for key in db.shops_of(user_id):
        info = config.SHOPINFO.get(key) or {}
        last = db.counter(user_id, "shop_paid_" + key)
        if not last:
            continue
        days = (now - last) // 86400
        if days <= 0:
            continue
        days = min(days, MAX_DAYS)
        amount = shop_daily(db, user_id, key) * days
        if amount <= 0:
            continue
        db.add_money(user_id, amount, REASON + info.get("name", key), now)
        db.set_counter(user_id, "shop_paid_" + key, last + days * 86400)
        got.append((info.get("name", key), amount, days))
    return got


def journal(db, user_id, limit=15):
    """Последние поступления: [{'amount','reason','at'}]."""
    return db.ledger_recent(user_id, REASON, limit)


def register_revenue(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def daily_lines(user_id):
        lines = []
        for biz in db.businesses_of(user_id):
            spec = config.BUSINESSES.get(biz["kind"])
            if not spec:
                continue
            lines.append(
                spec["emoji"] + " " + spec["name"] + " — <b>"
                + logic.money(business_daily(db, user_id, biz["kind"])) + "</b>/сутки"
            )
        for key in db.shops_of(user_id):
            info = config.SHOPINFO.get(key) or {}
            lines.append(
                info.get("emoji", "🏢") + " " + info.get("name", key) + " — <b>"
                + logic.money(shop_daily(db, user_id, key)) + "</b>/сутки"
            )
        return lines

    def screen(c, p, notice=None):
        uid = p["user_id"]
        rows = journal(db, uid, 15)
        daily = daily_lines(uid)
        head = (notice + "\n\n") if notice else ""
        body = head + "💰 <b>ВЫРУЧКА</b>\n━━━━━━━━━━━━━━━━━━\n"
        if daily:
            body += "📈 <b>Приносит в сутки:</b>\n" + "\n".join(daily) + "\n\n"
        if rows:
            body += "🧾 <b>Поступления:</b>\n"
            for i, r in enumerate(rows, 1):
                label = r["reason"][len(REASON):] if r["reason"].startswith(REASON) else r["reason"]
                when = time.strftime("%d.%m %H:%M", time.localtime(r["at"]))
                body += (
                    str(i) + ". <b>" + logic.money(r["amount"]) + "</b> · "
                    + label + " · <i>" + when + "</i>\n"
                )
        else:
            body += ("Пока поступлений не было. Купи бизнес или магазин — "
                     "выручка начнёт капать каждый день.")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if daily:
            kb.add(btn("⬇️ Собрать выручку", "revenue_collect"))
        kb.add(btn("🏢 Магазины", "shop"), btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "revenue")
    def cb_revenue(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        got = accrue(db, p["user_id"])
        notice = None
        if got:
            total = sum(g[1] for g in got)
            notice = "💵 Начислено за сутки: <b>" + logic.money(total) + "</b>"
        screen(c, db.get_player(p["user_id"]), notice)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "revenue_collect")
    def cb_collect(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        got = accrue(db, p["user_id"])
        notice = ("💵 Собрано: <b>" + logic.money(sum(g[1] for g in got)) + "</b>"
                  if got else "Новых поступлений пока нет — сутки ещё не прошли.")
        screen(c, db.get_player(p["user_id"]), notice)
        bot.answer_callback_query(c.id)
