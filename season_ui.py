"""Экран «Сезон»: время года, событие месяца с прогрессом и наградой.

Данные недели держит store.py (колонки *_week), календарь — season.py.
"""
import time

from telebot import types

import config
import logic
import season as sn


def register_season(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def week_rollover(p):
        wk = sn.week_key()
        if int(p.get("week_no") or 0) != wk:
            db.reset_week(p["user_id"], wk)
            db.conn.commit()
            return db.get_player(p["user_id"])
        return p

    def screen(c, p, notice=None):
        p = week_rollover(p)
        head = (notice + "\n\n") if notice else ""
        s = sn.season()
        ev = sn.event()
        prog = sn.event_progress(p, ev)
        goal = ev["target"]
        done = sn.event_done(p, ev)
        bar_fill = min(10, int(10 * prog / goal))
        bar = "▰" * bar_fill + "▱" * (10 - bar_fill)
        opens = int(float(p.get("week_earned") or 0))

        body = (head + s["emoji"] + " <b>" + s["name"] + " на Дальнем Востоке</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "<i>" + s["work"] + "</i>\n"
                "Работа в сезон: <b>+" + str(round(s["bonus"] * 100)) + "%</b> к смене\n"
                "Топливо: <b>+" + str(round(s["fuel"] * 100)) + "%</b>\n\n"
                + ev["emoji"] + " <b>Событие месяца: " + ev["name"] + "</b>\n"
                "Задание: " + ev["goal"] + "\n"
                + bar + "  <b>" + str(min(prog, goal)) + "/" + str(goal) + "</b>\n"
                "Награда: <b>" + logic.money(ev["reward"]["money"]) + "</b> и "
                + str(ev["reward"]["xp"]) + " XP\n\n"
                "📈 За неделю: доход <b>" + logic.money(opens) + "</b> · "
                + str(p.get("shifts_week") or 0) + " смен")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if done:
            kb.add(btn("✅ Награду получена", "season_claim"))
        elif prog >= goal:
            kb.add(btn("🎁 Забрать награду", "season_claim"))
        else:
            kb.add(btn("🏆 Рейтинги недели", "leaders"))
        kb.add(btn("⚠️ До смены наград: " + str(int(sn.week_left() // 86400)) + " дн.", "season"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "season")
    def cb_season(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "season_claim")
    def cb_claim(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        p = week_rollover(p)
        ev = sn.event()
        if sn.event_done(p, ev):
            return bot.answer_callback_query(c.id, "Награда уже получена", show_alert=True)
        if sn.event_progress(p, ev) < ev["target"]:
            return bot.answer_callback_query(c.id, "Задание ещё не выполнено", show_alert=True)
        db.add_money(p["user_id"], ev["reward"]["money"], "событие месяца")
        db.add_xp(p["user_id"], ev["reward"]["xp"])
        db.conn.execute(
            "UPDATE players SET event_month = ?, event_month_key = ? WHERE user_id = ?",
            (time.gmtime().tm_mon, ev["key"], p["user_id"]))
        db.conn.commit()
        bot.answer_callback_query(
            c.id, "Начислено " + logic.money(ev["reward"]["money"]), show_alert=True)
        screen(c, db.get_player(p["user_id"]))
