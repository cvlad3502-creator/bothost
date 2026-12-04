"""Живая арена: бой против реального игрока из базы.

Это не бот-соперник и не дуэль по приглашению: игрок видит живых людей
рядом по уровню, вызывает одного и сразу получает исход. Победы идут
в недельный рейтинг арены.
"""

import random
import time

from telebot import types

import logic
import config
import crystals

COOLDOWN = 3 * 60
MAX_PER_DAY = 20


def register_arena(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def rivals(p, limit=6):
        rows = db.active_players(limit=40)
        me = p["user_id"]
        my_lvl = logic.level_and_progress(p["xp"])[0]
        out = []
        for r in rows:
            if r["user_id"] == me:
                continue
            lvl = logic.level_and_progress(r["xp"])[0]
            if abs(lvl - my_lvl) <= 3:
                out.append((r, lvl, abs(lvl - my_lvl)))
        out.sort(key=lambda x: x[2])
        return out[:limit]

    def power(p):
        """Сила бойца: уровень, здоровье, энергия и репутация арены."""
        lvl = logic.level_and_progress(p["xp"])[0]
        health = int(p.get("health") or 100)
        energy = int(logic.energy_now(p))
        streak = min(10, int(p.get("arena_wins") or 0) // 3)
        return lvl * 12 + health * 0.6 + energy * 0.4 + streak

    def screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        p = upd_from(c)
        left = COOLDOWN - (int(time.time()) - int(p.get("last_arena") or 0))
        body = (head + "⚔️ <b>ЖИВАЯ АРЕНА</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Соперники — реальные игроки рядом по уровню.\n"
                "Победы считаются в рейтинге недели.\n\n"
                "Твои бои: <b>" + str(p.get("arena_wins") or 0) + " побед</b> · "
                + str(p.get("arena_losses") or 0) + " поражений\n"
                "Сила: <b>" + str(int(power(p))) + "</b> · "
                "баланс: <b>" + logic.money(p["balance"]) + "</b>\n")
        if left > 0:
            body += "\n⏳ Следующий бой через " + str(int(left // 60) + 1) + " мин."
        kb = types.InlineKeyboardMarkup(row_width=1)
        vs = rivals(p)
        if not vs:
            body += "\n<i>Рядом по уровню пока никого. Заходи позже.</i>\n"
        for r, lvl, _d in vs:
            kb.add(btn("🥊 " + r["rp_name"] + " · ур. " + str(lvl)
                       + " · " + config.CITIES.get(r["city"], {}).get("name", ""),
                       "arena_vs:" + str(r["user_id"])))
        kb.add(btn("🏆 Рейтинг недели", "leaders"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "arena")
    def cb_arena(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("arena_vs:"))
    def cb_vs(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if int(time.time()) - int(p.get("last_arena") or 0) < COOLDOWN:
            return bot.answer_callback_query(c.id, "Рано, отдышись", show_alert=True)
        if int(logic.energy_now(p)) < 10:
            return bot.answer_callback_query(c.id, "Слишком мало энергии", show_alert=True)
        try:
            foe_id = int(c.data.split(":", 1)[1])
        except ValueError:
            return bot.answer_callback_query(c.id)
        foe = db.get_player(foe_id)
        if not foe or foe_id == p["user_id"]:
            return bot.answer_callback_query(c.id, "Соперник ушёл", show_alert=True)

        mine = power(p) * random.uniform(0.82, 1.18)
        theirs = power(foe) * random.uniform(0.82, 1.18)
        win = mine >= theirs
        prize = max(2_000, int(min(p["balance"], foe["balance"]) * 0.12))
        prize = min(prize, 150_000)

        db.conn.execute("UPDATE players SET last_arena = ? WHERE user_id = ?",
                        (int(time.time()), p["user_id"]))
        db.arena_record(p["user_id"], win)
        db.arena_record(foe["user_id"], not win)
        db.bump_week(p["user_id"], "arena_week", 1)
        if win:
            db.add_money(p["user_id"], prize, "арена")
            db.add_xp(p["user_id"], 60)
            crystals.give(db, p["user_id"], 2, "победа на арене")
        else:
            db.conn.execute(
                "UPDATE players SET health = MAX(20, health - 12) WHERE user_id = ?",
                (p["user_id"],))
        db.conn.commit()

        text = ("⚔️ <b>Бой с " + foe["rp_name"] + "</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                + ("🏆 Ты победил! +" + logic.money(prize) + " и +60 XP"
                   if win else "💥 Ты проиграл. −12 здоровья.")
                + "\n\nТвоя сила " + str(int(power(p)))
                + " · соперника " + str(int(power(foe))))
        try:
            bot.send_message(foe["user_id"],
                             "⚔️ Тебя вызвали на арену: " + p["rp_name"]
                             + (" — он победил." if win else " — ты победил!"))
        except Exception:
            pass
        bot.answer_callback_query(c.id)
        screen(c, db.get_player(p["user_id"]), text)
