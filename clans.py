"""Организации как клан: склад, налоги, рейтинг.

Участники кладут деньги в общий склад, глава может снять часть.
Рейтинг — по размеру склада и числу участников.
"""

import time

from telebot import types

import config
import logic
import common

DEPOSIT_STEP = 50_000

# Уровень организации растёт со складом: чем больше вложили, тем больше
# бонусов получает каждый участник.
ORG_LEVELS = [
    (0, "Кружок по интересам", 0),
    (1, "Рабочая ячейка", 1_000_000),
    (2, "Местная ячейка", 3_000_000),
    (3, "Влиятельная организация", 8_000_000),
    (4, "Хозяева города", 20_000_000),
]
# бонус к доходу бизнеса и к зарплате за уровень
ORG_LEVEL_INCOME = 0.03
ORG_LEVEL_PAY = 0.01


TAX = 0.05

# Надбавка к зарплате за членство в организации: 5% за каждого участника,
# максимум 15%. Организация перестаёт быть декорацией — она кормит.
ORG_PAY_BONUS = 0.05
ORG_PAY_BONUS_MAX = 0.15


def org_level(db, org_key):
    """Уровень организации по размеру склада: (уровень, название, следующий)."""
    chest = db.chest_of(org_key)
    lvl, name, need = 0, ORG_LEVELS[0][1], None
    for n, title, cost in ORG_LEVELS:
        if chest >= cost:
            lvl, name = n, title
    nxt = next(((n, t, c) for n, t, c in ORG_LEVELS if c > chest), None)
    return lvl, name, nxt


def org_income_bonus(db, uid):
    """Бонус к доходу бизнеса от уровня организации."""
    org = db.org_of(uid)
    if not org:
        return 1.0
    lvl, _, _ = org_level(db, org["org"])
    return 1.0 + ORG_LEVEL_INCOME * lvl


def org_bonus(db, uid):
    """Множитель бонуса к зарплате по организации игрока."""
    org = db.org_of(uid)
    if not org:
        return 1.0
    members = len(db.org_members(org["org"]))
    bonus = min(ORG_PAY_BONUS * max(1, members), ORG_PAY_BONUS_MAX)
    if org["rank"] == "leader":
        bonus += 0.02
    lvl, _, _ = org_level(db, org["org"])
    bonus += ORG_LEVEL_PAY * lvl
    return 1.0 + bonus


def org_rating(db):
    rows = []
    for key, spec in config.ORGS.items():
        members = db.org_members(key)
        chest = db.chest_of(key)
        score = chest + len(members) * 500_000
        rows.append({
            "key": key, "name": spec["name"], "emoji": spec["emoji"],
            "members": len(members), "chest": chest, "score": score,
        })
    rows.sort(key=lambda r: r["score"], reverse=True)
    return rows


def register_clans(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def my_org(p):
        return db.org_of(p["user_id"])

    def screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        org = my_org(p)
        body = head + "🏛 <b>ОРГАНИЗАЦИИ</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=1)
        if org:
            spec = config.ORGS.get(org["org"], {})
            chest = db.chest_of(org["org"])
            members = db.org_members(org["org"])
            body += (spec.get("emoji", "🏛") + " <b>" + spec.get("name", org["org"])
                     + "</b>\nРанг: <b>" + org["rank"] + "</b>\n"
                     "Участников: <b>" + str(len(members)) + "</b>\n"
                     "Склад: <b>" + logic.money(chest) + "</b>\n"
                     "💼 Надбавка к зарплате: <b>+" + str(round((org_bonus(db, p["user_id"]) - 1) * 100)) + "%</b>\n\n")
            kb.add(btn("💰 Внести " + logic.money(DEPOSIT_STEP),
                       "clan_dep:" + str(DEPOSIT_STEP)))
            if org["rank"] == "leader":
                kb.add(btn("📤 Снять 10% склада", "clan_take"))
            kb.add(btn("👥 Состав", "clan_members"))
            kb.add(btn("🚪 Выйти из организации", "clan_leave"))
        else:
            body += "Ты пока ни в какой организации.\n"
        kb.add(btn("🏆 Рейтинг организаций", "clan_top"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "clans")
    def cb_clans(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "clan_top")
    def cb_top(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rows = org_rating(db)
        body = "🏆 <b>Рейтинг организаций</b>\n━━━━━━━━━━━━━━━━━━\n"
        for i, r in enumerate(rows, 1):
            body += (str(i) + ". " + r["emoji"] + " <b>" + r["name"] + "</b> — "
                     + logic.money(r["chest"]) + " · " + str(r["members"]) + " чел.\n")
        kb = types.InlineKeyboardMarkup()
        kb.add(btn("‹ Организации", "clans"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "clan_members")
    def cb_members(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        org = my_org(p)
        if not org:
            return bot.answer_callback_query(c.id, "Ты не в организации", show_alert=True)
        members = db.org_members(org["org"])
        body = "👥 <b>Состав:</b>\n"
        for m in members:
            pl = db.get_player(m["user_id"])
            body += "• " + (pl["rp_name"] if pl else str(m["user_id"])) + " · " + m["rank"] + "\n"
        kb = types.InlineKeyboardMarkup()
        kb.add(btn("‹ Организации", "clans"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("clan_dep:"))
    def cb_dep(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        org = my_org(p)
        if not org:
            return bot.answer_callback_query(c.id, "Ты не в организации", show_alert=True)
        amount = int(c.data.split(":", 1)[1])
        if p["balance"] < amount:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(p["user_id"], -amount, "склад организации")
        db.chest_add(org["org"], amount)
        screen(c, db.get_player(p["user_id"]),
               "💰 Внесено " + logic.money(amount) + " на общий склад.")
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "clan_take")
    def cb_take(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        org = my_org(p)
        if not org or org["rank"] != "leader":
            return bot.answer_callback_query(c.id, "Только глава", show_alert=True)
        chest = db.chest_of(org["org"])
        take = int(chest * 0.1)
        if take <= 0:
            return bot.answer_callback_query(c.id, "Склад пуст", show_alert=True)
        db.chest_add(org["org"], -take)
        db.add_money(p["user_id"], take, "снятие со склада")
        screen(c, db.get_player(p["user_id"]),
               "📤 Снято со склада " + logic.money(take))
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "clan_leave")
    def cb_leave(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        org = my_org(p)
        if not org:
            return bot.answer_callback_query(c.id, "Ты не в организации", show_alert=True)
        db.leave_org(p["user_id"], org["org"])
        screen(c, db.get_player(p["user_id"]), "🚪 Ты вышел из организации.")
        bot.answer_callback_query(c.id)
