"""
Работа: поле 5×5. Каждая клетка — символ своей работы.
Игрок нажимает символы, они исчезают. Все найдены — смена закрыта.
"""

import time

from telebot import types

import config
import logic

SHIFTS = {}


def register(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    @bot.callback_query_handler(func=lambda c: c.data.startswith("shift:"))
    def cb_shift(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        ok, reason = logic.work_check(p)
        if not ok:
            return bot.answer_callback_query(c.id, reason, show_alert=True)
        SHIFTS[c.from_user.id] = {
            "job": key,
            "board": logic.make_workboard(config.JOBS[key]["field"]),
            "picked": [],
            "at": int(time.time()),
        }
        text, kb = shift_view(c.from_user.id, btn)
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id, "Найди все символы")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("cell:"))
    def cb_cell(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        st = SHIFTS.get(c.from_user.id)
        if not st:
            return bot.answer_callback_query(c.id, "Смена уже закончилась", show_alert=True)
        idx = int(c.data.split(":", 1)[1])
        if idx in st["picked"]:
            return bot.answer_callback_query(c.id, "Эта клетка уже очищена")
        st["picked"].append(idx)
        if len(st["picked"]) < len(st["board"]):
            text, kb = shift_view(c.from_user.id, btn)
            send_or_edit(c, text, kb)
            left = len(st["board"]) - len(st["picked"])
            return bot.answer_callback_query(c.id, f"Очищено. Осталось {left}")
        return close_shift(c, p, st, bot, db, btn, send_or_edit)


def shift_view(uid, btn):
    st = SHIFTS[uid]
    job = config.JOBS[st["job"]]
    mg = config.MINIGAMES[job["field"]]
    picked = set(st["picked"])
    total = len(st["board"])
    found = len(picked)

    kb = types.InlineKeyboardMarkup()
    row = []
    for i, mark in enumerate(st["board"]):
        label = mg["done"] if i in picked else mark
        row.append(btn(label, f"cell:{i}"))
        if len(row) == 3:
            kb.row(*row)
            row = []
    if row:
        kb.row(*row)
    kb.add(btn("← Работы", "jobs"))

    bar = "▰" * found + "▱" * (total - found)
    text = (
        f"{job['emoji']} <b>{job['name']}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"{mg.get('hint', 'Найди все символы профессии')}\n\n"
        f"{bar}   {found}/{total}\n"
        f"🔍 Осталось найти: <b>{total - found}</b>\n\n"
        f"<i>Поле 3×3. Нажимай на символы, которые видишь. "
        f"Очистишь всё — смена закрыта.</i>"
    )
    return text, kb


def close_shift(c, p, st, bot, db, btn, send_or_edit):
    key = st["job"]
    job = config.JOBS[key]
    now = int(time.time())
    secs = max(1, now - st["at"])
    gross = logic.job_pay(key, p["city"])
    bonus = int(gross * config.WORK_REWARD_BONUS) if secs <= 45 else 0
    total_gross = gross + bonus
    tax = logic.salary_tax(total_gross)
    net = total_gross - tax
    energy_left = max(0, logic.energy_now(p, now) - logic.ENERGY_PER_SHIFT)

    db.add_money(p["user_id"], net, "зарплата")
    db.log_shift(p["user_id"], key, p["city"], net, now)
    db.bump_week(p["user_id"], "shifts_week", 1)
    db.add_xp(p["user_id"], config.XP_WORK)
    db.bump(p["user_id"], "shifts")
    db.touch(p["user_id"], last_work=now, energy=energy_left)
    SHIFTS.pop(c.from_user.id, None)

    bonus_line = f"\n⚡️ Быстро (меньше минуты): +{logic.money(bonus)}" if bonus else ""
    send_or_edit(
        c,
        f"✅ <b>Смена закрыта</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"💼 {job['name']}\n"
        f"⏱ {logic.human_time(secs)} на работе{bonus_line}\n\n"
        f"💰 Начислено: <b>+{logic.money(net)}</b>\n"
        f"🧾 Налог 13%: −{logic.money(tax)}\n"
        f"⚡️ Силы: {energy_left}%\n"
        f"📊 +{config.XP_WORK} XP",
        types.InlineKeyboardMarkup().add(btn("🔁 Работать снова", "shift:" + key)).add(btn("← В меню", "menu")),
    )
    bot.answer_callback_query(c.id, "Смена закрыта")
