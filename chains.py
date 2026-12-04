"""Квестовые цепочки: 3–5 связанных шагов вместо разовых миссий.

Каждая цепочка — история с завязкой, развитием и финалом. Шаги идут
по порядку, промежуточные шаги дают небольшие деньги, финал — крупный
приз и предмет. Активна одна цепочка; новая берётся в любой момент.
"""
import time

from telebot import types

import config
import logic
import crystals
import rare

CHAINS = {
    "letter": {
        "name": "Письмо без обратного адреса",
        "emoji": "✉️",
        "city": "khabarovsk",
        "intro": "На столе конверт: «Тому, кто прочтёт. Отдай это нужному человеку».",
        "steps": [
            {"text": "Расспросить старика на набережной",
             "pay": 4_000, "xp": 60},
            {"text": "Найти адрес в старых архивах",
             "pay": 9_000, "xp": 80},
            {"text": "Передать письмо в порту",
             "pay": 14_000, "xp": 120},
            {"text": "Выслушать того, кто ждал ответа",
             "pay": 25_000, "xp": 180},
        ],
        "final": {"money": 90_000, "xp": 400, "item": "rare_hat"},
    },
    "frost": {
        "name": "Мороз и застрявший поезд",
        "emoji": "🚂",
        "city": "komsomolsk",
        "intro": "На переезде стоит состав, машинист машет рукой — нужна помощь.",
        "steps": [
            {"text": "Принести горячий чай проводнику", "pay": 3_000, "xp": 40},
            {"text": "Помочь растянуть тормозные шланги", "pay": 8_000, "xp": 70},
            {"text": "Привести бригаду с завода", "pay": 16_000, "xp": 130},
        ],
        "final": {"money": 65_000, "xp": 300, "item": "rare_gloves"},
    },
    "sea": {
        "name": "Ночная смена в порту",
        "emoji": "⚓️",
        "city": "vladivostok",
        "intro": "Бригадир ищет людей: контейнер вскрыт не по графику.",
        "steps": [
            {"text": "Проверить пломбы на причале", "pay": 6_000, "xp": 70},
            {"text": "Опросить охрану смены", "pay": 12_000, "xp": 110},
            {"text": "Поймать грузчика с лишним ящиком", "pay": 22_000, "xp": 180},
            {"text": "Сдать отчёт бригадиру", "pay": 30_000, "xp": 240},
        ],
        "final": {"money": 120_000, "xp": 500, "item": "rare_boots"},
    },
    "north": {
        "name": "Дорога на север",
        "emoji": "🧭",
        "city": "yakutsk",
        "intro": "Проводник берёт только тех, кто не боится холода.",
        "steps": [
            {"text": "Купить тёплые вещи у торговца", "pay": 5_000, "xp": 60},
            {"text": "Дойти до промежуточной станции", "pay": 11_000, "xp": 100},
            {"text": "Переждать пургу в избушке", "pay": 18_000, "xp": 150},
            {"text": "Довести груз до посёлка", "pay": 28_000, "xp": 220},
            {"text": "Вернуться с обратным обозом", "pay": 40_000, "xp": 300},
        ],
        "final": {"money": 150_000, "xp": 700, "item": "rare_aura"},
    },
}

COOLDOWN = 15 * 60


