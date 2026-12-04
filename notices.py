"""Уведомления о событиях в городе.

Каждые 10 минут при активности в городе бот пишет короткие новости:
что происходит на улицах, кто-то нашёл дроп, сколько людей в городе.
Присылаем максимум раз в час на игрока, можно выключить.
"""
import random
import time

from telebot import types

import config
import logic

NOTICE_COOLDOWN = 3600

CITY_NEWS = [
    ("🌨 На Хабаровске снова снег — коммунальщики не успевают.", 0.20),
    ("🏗 На окраине закрыли старый рынок, торговцы ушли.", 0.12),
    ("🚚 В порт пришёл большой контейнеровоз, работы на всех хватит.", 0.14),
    ("🥶 Мороз крепчает — тёплая одежда сегодня важнее денег.", 0.16),
    ("🎪 На площади раскинули ярмарку, народ гуляет до позднего.", 0.10),
    ("⚡️ Веерное отключение: заряд телефонов, к сожалению, тоже.", 0.08),
    ("🚌 Автобусный маршрут продлили до микрорайона, дорога проще.", 0.10),
    ("🔥 Пожар рядом с жилым домом, улица перекрыта.", 0.10),
]


def register_notices(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def pick(p):
        """Новость по городу и ощущению игрока."""
        city = config.CITIES.get(p["city"], {}).get("name", p["city"])
        wt = logic.outside_temp(p["city"])
        pool = list(CITY_NEWS)
        if wt < -20:
            pool.append(("🧊 На термометре " + str(wt) + "°C — к холоду не привыкнуть.", 0.18))
        hours = time.localtime().tm_hour
        if 22 <= hours or hours < 6:
            pool.append(("🌙 Ночная смена на улицах: тихо и пусто.", 0.12))
        rnd = random.Random(int(p["user_id"]) + int(time.time() // 3600))
        total = sum(x[1] for x in pool)
        roll = rnd.uniform(0, total)
        acc = 0
        for text, w in pool:
            acc += w
            if roll <= acc:
                return text.replace("Хабаровске", city)
        return pool[0][0]

    def screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        last = int(p.get("last_notice") or 0)
        was = int(db.counter(p["user_id"], "notice_was"))
        body = (head + "📰 <b>НОВОСТИ ГОРОДА</b>\n━━━━━━━━━━━━━━━━━━\n"
                "📰 " + pick(p) + "\n\n"
                "Последняя сводка: " + (logic.dv_stamp(last)[:5] if last else "ещё не было") + "\n"
                "Пришло сводок: <b>" + str(was) + "</b>\n"
                "Уведомления приходят не чаще раза в час.\n\n"
                "<i>Если новости мешают — выключи их.</i>")
        kb = types.InlineKeyboardMarkup()
        kb.add(btn("🔕 Больше не присылать", "notice_off"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "notices")
    def cb_notices(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "notice_off")
    def cb_off(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        db.set_counter(p["user_id"], "notice_was", -1)
        db.conn.commit()
        bot.answer_callback_query(c.id, "Отключено", show_alert=True)
        screen(c, db.get_player(p["user_id"]),
               "🔕 Уведомления выключены. Включить: /notice_on")

    @bot.message_handler(commands=["notice_on"])
    def cmd_on(m):
        p = db.get_player(m.from_user.id)
        if not p:
            return bot.send_message(m.chat.id, "Сначала зарегистрируйся: /start")
        db.set_counter(p["user_id"], "notice_was", 1)
        db.conn.commit()
        bot.send_message(m.chat.id, "📰 Уведомления о событиях города включены.")


def push(bot, db, p):
    """Фоновая сводка: вызывается таймером, молчит, если рано или выключено."""
    was = int(db.counter(p["user_id"], "notice_was"))
    if was < 0:
        return False
    now = int(time.time())
    if now - int(p.get("last_notice") or 0) < NOTICE_COOLDOWN:
        return False
    db.conn.execute("UPDATE players SET last_notice = ? WHERE user_id = ?",
                    (now, p["user_id"]))
    db.bump(p["user_id"], "notice_was")
    db.conn.commit()
    kb = types.InlineKeyboardMarkup().add(
        types.InlineKeyboardButton("📰 Все новости", callback_data="notices"))
    try:
        bot.send_message(p["user_id"], "📰 " + pick(p), reply_markup=kb)
        return True
    except Exception:
        return False
