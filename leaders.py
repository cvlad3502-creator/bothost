"""Недельные рейтинги: доход, опыт, арена, сделки.

Считаются по колонкам *_week в таблице players, которые пишет store.py.
Рейтинг листается кнопками и не грузит длинную простыню сразу.
"""

from telebot import types

import logic
import season as sn
import config

BOARDS = [
    ("earned", "💰 Доход", "week_earned"),
    ("xp", "📊 Опыт", "xp_week"),
    ("arena", "⚔️ Арена", "arena_week"),
    ("trade", "🤝 Сделки", "trades_week"),
]
PAGE = 7


def register_leaders(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def board_body(p, key, page):
        spec = next((b for b in BOARDS if b[0] == key), BOARDS[0])
        rows = db.top_week(spec[2], limit=50)
        me = p["user_id"]
        my_rank = None
        for i, r in enumerate(rows, 1):
            if r["user_id"] == me:
                my_rank = i
                break
        start = page * PAGE
        part = rows[start:start + PAGE]
        med = {"💰 Доход": "₽", "📊 Опыт": " XP", "⚔️ Арена": " поб.", "🤝 Сделки": " шт."}
        head = (spec[1] + " · до конца недели "
                + str(int(sn.week_left() // 86400)) + " дн.\n"
                "━━━━━━━━━━━━━━━━━━\n")
        if not part:
            return head + "<i>Пока пусто — заработай первым.</i>\n"
        lines = []
        for i, r in enumerate(part, start + 1):
            mark = " › " if r["user_id"] == me else "   "
            value = r["score"]
            if spec[0] == "earned":
                value = logic.money(value)
            else:
                value = str(value) + med[spec[1]]
            lines.append(f"{mark}{i}. <b>{r['rp_name']}</b> — {value}")
        body = head + "\n".join(lines) + "\n"
        if my_rank:
            body += f"\nТы: <b>{my_rank}</b> место"
        else:
            body += "\nТы пока вне рейтинга"
        return body

    def screen(c, p, key="earned", page=0, notice=None):
        head = (notice + "\n\n") if notice else ""
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(*[btn(("✅ " if b[0] == key else "") + b[1], "lead:" + b[0] + ":0")
                 for b in BOARDS])
        nav = []
        if page > 0:
            nav.append(btn("‹", f"lead:{key}:{page - 1}"))
        nav.append(btn("•", "lead:" + key + ":" + str(page)))
        nav.append(btn("›", f"lead:{key}:{page + 1}"))
        kb.add(*nav)
        kb.row(btn("🌦 Сезон и событие", "season"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, head + "🏆 <b>РЕЙТИНГ НЕДЕЛИ</b>\n\n" + board_body(p, key, page), kb)

    @bot.callback_query_handler(func=lambda c: c.data == "leaders")
    def cb_top(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("lead:"))
    def cb_lead(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":")
        key = parts[1]
        try:
            page = int(parts[2])
        except (IndexError, ValueError):
            page = 0
        screen(c, p, key, max(0, page))
        bot.answer_callback_query(c.id)
