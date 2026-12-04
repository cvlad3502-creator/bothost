"""Трейд: обмен между игроками машинами, вещами, бизнесами и деньгами.

Один игрок предлагает сделку второму, второй принимает число доплаты
(или 0) и подтверждает — обмен проходит атомарно.
"""

import time

from telebot import types

import config
import logic

# сделки в памяти: {id: {...}}
DEALS = {}
DEAL_TTL = 15 * 60


def car_name(key):
    car = config.CARS_SALON.get(key)
    if car:
        return car["name"]
    for rows in (config.SHOP_PLANES, config.SHOP_HELIS, config.SHOP_YACHTS):
        for v in rows:
            if v[0] == key:
                return v[1]
    return key


def item_options(db, uid):
    """Что можно выставить: [('car:key', подпись, tag)]."""
    rows = []
    for car in db.cars_of(uid):
        rows.append(("car:" + car, "🚗 " + car_name(car), "car", car))
    for c in db.clothes_of(uid):
        spec = config.CLOTHES.get(c["item"])
        if spec:
            rows.append(("cloth:" + c["item"], "🧥 " + spec["name"], "cloth", c["item"]))
    for biz in db.businesses_of(uid):
        spec = config.BUSINESSES.get(biz["kind"])
        if spec:
            rows.append(("biz:" + biz["kind"], "🏪 " + spec["name"], "biz", biz["kind"]))
    return rows


def label_for_tag(tag):
    kind = tag.split(":", 1)[0]
    return {"car": "машина", "cloth": "вещь", "biz": "бизнес"}.get(kind, kind)


