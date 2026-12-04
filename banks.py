"""Банки: счёт, снятие наличных и переводы другим игрокам."""

import time

from telebot import types

import config
import logic

BANKS = {
    "tbank": ("Т-Банк", "🟡", "Быстрые переводы, чёрная карта."),
    "alfa": ("Альфа-Банк", "🔴", "Для тех, кто любит минимализм."),
    "sber": ("Сбербанк", "🟢", "Классика. Работает везде."),
}

_PENDING = {}


def _fmt(text):
    return text


def register_banks(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    def bank_screen(c, p, notice=None):
        bank = p.get("bank")
        name, emoji, slogan = BANKS.get(bank, ("не выбран", "🏦", "Открой счёт"))
        head = (notice + "\n\n") if notice else ""
        kb = types.InlineKeyboardMarkup(row_width=2)
        if not bank:
            for key, (nm, em, sl) in BANKS.items():
                kb.add(btn(em + " " + nm, "bank_open:" + key))
        else:
            kb.add(btn("💸 Перевести", "bank_transfer"))
            kb.add(btn("🏧 Снять наличные", "bank_withdraw"))
            kb.add(btn("📄 Переводы", "bank_log"))
            kb.add(btn("💳 Кредит", "loan"))
            kb.add(btn("📈 Вклад под 8%", "deposit"))
            kb.add(btn("🔄 Сменить банк", "bank_switch"))
        kb.add(btn("← В меню", "menu"))
        text = (
            head + "🏦 <b>Банк</b>\n━━━━━━━━━━━━━━━━━━\n"
            + emoji + " <b>" + name + "</b>\n<i>" + slogan + "</i>\n\n"
            + "💳 Счёт: <b>" + logic.money(p["balance"]) + "</b>\n"
        )
        if bank:
            text += "\n<i>Деньги всегда при тебе — счёт общий на весь кошелёк.</i>"
        else:
            text += "\nВыбери банк, чтобы переводить деньги другим."
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    def deposit_screen(c, p, notice=None):
        uid = p["user_id"]
        amount = db.counter(uid, "dep_amount")
        at = db.counter(uid, "dep_at")
        head = (notice + "\n\n") if notice else ""
        body = (head + "📈 <b>Вклад</b>\n━━━━━━━━━━━━━━━━━━\n"
                "8% в сутки, срок — до 7 дней. Забираешь в любой момент.\n\n")
        kb = types.InlineKeyboardMarkup(row_width=2)
        if amount:
            days = max(0, int(time.time()) - at) / 86400
            days = min(7, days)
            total = int(amount * (1 + 0.08 * days)) if days >= 1 else amount
            body += ("На вкладе: <b>" + logic.money(amount) + "</b>\n"
                     "Накоплено к снятию: <b>" + logic.money(total) + "</b>\n"
                     "Зачислено дней: " + str(int(days)) + " из 7\n")
            kb.add(btn("💵 Снять " + logic.money(total), "dep_take"))
        else:
            body += "Свободно: <b>" + logic.money(p["balance"]) + "</b>\n"
            offered = 0
            for amount_ in (50_000, 200_000, 1_000_000):
                if p["balance"] >= amount_:
                    kb.add(btn("Положить " + logic.money(amount_),
                               "dep_put:" + str(amount_)))
                    offered += 1
            if not offered:
                body += "\nНедостаточно денег для вклада."
        kb.add(btn("‹ Банк", "bank"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "deposit")
    def cb_deposit(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        deposit_screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("dep_put:"))
    def cb_dep_put(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        if db.counter(uid, "dep_amount"):
            return bot.answer_callback_query(c.id, "Вклад уже открыт", show_alert=True)
        tail = c.data.split(":", 1)[1]
        if not tail.isdigit():
            return bot.answer_callback_query(
                c.id, "Выбери сумму заново", show_alert=True)
        amount = int(tail)
        if p["balance"] < amount:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(uid, -amount, "открытие вклада")
        db.set_counter(uid, "dep_amount", amount)
        db.set_counter(uid, "dep_at", int(time.time()))
        deposit_screen(c, db.get_player(uid),
                       "📈 Вклад открыт: " + logic.money(amount))

    @bot.callback_query_handler(func=lambda c: c.data == "dep_take")
    def cb_dep_take(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        amount = db.counter(uid, "dep_amount")
        at = db.counter(uid, "dep_at")
        if not amount:
            return bot.answer_callback_query(c.id, "Вклада нет", show_alert=True)
        days = min(7, max(0, int(time.time()) - at) / 86400)
        total = int(amount * (1 + 0.08 * days)) if days >= 1 else amount
        db.set_counter(uid, "dep_amount", 0)
        db.set_counter(uid, "dep_at", 0)
        db.add_money(uid, total, "закрытие вклада")
        deposit_screen(c, db.get_player(uid),
                       "💵 Получено " + logic.money(total)
                       + " (вклад " + logic.money(amount) + ")")

    @bot.callback_query_handler(func=lambda c: c.data == "bank")
    def cb_bank(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        bank_screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("bank_open:"))
    def cb_bank_open(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        db.touch(p["user_id"], bank=key)
        p = db.get_player(p["user_id"])
        bank_screen(c, p, "✅ Счёт открыт: " + BANKS[key][0])

    @bot.callback_query_handler(func=lambda c: c.data == "bank_switch")
    def cb_bank_switch(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        db.touch(p["user_id"], bank=None)
        bank_screen(c, db.get_player(p["user_id"]))

    @bot.callback_query_handler(func=lambda c: c.data == "bank_withdraw")
    def cb_bank_withdraw(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if not p.get("bank"):
            return bank_screen(c, p, "Сначала выбери банк.")
        bank_screen(c, p, "💵 Наличные уже в кошельке. Счёт и наличные — один баланс.")

    @bot.callback_query_handler(func=lambda c: c.data == "bank_log")
    def cb_bank_log(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rows = db.ledger(p["user_id"], 10)
        body = "\n".join(
            ("+" if r["amount"] > 0 else "") + logic.money(r["amount"])
            + " · " + r["reason"] for r in rows) or "Пока пусто."
        send_or_edit(c, "📄 <b>Последние операции</b>\n━━━━━━━━━━━━━━━━━━\n" + body,
                     types.InlineKeyboardMarkup().add(btn("‹ Банк", "bank")))
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "bank_transfer")
    def cb_transfer(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if not p.get("bank"):
            return bank_screen(c, p, "Сначала выбери банк.")
        msg = bot.send_message(
            c.message.chat.id,
            "💸 Кому перевести?\n\nПришли номер паспорта получателя "
            "или его Telegram ID.\nНапример: <code>DV-123456</code>",
        )
        bot.register_next_step_handler(msg, _step_target, p["user_id"])

    def _step_target(m, sender_id):
        raw = (m.text or "").strip()
        target = db.find_player(raw)
        sender = db.get_player(sender_id)
        if not target:
            return bot.send_message(m.chat.id, "Получатель не найден. Перевод отменён.")
        if target["user_id"] == sender_id:
            return bot.send_message(m.chat.id, "Себе переводить смысла нет.")
        msg = bot.send_message(
            m.chat.id,
            "💰 Сколько перевести " + target["rp_name"] + "?\n"
            "В кошельке: " + logic.money(sender["balance"]),
        )
        bot.register_next_step_handler(msg, _step_amount, sender_id, target)

    def _step_amount(m, sender_id, target):
        raw = (m.text or "").strip().replace(" ", "").replace("₽", "")
        if raw.lower() in ("всё", "все", "all"):
            amount = db.get_player(sender_id)["balance"]
        else:
            try:
                amount = int(raw)
            except ValueError:
                return bot.send_message(m.chat.id, "Нужно число. Перевод отменён.")
        sender = db.get_player(sender_id)
        if amount <= 0:
            return bot.send_message(m.chat.id, "Сумма должна быть больше нуля.")
        if amount > sender["balance"]:
            return bot.send_message(m.chat.id, "Не хватает денег. Перевод отменён.")
        msg = bot.send_message(
            m.chat.id,
            "Подтверди: перевести <b>" + logic.money(amount) + "</b> игроку <b>"
            + target["rp_name"] + "</b>?\nОтправь «да», чтобы отправить.",
            parse_mode="HTML",
        )
        bot.register_next_step_handler(msg, _step_confirm, sender_id, target, amount)

    def _step_confirm(m, sender_id, target, amount):
        if (m.text or "").strip().lower() not in ("да", "yes", "y", "ок", "ok"):
            return bot.send_message(m.chat.id, "Перевод отменён.")
        sender = db.get_player(sender_id)
        target_now = db.get_player(target["user_id"])
        if not target_now:
            return bot.send_message(m.chat.id, "Получатель пропал. Отменено.")
        if sender["balance"] < amount:
            return bot.send_message(m.chat.id, "Денег уже не хватает. Отменено.")
        db.add_money(sender_id, -amount, "перевод: " + target_now["rp_name"])
        db.add_money(target_now["user_id"], amount, "перевод: " + sender["rp_name"])
        txt = ("✅ Перевод выполнен.\n\n"
               + sender["rp_name"] + " → " + target_now["rp_name"] + "\n"
               + "💸 <b>" + logic.money(amount) + "</b>")
        try:
            bot.send_message(target_now["user_id"],
                             "💸 Тебе перевёл <b>" + sender["rp_name"] + "</b>: <b>"
                             + logic.money(amount) + "</b>", parse_mode="HTML")
        except Exception:
            pass
        bot.send_message(
            m.chat.id, txt,
            reply_markup=types.InlineKeyboardMarkup().add(btn("🏦 Банк", "bank")))
