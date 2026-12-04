"""Кредиты в банке под проценты.

Взял сумму — вернул сумму с процентом. Просрочил — штраф и ухудшение
кредитной истории; повторная выдача станет дороже.
"""

import time

from telebot import types

import logic
import common

RATE = 0.25
LIMIT_BASE = 500_000
TERM = 7 * 86400


def limit_for(p):
    cap = LIMIT_BASE + (p["balance"] // 2)
    return min(20_000_000, cap)


def register_loans(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        loan = db.loan_of(p["user_id"])
        head = (notice + "\n\n") if notice else ""
        body = head + "🏦 <b>КРЕДИТ</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=1)
        if loan:
            left = max(0, loan["due"] - int(time.time()))
            body += ("Долг: <b>" + logic.money(loan["left"]) + "</b>\n"
                     "До возврата: <b>" + logic.human_time(left) + "</b>\n"
                     "Ставка: " + str(int(RATE * 100)) + "%\n")
            for amount in (50_000, 200_000, 1_000_000):
                if amount <= loan["left"]:
                    kb.add(btn("💵 Вернуть " + logic.money(amount),
                               "loan_pay:" + str(amount)))
            kb.add(btn("💵 Вернуть всё · " + logic.money(loan["left"]), "loan_pay:all"))
        else:
            cap = limit_for(p)
            body += ("Доступно: <b>" + logic.money(cap) + "</b>\n"
                     "Ставка: " + str(int(RATE * 100)) + "% · срок 7 дней\n\n"
                     "<i>Просрочишь — штраф "
                     + str(int(RATE * 60)) + "% и банк закроет доступ на год.</i>\n")
            for amount in (50_000, 200_000, 1_000_000):
                if amount <= cap:
                    kb.add(btn("💰 Взять " + logic.money(amount),
                               "loan_take:" + str(amount)))
        kb.add(btn("‹ Банк", "bank"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "loan")
    def cb_loan(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("loan_take:"))
    def cb_take(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        amount = int(c.data.split(":", 1)[1])
        if db.loan_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Сначала закрой старый долг", show_alert=True)
        if amount > limit_for(p):
            return bot.answer_callback_query(c.id, "Это выше лимита", show_alert=True)
        check = db.counter(p["user_id"], "loan_ban_until")
        if check > int(time.time()):
            return bot.answer_callback_query(
                c.id, "Банк не доверяет после просрочки", show_alert=True)
        debt = int(amount * (1 + RATE))
        db.add_money(p["user_id"], amount, "кредит")
        db.loan_take(p["user_id"], amount, debt, int(time.time()) + TERM)
        screen(c, db.get_player(p["user_id"]),
               "✅ Выдано " + logic.money(amount) + ". Вернуть: " + logic.money(debt))
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("loan_pay:"))
    def cb_pay(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        loan = db.loan_of(p["user_id"])
        if not loan:
            return bot.answer_callback_query(c.id, "Долгов нет", show_alert=True)
        raw = c.data.split(":", 1)[1]
        amount = loan["left"] if raw == "all" else int(raw)
        amount = min(amount, loan["left"], p["balance"])
        if amount <= 0:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(p["user_id"], -amount, "выплата кредита")
        db.loan_pay(p["user_id"], amount)
        db.add_xp(p["user_id"], 5)
        note = ("✅ Долг закрыт." if not db.loan_of(p["user_id"])
                else "Оплачено " + logic.money(amount))
        screen(c, db.get_player(p["user_id"]), note)
        bot.answer_callback_query(c.id)
