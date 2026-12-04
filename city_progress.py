"""Прогресс города: игроки вместе наполняют фонд и получают бонусы.

Фонд копится по всем игрокам города через таблицу city_progress.
Каждый уровень проекта даёт городу бонус к доходам, скидку на лечение
и возможность сдать жильё дороже.
"""

import time

from telebot import types

import config
import logic

PROJECTS = [
    ("road", "Новая дорога", 1_500_000, "Поездки по городу дешевле на 10%."),
    ("park", "Городской парк", 3_000_000, "Энергия восстанавливается быстрее."),
    ("hospital", "Больница", 6_000_000, "Лечение дешевле на треть."),
    ("port", "Расширение порта", 12_000_000, "Все работы в городе платят на 15% больше."),
]


def _conn(db):
    return db.conn


def city_fund(db, city):
    row = _conn(db).execute(
        "SELECT fund FROM city_progress WHERE city = ?", (city,)
    ).fetchone()
    return int(row["fund"]) if row else 0


def city_stage(db, city):
    """Сколько проектов уже достроено."""
    fund = city_fund(db, city)
    stage = 0
    spent = 0
    for _key, _name, cost, _bonus in PROJECTS:
        if fund - spent >= cost:
            spent += cost
            stage += 1
        else:
            break
    return stage


def add_to_fund(db, city, amount, now=None):
    now = now or int(time.time())
    _conn(db).execute(
        "INSERT INTO city_progress (city, fund, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(city) DO UPDATE SET fund = fund + excluded.fund, "
        "updated_at = excluded.updated_at",
        (city, int(amount), now),
    )
    _conn(db).commit()


def city_bonus(db, city):
    """Суммарный бонус города к доходам."""
    return 0.05 * city_stage(db, city)


def register_city_progress(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    @bot.callback_query_handler(func=lambda c: c.data == "city_progress")
    def cb_city_progress(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        city = p["city"]
        fund = city_fund(db, city)
        stage = city_stage(db, city)
        name = config.CITIES.get(city, {}).get("name", city)
        lines = []
        spent = 0
        for i, (key, title, cost, bonus) in enumerate(PROJECTS, 1):
            if i <= stage:
                mark = "✅"
            elif i == stage + 1:
                mark = "🛠"
            else:
                mark = "▫️"
            lines.append(mark + " <b>" + title + "</b> · " + logic.money(cost)
                         + "\n     <i>" + bonus + "</i>")
            spent += cost
        left = max(0, spent - fund) if stage < len(PROJECTS) else 0
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("💸 Внести 50 000 ₽ в фонд", "city_donate"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(
            c,
            "🏗 <b>ПРОГРЕСС ГОРОДА · " + name + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Общий фонд: <b>" + logic.money(fund) + "</b>\n"
            "Бонус к доходам: <b>+" + str(int(city_bonus(db, city) * 100))
            + "%</b>\n"
            + ("До следующего проекта: " + logic.money(left) + "\n" if left else "")
            + "\n" + "\n".join(lines)
            + "\n\n<i>Внести может любой житель — проект строится сообща.</i>",
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "city_donate")
    def cb_city_donate(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if p["balance"] < 50_000:
            return bot.answer_callback_query(
                c.id, "Нужно 50 000 ₽", show_alert=True)
        db.add_money(p["user_id"], -50_000, "взнос в проект города")
        add_to_fund(db, p["city"], 50_000)
        bot.answer_callback_query(c.id, "Внесено!")
        cb_city_progress(c)
