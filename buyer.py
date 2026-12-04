"""Скупщик: принимает любые предметы за 50% от цены.

Одежда — по цене из прайса. Товары магазинов — по цене витрины.
Что не найдено в прайсе (награды, редкие вещи, лут), оценивается
по минимальной ставке за единицу.
"""

from telebot import types

import config
import logic

SHARE = 0.5
FALLBACK_PRICE = 2_000     # оценка предмета, которого нет в прайсе
PAGE = 6


def price_of(item):
    """Сколько предмет стоит по прайсу."""
    for group in config.SHOP_GOODS.values():
        for g in group:
            if g[0] == item:
                return int(g[2])
    for group in config.SHOP_TECH.values():
        for g in group:
            if g[0] == item:
                return int(g[2])
    cloth = config.CLOTHES.get(item)
    if cloth:
        return int(cloth.get("price", FALLBACK_PRICE))
    try:
        import rare
        spec = (rare.RARE or {}).get(item)
        if spec and spec.get("price"):
            return int(spec["price"])
    except Exception:
        pass
    return FALLBACK_PRICE


def buy_price(item):
    return max(100, int(price_of(item) * SHARE))


def register_buyer(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def screen(c, p, page=0, notice=None):
        uid = p["user_id"]
        rows = db.inventory_of(uid)
        head = (notice + "\n\n") if notice else ""
        if not rows:
            kb = types.InlineKeyboardMarkup(row_width=1)
            kb.add(btn("‹ Ещё", "more"))
            return send_or_edit(
                c,
                head + "🏪 <b>СКУПЩИК</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Купит всё: одежду, товары, награды. Половина цены — "
                "наличными сразу.\n\n<i>Инвентарь пуст.</i>", kb)

        start = page * PAGE
        chunk = rows[start:start + PAGE]
        kb = types.InlineKeyboardMarkup(row_width=1)
        lines = []
        total = 0
        for r in chunk:
            item = r["item"]
            got = buy_price(item)
            total += got
            name = (config.CLOTHES.get(item) or {}).get("name") or item
            lines.append("· " + name + " — <b>" + logic.money(got) + "</b>")
            kb.add(btn("💸 " + name[:20] + " · " + logic.money(got),
                       "buy_sell:" + str(r["id"])))
        if start + PAGE < len(rows):
            kb.add(btn("➡️ Дальше", "buyer_page:" + str(page + 1)))
        if page > 0:
            kb.add(btn("⬅️ Назад", "buyer_page:" + str(page - 1)))
        kb.add(btn("💰 Сдать страницу · " + logic.money(total),
                   "buyer_page_sell:" + str(page)))
        kb.add(btn("‹ Ещё", "more"))
        send_or_edit(
            c,
            head + "🏪 <b>СКУПЩИК</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Берёт всё за <b>50%</b> от цены, без разговоров.\n"
            "Предметов в инвентаре: <b>" + str(len(rows)) + "</b>\n\n"
            + "\n".join(lines)
            + "\n\n<i>Жми на предмет или сдай всю страницу разом.</i>", kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "buyer")
    def cb_buyer(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buyer_page:"))
    def cb_page(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        page = int(c.data.split(":", 1)[1])
        screen(c, p, page=max(0, page))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buy_sell:"))
    def cb_sell_one(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rid = int(c.data.split(":", 1)[1])
        row = next((r for r in db.inventory_of(p["user_id"]) if r["id"] == rid), None)
        if not row:
            return bot.answer_callback_query(c.id, "Уже сдано", show_alert=True)
        money = buy_price(row["item"])
        db.conn.execute("DELETE FROM inventory WHERE id = ?", (rid,))
        db.conn.commit()
        db.add_money(p["user_id"], money, "сбыт скупщику")
        screen(c, db.get_player(p["user_id"]),
               page=0, notice="💸 Сдано за " + logic.money(money))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buyer_page_sell:"))
    def cb_sell_page(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        page = int(c.data.split(":", 1)[1])
        rows = db.inventory_of(p["user_id"])
        chunk = rows[page * PAGE:(page + 1) * PAGE]
        if not chunk:
            return bot.answer_callback_query(c.id, "Нечего сдавать", show_alert=True)
        total = 0
        for r in chunk:
            total += buy_price(r["item"])
            db.conn.execute("DELETE FROM inventory WHERE id = ?", (r["id"],))
        db.conn.commit()
        db.add_money(p["user_id"], total, "сбыт скупщику")
        screen(c, db.get_player(p["user_id"]), page=0,
               notice="💸 Сдано " + str(len(chunk)) + " предметов за "
               + logic.money(total))
