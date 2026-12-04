"""Цели и долгий прогресс после бизнеса.

Две ветки:
- goals  — путеводная цель на уровень (что делать дальше), смена после закрытия;
- mayor  — «мэр района»: вклад в город, репутация и бонус к доходу бизнеса.

Цели не блокируют игру, а показывают путь: следующая покупка, титул, город.
"""

from telebot import types

import config
import logic

GOALS = [
    {"key": "first_job", "title": "Устроиться на первую работу", "need": "career", "value": 1,
     "reward": {"money": 3_000, "xp": 40}},
    {"key": "passport", "title": "Получить паспорт", "need": "passport", "value": 1,
     "reward": {"money": 5_000, "xp": 60}},
    {"key": "housing", "title": "Снять жильё", "need": "housing", "value": 1,
     "reward": {"money": 8_000, "xp": 80}},
    {"key": "car", "title": "Купить машину", "need": "car", "value": 1,
     "reward": {"money": 20_000, "xp": 150}},
    {"key": "license", "title": "Сдать на права", "need": "license", "value": 1,
     "reward": {"money": 15_000, "xp": 120}},
    {"key": "business", "title": "Открыть бизнес", "need": "business", "value": 1,
     "reward": {"money": 60_000, "xp": 400}},
    {"key": "million", "title": "Накопить миллион", "need": "balance", "value": 1_000_000,
     "reward": {"money": 100_000, "xp": 800}},
    {"key": "org", "title": "Вступить в организацию", "need": "org", "value": 1,
     "reward": {"money": 25_000, "xp": 200}},
    {"key": "family", "title": "Создать семью", "need": "family", "value": 1,
     "reward": {"money": 40_000, "xp": 300}},
    {"key": "mayor", "title": "Стать мэром района", "need": "mayor", "value": 1,
     "reward": {"money": 500_000, "xp": 1200}},
]

MAYOR_NEED = 3_000_000
MAYOR_BONUS = 0.10


def register_goals(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def has(p, need, value):
        if need == "balance":
            return int(p["balance"]) >= value
        if need == "career":
            return bool(p.get("career") or p.get("job"))
        if need == "business":
            return bool(db.conn.execute(
                "SELECT 1 FROM businesses WHERE user_id = ? LIMIT 1",
                (p["user_id"],)).fetchone())
        if need == "mayor":
            return bool(p.get("mayor"))
        if need == "passport":
            return bool(p.get("passport_no"))
        if need == "housing":
            return bool(db.conn.execute(
                "SELECT 1 FROM housing WHERE user_id = ? LIMIT 1",
                (p["user_id"],)).fetchone())
        if need == "car":
            return bool(db.cars_of(p["user_id"]))
        if need == "license":
            return bool(db.counter(p["user_id"], "license"))
        if need == "org":
            return bool(db.org_of(p["user_id"]))
        if need == "family":
            return bool(db.family_of(p["user_id"]))
        return bool(p.get(need))

    def done_keys(p):
        raw = p.get("goals_done") or ""
        return set(x for x in raw.split(",") if x)

    def next_goal(p):
        done = done_keys(p)
        for g in GOALS:
            if g["key"] not in done:
                return g
        return None

    def screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        g = next_goal(p)
        done = done_keys(p)
        body = (head + "🎯 <b>ЦЕЛИ</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Прогресс не заканчивается на бизнесе: дальше город, титулы и власть.\n\n")
        if g:
            ok = has(p, g["need"], g["value"])
            body += ("Следующая цель:\n<b>" + g["title"] + "</b>\n"
                     "Награда: <b>" + logic.money(g["reward"]["money"]) + "</b> и "
                     + str(g["reward"]["xp"]) + " XP\n"
                     + ("✅ Готово — забирай." if ok else "⏳ Пока не выполнено.") + "\n")
        else:
            body += "Все цели пройдены. Ты — легенда Дальнего Востока.\n"
        body += "\nВыполнено: <b>" + str(len(done)) + "/" + str(len(GOALS)) + "</b>\n\n"

        contrib = int(p.get("city_fund") or 0)
        body += ("🏛 <b>Мэр района</b>\n"
                 "Вклад в город: <b>" + logic.money(contrib) + "</b> из "
                 + logic.money(MAYOR_NEED) + "\n"
                 "Бонус к доходу бизнеса при титуле: <b>+" + str(int(MAYOR_BONUS * 100)) + "%</b>")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if g and has(p, g["need"], g["value"]):
            kb.add(btn("🎁 Забрать награду", "goal_take"))
        kb.add(btn("🏛 Внести в фонд города 100 000 ₽", "goal_fund"))
        kb.add(btn("🗺 Что дальше в городах", "cities"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "goals")
    def cb_goals(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "goal_take")
    def cb_take(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        g = next_goal(p)
        if not g or not has(p, g["need"], g["value"]):
            return bot.answer_callback_query(c.id, "Цель ещё не закрыта", show_alert=True)
        raw = p.get("goals_done") or ""
        done = [x for x in raw.split(",") if x] + [g["key"]]
        db.conn.execute("UPDATE players SET goals_done = ? WHERE user_id = ?",
                        (",".join(done), p["user_id"]))
        db.add_money(p["user_id"], g["reward"]["money"], "цель: " + g["key"])
        db.add_xp(p["user_id"], g["reward"]["xp"])
        db.conn.commit()
        bot.answer_callback_query(c.id, "Награда получена", show_alert=True)
        screen(c, db.get_player(p["user_id"]))

    @bot.callback_query_handler(func=lambda c: c.data == "goal_fund")
    def cb_fund(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if p["balance"] < 100_000:
            return bot.answer_callback_query(c.id, "Нужно 100 000 ₽", show_alert=True)
        db.add_money(p["user_id"], -100_000, "взнос в фонд города")
        db.conn.execute("UPDATE players SET city_fund = COALESCE(city_fund, 0) + 100000 "
                        "WHERE user_id = ?", (p["user_id"],))
        fund = db.conn.execute("SELECT city_fund FROM players WHERE user_id = ?",
                               (p["user_id"],)).fetchone()[0]
        if fund >= MAYOR_NEED:
            db.conn.execute("UPDATE players SET mayor = 1 WHERE user_id = ?",
                            (p["user_id"],))
            db.conn.commit()
            bot.answer_callback_query(c.id, "Ты стал мэром района!", show_alert=True)
        else:
            db.conn.commit()
            bot.answer_callback_query(
                c.id, "Внесено. Осталось " + logic.money(MAYOR_NEED - fund), show_alert=True)
        screen(c, db.get_player(p["user_id"]))
