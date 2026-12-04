"""NPC-персонажи: слухи о подарках, скидках и событиях города.

Каждый город даёт несколько горожан. Разговор раз в 10 минут,
слух случаен и меняется — иногда полезный, иногда болтовня.
"""

import random
import time

from telebot import types

import config
import logic

TALK_COOLDOWN = 10 * 60

NPCS = {
    "khabarovsk": [
        ("Дядя Фёдор", "🧑‍🌾", "Таксист на стоянке"),
        ("Вера Ивановна", "👵", "Продавщица в ларьке"),
        ("Серый", "🧔", "Собеседник у перехода"),
    ],
    "vladivostok": [
        ("Моряк Дёма", "⚓️", "Стоит на пирсе"),
        ("Тоха", "🧑‍🎤", "Уличный музыкант"),
    ],
    "komsomolsk": [
        ("Мастер Коля", "🔧", "Из цеха на руднике"),
    ],
}

DEFAULT_NPCS = [
    ("Местный", "🧑", "Человек из очереди"),
]

RUMORS = [
    "Говорят, у станции лежит подарок. Ищи, пока не забрали.",
    "В порту сегодня платят больше — народ туда бежит.",
    "Вчера один на Bugatti налетел на поломку по трассе. Дорого вышло.",
    "На СТО очередь: у всех кузова гниют от соли.",
    "Мэр обещал новую дорогу, если жители соберут фонд.",
    "В старом дворе машину сняли с сигнализации за ночь.",
    "Бизнес в центре сгорел. Хозяин без страховки — плакал.",
    "На ярмарке скидка на канистры, пока зима.",
    "Кто-то сдаёт квартиру дешевле, чем в агентстве. Смотри объявления.",
    "На арене появился новый боец. Злой.",
]


def npcs_for(city):
    return NPCS.get(city) or DEFAULT_NPCS


def rumor(seed=None):
    rng = random.Random(seed)
    return rng.choice(RUMORS)


def register_npcs(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    @bot.callback_query_handler(func=lambda c: c.data == "npcs")
    def cb_npcs(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        people = npcs_for(p["city"])
        kb = types.InlineKeyboardMarkup(row_width=1)
        for name, emoji, role in people:
            kb.add(btn(emoji + " " + name + " · " + role, "talk:" + name))
        kb.add(btn("‹ Назад", "street"))
        send_or_edit(
            c,
            "👥 <b>КТО ВОКРУГ</b>\n━━━━━━━━━━━━━━━━━━\n"
            "Горожане знают то, чего нет в новостях.\n\n"
            + "\n".join("· " + e + " <b>" + n + "</b> — " + r
                        for n, e, r in people),
            kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("talk:"))
    def cb_talk(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        name = c.data.split(":", 1)[1]
        last = db.counter_at(p["user_id"], "talk")
        now = int(time.time())
        if last and now - last < TALK_COOLDOWN:
            left = TALK_COOLDOWN - (now - last)
            return bot.answer_callback_query(
                c.id, "Он занят. Ещё " + logic.human_time(left), show_alert=True)
        db.set_counter(p["user_id"], "talk", now)
        text = rumor(p["user_id"] + now)
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("‹ К людям", "npcs"))
        send_or_edit(
            c,
            "💬 <b>" + name + "</b>\n━━━━━━━━━━━━━━━━━━\n"
            "«" + text + "»\n\n<i>Совет бесплатный — проверять самому.</i>",
            kb)
        bot.answer_callback_query(c.id, "Интересно")
