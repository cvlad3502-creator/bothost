"""Вторая валюта — кристаллы «Амура».

Кристаллы не покупаются за рубли: их дают редкие находки, арена,
финалы цепочек и события. Тратятся на редкие вещи и ускорения.
"""
import time

from telebot import types

import config
import logic
import rare

STORE = {
    "crystal_hat": {"name": "Шапка «Морозко»", "price": 120, "item": "rare_hat"},
    "crystal_gloves": {"name": "Перчатки «Ледокол»", "price": 90, "item": "rare_gloves"},
    "crystal_boots": {"name": "Унты «Тайга»", "price": 180, "item": "rare_boots"},
    "crystal_aura": {"name": "Пуховик «Северное сияние»", "price": 420, "item": "rare_aura"},
    "crystal_fuel": {"name": "Канистра топлива (20 л)", "price": 40, "item": None},
    "crystal_xp": {"name": "Пакет опыта ×3", "price": 60, "item": None},
}


def balance(db, uid):
    row = db.conn.execute(
        "SELECT crystals FROM players WHERE user_id = ?", (uid,)).fetchone()
    return int(row[0]) if row else 0


def give(db, uid, amount, reason):
    if amount <= 0:
        return
    db.conn.execute("UPDATE players SET crystals = crystals + ? WHERE user_id = ?",
                    (amount, uid))
    db.conn.execute(
        "INSERT INTO crystals_log (user_id, amount, reason, at) VALUES (?, ?, ?, ?)",
        (uid, amount, reason, int(time.time())))
    db.conn.commit()


def take(db, uid, amount):
    if balance(db, uid) < amount:
        return False
    db.conn.execute("UPDATE players SET crystals = crystals - ? WHERE user_id = ?",
                    (amount, uid))
    db.conn.execute(
        "INSERT INTO crystals_log (user_id, amount, reason, at) VALUES (?, ?, ?, ?)",
        (uid, -amount, "покупка на кристаллы", int(time.time())))
    db.conn.commit()
    return True


def register_crystals(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        bal = balance(db, p["user_id"])
        body = (head + "💎 <b>КРИСТАЛЛЫ АМУРА</b>\n━━━━━━━━━━━━━━━━━━\n"
                "За них нельзя заплатить рублями — только получить в игре.\n"
                "У тебя: <b>" + str(bal) + " 💎</b>\n\n"
                "<i>Где взять: арена, финалы цепочек, зимние события, находки.</i>\n\n")
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key, spec in STORE.items():
            own = rare.RARE.get(spec["item"]) if spec["item"] else None
            mark = " · есть" if own and db.own_clothes(p["user_id"], spec["item"]) else ""
            body += ("▫️ " + spec["name"] + " — <b>" + str(spec["price"]) + " 💎</b>"
                     + mark + "\n")
            kb.add(btn("Купить · " + spec["name"][:24], "crystal_buy:" + key))
        kb.add(btn("📜 История", "crystal_log"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "crystals")
    def cb_crystals(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "crystal_log")
    def cb_log(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rows = db.conn.execute(
            "SELECT amount, reason, at FROM crystals_log WHERE user_id = ? "
            "ORDER BY id DESC LIMIT 10", (p["user_id"],)).fetchall()
        lines = ["📜 <b>Кристаллы: история</b>", "━━━━━━━━━━━━━━━━━━"]
        for r in rows:
            sign = "+" if r["amount"] > 0 else ""
            lines.append(f"{sign}{r['amount']} 💎 · {r['reason']} · "
                         + logic.dv_stamp(r["at"])[:5])
        if not rows:
            lines.append("Пока пусто.")
        kb = types.InlineKeyboardMarkup().add(btn("‹ Назад", "crystals"))
        send_or_edit(c, "\n".join(lines), kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("crystal_buy:"))
    def cb_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        spec = STORE.get(key)
        if not spec:
            return bot.answer_callback_query(c.id)
        if not take(db, p["user_id"], spec["price"]):
            return bot.answer_callback_query(
                c.id, "Не хватает кристаллов", show_alert=True)
        if spec["item"]:
            db.add_clothes(p["user_id"], spec["item"],
                           rare.RARE[spec["item"]]["slot"])
        elif key == "crystal_xp":
            db.add_xp(p["user_id"], 1200)
        elif key == "crystal_fuel":
            db.set_counter(p["user_id"], "fuel_can", db.counter(p["user_id"], "fuel_can") + 1)
        bot.answer_callback_query(c.id, "Куплено", show_alert=True)
        screen(c, db.get_player(p["user_id"]),
               "💎 <b>" + spec["name"] + "</b> — твоё")
