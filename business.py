"""Бизнесы: покупка, задания каждые 4 часа, улучшения и запасы.

Владелец получает задание раз в 4 часа. Пропустил три подряд — дело уходит
государству. Задания и улучшения поднимают доход бизнеса.
"""

import random
import time

from telebot import types

import config
import logic

BIZ_GOODS = {
    "kiosk_shop": [
        ("mandarins", "Ящик мандаринов", 900, 1_700),
        ("juice", "Сок и вода", 600, 1_150),
        ("sweets", "Конфеты и печенье", 700, 1_300),
    ],
    "coffee": [
        ("beans", "Килограмм зерна", 1_900, 3_400),
        ("syrup", "Сиропы и молоко", 1_200, 2_200),
        ("cups", "Стаканы и крышки", 800, 1_500),
    ],
    "autoservice": [
        ("oil", "Масло и фильтры", 3_400, 6_200),
        ("tyres", "Комплект шин", 7_500, 12_500),
        ("tools", "Подъёмник и инструмент", 5_000, 9_000),
    ],
    "mall_shop": [
        ("clothes", "Партия одежды", 5_500, 9_800),
        ("toys", "Новогодние игрушки", 3_800, 7_200),
        ("gifts", "Подарочные наборы", 4_600, 8_400),
    ],
    "paint_shop": [
        ("film", "Рулон плёнки", 4_200, 7_600),
        ("paint", "Краска и лак", 2_800, 5_100),
        ("chrome", "Хром и наклейки", 1_900, 3_400),
    ],
    "sto_shop": [
        ("parts", "Комплект деталей", 5_400, 9_600),
        ("lift", "Обслуживание подъёмника", 3_100, 5_600),
        ("olifs", "Масло на смену", 2_400, 4_300),
    ],
    "tuning_shop": [
        ("turbo", "Турбина", 9_500, 16_500),
        ("ecu", "Прошивка ЭБУ", 6_200, 10_800),
        ("stand", "Стенд-тест", 4_800, 8_600),
    ],
}

TASK_STEP = getattr(config, "BIZ_TASK_STEP", 4 * 3600)
TASK_LIMIT = getattr(config, "BIZ_TASK_LIMIT", 3)


# ------------------------------------------------------------- склады -----
def biz_stock(db, uid, kind):
    return {key: db.counter(uid, "stock_" + kind + "_" + key) for key, *_ in BIZ_GOODS[kind]}


def biz_sold(db, uid, kind):
    return db.counter(uid, "sold_" + kind)


def biz_key(kind):
    return "biz_" + kind


def upgrades_state(db, uid, kind):
    return {up: db.counter(uid, "up_" + kind + "_" + up) for up in config.BIZ_UPGRADES}


def bonus_pct(db, uid, kind):
    """Сумма бонусов от улучшений в процентах."""
    state = upgrades_state(db, uid, kind)
    total = 0.0
    for up, spec in config.BIZ_UPGRADES.items():
        lvl = min(state.get(up, 0), len(spec["levels"]) - 1)
        total += spec["bonus"][lvl]
    return total


def stock_cap(db, uid, kind):
    """Ёмкость склада с учётом расширения."""
    base = 40
    state = upgrades_state(db, uid, kind)
    spec = config.BIZ_UPGRADES["stock"]
    lvl = min(state.get("stock", 0), len(spec["levels"]) - 1)
    return int(base * (1 + spec["bonus"][lvl] * 2))


def current_task(db, uid, kind):
    """Задание текущего окна: {"key","name","desc","pay","deadline","kinds"}."""
    now = int(time.time())
    base = db.counter(uid, "task_base_" + kind)
    if not base:
        base = now
        db.set_counter(uid, "task_base_" + kind, base)
    window = (now - base) // TASK_STEP
    pool = config.biz_tasks(kind)
    if not pool:
        return None
    seed = db.counter(uid, "task_seed_" + kind)
    rnd = random.Random(seed * 7919 + window)
    picks = rnd.sample(pool, min(2, len(pool)))
    task = picks[0]
    deadline = base + (window + 1) * TASK_STEP
    return {
        "key": task[0],
        "name": task[1],
        "desc": task[2],
        "pay": (task[3], task[4]),
        "deadline": deadline,
        "window": window,
        "kinds": picks,
    }


