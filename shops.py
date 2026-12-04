"""Магазины: каталог витрин, листание карточками, автосалоны, терминал Бургер Кинга."""

import random
import time

from telebot import types

import config
import logic
import revenue
import scenes

PENDING = {}


def stars(n):
    return "\u2605" * n + "\u2606" * (5 - n)


def slice_page(items, idx):
    idx = max(0, min(idx, len(items) - 1))
    return items[idx], idx


def shop_catalog(key):
    """Позиции витрины: [(id, имя, цена)] — товары, одежда, машины, техника."""
    info = config.SHOPINFO.get(key) or {}
    kind = info.get("kind")
    rows = []
    if kind == "cars":
        for ck in config.SALON_ORDER.get(key, []):
            car = config.CARS_SALON.get(ck)
            if car:
                rows.append((ck, car["name"], car["price"]))
        return rows
    if kind in ("planes", "helis", "yachts"):
        for v in config.vehicles_of(key):
            rows.append((v[0], v[1], v[2]))
        return rows
    if kind == "clothes":
        for ck, it in config.CLOTHES.items():
            rows.append((ck, it["name"], it["price"]))
        return rows
    if kind == "food":
        for g in config.BURGER_MENU:
            rows.append((g[0], g[1], g[2]))
        return rows
    if kind == "goods" and key == "tech":
        for group in config.SHOP_TECH.values():
            for g in group:
                rows.append((g[0], g[1], g[2]))
        return rows
    for g in config.shop_goods(key):
        rows.append((g[0], g[1], g[2]))
    return rows


def stock_key(shop, item):
    return "stk_" + shop + "_" + item


def stock_of(db, user_id, shop, item):
    return db.counter(user_id, stock_key(shop, item))


def stock_cap_of(db, user_id, shop):
    """Сколько единиц одной позиции держит полка купленного магазина."""
    base = config.shop_cap(shop)
    lvl = min(db.counter(user_id, "shopup_" + shop + "_stock"),
              len(config.SHOP_UPGRADES["stock"]["levels"]) - 1)
    return int(base * (1 + config.SHOP_UPGRADES["stock"]["bonus"][lvl]))


def stock_total(db, user_id, shop):
    return sum(stock_of(db, user_id, shop, i) for i, _, _ in shop_catalog(shop))


def stock_capacity(db, user_id, shop):
    return stock_cap_of(db, user_id, shop) * len(shop_catalog(shop))


def is_owned(db, user_id, shop):
    return db.counter(user_id, "shop_own_" + shop) > 0


def take_stock(db, user_id, shop, item):
    """Списывает единицу товара. У государственного магазина полки бесконечны."""
    if not is_owned(db, user_id, shop):
        return True
    if stock_of(db, user_id, shop, item) <= 0:
        return False
    db.bump(user_id, stock_key(shop, item), -1)
    return True


def stock_line(db, user_id, shop, item):
    """Строка остатка в карточке: бесконечно у государства, счётчик у своего."""
    if not is_owned(db, user_id, shop):
        return "\U0001F4E6 Запас: бесконечно (магазин государственный)\n"
    have = stock_of(db, user_id, shop, item)
    cap = stock_cap_of(db, user_id, shop)
    return "\U0001F4E6 На полке: <b>" + str(have) + "/" + str(cap) + "</b>\n"


def _int_arg(data, n, default=0):
    """Берёт n-й аргумент callback как число; битые кнопки дают default."""
    parts = str(data).split(":")
    if len(parts) <= n:
        return default
    tail = parts[n]
    return int(tail) if tail.lstrip("-").isdigit() else default


def wholesale(price):
    return max(1, int(price * config.SHOP_WHOLESALE))


def show_photo(bot, c, buf, caption, kb):
    try:
        bot.edit_message_media(
            types.InputMediaPhoto(buf, caption=caption, parse_mode="HTML"),
            c.message.chat.id, c.message.message_id, reply_markup=kb,
        )
    except Exception:
        try:
            bot.delete_message(c.message.chat.id, c.message.message_id)
        except Exception:
            pass
        buf.seek(0)
        bot.send_photo(c.message.chat.id, buf, caption=caption, reply_markup=kb)


