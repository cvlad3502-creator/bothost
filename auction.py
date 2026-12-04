"""Аукцион между игроками: выставляют машины, вещи и бизнесы.

Лот живёт 12 часов. Покупатель платит напрямую продавцу; переоформление
проходит только за выкуп, если лот ещё открыт.
"""

import time

from telebot import types

import config
import logic
import trade

LOT_TTL = 12 * 3600


def label_of(tag):
    kind, _, key = tag.partition(":")
    if kind == "car":
        return "🚗 " + trade.car_name(key)
    if kind == "cloth":
        spec = config.CLOTHES.get(key) or {}
        return "🧥 " + spec.get("name", key)
    spec = config.BUSINESSES.get(key) or {}
    return "🏪 " + spec.get("name", key)


def owned(db, uid, tag):
    kind, _, key = tag.partition(":")
    if kind == "car":
        return key in db.cars_of(uid)
    if kind == "cloth":
        return db.own_clothes(uid, key)
    return any(bz["kind"] == key for bz in db.businesses_of(uid))


def register_auction(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, notice=None):
        lots = db.auction_open()
        head = (notice + "\n\n") if notice else ""
        body = head + "🔨 <b>АУКЦИОН</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=1)
        if lots:
            for lot in lots[:10]:
                left = max(0, LOT_TTL - (int(time.time()) - lot["at"]))
                kb.add(btn(lot["label"] + " · " + logic.money(lot["bid"]),
                           "auc_lot:" + str(lot["id"])))
            body += "Лотов на торгах: <b>" + str(len(lots)) + "</b>\n"
        else:
            body += "Торги пусты. Выставь что-нибудь — покупатель найдётся.\n"
        kb.add(btn("🆕 Выставить лот", "auc_new"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "auction")
    def cb_auction(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("auc_lot:"))
    def cb_lot(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        aid = int(c.data.split(":", 1)[1])
        lot = db.auction_get(aid)
        if not lot:
            return bot.answer_callback_query(c.id, "Лот не найден", show_alert=True)
        left = max(0, LOT_TTL - (int(time.time()) - lot["at"]))
        mine = lot["seller"] == p["user_id"]
        body = (lot["label"] + "\n━━━━━━━━━━━━━━━━━━\n"
                "Продавец: ID " + str(lot["seller"]) + "\n"
                "Цена: <b>" + logic.money(lot["price"]) + "</b>\n"
                "Текущая ставка: <b>" + logic.money(lot["bid"]) + "</b>\n"
                "⏳ До конца: " + logic.human_time(left) + "\n")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if mine:
            kb.add(btn("✖️ Снять лот", "auc_cancel:" + str(aid)))
        elif lot["status"] == "open":
            kb.add(btn("💰 Купить за " + logic.money(lot["bid"]), "auc_buy:" + str(aid)))
        kb.add(btn("‹ Аукцион", "auction"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "auc_new")
    def cb_new(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        items = trade.item_options(db, p["user_id"])
        if not items:
            return bot.answer_callback_query(c.id, "Выставлять нечего", show_alert=True)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for tag, label, kind, raw in items:
            kb.add(btn(label, "auc_pick:" + tag))
        kb.add(btn("‹ Аукцион", "auction"))
        send_or_edit(c, "🆕 <b>Что выставляем?</b>\n━━━━━━━━━━━━━━━━━━\n"
                        "Выбери одну позицию.", kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("auc_pick:"))
    def cb_pick(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        tag = c.data.split(":", 1)[1]
        if not owned(db, p["user_id"], tag):
            return bot.answer_callback_query(c.id, "Нет у тебя", show_alert=True)
        kb = types.InlineKeyboardMarkup(row_width=3)
        for base in (100_000, 1_000_000, 10_000_000):
            kb.add(btn("от " + logic.money(base), "auc_start:" + tag + ":" + str(base)))
        kb.add(btn("‹ Аукцион", "auction"))
        send_or_edit(c, "💰 <b>Стартовая цена</b>\n━━━━━━━━━━━━━━━━━━\n"
                        + label_of(tag), kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("auc_start:"))
    def cb_start(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, tag, base = c.data.split(":", 2)
        if not owned(db, p["user_id"], tag):
            return bot.answer_callback_query(c.id, "Нет у тебя", show_alert=True)
        if len(db.auction_of(p["user_id"])) >= 3:
            return bot.answer_callback_query(c.id, "Не больше трёх лотов", show_alert=True)
        db.auction_add(p["user_id"], tag, label_of(tag), int(base))
        screen(c, db.get_player(p["user_id"]),
               "✅ Лот выставлен на 12 часов.")
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("auc_buy:"))
    def cb_buy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        aid = int(c.data.split(":", 1)[1])
        lot = db.auction_get(aid)
        if not lot or lot["status"] != "open":
            return bot.answer_callback_query(c.id, "Лот закрыт", show_alert=True)
        if lot["seller"] == p["user_id"]:
            return bot.answer_callback_query(c.id, "Свой же лот", show_alert=True)
        price = lot["bid"]
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        if not owned(db, lot["seller"], lot["tag"]):
            db.auction_close(aid, "cancelled")
            return bot.answer_callback_query(c.id, "Продавец больше не владеет",
                                             show_alert=True)
        db.add_money(p["user_id"], -price, "аукцион: покупка")
        db.add_money(lot["seller"], price, "аукцион: продажа")
        src = lot["seller"]
        tag = lot["tag"]
        if tag.startswith("car:"):
            db.move_car(src, p["user_id"], tag[4:])
        elif tag.startswith("cloth:"):
            db.move_clothes(src, p["user_id"], tag[6:])
        else:
            row = [bz for bz in db.businesses_of(src) if bz["kind"] == tag[4:]]
            db.move_business(src, p["user_id"], tag[4:],
                             row[0]["city"] if row else "")
        db.auction_close(aid, "sold")
        db.add_xp(p["user_id"], 8)
        try:
            bot.send_message(src, "🔨 Твой лот куплен за " + logic.money(price))
        except Exception:
            pass
        screen(c, db.get_player(p["user_id"]), "✅ Куплено за " + logic.money(price))
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("auc_cancel:"))
    def cb_cancel(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        aid = int(c.data.split(":", 1)[1])
        lot = db.auction_get(aid)
        if not lot or lot["seller"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Не твой лот", show_alert=True)
        db.auction_close(aid, "cancelled")
        screen(c, p, "Лот снят.")
        bot.answer_callback_query(c.id)