def misses(db, uid, kind):
    return db.counter(uid, "misses_" + kind)


def settle_task(db, uid, kind):
    """Считает пропущенные задания и списывает бизнес. Возвращает текст."""
    now = int(time.time())
    base = db.counter(uid, "task_base_" + kind)
    if not base:
        return None
    done = db.counter(uid, "done_window_" + kind)
    window = (now - base) // TASK_STEP
    missed = max(0, window - done)
    if missed <= 0:
        return None
    shield = upgrades_state(db, uid, kind)["staff"]
    shielded = min(shield, missed)
    if shielded:
        missed -= shielded
    if not missed:
        db.set_counter(uid, "done_window_" + kind, window)
        return None
    total = db.counter(uid, "misses_" + kind) + missed
    db.set_counter(uid, "misses_" + kind, total)
    db.set_counter(uid, "done_window_" + kind, window)
    if total >= TASK_LIMIT:
        db.remove_business(uid, kind)
        db.set_counter(uid, "misses_" + kind, 0)
        db.set_counter(uid, "biz_lost_at", now)
        return ("⚠️ Пропущено " + str(total) + " заданий подряд. Бизнес ушёл"
                " государству.")
    return "⚠️ Пропущено " + str(missed) + " из " + str(TASK_LIMIT) + " заданий."


def task_done(db, uid, kind, task):
    """Начисляет награду и сдвигает окно."""
    now = int(time.time())
    base = db.counter(uid, "task_base_" + kind)
    window = task["window"]
    if not base:
        base = now
    bonus = bonus_pct(db, uid, kind)
    pay = int(random.randint(task["pay"][0], task["pay"][1]) * (1 + bonus))
    db.add_money(uid, pay, "задание бизнеса")
    db.add_xp(uid, config.BIZ_TASK_BASE_XP)
    db.set_counter(uid, "done_window_" + kind, window + 1)
    db.set_counter(uid, "misses_" + kind, 0)
    return pay