def register_shop(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def shops(city):
        return config.shops_in_city(city)

    # ------------------------------------------------------------ каталог --
    @bot.callback_query_handler(func=lambda c: c.data == "shop")
    def cb_shop(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        shop_card(bot, c, p, 0)

    def shop_card(bot, c, p, idx):
        keys = shops(p["city"])
        key, idx = slice_page(keys, idx)
        info = config.shop_info(key)
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.row(btn("\u25c0", "shoppage:" + str(idx - 1)), btn("\u25b6", "shoppage:" + str(idx + 1)))
        own = db.counter(p["user_id"], "shop_own_" + key) > 0
        price = config.shop_price(key)
        kb.row(btn("\U0001F6AA Войти в магазин", "enter:" + key))
        if own:
            kb.row(btn("\u2705 Твой магазин · выручка", "ownshop:" + key))
        else:
            kb.row(btn("\U0001F4BC Купить магазин · " + logic.money(price), "buyshop:" + key))
        kb.row(btn("\U0001F3E2 Список магазинов", "shoplist"), btn("\u2039 В меню", "menu"))
        caption = (
            info["emoji"] + " <b>" + info["name"] + "</b>\n"
            "🏢 <i>Магазины · " + info["short"] + " · " + str(idx + 1) + "/" + str(len(keys)) + "</i>\n\n"
            "「" + info["desc"] + "」\n\n"
            + stars(info["rating"]) + "\n"
            + ("\U0001F3E0 <b>Твой магазин</b>\n" if own else "")
            + ("📦 Запас на складе: <b>" + str(stock_total(db, p["user_id"], key)) + "/"
               + str(stock_capacity(db, p["user_id"], key)) + "</b>\n" if own else
               "\U0001F4E6 Запас: <b>без ограничений</b> (магазин государственный)\n")
            + "💼 Цена выкупа: <b>" + logic.money(price) + "</b>\n"
            + "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>"
        )
        show_photo(bot, c, scenes.shop_image(key), caption, kb)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buyshop:"))
    def cb_buyshop(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        info = config.SHOPINFO.get(key)
        if not info:
            return bot.answer_callback_query(c.id, "Нет такого магазина", show_alert=True)
        if db.counter(p["user_id"], "shop_own_" + key):
            return bot.answer_callback_query(c.id, "Этот магазин уже твой", show_alert=True)
        price = config.SHOP_PRICE.get(key, 10_000_000)
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(price - p["balance"]), show_alert=True)
        db.add_money(p["user_id"], -price, "выкуп магазина: " + key)
        db.set_counter(p["user_id"], "shop_own_" + key, 1)
        db.set_counter(p["user_id"], "shop_paid_" + key, int(time.time()))
        db.add_xp(p["user_id"], 60)
        idx = shops(p["city"]).index(key) if key in shops(p["city"]) else 0
        shop_card(bot, c, db.get_player(p["user_id"]), idx)
        bot.answer_callback_query(c.id, "Магазин твой!")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("ownshop:"))
    def cb_ownshop(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        return own_shop_panel(c, c.data.split(":", 1)[1])

    def own_shop_panel(c, key):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if not is_owned(db, p["user_id"], key):
            return bot.answer_callback_query(c.id, "Это не твой магазин", show_alert=True)
        info = config.shop_info(key)
        uid = p["user_id"]
        revenue.accrue(db, uid)
        p = db.get_player(uid)
        base = int(config.SHOP_PRICE.get(key, 10_000_000) * config.SHOP_INCOME)
        bonus = 0.0
        for up, spec in config.SHOP_UPGRADES.items():
            lvl = db.counter(uid, "shopup_" + key + "_" + up)
            lvl = min(lvl, len(spec["levels"]) - 1)
            bonus += spec["bonus"][lvl]
        daily = int(base * (1 + bonus))
        total = stock_total(db, uid, key)
        cap = stock_capacity(db, uid, key)
        ups = sum(db.counter(uid, "shopup_" + key + "_" + u) for u in config.SHOP_UPGRADES)
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("🚪 Товары", "enter:" + key))
        kb.add(btn("🛠 Улучшения", "shopup:" + key))
        kb.add(btn("🛒 Пополнение", "ssrest:" + key))
        kb.add(btn("📦 Запасы · " + str(total) + "/" + str(cap), "ssstock:" + key))
        kb.add(btn("‹ Магазины", "shop"))
        send_or_edit(
            c,
            info["emoji"] + " <b>" + info["name"] + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🏠 Магазин твой. Выручка — "
            + str(int(config.SHOP_INCOME * 100)) + "% выкупа в сутки.\n\n"
            + "📈 Доход: <b>" + logic.money(daily) + "</b>/сутки\n"
            + "🛠 Улучшений куплено: <b>" + str(ups) + "</b>\n"
            + "📦 Запас на складе: <b>" + str(total) + "/" + str(cap) + "</b>\n"
            + "↗️ Наценка: <b>+" + str(int(bonus * 100)) + "%</b>\n\n"
            + "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>",
            kb,
        )
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("shopup:"))
    def cb_shopup(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if not is_owned(db, p["user_id"], key):
            return bot.answer_callback_query(c.id, "Это не твой магазин", show_alert=True)
        rows = []
        kb = types.InlineKeyboardMarkup(row_width=1)
        for up, spec in config.SHOP_UPGRADES.items():
            lvl = db.counter(p["user_id"], "shopup_" + key + "_" + up)
            maxlvl = len(spec["levels"]) - 1
            if lvl >= maxlvl:
                kb.add(btn("✅ " + spec["name"] + " · макс.", "noop"))
                rows.append("▪️ <b>" + spec["name"] + "</b> · " + str(lvl) + "/"
                            + str(maxlvl) + " · максимум")
                continue
            price = spec["levels"][lvl + 1]
            kb.add(btn("⬆️ " + spec["name"] + " → " + str(lvl + 1) + " ур. · "
                       + logic.money(price), "shopupbuy:" + key + ":" + up))
            rows.append("▪️ <b>" + spec["name"] + "</b> · ур. " + str(lvl) + "/"
                        + str(maxlvl) + "\n     " + spec["desc"]
                        + "\n     цена: " + logic.money(price))
        kb.add(btn("‹ Магазин", "ownshop:" + key))
        send_or_edit(
            c,
            "🛠 <b>Улучшения · " + config.shop_name(key) + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n\n"
            + "\n\n".join(rows),
            kb,
        )
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("shopupbuy:"))
    def cb_shopupbuy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, key, up = c.data.split(":", 2)
        if not is_owned(db, p["user_id"], key):
            return bot.answer_callback_query(c.id, "Это не твой магазин", show_alert=True)
        spec = config.SHOP_UPGRADES.get(up)
        if not spec:
            return bot.answer_callback_query(c.id, "Нет такого улучшения", show_alert=True)
        lvl = db.counter(p["user_id"], "shopup_" + key + "_" + up)
        if lvl >= len(spec["levels"]) - 1:
            return bot.answer_callback_query(c.id, "Уже максимум", show_alert=True)
        price = spec["levels"][lvl + 1]
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(price - p["balance"]), show_alert=True)
        db.add_money(p["user_id"], -price, "улучшение магазина: " + spec["name"])
        db.set_counter(p["user_id"], "shopup_" + key + "_" + up, lvl + 1)
        bot.answer_callback_query(c.id, "Улучшено: " + spec["name"])
        return cb_shopup(c)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("ssrest:"))
    def cb_ssrest(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if not is_owned(db, p["user_id"], key):
            return bot.answer_callback_query(c.id, "Это не твой магазин", show_alert=True)
        cap = stock_cap_of(db, p["user_id"], key)
        rows = []
        kb = types.InlineKeyboardMarkup(row_width=1)
        for item, name, price in shop_catalog(key)[:20]:
            have = stock_of(db, p["user_id"], key, item)
            cost = wholesale(price)
            kb.add(btn("📥 " + name[:26] + " · " + logic.money(cost)
                       + "  (" + str(have) + "/" + str(cap) + ")",
                       "ssbuy:" + key + ":" + item))
            rows.append("▪️ <b>" + name + "</b> · " + str(have) + "/" + str(cap)
                        + " · опт " + logic.money(cost))
        full_cost = 0
        need_total = 0
        for item, name, price in shop_catalog(key):
            have = stock_of(db, p["user_id"], key, item)
            need = max(0, cap - have)
            need_total += need
            full_cost += wholesale(price) * need
        if need_total:
            label = ("⬆️ Заполнить полки · " + logic.money(full_cost)
                     if p["balance"] >= full_cost else
                     "⬆️ Купить сколько хватит · до " + logic.money(p["balance"]))
            kb.add(btn(label, "ssfill:" + key))
        kb.add(btn("‹ Магазин", "ownshop:" + key))
        send_or_edit(
            c,
            "🛒 <b>Пополнение · " + config.shop_name(key) + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Закупка оптом по " + str(int(config.SHOP_WHOLESALE * 100))
            + "% от цены на полке. Полка — <b>" + str(cap) + "</b> единиц позиции.\n\n"
            + "\n".join(rows)
            + "\n\n💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>",
            kb,
        )
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("ssfill:"))
    def cb_ssfill(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if not is_owned(db, p["user_id"], key):
            return bot.answer_callback_query(c.id, "Это не твой магазин",
                                             show_alert=True)
        cap = stock_cap_of(db, p["user_id"], key)
        balance = p["balance"]
        units = 0
        spent = 0
        for item, name, price in shop_catalog(key):
            cost = wholesale(price)
            if cost <= 0:
                continue
            free = cap - stock_of(db, p["user_id"], key, item)
            if free <= 0:
                continue
            can = int((balance - spent) // cost)
            if can <= 0:
                continue
            take = min(free, can)
            db.bump(p["user_id"], stock_key(key, item), take)
            spent += cost * take
            units += take
            if spent >= balance:
                break
        if not units:
            return bot.answer_callback_query(
                c.id, "Не хватает денег даже на одну позицию",
                show_alert=True)
        db.add_money(p["user_id"], -spent, "пополнение магазина")
        total = stock_total(db, p["user_id"], key)
        full = stock_capacity(db, p["user_id"], key)
        c.data = "ssrest:" + key
        cb_ssrest(c)
        bot.answer_callback_query(
            c.id, "Куплено " + str(units) + " шт за " + logic.money(spent)
            + ". Запас " + str(total) + "/" + str(full), show_alert=True)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("ssbuy:"))
    def cb_ssbuy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, key, item = c.data.split(":", 2)
        if not is_owned(db, p["user_id"], key):
            return bot.answer_callback_query(c.id, "Это не твой магазин", show_alert=True)
        found = [r for r in shop_catalog(key) if r[0] == item]
        if not found:
            return bot.answer_callback_query(c.id, "Нет такой позиции", show_alert=True)
        item, name, price = found[0]
        cap = stock_cap_of(db, p["user_id"], key)
        if stock_of(db, p["user_id"], key, item) >= cap:
            return bot.answer_callback_query(
                c.id, "Полка забита — сначала продай запас", show_alert=True)
        cost = wholesale(price)
        if p["balance"] < cost:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(cost - p["balance"]), show_alert=True)
        free = cap - stock_of(db, p["user_id"], key, item)
        can = int(p["balance"] // cost) if cost else 0
        take = max(1, min(5, free, can))
        db.add_money(p["user_id"], -cost * take, "пополнение магазина: " + item)
        db.bump(p["user_id"], stock_key(key, item), take)
        bot.answer_callback_query(
            c.id, "Закуплено: " + name + " ×" + str(take))
        return cb_ssrest(c)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("ssstock:"))
    def cb_ssstock(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if not is_owned(db, p["user_id"], key):
            return bot.answer_callback_query(c.id, "Это не твой магазин", show_alert=True)
        cap = stock_cap_of(db, p["user_id"], key)
        catalog = shop_catalog(key)
        filled = 0
        empties = []
        rows = []
        for item, name, price in catalog:
            have = stock_of(db, p["user_id"], key, item)
            if have >= cap:
                filled += 1
            if have == 0:
                empties.append(name)
            rows.append((have, name))
        # неполные — вперёд: видно, что докупить
        rows.sort(key=lambda r: (r[0] >= cap, r[0]))
        shown = 25
        body = "📦 <b>Запасы · " + config.shop_name(key) + "</b>\n"
        body += "━━━━━━━━━━━━━━━━━━\n"
        body += ("📥 Забито <b>" + str(filled) + "</b> из <b>"
                 + str(len(catalog)) + "</b> позиций\n")
        body += ("📦 Всего на складе: " + str(stock_total(db, p["user_id"], key))
                 + "/" + str(stock_capacity(db, p["user_id"], key)) + " шт\n")
        body += "Полка: <b>" + str(cap) + "</b> единиц позиции\n\n"
        body += "\n".join(
            ("▪️ " if h >= cap else "▫️ ") + n + " — <b>" + str(h) + "/"
            + str(cap) + "</b>" for h, n in rows[:shown]) or "Пусто"
        if len(rows) > shown:
            body += ("\n\n<i>…и ещё " + str(len(rows) - shown)
                     + " позиций, которые уже полны</i>")
        if empties:
            body += "\n\n⚠️ Пусто: " + str(len(empties)) + " поз. (" \
                + ", ".join(empties[:4]) + ("…" if len(empties) > 4 else "") + ")"
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("🛒 Пополнить", "ssrest:" + key))
        if filled < len(catalog):
            kb.add(btn("⬆️ Заполнить полки", "ssfill:" + key))
        kb.add(btn("‹ Магазин", "ownshop:" + key))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("shoppage:"))
    def cb_shoppage(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        n = _int_arg(c.data, 1)
        keys = shops(p["city"])
        n = 0 if n < 0 else (len(keys) - 1 if n >= len(keys) else n)
        shop_card(bot, c, p, n)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "shoplist")
    def cb_shoplist(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for key in shops(p["city"]):
            info = config.shop_info(key)
            kb.add(btn(info["emoji"] + " " + info["name"] + " · " + stars(info["rating"]),
                       "enter:" + key))
        kb.add(btn("\u2039 В меню", "menu"))
        send_or_edit(c, "🏢 <b>Магазины</b>\n━━━━━━━━━━━━━━━━━━\nВыбери витрину.", kb)
        bot.answer_callback_query(c.id)

    # ---------------------------------------------------------- вход в магазин --
    @bot.callback_query_handler(func=lambda c: c.data.startswith("enter:"))
    def cb_enter(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if key == "wear":
            return clothes_list(bot, db, btn, send_or_edit, upd_from, c)
        if key == "wear_x":
            opener = CLOTHES_CARD.get("open")
            if opener:
                return opener(c, bot)
            return bot.answer_callback_query(c.id, "Магазин одежды недоступен", show_alert=True)
        if key == "burger":
            return terminal(c, p, 0)
        if key in config.SALON_ORDER:
            return car_card(bot, c, p, key, 0)
        if key in ("avia", "heli", "yacht"):
            return veh_card(bot, c, p, key, 0)
        if key == "tech":
            return tech_menu(c, p)
        goods = config.shop_goods(key)
        if goods:
            return product_card(bot, c, p, key, 0)
        return bot.answer_callback_query(c.id, "Магазин пуст", show_alert=True)

    # ---------------------------------------------------------- товары ----
    def tech_menu(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        lines = []
        kb = types.InlineKeyboardMarkup(row_width=1)
        for group, title in config.TECH_GROUPS.items():
            goods = config.SHOP_TECH[group]
            kb.add(btn(title, "techgrp:" + group))
            lines.append(title + " — от " + logic.money(min(g[2] for g in goods)))
        kb.row(btn("‹ Магазины", "shop"), btn("‹ В меню", "menu"))
        send_or_edit(
            c,
            head + "💻 <b>Магазин техники «Чип и Дейл»</b>\n"
            "━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines) +
            "\n\n💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>",
            kb,
        )
        bot.answer_callback_query(c.id)

    def tech_card(bot, c, p, group, idx):
        goods = config.SHOP_TECH[group]
        item, idx = slice_page(goods, idx)
        gkey, name, price, energy, desc, emoji = item
        kb = types.InlineKeyboardMarkup(row_width=3)
        kb.row(btn("\u25c0", "techpage:" + group + ":" + str(idx - 1)),
               btn("🛍 " + str(idx + 1) + "/" + str(len(goods)), "noop"),
               btn("\u25b6", "techpage:" + group + ":" + str(idx + 1)))
        kb.row(btn("💳 Купить · " + logic.money(price), "buytech:" + group + ":" + gkey))
        kb.row(btn("‹ Техника", "tech"), btn("‹ В меню", "menu"))
        own = db.counter(p["user_id"], "tech_" + gkey)
        caption = (
            emoji + " <b>" + name + "</b>\n"
            "🏢 <i>Техника · " + str(idx + 1) + "/" + str(len(goods)) + "</i>\n\n"
            + "「" + desc + "」\n\n"
            + ("💵 Стоимость: <b>" + logic.money(price) + "</b>\n" if price else "")
            + ("✅ Куплено: " + str(own) + "\n" if own else "")
            + "👛 Кошелёк: " + logic.money(p["balance"])
        )
        show_photo(bot, c, scenes.product_image(gkey, emoji), caption, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "tech")
    def cb_tech(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        tech_menu(c, p)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("techgrp:"))
    def cb_techgrp(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        tech_card(bot, c, p, c.data.split(":", 1)[1], 0)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("techpage:"))
    def cb_techpage(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3 or not parts[2].lstrip("-").isdigit():
            return bot.answer_callback_query(
                c.id, "Кнопка устарела — открой магазин заново", show_alert=True)
        group, n = parts[1], int(parts[2])
        goods = config.SHOP_TECH[group]
        n = 0 if n < 0 else (len(goods) - 1 if n >= len(goods) else n)
        tech_card(bot, c, p, group, n)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buytech:"))
    def cb_buytech(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, group, gkey = c.data.split(":", 2)
        found = [g for g in config.SHOP_TECH[group] if g[0] == gkey]
        if not found:
            return bot.answer_callback_query(c.id, "Нет такого товара", show_alert=True)
        gkey, name, price, energy, desc, emoji = found[0]
        if gkey.startswith("tech_pc_rig") or gkey == "tech_pc_jumbo":
            if not logic.housing_state(db, p):
                return bot.answer_callback_query(
                    c.id, "Ферме нужно помещение — купи жильё.", show_alert=True)
            if gkey == "tech_pc_jumbo" and not any(
                    k in ("house", "apartment") for k in logic.housing_state(db, p)):
                return bot.answer_callback_query(
                    c.id, "Такая мощность только для дома или большой квартиры.",
                    show_alert=True)
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает " + logic.money(price - p["balance"]),
                                             show_alert=True)
        db.add_money(p["user_id"], -price, "техника: " + name)
        db.add_item(p["user_id"], gkey)
        db.bump(p["user_id"], "tech_" + gkey)
        db.bump(p["user_id"], "shop")
        bot.answer_callback_query(c.id, "Куплено: " + name)
        idx = [g[0] for g in config.SHOP_TECH[group]].index(gkey)
        tech_card(bot, c, db.get_player(p["user_id"]), group, idx)

    def product_card(bot, c, p, key, idx):
        info = config.shop_info(key)
        goods = config.shop_goods(key)
        item, idx = slice_page(goods, idx)
        gkey, name, price, energy, desc, emoji = item
        kb = types.InlineKeyboardMarkup(row_width=3)
        kb.row(btn("\u25c0", "gpage:" + key + ":" + str(idx - 1)),
               btn("\U0001F6CD " + str(idx + 1) + "/" + str(len(goods)), "noop"),
               btn("\u25b6", "gpage:" + key + ":" + str(idx + 1)))
        kb.row(btn("\U0001F4B3 Купить · " + logic.money(price), "buyprod:" + key + ":" + gkey))
        kb.row(btn("\U0001F4E6 Под заказ · " + logic.money(int(price * 1.2)),
                   "orderprod:" + key + ":" + gkey))
        kb.row(btn("\u2039 Магазины", "shop"))
        caption = (
            emoji + " <b>" + name + "</b>\n"
            "🏢 <i>" + info["name"] + " · " + str(idx + 1) + "/" + str(len(goods)) + "</i>\n\n"
            + "「" + desc + "」\n\n"
            + ("⚡ +" + str(energy) + " сил\n" if energy else "")
            + "💵 Стоимость: <b>" + logic.money(price) + "</b>\n"
            + stock_line(db, p["user_id"], key, gkey)
            + "👛 Кошелёк: " + logic.money(p["balance"])
        )
        show_photo(bot, c, scenes.product_image(gkey, emoji), caption, kb)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("gpage:"))
    def cb_gpage(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3 or not parts[2].lstrip("-").isdigit():
            return bot.answer_callback_query(c.id, "Кнопка устарела — открой магазин заново", show_alert=True)
        key, n = parts[1], int(parts[2])
        goods = config.shop_goods(key)
        n = 0 if n < 0 else (len(goods) - 1 if n >= len(goods) else n)
        product_card(bot, c, p, key, n)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "noop")
    def cb_noop(c):
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buyprod:"))
    def cb_buyprod(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, key, gkey = c.data.split(":", 2)
        found = [g for g in config.shop_goods(key) if g[0] == gkey]
        if not found:
            return bot.answer_callback_query(c.id, "Нет такого товара", show_alert=True)
        gkey, name, price, energy, desc, emoji = found[0]
        if not take_stock(db, p["user_id"], key, gkey):
            return bot.answer_callback_query(
                c.id, "На полке закончилось — пополни склад", show_alert=True)
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает " + logic.money(price - p["balance"]),
                                             show_alert=True)
        db.add_money(p["user_id"], -price, "магазин: " + gkey)
        db.add_item(p["user_id"], gkey)
        db.bump(p["user_id"], "shop")
        bot.answer_callback_query(c.id, "Куплено: " + name)
    @bot.callback_query_handler(func=lambda c: c.data.startswith("orderprod:"))
    def cb_orderprod(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, key, gkey = c.data.split(":", 2)
        found = [g for g in config.shop_goods(key) if g[0] == gkey]
        if not found:
            return bot.answer_callback_query(c.id, "Нет такого товара", show_alert=True)
        gkey, name, price, energy, desc, emoji = found[0]
        price = int(price * 1.2)
        if p["balance"] < price:
            return bot.answer_callback_query(
                c.id, "Не хватает " + logic.money(price - p["balance"]), show_alert=True)
        db.add_money(p["user_id"], -price, "заказ под доставку: " + gkey)
        db.add_item(p["user_id"], gkey)
        db.bump(p["user_id"], "shop")
        bot.answer_callback_query(c.id, "Привезли: " + name)
        idx = [g[0] for g in config.shop_goods(key)].index(gkey)
        product_card(bot, c, db.get_player(p["user_id"]), key, idx)

        idx = [g[0] for g in config.shop_goods(key)].index(gkey)
        product_card(bot, c, db.get_player(p["user_id"]), key, idx)

    # ---------------------------------------------------- терминал Кинг ---
    def terminal(c, p, idx):
        menu = config.BURGER_MENU
        item, idx = slice_page(menu, idx)
        gkey, name, price, energy, desc, emoji = item
        kb = types.InlineKeyboardMarkup(row_width=3)
        kb.row(btn("\u25c0", "bkpage:" + str(idx - 1)),
               btn("\U0001F5A5 " + str(idx + 1) + "/" + str(len(menu)), "noop"),
               btn("\u25b6", "bkpage:" + str(idx + 1)))
        kb.row(btn("\U0001F4B3 Оплатить картой · " + logic.money(price), "bkpays:" + gkey))
        kb.row(btn("\u2039 Магазины", "shop"))
        order = PENDING.get((c.from_user.id, gkey))
        wait = ""
        if order and order > time.time():
            left = int(order - time.time())
            wait = "\n\n\u23F3 Заказ готовится, ещё " + str(left) + " сек."
        caption = (
            emoji + " <b>" + name + "</b>\n"
            "\U0001F5A5 <i>Терминал · Бургер Кинг · " + str(idx + 1) + "/" + str(len(menu)) + "</i>\n\n"
            + "「" + desc + "」\n\n"
            + ("⚡ +" + str(energy) + " сил\n" if energy else "")
            + "💵 К оплате: <b>" + logic.money(price) + "</b>\n"
            + "👛 Кошелёк: " + logic.money(p["balance"]) + wait
        )
        show_photo(bot, c, scenes.product_image(gkey, emoji), caption, kb)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("bkpage:"))
    def cb_bkpage(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        n = _int_arg(c.data, 1)
        n = 0 if n < 0 else (len(config.BURGER_MENU) - 1 if n >= len(config.BURGER_MENU) else n)
        terminal(c, p, n)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("bkpays:"))
    def cb_bkpays(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        gkey = c.data.split(":", 1)[1]
        found = [g for g in config.BURGER_MENU if g[0] == gkey]
        if not found:
            return bot.answer_callback_query(c.id, "Нет такого", show_alert=True)
        gkey, name, price, energy, desc, emoji = found[0]
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает " + logic.money(price - p["balance"]),
                                             show_alert=True)
        PENDING[(c.from_user.id, gkey)] = time.time() + 60
        db.add_money(p["user_id"], -price, "терминал: " + gkey)
        db.add_item(p["user_id"], gkey, now=int(time.time()) + 60)
        idx = [g[0] for g in config.BURGER_MENU].index(gkey)
        bot.answer_callback_query(c.id, "Оплачено! Ждите 60 секунд", show_alert=True)
        terminal(c, db.get_player(p["user_id"]), idx)

    # -------------------------------------------------------- автосалоны --
    @bot.callback_query_handler(func=lambda c: c.data.startswith("carpage:"))
    def cb_carpage(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3 or not parts[2].lstrip("-").isdigit():
            return bot.answer_callback_query(c.id, "Кнопка устарела — открой магазин заново", show_alert=True)
        car_card(bot, c, p, parts[1], int(parts[2]))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buycar:"))
    def cb_buycar(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        _, key, ckey = c.data.split(":", 2)
        car = config.CARS_SALON.get(ckey)
        if not car:
            return bot.answer_callback_query(c.id, "Нет такой машины", show_alert=True)
        if ckey in db.cars_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Уже в гараже", show_alert=True)
        if p["balance"] < car["price"]:
            return bot.answer_callback_query(c.id, "Не хватает " + logic.money(car["price"] - p["balance"]),
                                             show_alert=True)
        take_stock(db, p["user_id"], key, ckey)
        db.add_money(p["user_id"], -car["price"], "машина: " + ckey)
        db.add_car(p["user_id"], ckey)
        db.bump(p["user_id"], "cars")
        db.add_xp(p["user_id"], 25)
        bot.answer_callback_query(c.id, "Куплено: " + car["name"])
        n = [k for k in config.SALON_ORDER[key] if k in config.CARS_SALON].index(ckey)
        car_card(bot, c, db.get_player(p["user_id"]), key, n)

    def car_card(bot, c, p, key, idx):
        info = config.shop_info(key)
        order = [k for k in config.SALON_ORDER[key] if k in config.CARS_SALON]
        ckey, idx = slice_page(order, idx)
        car = config.CARS_SALON[ckey]
        owned = ckey in db.cars_of(p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=3)
        kb.row(btn("\u25c0", "carpage:" + key + ":" + str(idx - 1)),
               btn("\U0001F697 " + str(idx + 1) + "/" + str(len(order)), "noop"),
               btn("\u25b6", "carpage:" + key + ":" + str(idx + 1)))
        if owned:
            kb.row(btn("\u2705 Уже в гараже", "noop"))
        else:
            kb.row(btn("\U0001F4B3 Купить · " + logic.money(car["price"]), "buycar:" + key + ":" + ckey))
        kb.row(btn("\u2039 Магазины", "shop"))
        caption = (
            car["emoji"] + " <b>" + car["name"] + "</b>\n"
            "🏢 <i>" + info["name"] + " · " + str(idx + 1) + "/" + str(len(order)) + "</i>\n\n"
            + "「" + car["desc"] + "」\n\n"
            + "🏷 Класс: " + car["cls"] + "\n"
            + "⚙️ Двигатель: " + car["engine"] + "\n"
            + "🚀 Максимум: " + str(car["top"]) + " км/ч\n\n"
            + "💵 Стоимость: <b>" + logic.money(car["price"]) + "</b>\n"
            + "👛 Кошелёк: " + logic.money(p["balance"])
        )
        show_photo(bot, c, scenes.car_image(ckey, key), caption, kb)


    # ---------------------------------------------------- транспорт (салоны) --
    @bot.callback_query_handler(func=lambda c: c.data.startswith("vehpage:"))
    def cb_vehpage(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3 or not parts[2].lstrip("-").isdigit():
            return bot.answer_callback_query(
                c.id, "Кнопка устарела — открой магазин заново", show_alert=True)
        veh_card(bot, c, p, parts[1], int(parts[2]))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buyveh:"))
    def cb_buyveh(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        parts = c.data.split(":", 2)
        if len(parts) < 3:
            return bot.answer_callback_query(c.id, "Нет такого", show_alert=True)
        key, vkey = parts[1], parts[2]
        rows = config.vehicles_of(key)
        found = [r for r in rows if r[0] == vkey]
        if not found:
            return bot.answer_callback_query(c.id, "Нет такого", show_alert=True)
        vkey, name, price, desc = found[0]
        if vkey in db.cars_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Уже куплено", show_alert=True)
        if p["balance"] < price:
            return bot.answer_callback_query(c.id, "Не хватает " + logic.money(price - p["balance"]),
                                             show_alert=True)
        db.add_money(p["user_id"], -price, "техника: " + vkey)
        db.add_car(p["user_id"], vkey)
        db.bump(p["user_id"], "cars")
        db.add_xp(p["user_id"], 30)
        bot.answer_callback_query(c.id, "Куплено: " + name)
        veh_card(bot, c, db.get_player(p["user_id"]), key, [r[0] for r in rows].index(vkey))

    def veh_card(bot, c, p, key, idx):
        info = config.shop_info(key)
        rows = config.vehicles_of(key)
        if not rows:
            return bot.answer_callback_query(c.id, "Магазин пуст", show_alert=True)
        idx = max(0, min(idx, len(rows) - 1))
        vkey, name, price, desc = rows[idx]
        owned = vkey in db.cars_of(p["user_id"])
        kb = types.InlineKeyboardMarkup(row_width=3)
        kb.row(btn("\u25c0", "vehpage:" + key + ":" + str(idx - 1)),
               btn(info["emoji"] + " " + str(idx + 1) + "/" + str(len(rows)), "noop"),
               btn("\u25b6", "vehpage:" + key + ":" + str(idx + 1)))
        if owned:
            kb.row(btn("\u2705 Уже куплено", "noop"))
        else:
            kb.row(btn("\U0001F4B3 Купить · " + logic.money(price), "buyveh:" + key + ":" + vkey))
        kb.row(btn("\u2039 Магазины", "shop"))
        caption = (
            info["emoji"] + " <b>" + name + "</b>\n"
            "🏢 <i>" + info["name"] + " · " + str(idx + 1) + "/" + str(len(rows)) + "</i>\n\n"
            + "「" + desc + "」\n\n"
            + "💵 Стоимость: <b>" + logic.money(price) + "</b>\n"
            + "👛 Кошелёк: " + logic.money(p["balance"])
        )
        show_photo(bot, c, scenes.product_image(vkey, info["emoji"]), caption, kb)





def clothes_list(bot, db, btn, send_or_edit, upd_from, c):
    p = upd_from(c)
    keys = list(config.CLOTHES)
    worn = db.worn_items(p["user_id"])
    kb = types.InlineKeyboardMarkup(row_width=2)
    for key in keys:
        it = config.CLOTHES[key]
        own = db.own_clothes(p["user_id"], key)
        mark = "✅ " if key in worn else ("🎒 " if own else "")
        kb.add(btn(mark + it["name"], "clothcard:" + key))
    kb.row(btn("‹ Магазины", "shop"))
    send_or_edit(
        c,
        "🧥 <b>Магазин одежды «Раптор»</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Выбери вещь — покажем карточку с фото.\n"
        "✅ надето · 🎒 в гардеробе\n\n"
        "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>",
        kb,
    )


def clothes_card_impl(bot, db, btn, send_or_edit, upd_from, c, idx):
    p = upd_from(c)
    keys = list(config.CLOTHES)
    key, idx = slice_page(keys, idx)
    it = config.CLOTHES[key]
    own = db.own_clothes(p["user_id"], key)
    worn = key in db.worn_items(p["user_id"])
    kb = types.InlineKeyboardMarkup(row_width=3)
    kb.row(btn("◀", "clpage:" + str(idx - 1)),
           btn("🧥 " + str(idx + 1) + "/" + str(len(keys)), "clist"),
           btn("▶", "clpage:" + str(idx + 1)))
    if not own:
        kb.row(btn("💳 Купить · " + logic.money(it["price"]), "buycloth:" + key))
    elif worn:
        kb.row(btn("🙈 Снять", "takeoff:" + key))
    else:
        kb.row(btn("✅ Надеть", "puton:" + key))
    kb.row(btn("‹ Список", "clist"), btn("‹ Магазины", "shop"))
    caption = (
        "🧥 <b>" + it["name"] + "</b>\n"
        "🏢 <i>Магазин одежды «Раптор» · " + str(idx + 1) + "/" + str(len(keys)) + "</i>\n\n"
        + "「" + it["desc"] + "」\n\n"
        + "🔥 Тепло: " + str(it["warmth"]) + "/3\n"
        + ("✅ Надето" if worn else ("🎒 В гардеробе" if own else "💵 " + logic.money(it["price"])))
        + "\n👛 Кошелёк: " + logic.money(p["balance"])
    )
    show_photo(bot, c, scenes.clothes_image(key), caption, kb)
    return key


CLOTHES_CARD = {}


def register_clothes(bot, db, btn, send_or_edit, upd_from, need_player_msg):
    def clothes_card(c, idx):
        return clothes_card_impl(bot, db, btn, send_or_edit, upd_from, c, idx)

    CLOTHES_CARD["open"] = lambda c, bot_: clothes_card(c, 0)

    @bot.callback_query_handler(func=lambda c: c.data == "wear_shop")
    def cb_wear_shop(c):
        if not upd_from(c):
            return need_player_msg(c)
        clothes_card(c, 0)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "clist")
    def cb_clothes_list(c):
        if not upd_from(c):
            return need_player_msg(c)
        clothes_list(bot, db, btn, send_or_edit, upd_from, c)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("clothcard:"))
    def cb_cloth_card(c):
        if not upd_from(c):
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        keys = list(config.CLOTHES)
        if key not in keys:
            return bot.answer_callback_query(
                c.id, "Вещь больше не продаётся", show_alert=True)
        clothes_card(c, keys.index(key))
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("clpage:"))
    def cb_clpage(c):
        n = _int_arg(c.data, 1)
        n = 0 if n < 0 else (len(config.CLOTHES) - 1 if n >= len(config.CLOTHES) else n)
        clothes_card(c, n)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("buycloth:"))
    def cb_buy_cloth(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        it = config.CLOTHES[key]
        if db.own_clothes(p["user_id"], key):
            return bot.answer_callback_query(c.id, "Уже куплено", show_alert=True)
        if p["balance"] < it["price"]:
            return bot.answer_callback_query(c.id, "Не хватает " + logic.money(it["price"] - p["balance"]),
                                             show_alert=True)
        db.add_money(p["user_id"], -it["price"], "одежда: " + key)
        db.add_clothes(p["user_id"], key, it["slot"])
        db.bump(p["user_id"], "wear")
        db.add_xp(p["user_id"], 5)
        bot.answer_callback_query(c.id, "Куплено: " + it["name"])
        clothes_card(c, list(config.CLOTHES).index(key))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("puton:"))
    def cb_puton(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        db.wear_clothes(p["user_id"], key, config.CLOTHES[key]["slot"])
        bot.answer_callback_query(c.id, "Надето")
        clothes_card(c, list(config.CLOTHES).index(key))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("takeoff:"))
    def cb_takeoff(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        db.take_off(p["user_id"], key)
        bot.answer_callback_query(c.id, "Снято")
        clothes_card(c, list(config.CLOTHES).index(key))