def register_chains(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def my_chain(p):
        key = p.get("quest_key")
        return CHAINS.get(key) if key else None

    def screen(c, p, notice=None):
        head = (notice + "\n\n") if notice else ""
        key = p.get("quest_key")
        step = int(p.get("quest_step") or 0)
        last = db.counter_at(p["user_id"], "chain_at")
        left = max(0, COOLDOWN - (int(time.time()) - last)) if last else 0
        kb = types.InlineKeyboardMarkup(row_width=1)
        body = head + "📜 <b>КВЕСТОВЫЕ ЦЕПОЧКИ</b>\n━━━━━━━━━━━━━━━━━━\n"
        if key in CHAINS:
            ch = CHAINS[key]
            body += (ch["emoji"] + " <b>" + ch["name"] + "</b>\n"
                     "<i>" + ch["intro"] + "</i>\n\n")
            done = 0
            for i, st in enumerate(ch["steps"]):
                if i < step:
                    body += "✅ " + st["text"] + "\n"
                    done += 1
                elif i == step:
                    body += "▶️ <b>" + st["text"] + "</b> · "
                    body += logic.money(st["pay"]) + " и " + str(st["xp"]) + " XP\n"
                else:
                    body += "▫️ " + st["text"] + "\n"
            body += "\nШаг " + str(min(step + 1, len(ch["steps"]))) + "/" + str(len(ch["steps"]))
            if left:
                body += "\n⏳ " + str(int(left // 60) + 1) + " мин до действий"
            else:
                if step < len(ch["steps"]):
                    kb.add(btn("▶️ " + ch["steps"][step]["text"],
                               "chain_go"))
                else:
                    kb.add(btn("🏁 Завершить цепочку", "chain_finish"))
        else:
            body += "Выбери историю. Внутри 3–5 шагов и приз в конце.\n\n"
            for k, ch in CHAINS.items():
                body += (ch["emoji"] + " <b>" + ch["name"] + "</b> · "
                         + config.CITIES.get(ch["city"], {}).get("name", "") + "\n")
                kb.add(btn(ch["emoji"] + " " + ch["name"], "chain_start:" + k))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)

    @bot.callback_query_handler(func=lambda c: c.data == "chains")
    def cb_chains(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        screen(c, p)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("chain_start:"))
    def cb_start(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = c.data.split(":", 1)[1]
        if key not in CHAINS:
            return bot.answer_callback_query(c.id)
        db.conn.execute(
            "UPDATE players SET quest_key = ?, quest_step = 0 WHERE user_id = ?",
            (key, p["user_id"]))
        db.conn.commit()
        bot.answer_callback_query(c.id)
        screen(c, db.get_player(p["user_id"]),
               "Начата цепочка: " + CHAINS[key]["name"])

    @bot.callback_query_handler(func=lambda c: c.data == "chain_go")
    def cb_go(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = p.get("quest_key")
        step = int(p.get("quest_step") or 0)
        if key not in CHAINS:
            return bot.answer_callback_query(c.id)
        ch = CHAINS[key]
        if step >= len(ch["steps"]):
            return bot.answer_callback_query(c.id, "Уже всё пройдено", show_alert=True)
        last = db.counter_at(p["user_id"], "chain_at")
        if last and int(time.time()) - last < COOLDOWN:
            return bot.answer_callback_query(c.id, "Рано, жди", show_alert=True)
        st = ch["steps"][step]
        db.set_counter(p["user_id"], "chain_at", int(time.time()))
        db.conn.execute("UPDATE players SET quest_step = ? WHERE user_id = ?",
                        (step + 1, p["user_id"]))
        db.add_money(p["user_id"], st["pay"], "квест: " + ch["name"])
        db.add_xp(p["user_id"], st["xp"])
        db.bump_week(p["user_id"], "missions_week", 1)
        db.conn.commit()
        bot.answer_callback_query(c.id, "Шаг пройден")
        screen(c, db.get_player(p["user_id"]),
               "✅ " + st["text"] + " · +" + logic.money(st["pay"]))

    @bot.callback_query_handler(func=lambda c: c.data == "chain_finish")
    def cb_finish(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        key = p.get("quest_key")
        step = int(p.get("quest_step") or 0)
        if key not in CHAINS:
            return bot.answer_callback_query(c.id)
        ch = CHAINS[key]
        if step < len(ch["steps"]):
            return bot.answer_callback_query(c.id, "Шаги не пройдены", show_alert=True)
        fin = ch["final"]
        db.add_money(p["user_id"], fin["money"], "финал: " + ch["name"])
        db.add_xp(p["user_id"], fin["xp"])
        crystals.give(db, p["user_id"], 25, "финал цепочки")
        try:
            db.add_clothes(p["user_id"], fin["item"],
                           rare.RARE[fin["item"]]["slot"])
        except Exception:
            pass
        db.conn.execute("UPDATE players SET quest_key = NULL, quest_step = 0 "
                        "WHERE user_id = ?", (p["user_id"],))
        db.conn.commit()
        text = ("🏁 Цепочка «" + ch["name"] + "» завершена!\n"
                "+" + logic.money(fin["money"]) + ", " + str(fin["xp"]) + " XP"
                + " и редкая вещь на память.")
        bot.answer_callback_query(c.id, "Цепочка пройдена", show_alert=True)
        screen(c, db.get_player(p["user_id"]), text)
