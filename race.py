"""Гонки: дуэль на три раунда.

Каждый раунд — три кнопки (старт, вираж, обгон). Скорость машины даёт
базу, выбор хода добавляет или отнимает очки. Победитель забирает банк
минус комиссия трассы.
"""

import random
import time

from telebot import types

import config
import logic
import common

FEE = 0.05
MIN_BET = 5_000
MAX_BET = 2_000_000
ROUNDS = 3
WAIT_SECONDS = 120

MOVES = {
    "start": ("🚀 Старт", 12),
    "turn": ("🌀 Вираж", 16),
    "overtake": ("⚡ Обгон", 19),
}

_OFFERS = {}
_RUNS = {}


def speed_of(db, uid):
    """Базовая скорость: лучшая машина в гараже."""
    best = 90
    for key in db.cars_of(uid):
        spec = config.CARS_SALON.get(key)
        if spec:
            best = max(best, int(spec.get("top") or 0))
    return best


def _finish(db, run, winner, loser, pot):
    fee = int(pot * FEE)
    prize = pot - fee
    db.add_money(winner, prize, "победа в гонке")
    db.add_xp(winner, 250)
    db.add_xp(loser, 60)
    db.bump(winner, "races_won", 1)
    db.bump(loser, "races_lost", 1)
    return prize, fee


