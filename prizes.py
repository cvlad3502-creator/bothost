"""Призы за неделю: отдельный экран «Заработок» и призы организациям.

- earn: топ по недельному доходу с реальными призами, выдаются по кнопке;
- orgs: организации соревнуются взносами на склад, победитель забирает приз.
"""
import time

from telebot import types

import config
import logic
import season as sn

WEEK_PRIZES = [(1, 500_000), (2, 250_000), (3, 100_000)]
ORG_PRIZE = 2_000_000


def register_prizes(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def week_no():
        return sn.week_key()

    def week_over():
        """Неделя закончилась, когда счётчикweek_key сменился."""
        return sn.week_key() > int(db.counter(0, "prizes_week_key") or 0)

    def closed_key():
        """Ключ недели, которая уже закрылась."""
        return int(db.counter(0, "prizes_last_week") or 0)


    def paid(uid, tag):
        return db.counter(uid, "prize_" + tag + "_" + str(week_no()))

    def earn_screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        rows = db.top_week("week_earned", limit=10)
        me = p["user_id"]
        my_rank = next((i for i, r in enumerate(rows, 1) if r["user_id"] == me), None)
        over = week_over()
        body = (head + "💰 <b>ЗАРАБОТОК НЕДЕЛИ</b>\n━━━━━━━━━━━━━━━━━━\n"
                + ("✅ Неделя закончилась — призы можно забрать.\n\n"
                   if over else
                   "⏳ Призы начисляются только после окончания недели.\n\n"))
        prizes = {1: 500_000, 2: 250_000, 3: 100_000}
        for i, r in enumerate(rows[:10], 1):
            mark = " ›" if r["user_id"] == me else "  "
            bonus = (" · 🏅 " + logic.money(prizes[i])) if i in prizes else ""
            body += (f"{mark}{i}. <b>{r['rp_name']}</b> — "
                     + logic.money(r["score"]) + bonus + "\n")
        if not rows:
            body += "<i>Пока никто не заработал. Будь первым.</i>\n"
        body += "\n" + ("Твоё место: <b>" + str(my_rank) + "</b>"
                        if my_rank else "Ты вне десятки")
        body += "\nДо смены недели: " + str(int(sn.week_left() // 86400)) + " дн."
        kb = types.InlineKeyboardMarkup(row_width=1)
        if my_rank and my_rank in prizes and not paid(me, "earn"):
            if over:
                kb.add(btn("🎁 Забрать приз " + logic.money(prizes[my_rank]),
                           "prize_earn"))
            else:
                kb.add(btn("⏳ Приз после окончания недели · "
                           + logic.money(prizes[my_rank]), "prize_wait"))
        kb.add(btn("🏛 Организации", "prize_orgs"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    def org_screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        org = db.org_of(p["user_id"])
        rows = []
        for key, spec in config.ORGS.items():
            members = db.org_members(key)
            chest = db.chest_of(key)
            rows.append({"key": key, "name": spec["name"], "emoji": spec["emoji"],
                         "members": len(members), "chest": chest})
        rows.sort(key=lambda r: r["chest"], reverse=True)
        body = (head + "🏛 <b>ПРИЗ ОРГАНИЗАЦИЯМ</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Побеждает организация с самым большим складом. Раз в неделю "
                + logic.money(ORG_PRIZE) + " уходит на склад лучшей.\n\n")
        kb = types.InlineKeyboardMarkup(row_width=1)
        for i, r in enumerate(rows, 1):
            mark = " ›" if org and org["org"] == r["key"] else "  "
            body += (f"{mark}{i}. {r['emoji']} <b>{r['name']}</b> — "
                     + logic.money(r["chest"]) + " · " + str(r["members"]) + " чел.\n")
        kb.add(btn("🎁 Забрать приз недели", "prize_org_take"))
        kb.add(btn("💰 Заработок", "prize_earn_screen"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "prize_earn_screen")
    def cb_earn(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        earn_screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "prize_orgs")
    def cb_orgs(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        org_screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "prize_wait")
    def cb_prize_wait(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        left = sn.week_left()
        bot.answer_callback_query(
            c.id, "Неделя ещё идёт. Осталось " + logic.human_time(left),
            show_alert=True)

    @bot.callback_query_handler(func=lambda c: c.data == "prize_earn")
    def cb_take_earn(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rows = db.top_week("week_earned", limit=10)
        rank = next((i for i, r in enumerate(rows, 1) if r["user_id"] == p["user_id"]), None)
        prizes = {1: 500_000, 2: 250_000, 3: 100_000}
        if not rank or rank not in prizes:
            return bot.answer_callback_query(c.id, "Не твоё место в топе", show_alert=True)
        if paid(p["user_id"], "earn"):
            return bot.answer_callback_query(c.id, "Приз уже получен", show_alert=True)
        if not week_over():
            return bot.answer_callback_query(
                c.id, "Неделя ещё идёт. Приз — после её окончания", show_alert=True)
        db.set_counter(p["user_id"], "prize_earn_" + str(week_no()), 1)
        db.add_money(p["user_id"], prizes[rank], "приз за заработок")
        bot.answer_callback_query(c.id, "Зачислено " + logic.money(prizes[rank]),
                                  show_alert=True)
        earn_screen(c, db.get_player(p["user_id"]))

    @bot.callback_query_handler(func=lambda c: c.data == "prize_org_take")
    def cb_take_org(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        org = db.org_of(p["user_id"])
        if not org:
            return bot.answer_callback_query(c.id, "Ты не в организации", show_alert=True)
        best = max(config.ORGS, key=lambda k: db.chest_of(k))
        if best != org["org"]:
            return bot.answer_callback_query(c.id, "Приз забирает лучшая организация",
                                             show_alert=True)
        tag = "prize_org_" + str(week_no())
        if db.counter(p["user_id"], tag):
            return bot.answer_callback_query(c.id, "Приз недели уже взят", show_alert=True)
        db.set_counter(p["user_id"], tag, 1)
        db.chest_add(best, ORG_PRIZE)
        for m in db.org_members(best):
            uid = m["user_id"] if isinstance(m, dict) else m[0]
            db.add_xp(uid, 150)
        db.conn.commit()
        bot.answer_callback_query(c.id, "Приз на складе организации!", show_alert=True)
        org_screen(c, db.get_player(p["user_id"]))
