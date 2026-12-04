"""Достижения и статусы в паспорте."""

import time

from telebot import types

import logic
import common

ACHIEVEMENTS = {
    "first_shift": {"name": "Первая смена", "desc": "Отработать первую смену",
                    "money": 5_000, "xp": 50},
    "rich_1m": {"name": "Миллион", "desc": "Накопить 1 000 000 ₽",
                "money": 50_000, "xp": 400},
    "cars_3": {"name": "Свой гараж", "desc": "Три машины в гараже",
               "money": 30_000, "xp": 250},
    "biz_1": {"name": "Дело", "desc": "Купить первый бизнес",
              "money": 40_000, "xp": 300},
    "shop_1": {"name": "Владелец", "desc": "Выкупить магазин",
               "money": 60_000, "xp": 350},
    "set_snow": {"name": "Город снега", "desc": "Собрать коллекцию редких вещей",
                 "money": 80_000, "xp": 500, "item": True},
    "pvp_win": {"name": "Победитель ставки", "desc": "Выиграть PvP-ставку",
                "money": 15_000, "xp": 150},
    "route_all": {"name": "Край земли", "desc": "Пройти весь путь по Дальнему Востоку",
                  "money": 100_000, "xp": 700},
    "loan_paid": {"name": "Чистая репутация", "desc": "Полностью закрыть кредит",
                  "money": 25_000, "xp": 200},
}

# за «Город снега» выдаём вещь-награду
ITEM_REWARD = ("seal_dv", "Печать Дальнего Востока", "медаль")


def status_of(db, p):
    """Три ступени статуса по прогрессу."""
    uid = p["user_id"]
    if db.counter(uid, "route_3"):
        return "Легенда Дальнего Востока"
    if len(db.businesses_of(uid)) or db.shops_of(uid):
        return "Хозяин дела"
    if p["balance"] >= 1_000_000:
        return "Человек с деньгами"
    if db.counter(uid, "route_1"):
        return "Своё место"
    if db.counter(uid, "shifts"):
        return "Работяга"
    return "Новичок"


def sync(db, uid):
    """Проставляет достижения по текущему состоянию игрока."""
    p = db.get_player(uid)
    if not p:
        return []
    new = []
    checks = [
        ("first_shift", db.counter(uid, "shifts") >= 1),
        ("rich_1m", p["balance"] >= 1_000_000),
        ("cars_3", len(db.cars_of(uid)) >= 3),
        ("biz_1", len(db.businesses_of(uid)) >= 1),
        ("shop_1", len(db.shops_of(uid)) >= 1),
        ("set_snow", db.counter(uid, "set_snow_city") >= 1),
        ("route_all", db.counter(uid, "route_3") >= 1),
    ]
    for key, ok in checks:
        if ok and not db.has_achievement(uid, key):
            db.add_achievement(uid, key)
            new.append(key)
            spec = ACHIEVEMENTS.get(key) or {}
            db.add_xp(uid, spec.get("xp", 15))
            money = int(spec.get("money") or 0)
            if money:
                db.add_money(uid, money, "достижение: " + spec.get("name", key))
            if spec.get("item"):
                try:
                    db.add_item(uid, ITEM_REWARD[0], ITEM_REWARD[1], "медаль")
                except Exception:
                    pass
    return new


def register_achievements(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        sync(db, p["user_id"])
        got = {r["key"] for r in db.achievements_of(p["user_id"])}
        head = (notice + "\n\n") if notice else ""
        body = head + "🎖 <b>ДОСТИЖЕНИЯ</b>\n━━━━━━━━━━━━━━━━━━\n"
        body += "Статус: <b>" + status_of(db, p) + "</b>\n\n"
        body += "Собрано: <b>" + str(len(got)) + "/" + str(len(ACHIEVEMENTS)) + "</b>\n\n"
        for key, spec in ACHIEVEMENTS.items():
            mark = "✅ " if key in got else "▫️ "
            body += mark + "<b>" + spec["name"] + "</b> — " + spec["desc"] + "\n"
        kb = types.InlineKeyboardMarkup()
        kb.add(btn("‹ Паспорт", "passport"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "achievements")
    def cb_ach(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)
