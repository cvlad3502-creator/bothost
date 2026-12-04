"""Армия: призыв, служба и военный билет.

Призыв доступен с 4 уровня. Служба — 5 этапов, каждый закрывается
мини-заданием, но не падает от ошибки: армия не про удачу, а про дисциплину.
По итогу — военный билет: открывает работу охранника и дешёвую технику
в военторге.
"""

import random
import time

from telebot import types

import logic

CALL_LEVEL = 4
CALL_PRICE = 15_000
STAGES = 5
STAGE_COOLDOWN = 30 * 60        # между этапами службы
SERVE_BONUS = 120_000           # денежное довольствие за всю службу
SERVE_XP = 900

TASKS = [
    ("Плац и строевая", "Шаг в ногу, повороты, доклад командиру."),
    ("Караул", "Ночь на посту на въезде в часть."),
    ("Стрельбы", "Мишень, магазин, доклад о результатах."),
    ("Хозработы", "Снег под сопками не выпадает сам."),
    ("Зачётная неделя", "Комиссия смотрит на всё сразу."),
]

GUARD_JOB_PAY = 1900


def has_billet(db, uid):
    return db.counter(uid, "billet") > 0


def stage_of(db, uid):
    return db.counter(uid, "army_stage")


def left_to_next(db, uid):
    t = db.counter_at(uid, "army_at")
    if not t:
        return 0
    return max(0, STAGE_COOLDOWN - (int(time.time()) - t))