def register_race(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def lobby(c, p, notice=None):
        uid = p["user_id"]
        cars = db.cars_of(uid)
        speed = speed_of(db, uid)
        head = (notice + "\n\n") if notice else ""
        body = (head + "🏁 <b>ГОНКИ</b>\n━━━━━━━━━━━━━━━━━━\n"
                "🛞 Твоя скорость: <b>" + str(speed) + " км/ч</b>\n"
                "🚗 Машин в гараже: <b>" + str(len(cars)) + "</b>\n"
                "🏆 Побед: <b>" + str(db.counter(uid, "races_won")) + "</b> · "
                "поражений: <b>" + str(db.counter(uid, "races_lost")) + "</b>\n\n"
                "Ставка: от " + logic.money(MIN_BET) + " до "
                + logic.money(MAX_BET) + ". Комиссия трассы "
                + str(int(FEE * 100)) + "%.\n"
                "<i>Три раунда, в каждом выбираешь ход.</i>")
        kb = types.InlineKeyboardMarkup(row_width=2)
        if not cars:
            body += "\n\n⚠️ Без машины на старт не выпускают."
        else:
            kb.add(btn("🎯 Вызвать соперника", "race_call"))
        kb.add(btn("📜 Вызовы", "race_list"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    def pick_car(c, p, mode, target=None, bet=None):
        cars = db.cars_of(p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key in cars:
            spec = config.CARS_SALON.get(key, {})
            kb.add(btn(spec.get("emoji", "🚗") + " " + spec.get("name", key)
                       + " · " + str(spec.get("top", "?")), "race_car:" + key))
        kb.add(btn("‹ Назад", "race"))
        send_or_edit(c, "🚗 <b>На чём едем?</b>\n━━━━━━━━━━━━━━━━━━\n"
                    "<i>Чем выше максималка, тем больше шансов.</i>", kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "race")
    def cb_race(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        lobby(c, p)

    @bot.callback_query_handler(func=lambda c: c.data == "race_call")
    def cb_call(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        msg = bot.send_message(
            c.message.chat.id,
            "🎯 Введи ID или @username соперника и ставку через пробел.\n"
            "Например: <code>8755893345 50000</code>",
            parse_mode="HTML",
            reply_markup=types.ForceReply(selective=False),
        )
        bot.register_next_step_handler(msg, _call_step, p)
        bot.answer_callback_query(c.id)

    def _call_step(m, p):
        parts = (m.text or "").split()
        if len(parts) < 2:
            return bot.send_message(m.chat.id, "Нужно два значения: соперник и ставка.")
        who = parts[0].lstrip("@")
        try:
            bet = int(parts[1].replace(" ", "").replace("₽", ""))
        except ValueError:
            return bot.send_message(m.chat.id, "Ставка должна быть числом.")
        if not (MIN_BET <= bet <= MAX_BET):
            return bot.send_message(m.chat.id, "Ставка вне лимита: "
                                    + logic.money(MIN_BET) + " … " + logic.money(MAX_BET))
        target = None
        if who.isdigit():
            target = db.get_player(int(who))
        else:
            row = db.conn.execute(
                "SELECT * FROM players WHERE lower(username) = lower(?)", (who,)
            ).fetchone()
            target = dict(row) if row else None
        if not target:
            return bot.send_message(m.chat.id, "Соперник не найден.")
        if target["user_id"] == p["user_id"]:
            return bot.send_message(m.chat.id, "С собой гоняться нельзя.")
        if p["balance"] < bet or target["balance"] < bet:
            return bot.send_message(m.chat.id, "У кого-то не хватает денег на ставку.")
        if not db.cars_of(target["user_id"]):
            return bot.send_message(m.chat.id, "У соперника нет машины.")
        oid = str(p["user_id"]) + "-" + str(target["user_id"])
        _OFFERS[oid] = {"from": p["user_id"], "to": target["user_id"],
                        "bet": bet, "at": int(time.time())}
        kb = types.InlineKeyboardMarkup().add(
            btn("✅ Принять", "race_ok:" + oid),
            btn("❌ Отказать", "race_no:" + oid),
        )
        try:
            bot.send_message(target["user_id"],
                             "🏁 <b>Вызов на гонку</b>\n━━━━━━━━━━━━━━━━━━\n"
                             + str(p.get("rp_name")) + " ставит "
                             + logic.money(bet) + ".\n<i>Принимаешь?</i>",
                             parse_mode="HTML", reply_markup=kb)
        except Exception:
            return bot.send_message(m.chat.id, "Соперник не открывал бота.")
        bot.send_message(m.chat.id, "✅ Вызов отправлен.")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("race_no:"))
    def cb_no(c):
        oid = c.data.split(":", 1)[1]
        _OFFERS.pop(oid, None)
        bot.answer_callback_query(c.id, "Отказ")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("race_ok:"))
    def cb_ok(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        oid = c.data.split(":", 1)[1]
        offer = _OFFERS.get(oid)
        if not offer or offer["to"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Вызов уже неактуален", show_alert=True)
        if int(time.time()) - offer["at"] > WAIT_SECONDS:
            _OFFERS.pop(oid, None)
            return bot.answer_callback_query(c.id, "Вызов истёк", show_alert=True)
        a, b = offer["from"], offer["to"]
        bet = offer["bet"]
        pa, pb = db.get_player(a), db.get_player(b)
        if not pa or not pb or pa["balance"] < bet or pb["balance"] < bet:
            _OFFERS.pop(oid, None)
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(a, -bet, "ставка в гонке")
        db.add_money(b, -bet, "ставка в гонке")
        _RUNS[oid] = {
            "a": a, "b": b, "bet": bet, "round": 1,
            "sa": 0, "sb": 0,
            "spa": speed_of(db, a), "spb": speed_of(db, b),
            "pick_a": None, "pick_b": None,
        }
        _OFFERS.pop(oid, None)
        for uid in (a, b):
            try:
                bot.send_message(uid, round_text(db, _RUNS[oid], uid),
                                 parse_mode="HTML", reply_markup=moves_kb(oid))
            except Exception:
                pass
        bot.answer_callback_query(c.id, "Погнали!")

    def moves_kb(oid):
        kb = types.InlineKeyboardMarkup(row_width=3)
        for key, (label, _bonus) in MOVES.items():
            kb.add(btn(label, "race_move:" + oid + ":" + key))
        return kb

    def round_text(db_, run, uid):
        me = "🟢 Ты" if uid == run["a"] else "🔵 Ты"
        opp = "🔵 Соперник" if uid == run["a"] else "🟢 Соперник"
        body = ("🏁 <b>Раунд " + str(run["round"]) + " из " + str(ROUNDS) + "</b>\n"
                "━━━━━━━━━━━━━━━━━━\n")
        body += "Очки " + me + ": <b>" + str(run["sa"] if uid == run["a"] else run["sb"]) + "</b>\n"
        body += "Очки " + opp + ": <b>" + str(run["sb"] if uid == run["a"] else run["sa"]) + "</b>\n\n"
        body += ("Скорость: " + str(run["spa"] if uid == run["a"] else run["spb"])
                 + " км/ч против " + str(run["spb"] if uid == run["a"] else run["spa"]) + "\n\n"
                 "<i>Выбери ход.</i>")
        return body

    @bot.callback_query_handler(func=lambda c: c.data.startswith("race_move:"))
    def cb_move(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3:
            return bot.answer_callback_query(
                c.id, "Заезд завершён", show_alert=True)
        oid, move = parts[1], parts[2]
        run = _RUNS.get(oid)
        if not run:
            return bot.answer_callback_query(c.id, "Заезд завершён", show_alert=True)
        side = "a" if p["user_id"] == run["a"] else "b" if p["user_id"] == run["b"] else None
        if not side:
            return bot.answer_callback_query(c.id, "Это не твой заезд", show_alert=True)
        if run["pick_" + side]:
            return bot.answer_callback_query(c.id, "Ход уже сделан", show_alert=True)
        run["pick_" + side] = move
        bot.answer_callback_query(c.id, "Ход принят")
        try:
            send_or_edit(c, "⏳ Ход принят. Ждём соперника…",
                         types.InlineKeyboardMarkup())
        except Exception:
            pass
        if run["pick_a"] and run["pick_b"]:
            resolve(oid)

    def resolve(oid):
        run = _RUNS.get(oid)
        if not run:
            return
        bonus = lambda m: MOVES.get(m, ("", 10))[1]
        sa = run["spa"] / 6 + bonus(run["pick_a"]) + random.randint(0, 4)
        sb = run["spb"] / 6 + bonus(run["pick_b"]) + random.randint(0, 4)
        run["sa"] += int(sa)
        run["sb"] += int(sb)
        run["round"] += 1
        run["pick_a"] = run["pick_b"] = None
        if run["round"] > ROUNDS:
            finish(oid)
            return
        for uid in (run["a"], run["b"]):
            try:
                bot.send_message(uid, round_text(db, run, uid),
                                 parse_mode="HTML", reply_markup=moves_kb(oid))
            except Exception:
                pass

    def finish(oid):
        run = _RUNS.pop(oid)
        pot = run["bet"] * 2
        if run["sa"] == run["sb"]:
            db.add_money(run["a"], run["bet"], "возврат ставки")
            db.add_money(run["b"], run["bet"], "возврат ставки")
            text = ("🏁 <b>Ничья</b>\n━━━━━━━━━━━━━━━━━━\n"
                    "Очки " + str(run["sa"]) + " : " + str(run["sb"])
                    + ". Ставки возвращены.")
            for uid in (run["a"], run["b"]):
                try:
                    bot.send_message(uid, text, parse_mode="HTML")
                except Exception:
                    pass
            return
        winner, loser = ((run["a"], run["b"]) if run["sa"] > run["sb"]
                         else (run["b"], run["a"]))
        prize, fee = _finish(db, run, winner, loser, pot)
        for uid in (run["a"], run["b"]):
            won = uid == winner
            body = ("🏁 <b>" + ("Победа!" if won else "Поражение") + "</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    "Очки: " + str(run["sa"]) + " : " + str(run["sb"]) + "\n")
            body += ("💰 Выигрыш: <b>" + logic.money(prize) + "</b>\n"
                     "🏦 Комиссия трассы: " + logic.money(fee)
                     if won else "💸 Ставка ушла сопернику.")
            try:
                bot.send_message(uid, body, parse_mode="HTML")
            except Exception:
                pass

    @bot.callback_query_handler(func=lambda c: c.data == "race_list")
    def cb_list(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        mine = [(k, v) for k, v in _OFFERS.items() if v["to"] == p["user_id"]]
        if not mine:
            return bot.answer_callback_query(c.id, "Вызовов нет", show_alert=True)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for oid, off in mine:
            kb.add(btn("Ставка " + logic.money(off["bet"]) + " · принять",
                       "race_ok:" + oid))
        send_or_edit(c, "📜 <b>Вызовы</b>\n━━━━━━━━━━━━━━━━━━", kb)
        bot.answer_callback_query(c.id)