def register_trade(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    MAX_ITEMS = 5

    def expire():
        now = int(time.time())
        for did in list(DEALS):
            if now - DEALS[did]["at"] > DEAL_TTL and DEALS[did]["status"] == "pending":
                DEALS[did]["status"] = "expired"

    def new_deal(a, b):
        did = str(int(time.time() * 1000))[-9:] + str(a)[-4:]
        DEALS[did] = {
            "id": did,
            "from": a,
            "to": b,
            "give": [],
            "want": [],
            "money": 0,       # >0 — доплачивает «от»
            "status": "pending",
            "at": int(time.time()),
        }
        return did

    def item_line(tag):
        kind, _, key = tag.partition(":")
        if kind == "car":
            return "🚗 " + car_name(key)
        if kind == "cloth":
            spec = config.CLOTHES.get(key) or {}
            return "🧥 " + spec.get("name", key)
        spec = config.BUSINESSES.get(key) or {}
        return "🏪 " + spec.get("name", key)

    # ------------------------------------------------------- переходы -----
    @bot.callback_query_handler(func=lambda c: c.data == "trade")
    def cb_trade(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        expire()
        incoming = [d for d in DEALS.values()
                    if d["to"] == p["user_id"] and d["status"] == "pending"]
        outgoing = [d for d in DEALS.values()
                    if d["from"] == p["user_id"] and d["status"] == "pending"]
        kb = types.InlineKeyboardMarkup(row_width=1)
        body = "🤝 <b>ТРЕЙД</b>\n━━━━━━━━━━━━━━━━━━\n"
        body += ("Обменивайся машинами, вещами и бизнесами — с доплатой "
                 "или без.\n\n")
        if incoming:
            body += "📥 <b>Тебе предлагают:</b>\n"
            for d in incoming:
                kb.add(btn("📥 Сделка от ID " + str(d["from"]), "tradeview:" + d["id"]))
        else:
            body += "📥 Предложений тебе пока нет.\n"
        if outgoing:
            body += "\n📤 <b>Твои предложения:</b>\n"
            for d in outgoing:
                rows = ", ".join(item_line(t) for t in d["give"]) or "ничего"
                kb.add(btn("📤 ID " + str(d["to"]) + " · " + str(d["status"]),
                           "tradeview:" + d["id"]))
        kb.add(btn("🆕 Предложить сделку", "tradenew"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "tradenew")
    def cb_new(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        msg = bot.send_message(
            c.message.chat.id,
            "Кому предложить сделку?\n"
            "Отправь <b>паспорт-код</b> игрока — он в его паспорте, вида DV-123456.\n"
            "Можно и числовой ID. Или «отмена».",
        )
        bot.register_next_step_handler(msg, step_partner)

    def step_partner(message):
        if not message.text or message.text.strip().lower() in ("отмена", "/cancel"):
            return bot.send_message(message.chat.id, "Отменено.")
        raw = message.text.strip().lstrip("@")
        to = None
        if raw.isdigit():
            to = int(raw)
        elif raw.upper().startswith("DV-"):
            digits = raw[3:].strip()
            if digits.isdigit():
                code = "DV-" + digits.zfill(6)
                row = db.conn.execute(
                    "SELECT user_id FROM players WHERE passport_no = ?", (code,)
                ).fetchone()
                if row:
                    to = row["user_id"]
        if to is None:
            return bot.send_message(
                message.chat.id,
                "Такого паспорт-кода нет. Нужен код вида DV-123456 из паспорта.")
        me = message.from_user.id
        me = message.from_user.id
        if to == me:
            return bot.send_message(message.chat.id, "Сам с собой — это тренировка, не трейд.")
        other = db.get_player(to)
        if not other:
            return bot.send_message(message.chat.id, "Игрок с таким ID не найден.")
        items = item_options(db, me)
        if not items and db.get_player(me)["balance"] < 1:
            return bot.send_message(message.chat.id, "У тебя нечего предложить.")
        did = new_deal(me, to)
        DEALS[did]["stage"] = "give"
        show_pick(message.chat.id, did, "give")

    def show_pick(chat_id, did, side):
        d = DEALS[did]
        uid = d["from"]
        rows = item_options(db, uid)
        kb = types.InlineKeyboardMarkup(row_width=1)
        chosen = d["give"] if side == "give" else d["want"]
        for tag, label, kind, raw in rows:
            mark = "✅ " if tag in chosen else "▫️ "
            kb.add(btn(mark + label, "tradetog:" + did + ":" + side + ":" + tag))
        kb.add(btn("➡️ Дальше", "tradestep:" + did + ":" + side))
        kb.add(btn("✖️ Отменить", "tradecancel:" + did))
        title = ("Что отдаёшь ты" if side == "give" else "Что забираешь у партнёра")
        nb = "или сразу нажми «Дальше»" if side == "want" else ""
        bot.send_message(
            chat_id,
            "🤝 <b>Трейд с ID " + str(d["to"]) + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            + title + " (до " + str(MAX_ITEMS) + " позиций)\n"
            + "Нажимай на позиции, чтобы отметить.\n" + nb,
            reply_markup=kb,
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("tradetog:"))
    def cb_toggle(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 3)
        if len(parts) < 4:
            return bot.answer_callback_query(
                c.id, "Сделка закрыта — открой заново", show_alert=True)
        did, side, tag = parts[1], parts[2], parts[3]
        d = DEALS.get(did)
        if not d or d["from"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Сделка недоступна", show_alert=True)
        bucket = d["give"] if side == "give" else d["want"]
        if tag in bucket:
            bucket.remove(tag)
        elif len(bucket) < MAX_ITEMS:
            bucket.append(tag)
        else:
            return bot.answer_callback_query(
                c.id, "Максимум " + str(MAX_ITEMS) + " позиций", show_alert=True)
        rows = item_options(db, d["from"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        for t, label, kind, raw in rows:
            mark = "✅ " if t in bucket else "▫️ "
            kb.add(btn(mark + label, "tradetog:" + did + ":" + side + ":" + t))
        kb.add(btn("➡️ Дальше", "tradestep:" + did + ":" + side))
        kb.add(btn("✖️ Отменить", "tradecancel:" + did))
        title = ("Что отдаёшь ты" if side == "give" else "Что забираешь у партнёра")
        try:
            bot.edit_message_text(
                "🤝 <b>Трейд с ID " + str(d["to"]) + "</b>\n"
                "━━━━━━━━━━━━━━━━━━\n" + title + "\nОтмечай позиции.",
                c.message.chat.id, c.message.message_id, reply_markup=kb)
        except Exception:
            pass
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("tradestep:"))
    def cb_step(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3:
            return bot.answer_callback_query(
                c.id, "Сделка закрыта — открой заново", show_alert=True)
        did, side = parts[1], parts[2]
        d = DEALS.get(did)
        if not d or d["from"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Сделка недоступна", show_alert=True)
        if side == "give":
            d["stage"] = "want"
            return show_pick(c.message.chat.id, did, "want")
        return ask_money(c.message.chat.id, did)

    def ask_money(chat_id, did):
        d = DEALS[did]
        bal = db.get_player(d["from"])["balance"]
        kb = types.InlineKeyboardMarkup(row_width=3)
        for v in (0, 50_000, 500_000, 5_000_000):
            kb.add(btn(("без доплаты" if v == 0 else "+" + logic.money(v)),
                       "trademoney:" + did + ":" + str(v)))
        kb.add(btn("✖️ Отменить", "tradecancel:" + did))
        bot.send_message(
            chat_id,
            "💰 <b>Доплата</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Сколько ты доплачиваешь сверху? Партнёр сможет попросить вместо "
            "этого доплату себе.\n\nКошелёк: <b>" + logic.money(bal) + "</b>",
            reply_markup=kb,
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("trademoney:"))
    def cb_money(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3 or not parts[2].lstrip("-").isdigit():
            return bot.answer_callback_query(
                c.id, "Сделка закрыта — открой заново", show_alert=True)
        did, v = parts[1], parts[2]
        d = DEALS.get(did)
        if not d or d["from"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Сделка недоступна", show_alert=True)
        amount = int(v)
        if amount > db.get_player(p["user_id"])["balance"]:
            return bot.answer_callback_query(c.id, "Нет денег", show_alert=True)
        d["money"] = amount
        d["return_money"] = 0
        DEALS[did] = d
        notify_partner(did)
        bot.answer_callback_query(c.id, "Предложение отправлено")
        try:
            bot.edit_message_text("📤 Предложение отправлено игроку ID " + str(d["to"]),
                                  c.message.chat.id, c.message.message_id,
                                  reply_markup=types.InlineKeyboardMarkup().add(
                                      btn("‹ Трейд", "trade")))
        except Exception:
            pass

    @bot.callback_query_handler(func=lambda c: c.data.startswith("tradereq:"))
    def cb_requester(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        did = c.data.split(":", 1)[1]
        d = DEALS.get(did)
        if not d or d["status"] != "pending":
            return bot.answer_callback_query(c.id, "Сделка неактуальна", show_alert=True)
        if d["to"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Это решает получатель", show_alert=True)
        msg = bot.send_message(
            c.message.chat.id,
            "Берёшь себе доплату? Напиши сумму в рублях (например 250000) "
            "или «0», если доплату не берёшь.\nДля отмены — «отмена».",
        )
        bot.register_next_step_handler(msg, step_return, did)

    def step_return(message, did):
        d = DEALS.get(did)
        if not d or d["status"] != "pending":
            return bot.send_message(message.chat.id, "Сделка неактуальна.")
        raw = (message.text or "").strip().lower().replace(" ", "").replace("₽", "")
        if raw in ("отмена", "/cancel"):
            return bot.send_message(message.chat.id, "Сделка не изменена.")
        if not raw.isdigit():
            return bot.send_message(message.chat.id, "Нужно число.")
        amount = int(raw)
        if amount > db.get_player(d["from"])["balance"]:
            return bot.send_message(message.chat.id, "У партнёра столько нет.")
        d["return_money"] = amount
        d["money"] = 0
        bot.send_message(message.chat.id, "Сумма запрошена — партнёр увидит её в сделке.")
        try:
            bot.send_message(
                d["from"],
                "💸 Партнёр запросил доплату " + logic.money(amount)
                + " по сделке. Открой трейд.",
                reply_markup=types.InlineKeyboardMarkup().add(
                    btn("Посмотреть", "tradeview:" + did)))
        except Exception:
            pass

    def show_deal(c, did):
        d = DEALS.get(did)
        if not d:
            return bot.answer_callback_query(c.id, "Сделка не найдена", show_alert=True)
        mine = c.from_user.id
        give = "\n".join("   • " + item_line(t) for t in d["give"]) or "   • ничего"
        want = "\n".join("   • " + item_line(t) for t in d["want"]) or "   • ничего"
        if d["from"] == mine:
            head = "📤 <b>Твоё предложение игроку ID " + str(d["to"]) + "</b>"
            tail = ""
        else:
            head = "📥 <b>Предложение от игрока ID " + str(d["from"]) + "</b>"
            tail = ("\n<i>Отвечая согласием, доплату можешь запросить себе "
                    "вместо отдачи.</i>")
        body = (head + "\n━━━━━━━━━━━━━━━━━━\n"
                "Отдаёт (ID " + str(d["from"]) + "):\n" + give + "\n\n"
                "Отдаёт (ID " + str(d["to"]) + "):\n" + want + "\n\n")
        if d.get("money"):
            body += "💸 Доплата от ID " + str(d["from"]) + ": <b>" + logic.money(d["money"]) + "</b>\n"
        if d.get("return_money"):
            body += "💸 Доплата от ID " + str(d["to"]) + ": <b>" + logic.money(d["return_money"]) + "</b>\n"
        body += "Статус: " + {"pending": "ожидает", "done": "завершена",
                              "cancelled": "отменена", "expired": "истекла"}.get(d["status"], d["status"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        if d["status"] == "pending":
            if d["to"] == mine:
                kb.add(btn("✅ Принять", "tradeok:" + did))
                kb.add(btn("💸 Запросить доплату", "tradereq:" + did))
                kb.add(btn("✖️ Отклонить", "tradecancel:" + did))
            elif d["from"] == mine:
                kb.add(btn("✖️ Отменить", "tradecancel:" + did))
        kb.add(btn("‹ Трейд", "trade"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("tradeview:"))
    def cb_view(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        return show_deal(c, c.data.split(":", 1)[1])

    def notify_partner(did):
        d = DEALS[did]
        try:
            bot.send_message(
                d["to"],
                "🤝 <b>Тебе предложили трейд</b>\n━━━━━━━━━━━━━━━━━━\n"
                "От игрока ID " + str(d["from"]) + ".\n"
                "Открой «🤝 Трейд» в меню, чтобы посмотреть.",
                reply_markup=types.InlineKeyboardMarkup().add(
                    btn("📥 Посмотреть", "tradeview:" + did)),
            )
        except Exception:
            pass

    @bot.callback_query_handler(func=lambda c: c.data.startswith("tradecancel:"))
    def cb_cancel(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        did = c.data.split(":", 1)[1]
        d = DEALS.get(did)
        if not d:
            return bot.answer_callback_query(c.id, "Сделка не найдена", show_alert=True)
        if p["user_id"] not in (d["from"], d["to"]):
            return bot.answer_callback_query(c.id, "Не твоя сделка", show_alert=True)
        d["status"] = "cancelled"
        try:
            bot.edit_message_text("❌ Сделка отменена.", c.message.chat.id,
                                  c.message.message_id,
                                  reply_markup=types.InlineKeyboardMarkup().add(
                                      btn("‹ Трейд", "trade")))
        except Exception:
            pass
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("tradeok:"))
    def cb_ok(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        did = c.data.split(":", 1)[1]
        d = DEALS.get(did)
        if not d or d["status"] != "pending":
            return bot.answer_callback_query(c.id, "Сделка уже неактуальна", show_alert=True)
        if p["user_id"] != d["to"]:
            return bot.answer_callback_query(c.id, "Решает тот, кому предложили",
                                             show_alert=True)
        reason = apply_deal(db, d)
        if reason:
            return bot.answer_callback_query(c.id, reason, show_alert=True)
        d["status"] = "done"
        body = ("✅ <b>Сделка прошла.</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Машины, вещи, бизнесы и деньги переоформлены.")
        try:
            bot.edit_message_text(body, c.message.chat.id, c.message.message_id,
                                  reply_markup=types.InlineKeyboardMarkup().add(
                                      btn("‹ Трейд", "trade")))
        except Exception:
            pass
        try:
            bot.send_message(d["from"], "✅ Сделка с ID " + str(d["to"]) + " прошла.")
        except Exception:
            pass
        bot.answer_callback_query(c.id, "Готово")

    def apply_deal(db, d):
        a, b = d["from"], d["to"]
        pa, pb = db.get_player(a), db.get_player(b)
        if not pa or not pb:
            return "Участник не найден"
        give, want = d["give"], d["want"]
        for tag in give:
            if not owns(db, a, tag):
                return "У тебя нет: " + item_line(tag) + " — сделка недействительна"
        for tag in want:
            if not owns(db, b, tag):
                return "Партнёр уже не владеет: " + item_line(tag)
        money = d.get("money") or 0
        back = d.get("return_money") or 0
        if money and pa["balance"] < money:
            return "Не хватает на доплату"
        if back and pb["balance"] < back:
            return "У партнёра нет денег на доплату"
        for tag in give:
            transfer(db, a, b, tag)
        for tag in want:
            transfer(db, b, a, tag)
        if money:
            db.bump_week(a["user_id"], "trades_week", 1)
            db.add_money(a, -money, "трейд: доплата")
            db.add_money(b, money, "трейд: доплата")
        if back:
            db.add_money(b, -back, "трейд: доплата")
            db.add_money(a, back, "трейд: доплата")
        db.add_xp(a, 5)
        db.add_xp(b, 5)
        return None

    def owns(db, uid, tag):
        kind, _, key = tag.partition(":")
        if kind == "car":
            return key in db.cars_of(uid)
        if kind == "cloth":
            return db.own_clothes(uid, key)
        return any(bz["kind"] == key for bz in db.businesses_of(uid))

    def transfer(db, src, dst, tag):
        kind, _, key = tag.partition(":")
        if kind == "car":
            db.move_car(src, dst, key)
        elif kind == "cloth":
            db.move_clothes(src, dst, key)
        else:
            row = [bz for bz in db.businesses_of(src) if bz["kind"] == key]
            city = row[0]["city"] if row else ""
            db.move_business(src, dst, key, city)