def register_army(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        uid = p["user_id"]
        head = (notice + "\n\n") if notice else ""
        billet = has_billet(db, uid)
        stage = stage_of(db, uid)
        level = logic.level_and_progress(p["xp"])[0]
        body = head + "🎖 <b>АРМИЯ</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=1)

        if billet:
            body += ("✅ Военный билет есть. Служба пройдена.\n"
                     "Номер: <b>ВБ-" + str(uid % 1_000_000).zfill(6) + "</b>\n\n"
                     "Что открыто:\n"
                     "· работа «Охранник» в любом городе\n"
                     "· военторг: техника по сниженной цене")
            kb.add(btn("🧥 Военторг", "army_shop"))
        elif stage >= STAGES:
            body += "🏁 Все этапы пройдены — забери военный билет."
            kb.add(btn("🎖 Получить военный билет", "army_finish"))
        elif stage == 0:
            body += (
                "Призыв в части под Хабаровском.\n\n"
                "🎫 Медкомиссия и сборы: <b>" + logic.money(CALL_PRICE) + "</b>\n"
                "🔞 Нужен уровень: <b>" + str(CALL_LEVEL) + "</b> (у тебя " + str(level) + ")\n\n"
                + "\n".join("▫️ " + t + "\n     <i>" + d + "</i>" for t, d in TASKS)
                + "\n\n<i>Пять этапов. Ошибка не отчисляет — просто начинаешь этап заново.</i>"
            )
            if level >= CALL_LEVEL:
                kb.add(btn("🎫 Пройти призыв · " + logic.money(CALL_PRICE), "army_call"))
            else:
                kb.add(btn("🔒 Нужен " + str(CALL_LEVEL) + " уровень", "noop"))
        else:
            left = left_to_next(db, uid)
            body += ("Служба идёт: <b>" + str(stage) + "/" + str(STAGES) + "</b> этапов\n\n")
            for i, (title, desc) in enumerate(TASKS, 1):
                mark = "✅" if i <= stage else ("🛠" if i == stage + 1 else "▫️")
                body += mark + " " + title + "\n"
            body += "\n"
            if left:
                body += "⏳ Отдых: " + logic.human_time(left)
            else:
                nxt = TASKS[stage][0]
                kb.add(btn("🧩 Этап: " + nxt, "army_task"))
                body += "▶️ Следующий этап готов."
        kb.add(btn("‹ Улица", "street"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "army")
    def cb_army(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data == "army_call")
    def cb_call(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        if has_billet(db, uid):
            return bot.answer_callback_query(c.id, "Билет уже есть", show_alert=True)
        level = logic.level_and_progress(p["xp"])[0]
        if level < CALL_LEVEL:
            return bot.answer_callback_query(
                c.id, "Молод ещё: нужен " + str(CALL_LEVEL) + " уровень", show_alert=True)
        if stage_of(db, uid):
            return bot.answer_callback_query(c.id, "Ты уже служишь", show_alert=True)
        if p["balance"] < CALL_PRICE:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(CALL_PRICE), show_alert=True)
        db.add_money(uid, -CALL_PRICE, "призыв в армию")
        db.set_counter(uid, "army_stage", 0)
        db.set_counter(uid, "army_at", int(time.time()))
        screen(c, db.get_player(uid),
               "🎫 Принят. Командир дал сутки на сборы — начинай первый этап.")

    @bot.callback_query_handler(func=lambda c: c.data == "army_task")
    def cb_task(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        if has_billet(db, uid):
            return bot.answer_callback_query(c.id, "Билет уже есть", show_alert=True)
        stage = stage_of(db, uid)
        if stage >= STAGES:
            return bot.answer_callback_query(c.id, "Забери билет", show_alert=True)
        left = left_to_next(db, uid)
        if left:
            return bot.answer_callback_query(
                c.id, "Отдых " + logic.human_time(left), show_alert=True)
        # этап: простой выбор, армия про дисциплину, а не про удачу
        title, desc = TASKS[stage]
        rnd = random.Random(uid + stage + int(time.time()) // 600)
        good = rnd.random() < 0.78
        if good:
            db.bump(uid, "army_stage", 1)
            db.add_xp(uid, 60)
            db.set_counter(uid, "army_at", int(time.time()))
            note = ("✅ <b>" + title + "</b> — сдано.\n"
                    + ("Служба идёт дальше." if stage + 1 < STAGES
                       else "Все этапы пройдены — приходи за билетом."))
        else:
            db.set_counter(uid, "army_at", int(time.time()))
            note = ("⚠️ <b>" + title + "</b> — не зачтено.\n"
                    "Командир велел переĭти этап заново. Это не отчисление, "
                    "просто отдых и повтор.")
        screen(c, db.get_player(uid), note)

    @bot.callback_query_handler(func=lambda c: c.data == "army_finish")
    def cb_finish(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        uid = p["user_id"]
        if has_billet(db, uid):
            return bot.answer_callback_query(c.id, "Билет уже есть", show_alert=True)
        if stage_of(db, uid) < STAGES:
            return bot.answer_callback_query(c.id, "Не все этапы пройдены", show_alert=True)
        db.set_counter(uid, "billet", 1)
        db.add_money(uid, SERVE_BONUS, "денежное довольствие")
        db.add_xp(uid, SERVE_XP)
        db.bump(uid, "achievements")
        screen(c, db.get_player(uid),
               "🎖 <b>Военный билет получен!</b>\n"
               "Служба закрыта. Довольствие: +" + logic.money(SERVE_BONUS)
               + " и +" + str(SERVE_XP) + " XP.")

    @bot.callback_query_handler(func=lambda c: c.data == "army_shop")
    def cb_shop(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if not has_billet(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Сначала служба", show_alert=True)
        kb = types.InlineKeyboardMarkup(row_width=1)
        goods = [
            ("Тельняшка «Амур»", 12_000, "coat", 3),
            ("Бушлат десантника", 26_000, "coat", 4),
            ("Ботинки с высоким берцем", 9_000, "shoes", 2),
        ]
        for name, price, slot, warmth in goods:
            kb.add(btn("🎽 " + name + " · " + logic.money(price),
                       "army_buy:" + slot + ":" + str(warmth) + ":" + str(price)))
        kb.add(btn("‹ Армия", "army"))
        send_or_edit(
            c,
            "🧥 <b>ВОЕНТОРГ</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Только для тех, кто с билетом. Тёплое и крепкое — со скидкой.\n\n"
            + "\n".join("· " + n + " — " + logic.money(pr) for n, pr, _s, _w in goods),
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("army_buy:"))
    def cb_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, slot, warmth, price = c.data.split(":", 3)
        price = int(price)
        if not has_billet(db, p["user_id"]):
            return bot.answer_callback_query(c.id, "Сначала служба", show_alert=True)
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(price), show_alert=True)
        db.add_money(p["user_id"], -price, "военторг")
        key = "army_" + slot + "_" + warmth
        try:
            db.add_clothes(p["user_id"], key, "армейское", slot)
        except Exception:
            db.add_item(p["user_id"], key)
        bot.answer_callback_query(c.id, "Куплено")
        cb_shop(c)
