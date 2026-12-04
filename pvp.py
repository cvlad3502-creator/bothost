"""PvP между игроками: дуэль в казино и рулетка на призовой банк.

Оба игрока должны поставить одинаковую сумму. Второй участник получает
приглашение, принимает — исход решает случай, банк уходит победителю.
"""

import random
import time

from telebot import types

import logic
import common

PVP = {}
PVP_TTL = 10 * 60
MIN_BET = 10_000


def register_pvp(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def expire():
        now = int(time.time())
        for pid in list(PVP):
            if PVP[pid]["status"] == "wait" and now - PVP[pid]["at"] > PVP_TTL:
                PVP[pid]["status"] = "expired"

    def screen(c, p, notice=None):
        expire()
        uid = p["user_id"]
        head = (notice + "\n\n") if notice else ""
        mine = [v for v in PVP.values() if v["host"] == uid and v["status"] == "wait"]
        incoming = [v for v in PVP.values() if v["guest"] == uid and v["status"] == "wait"]
        body = head + "⚔️ <b>СТАВКИ С ИГРОКАМИ</b>\n━━━━━━━━━━━━━━━━━━\n"
        body += ("Дуэль и рулетка между людьми. Оба ставят одинаково, "
                 "победитель забирает банк.\n\n")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if incoming:
            body += "📥 <b>Тебя вызывают:</b>\n"
            for v in incoming:
                kb.add(btn("📥 " + v["mode_name"] + " · " + logic.money(v["bet"]),
                           "pvp_view:" + v["id"]))
        if mine:
            body += "📤 <b>Твои вызовы:</b>\n"
            for v in mine:
                kb.add(btn("📤 ждём ответа · " + logic.money(v["bet"]),
                           "pvp_view:" + v["id"]))
        kb.add(btn("⚔️ Дуэль", "pvp_new:duel"))
        kb.add(btn("🎡 Рулетка на двоих", "pvp_new:roulette"))
        kb.add(btn("‹ Развлечения", "fun"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "pvp")
    def cb_pvp(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("pvp_new:"))
    def cb_new(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        mode = c.data.split(":", 1)[1]
        if p["balance"] < MIN_BET:
            return bot.answer_callback_query(
                c.id, "Нужно хотя бы " + logic.money(MIN_BET), show_alert=True)
        msg = bot.send_message(
            c.message.chat.id,
            "Кому бросить вызов? Отправь числовой ID игрока (он в паспорте).",
        )
        bot.register_next_step_handler(msg, step_target, mode)

    def step_target(message, mode):
        me = message.from_user.id
        if not db.get_player(me):
            return bot.send_message(message.chat.id, "Сначала зарегистрируйся /start.")
        raw = (message.text or "").strip().lstrip("@")
        if not raw.isdigit():
            return bot.send_message(message.chat.id, "Нужен числовой ID.")
        other = int(raw)
        if other == me or not db.get_player(other):
            return bot.send_message(message.chat.id, "Нет такого игрока.")
        msg = bot.send_message(message.chat.id, "Сумма ставки в рублях (например 50000)?")
        bot.register_next_step_handler(msg, step_bet, other, mode)

    def step_bet(message, other, mode):
        me = message.from_user.id
        raw = (message.text or "").strip().replace(" ", "").replace("₽", "")
        if not raw.isdigit():
            return bot.send_message(message.chat.id, "Нужно число.")
        bet = int(raw)
        if bet < MIN_BET:
            return bot.send_message(message.chat.id, "Минимум " + logic.money(MIN_BET))
        bal = db.get_player(me)["balance"]
        if bet > bal:
            return bot.send_message(message.chat.id, "У тебя только " + logic.money(bal))
        pid = str(int(time.time() * 1000))[-8]
        PVP[pid] = {
            "id": pid, "host": me, "guest": other, "mode": mode,
            "mode_name": "Дуэль" if mode == "duel" else "Рулетка на двоих",
            "bet": bet, "status": "wait", "at": int(time.time()),
        }
        try:
            bot.send_message(
                other,
                "⚔️ <b>Тебя вызвали на ставку</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Режим: " + PVP[pid]["mode_name"] + "\n"
                "Ставка: <b>" + logic.money(bet) + "</b>",
                reply_markup=types.InlineKeyboardMarkup().add(
                    btn("Посмотреть", "pvp_view:" + pid)),
            )
        except Exception:
            pass
        bot.send_message(message.chat.id, "Вызов отправлен.")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("pvp_view:"))
    def cb_view(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        pid = c.data.split(":", 1)[1]
        v = PVP.get(pid)
        if not v:
            return bot.answer_callback_query(c.id, "Вызов не найден", show_alert=True)
        uid = p["user_id"]
        body = (v["mode_name"] + "\n━━━━━━━━━━━━━━━━━━\n"
                "Хозяин: ID " + str(v["host"]) + "\n"
                "Соперник: ID " + str(v["guest"]) + "\n"
                "Ставка: <b>" + logic.money(v["bet"]) + "</b>\n"
                "Статус: " + {"wait": "ждём ответа", "done": "сыграно",
                              "cancelled": "отменено",
                              "expired": "истёк"}.get(v["status"], v["status"]))
        kb = types.InlineKeyboardMarkup(row_width=1)
        if v["status"] == "wait":
            if uid == v["guest"]:
                kb.add(btn("✅ Принять вызов", "pvp_join:" + pid))
                kb.add(btn("✖️ Отказаться", "pvp_decl:" + pid))
            elif uid == v["host"]:
                kb.add(btn("✖️ Отменить", "pvp_decl:" + pid))
        kb.add(btn("‹ Ставки", "pvp"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("pvp_join:"))
    def cb_join(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        pid = c.data.split(":", 1)[1]
        v = PVP.get(pid)
        if not v or v["status"] != "wait":
            return bot.answer_callback_query(c.id, "Вызов неактуален", show_alert=True)
        if v["guest"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Это не твой вызов", show_alert=True)
        bet = v["bet"]
        host = db.get_player(v["host"])
        if not host or host["balance"] < bet or p["balance"] < bet:
            v["status"] = "cancelled"
            return bot.answer_callback_query(c.id, "У кого-то не хватает денег",
                                             show_alert=True)
        db.add_money(v["host"], -bet, "ставка pvp")
        db.add_money(v["guest"], -bet, "ставка pvp")
        rnd = random.Random(int(time.time()) + v["host"] + v["guest"])
        if v["mode"] == "duel":
            host_win = rnd.random() < 0.5
        else:
            host_win = rnd.random() < 0.5
        winner = v["host"] if host_win else v["guest"]
        pot = bet * 2
        db.add_money(winner, pot, "выигрыш pvp")
        v["status"] = "done"
        db.add_xp(winner, 12)
        body = ("⚔️ <b>Итог</b>\n━━━━━━━━━━━━━━━━━━\n"
                + ("Победил хозяин ID " + str(v["host"]) if host_win
                   else "Победил соперник ID " + str(v["guest"]))
                + "\nБанк: <b>" + logic.money(pot) + "</b>")
        try:
            bot.edit_message_text(body, c.message.chat.id, c.message.message_id,
                                  reply_markup=types.InlineKeyboardMarkup().add(
                                      btn("‹ Ставки", "pvp")))
        except Exception:
            pass
        try:
            bot.send_message(v["host"], "⚔️ Итог: "
                             + ("ты победил" if host_win else "ты проиграл")
                             + ". Банк " + logic.money(pot))
        except Exception:
            pass
        bot.answer_callback_query(c.id, "Выиграл!" if not host_win else "Проиграл")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("pvp_decl:"))
    def cb_decl(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        pid = c.data.split(":", 1)[1]
        v = PVP.get(pid)
        if not v:
            return bot.answer_callback_query(c.id, "Вызов не найден", show_alert=True)
        if p["user_id"] not in (v["host"], v["guest"]):
            return bot.answer_callback_query(c.id, "Не твой вызов", show_alert=True)
        v["status"] = "cancelled"
        try:
            bot.edit_message_text("❌ Вызов отменён.", c.message.chat.id,
                                  c.message.message_id,
                                  reply_markup=types.InlineKeyboardMarkup().add(
                                      btn("‹ Ставки", "pvp")))
        except Exception:
            pass
        bot.answer_callback_query(c.id)
