"""Износ имущества и ремонт.

Машина и жильё теряют прочность от поездок и от времени. Поломка бьёт
по скорости поездок и по комфорту; ремонт возвращает прочность.
"""
import time

from telebot import types

import config
import logic

CAR_WEAR_PER_TRIP = 3
CAR_WEAR_DAY = 2
HOME_WEAR_DAY = 1
REPAIR_PER_PCT_CAR = 900
REPAIR_PER_PCT_HOME = 600


def car_pct(p):
    return max(0, min(100, int(p.get("wear_car") or 100)))


def home_pct(p):
    return max(0, min(100, int(p.get("wear_home") or 100)))


def car_speed(p):
    """Скорость падает: при 50% — на четверть, при 0% — пополам."""
    return 1.0 - 0.5 * (1 - car_pct(p) / 100.0)


def car_state(p):
    v = car_pct(p)
    if v > 80:
        return "🟢 в порядке"
    if v > 50:
        return "🟡 требует внимания"
    if v > 20:
        return "🟠 изношена"
    return "🔴 непригодна"


def register_wear(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def decay(p):
        """Естественный износ от времени: раз в сутки, максимум за 7 суток."""
        now = int(time.time())
        last = db.counter_at(p["user_id"], "wear_at")
        if not last:
            db.set_counter(p["user_id"], "wear_at", now)
            return p
        days = min(7, (now - last) // 86400)
        if days <= 0:
            return p
        db.set_counter(p["user_id"], "wear_at", now)
        car = max(0, car_pct(p) - CAR_WEAR_DAY * days)
        home = max(0, home_pct(p) - HOME_WEAR_DAY * days)
        db.conn.execute(
            "UPDATE players SET wear_car = ?, wear_home = ? WHERE user_id = ?",
            (car, home, p["user_id"]))
        db.conn.commit()
        return db.get_player(p["user_id"])

    def screen(c, p, notice=None):
        p = decay(p)
        head = (notice + "\n\n") if notice else ""
        cars = db.cars_of(p["user_id"])
        if cars:
            spec = config.CARS_SALON.get(cars[0]) or {}
            car_name = spec.get("name") or "машина"
        else:
            car_name = "машины нет"
        cost_car = max(0, 100 - car_pct(p)) * REPAIR_PER_PCT_CAR
        cost_home = max(0, 100 - home_pct(p)) * REPAIR_PER_PCT_HOME
        body = (head + "🔧 <b>ИЗНОС И РЕМОНТ</b>\n━━━━━━━━━━━━━━━━━━\n"
                "🚗 Машина: <b>" + str(car_pct(p)) + "%</b> · " + car_state(p) + "\n"
                "<i>" + (car_name if isinstance(car_name, str) else str(car_name)) + "</i>\n"
                "Скорость поездок: <b>" + str(int(car_speed(p) * 100)) + "%</b>\n\n"
                "🏠 Жильё: <b>" + str(home_pct(p)) + "%</b>\n"
                "Комфорт влияет на восстановление энергии.\n\n"
                "Ремонт машины: <b>" + logic.money(cost_car) + "</b>\n"
                "Ремонт жилья: <b>" + logic.money(cost_home) + "</b>")
        kb = types.InlineKeyboardMarkup(row_width=1)
        if cost_car:
            kb.add(btn("🔧 Починить машину · " + logic.money(cost_car), "wear_fix_car"))
        if cost_home:
            kb.add(btn("🏠 Починить жильё · " + logic.money(cost_home), "wear_fix_home"))
        kb.add(btn("‹ Гараж", "garage"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "wear")
    def cb_wear(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "wear_fix_car")
    def cb_fix_car(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        cost = max(0, 100 - car_pct(p)) * REPAIR_PER_PCT_CAR
        if cost <= 0:
            return bot.answer_callback_query(c.id, "Машина цела", show_alert=True)
        if p["balance"] < cost:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(cost), show_alert=True)
        db.add_money(p["user_id"], -cost, "ремонт машины")
        db.conn.execute("UPDATE players SET wear_car = 100 WHERE user_id = ?",
                        (p["user_id"],))
        db.conn.commit()
        bot.answer_callback_query(c.id, "Машина как новая", show_alert=True)
        screen(c, db.get_player(p["user_id"]))

    @bot.callback_query_handler(func=lambda c: c.data == "wear_fix_home")
    def cb_fix_home(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        cost = max(0, 100 - home_pct(p)) * REPAIR_PER_PCT_HOME
        if cost <= 0:
            return bot.answer_callback_query(c.id, "Жильё в порядке", show_alert=True)
        if p["balance"] < cost:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(cost), show_alert=True)
        db.add_money(p["user_id"], -cost, "ремонт жилья")
        db.conn.execute("UPDATE players SET wear_home = 100 WHERE user_id = ?",
                        (p["user_id"],))
        db.conn.commit()
        bot.answer_callback_query(c.id, "Жильё отремонтировано", show_alert=True)
        screen(c, db.get_player(p["user_id"]))