# ------------------------------------------------------------ регистрация --
def register_business(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def owned_kinds(uid):
        return {x["kind"]: x for x in db.businesses_of(uid)}

    def income_per_day(uid, kind):
        spec = config.BUSINESSES[kind]
        return int(spec["income"] * (1 + bonus_pct(db, uid, kind)))

    @bot.callback_query_handler(func=lambda c: c.data == "businesses")
    def cb_businesses(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        notice = None
        owned = owned_kinds(p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        lines = []
        for kind, spec in config.BUSINESSES.items():
            if kind in owned:
                lost = settle_task(db, p["user_id"], kind)
                if lost:
                    notice = lost
                if kind in owned_kinds(p["user_id"]):
                    task = current_task(db, p["user_id"], kind)
                    left = max(0, task["deadline"] - int(time.time()))
                    state = "📋 задание · " + logic.human_time(left)
                    kb.add(btn(spec["emoji"] + " " + spec["name"], "biz:" + kind))
                    lines.append(
                        spec["emoji"] + " <b>" + spec["name"] + "</b> — твой · "
                        + state
                    )
                    continue
            kb.add(btn(spec["emoji"] + " " + spec["name"] + " · "
                       + logic.money(spec["price"]), "biz:" + kind))
        kb.add(btn("← В меню", "menu"))
        if notice:
            notice += "\n\n"
        else:
            notice = ""
        body = (
            notice + "🏪 <b>БИЗНЕСЫ</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Один бизнес на человека. Каждые 4 часа приходит задание: "
            "три пропуска подряд — дело уходит государству.\n\n"
            "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n\n"
        )
        if lines:
            body += "\n".join(lines) + "\n\n"
        body += "\n".join(
            f"{spec['emoji']} <b>{spec['name']}</b> — {logic.money(spec['price'])}\n"
            f"     {logic.money(spec['income'])}/сутки · налог {int(spec['tax'] * 100)}%"
            for spec in config.BUSINESSES.values()
        )
        if owned:
            kb.add(btn("📋 Мой бизнес", "biz:" + next(iter(owned))))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    def biz_panel(c, p, kind, notice=None):
        """Панель владельца: задание на день и кнопка выполнения."""
        spec = config.BUSINESSES[kind]
        uid = p["user_id"]
        task = current_task(db, uid, kind)
        miss = misses(db, uid, kind)
        done = db.counter(uid, "done_window_" + kind)
        head = (notice + "\n\n") if notice else ""
        kb = types.InlineKeyboardMarkup(row_width=1)
        body = (head + spec["emoji"] + " <b>" + spec["name"] + "</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "📈 Доход: " + logic.money(income_per_day(uid, kind)) + "/сутки\n"
                "🧾 Налог: " + str(int(spec["tax"] * 100)) + "%\n"
                "⚠️ Пропусков подряд: " + str(miss) + "/" + str(TASK_LIMIT) + "\n\n")
        if task:
            left = max(0, task["deadline"] - int(time.time()))
            body += ("📋 <b>Задание:</b> " + task["name"] + "\n"
                     + "     <i>" + task["desc"] + "</i>\n"
                     + "⏳ До срока: " + logic.human_time(left) + "\n"
                     + "💰 Оплата: " + logic.money(task["pay"][0]) + "–"
                     + logic.money(task["pay"][1]) + "\n\n")
            if task["window"] >= done:
                kb.add(btn("✅ Выполнить задание", "biz_task:" + kind))
            else:
                body += "✅ Задание этой смены уже выполнено.\n"
        kb.add(btn("📦 Запасы", "biz_stockv:" + kind))
        kb.add(btn("‹ Бизнесы", "businesses"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    # -------------------------------------------------------- закуп -------
    def stock_screen(c, p, kind, notice=None):
        """Закуп товара: по одной позиции или всё сразу."""
        spec = config.BUSINESSES.get(kind) or {}
        uid = p["user_id"]
        goods = BIZ_GOODS.get(kind) or []
        stock = biz_stock(db, uid, kind)
        cap = stock_cap(db, uid, kind)
        head = (notice + "\n\n") if notice else ""
        kb = types.InlineKeyboardMarkup(row_width=1)
        lines = []
        total_all = 0
        bought_all = 0
        for gkey, gname, price, sell in goods:
            have = stock.get(gkey, 0)
            can = max(0, cap - have)
            lines.append(gname + " · " + str(have) + "/" + str(cap)
                         + " · " + logic.money(price))
            if can > 0:
                kb.add(btn("📦 " + gname[:18] + " · " + str(have) + "/" + str(cap)
                           + " · " + logic.money(price),
                           "biz_pos:" + kind + ":" + gkey))
                total_all += price
                bought_all += 1
        if bought_all:
            kb.add(btn("💰 Купить по 1 шт · " + logic.money(total_all),
                       "biz_buyall:" + kind))
            full_cost = 0
            for gkey, gname, price, sell in goods:
                have = stock.get(gkey, 0)
                full_cost += price * max(0, cap - have)
            if full_cost and p["balance"] >= full_cost:
                kb.add(btn("⬆️ Заполнить до отказа · " + logic.money(full_cost),
                           "biz_fill:" + kind))
        kb.add(btn("‹ Бизнес", "biz:" + kind))
        send_or_edit(
            c,
            head + "📦 <b>ЗАКУП · " + spec.get("name", kind) + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n\n"
            + "\n".join(lines)
            + "\n\n<i>Позиция закупается по одной или всё разом. "
              "Запас ограничен складом.</i>",
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("biz_stockv:"))
    def cb_biz_stock(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kind = c.data.split(":", 1)[1]
        if kind not in owned_kinds(p["user_id"]):
            return bot.answer_callback_query(c.id, "Это не твой бизнес",
                                             show_alert=True)
        stock_screen(c, p, kind)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("biz_pos:"))
    def cb_biz_pos(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, kind, gkey = c.data.split(":", 2)
        if kind not in owned_kinds(p["user_id"]):
            return bot.answer_callback_query(c.id, "Это не твой бизнес",
                                             show_alert=True)
        spec = next((g for g in BIZ_GOODS.get(kind, []) if g[0] == gkey), None)
        if not spec:
            return bot.answer_callback_query(c.id, "Нет такой позиции",
                                             show_alert=True)
        gname, price = spec[1], spec[2]
        uid = p["user_id"]
        have = db.counter(uid, "stock_" + kind + "_" + gkey)
        cap = stock_cap(db, uid, kind)
        free = max(0, cap - have)
        kb = types.InlineKeyboardMarkup(row_width=2)
        for n in (1, 5, 10, 25):
            if n <= free and p["balance"] >= price * n:
                kb.add(btn("+" + str(n) + " · " + logic.money(price * n),
                           "biz_buyk:" + kind + ":" + gkey + ":" + str(n)))
        if free > 0 and p["balance"] >= price * free:
            kb.add(btn("⬆️ До полного · " + str(free) + " шт · "
                       + logic.money(price * free),
                       "biz_buyk:" + kind + ":" + gkey + ":" + str(free)))
        kb.add(btn("‹ Закуп", "biz_stockv:" + kind))
        send_or_edit(
            c,
            "📦 <b>" + gname + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "На складе: <b>" + str(have) + "/" + str(cap) + "</b>\n"
            "Свободно мест: <b>" + str(free) + "</b>\n"
            "Цена за штуку: <b>" + logic.money(price) + "</b>\n"
            "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n\n"
            + ("<i>Выбери, сколько закупить.</i>" if free
               else "<i>Склад полон по этой позиции.</i>"),
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("biz_buyk:"))
    def cb_biz_buyk(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, kind, gkey, raw = c.data.split(":", 3)
        if kind not in owned_kinds(p["user_id"]):
            return bot.answer_callback_query(c.id, "Это не твой бизнес",
                                             show_alert=True)
        spec = next((g for g in BIZ_GOODS.get(kind, []) if g[0] == gkey), None)
        if not spec:
            return bot.answer_callback_query(c.id, "Нет такой позиции",
                                             show_alert=True)
        gname, price = spec[1], spec[2]
        try:
            n = int(raw)
        except ValueError:
            n = 1
        uid = p["user_id"]
        have = db.counter(uid, "stock_" + kind + "_" + gkey)
        cap = stock_cap(db, uid, kind)
        free = max(0, cap - have)
        n = max(1, min(n, free))
        total = price * n
        if p["balance"] < total:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(total), show_alert=True)
        if free <= 0:
            return bot.answer_callback_query(c.id, "Склад полон",
                                             show_alert=True)
        db.add_money(uid, -total, "закуп: " + gname)
        db.bump(uid, "stock_" + kind + "_" + gkey, n)
        stock_screen(c, db.get_player(uid), kind,
                     "📦 " + gname + " ×" + str(n) + " · −" + logic.money(total))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("biz_buy1:"))
    def cb_biz_buy1(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, kind, gkey = c.data.split(":", 2)
        if kind not in owned_kinds(p["user_id"]):
            return bot.answer_callback_query(c.id, "Это не твой бизнес",
                                             show_alert=True)
        spec = None
        for g in BIZ_GOODS.get(kind, []):
            if g[0] == gkey:
                spec = g
                break
        if not spec:
            return bot.answer_callback_query(c.id, "Нет такой позиции",
                                             show_alert=True)
        gname, price = spec[1], spec[2]
        uid = p["user_id"]
        have = db.counter(uid, "stock_" + kind + "_" + gkey)
        cap = stock_cap(db, uid, kind)
        if have >= cap:
            return bot.answer_callback_query(
                c.id, "Склад полон по этой позиции", show_alert=True)
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(price), show_alert=True)
        db.add_money(uid, -price, "закуп: " + gname)
        db.bump(uid, "stock_" + kind + "_" + gkey, 1)
        stock_screen(c, db.get_player(uid), kind,
                     "📦 " + gname + " закуплен за " + logic.money(price))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("biz_buyall:"))
    def cb_biz_buyall(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kind = c.data.split(":", 1)[1]
        if kind not in owned_kinds(p["user_id"]):
            return bot.answer_callback_query(c.id, "Это не твой бизнес",
                                             show_alert=True)
        uid = p["user_id"]
        cap = stock_cap(db, uid, kind)
        need = []
        total = 0
        for gkey, gname, price, _sell in BIZ_GOODS.get(kind, []):
            have = db.counter(uid, "stock_" + kind + "_" + gkey)
            if have < cap:
                need.append((gkey, gname, price))
                total += price
        if not need:
            return bot.answer_callback_query(c.id, "Склад уже полон",
                                             show_alert=True)
        if p["balance"] < total:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(total) + " на весь закуп",
                show_alert=True)
        db.add_money(uid, -total, "закуп всех позиций")
        for gkey, gname, price in need:
            db.bump(uid, "stock_" + kind + "_" + gkey, 1)
        stock_screen(c, db.get_player(uid), kind,
                     "💰 Закуплено " + str(len(need)) + " позиций за "
                     + logic.money(total))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("biz_fill:"))
    def cb_biz_fill(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kind = c.data.split(":", 1)[1]
        if kind not in owned_kinds(p["user_id"]):
            return bot.answer_callback_query(c.id, "Это не твой бизнес",
                                             show_alert=True)
        uid = p["user_id"]
        cap = stock_cap(db, uid, kind)
        plan = []
        total = 0
        for gkey, gname, price, _sell in BIZ_GOODS.get(kind, []):
            have = db.counter(uid, "stock_" + kind + "_" + gkey)
            need = max(0, cap - have)
            if need:
                plan.append((gkey, gname, price, need))
                total += price * need
        if not plan:
            return bot.answer_callback_query(c.id, "Склад уже полон",
                                             show_alert=True)
        if p["balance"] < total:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(total), show_alert=True)
        db.add_money(uid, -total, "заполнение склада")
        units = 0
        for gkey, gname, price, need in plan:
            db.bump(uid, "stock_" + kind + "_" + gkey, need)
            units += need
        stock_screen(c, db.get_player(uid), kind,
                     "⬆️ Склад заполнен: +" + str(units) + " шт за "
                     + logic.money(total))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("biz_task:"))
    def cb_biz_task(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kind = c.data.split(":", 1)[1]
        if kind not in owned_kinds(p["user_id"]):
            return bot.answer_callback_query(c.id, "Это не твой бизнес",
                                             show_alert=True)
        lost = settle_task(db, p["user_id"], kind)
        if lost:
            return bot.answer_callback_query(c.id, lost, show_alert=True)
        task = current_task(db, p["user_id"], kind)
        if not task:
            return bot.answer_callback_query(c.id, "Задание кончилось",
                                             show_alert=True)
        if db.counter(p["user_id"], "done_window_" + kind) >= task["window"]:
            return bot.answer_callback_query(c.id, "Уже выполнено",
                                             show_alert=True)
        pay = task_done(db, p["user_id"], kind, task)
        biz_panel(c, db.get_player(p["user_id"]), kind,
                  "✅ Задание «" + task["name"] + "» закрыто: +"
                  + logic.money(pay))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("biz:"))
    def cb_biz(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kind = c.data.split(":", 1)[1]
        spec = config.BUSINESSES.get(kind)
        if not spec:
            return bot.answer_callback_query(c.id, "Нет такого бизнеса", show_alert=True)
        owned = owned_kinds(p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        if kind in owned:
            lost = settle_task(db, p["user_id"], kind)
            if lost:
                bot.answer_callback_query(c.id, lost, show_alert=True)
                return cb_businesses(c)
            return biz_panel(c, p, kind)
        kb.add(btn("💼 Купить · " + logic.money(spec["price"]), "buybiz:" + kind))
        kb.add(btn("‹ Бизнесы", "businesses"))
        send_or_edit(
            c,
            spec["emoji"] + " <b>" + spec["name"] + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n" + spec["desc"] + "\n\n"
            "💼 Цена: " + logic.money(spec["price"]) + "\n"
            "📈 Доход: " + logic.money(spec["income"]) + "/сутки\n"
            "🧾 Налог: " + str(int(spec["tax"] * 100)) + "%\n\n"
            "<i>Каждый бизнес даёт выручку и задания. Держи сколько хочешь.</i>",
            types.InlineKeyboardMarkup().add(btn("‹ Бизнесы", "businesses")),
        )
        bot.answer_callback_query(c.id, "Куплено!")
