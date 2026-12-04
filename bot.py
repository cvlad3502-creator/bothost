"""РП-бот «Дальний Восток»: экраны на кнопках, без Mini App.

Запуск: python run_local.py  (токен в .env)
или:   BOT_TOKEN=... ADMIN_IDS=... python bot.py
"""

import io
import os
import random
import sys
import time

from telebot import apihelper, types
import telebot

import config
import logic
import cards
import navbar
import passport
import extras
import scenes
import shifts
import shops
import drops
import banks
import home
import business
import revenue
import trade
import race
import remote
import needs
import drive
import missions
import family
import achievements
import donat
import partners
import risks
import city_progress
import npcs
import daily
import taxi
import mining
import army
import buyer
import groups
import contest
import raptor_pass
import rare
import route
import clans
import crime
import loans
import pvp
import auction
import events
import season_ui
import leaders
import arena
import goals
import festival
import prizes
import chains
import wear
import districts
import crystals
import notices
from store import Store

TOKEN = os.environ.get("BOT_TOKEN", "").strip()
ADMIN_IDS = {
    int(x) for x in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(",") if x
}

# Бесплатные площадки бывают за прокси — поддерживаем, если нужно.
PROXY = os.environ.get("PROXY_URL", "").strip()
if PROXY:
    apihelper.proxy = {"https": PROXY, "http": PROXY}

bot = telebot.TeleBot(TOKEN, parse_mode="HTML", threaded=True, num_threads=8)


def _quiet_api(call, *args, **kwargs):
    """Молча глотает «старую» кнопку: её уже отработал другой процесс."""
    try:
        return call(*args, **kwargs)
    except Exception as exc:
        text = str(exc)
        if "query is too old" in text or "message is not modified" in text:
            return None
        raise


for _name in ("answer_callback_query", "edit_message_text",
              "edit_message_reply_markup", "delete_message"):
    if hasattr(bot, _name):
        setattr(bot, _name, (lambda fn: lambda *a, **k: _quiet_api(fn, *a, **k))(
            getattr(bot, _name)))
db = Store(os.environ.get("RP_DB", "rp_bot.sqlite3"))

_home_text, _home_kb = None, None

SEASON_EMOJI = {"новогодний": "❄️"}


# ------------------------------------------------------------- помощники --
def is_admin(uid):
    return uid in ADMIN_IDS


def city_label(key):
    return config.CITIES.get(key, {}).get("name", key)


def upd(player):
    """Свежие данные игрока — чтобы не держать встроенные кнопки."""
    return db.get_player(player["user_id"])


def btn(text, data):
    return types.InlineKeyboardButton(text, callback_data=data)


def cb_chat(c):
    """id чата из callback или сообщения — у CallbackQuery нет .chat."""
    msg = getattr(c, "message", None)
    chat = getattr(msg, "chat", None)
    if chat is not None:
        return chat.id
    return getattr(c, "from_user", None) and c.from_user.id


def send_or_edit(c, text, kb):
    text = with_clock(text)
    chat_id = cb_chat(c)
    msg_id = getattr(getattr(c, "message", None), "message_id", None)
    if msg_id:
        try:
            return bot.edit_message_text(text, chat_id, msg_id, reply_markup=kb)
        except Exception:
            pass
    return bot.send_message(chat_id, text, reply_markup=kb)


def with_clock(text, now=None):
    """Каждый экран помечается дальневосточным временем."""
    line = f"\n\n🕒 <i>{logic.dv_stamp(now)}</i>"
    return text + line if "🕒" not in text else text

START_STEPS = [
    ("💼", "Устроиться на работу", "Работа — кнопка «💼 Работа» снизу. Смена даёт деньги и опыт."),
    ("🏠", "Снять жильё", "Без крыши холодно: силы уходят быстрее. «🌍 Города» → «🏠 Жильё»."),
    ("🎫", "Оформить паспорт", "«👤 Паспорт» — твоя карточка в игре. Её просят для сделок."),
    ("🚗", "Купить первую машину", "«🚗 Улица» → гараж. Запчасти и бензин — там же."),
    ("🏢", "Открыть бизнес", "«⚙️ Ещё» → бизнесы. Приносит деньги каждый день."),
]


def daily_hint(p):
    """Строка про ежедневный бонус, если он ещё не забран."""
    try:
        line = daily.daily_line(db, p["user_id"])
    except Exception:
        return ""
    if line.startswith("✅"):
        return ""
    return "\n🎁 " + line.replace("<b>", "").replace("</b>", "")


def start_checklist(p):
    """Возвращает строку-чеклист с прогрессом для нового игрока."""
    done = [
        bool(p.get("career") or p.get("job")),
        bool(logic.housing_state(db, p)),
        bool(p.get("passport_no")),
        bool(db.cars_of(p["user_id"])),
        bool(db.businesses_of(p["user_id"])),
    ]
    if all(done):
        return ""
    lines = []
    for (emoji, title, hint), ok in zip(START_STEPS, done):
        mark = "✅" if ok else "▫️"
        lines.append(mark + " <b>" + title + "</b>\n     <i>" + hint + "</i>")
    done_count = sum(done)
    return ("\n━━━━━━━━━━━━━━━━━━━\n"
            "🚀 <b>С чего начать</b> · " + str(done_count) + "/5\n"
            + "\n".join(lines) + "\n")



def home_view(player, notice=None):
    p = upd(player)
    level, prog, need = logic.level_and_progress(p["xp"])
    city = config.CITIES.get(p["city"], {})
    job = config.JOBS.get(p["career"] or p["job"] or "", {})
    homes = logic.housing_state(db, p)
    home_label = (
        config.HOUSING[next(iter(homes))]["name"] if homes else "пока без жилья"
    )
    snow = SEASON_EMOJI.get(config.SEASON, "")
    worn = db.worn_items(p["user_id"])
    wt = (logic.outside_temp(p["city"]), logic.body_temp(p, worn))

    head = f"{notice}\n\n" if notice else ""
    greet = logic.greeting_dv()
    text = (
        f"{head}{snow} 🎄 <b>{city.get('emoji', '')} {city.get('name', '—')}</b>"
        f" <i>· {city.get('motto', '')}</i>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"<i>{greet}</i>\n\n"
        f"👤 <b>{p['rp_name']}</b>  ·  ур. {level}\n"
        f"💳 <b>{logic.money(p['balance'])}</b>   ⚡️ {logic.energy_now(p)}%   ❤️ {p.get('health', 100)}%\n"
        f"🌡 На улице {wt[0]}°C · тело {wt[1]}°C\n"
        f"{needs.status(p)}\n"
        f"📊 {prog}/{need} XP\n\n"
        f"🔧 {job.get('emoji', '💼')} {job.get('name', 'Безработный')}\n"
        f"🏠 {home_label}"
        + start_checklist(p)
        + daily_hint(p)
    )
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(btn("🎫 Паспорт", "passport"), btn("💼 Работать", "jobs"))
    kb.add(btn("🗣 Фолькс", "social"), btn("🚗 Улица", "street"))
    kb.add(btn("🏢 Магазины", "shop"), btn("🏙 Города", "cities"))
    kb.add(btn("⚔️ Арена", "arena"), btn("📜 Цепочки", "chains"))
    kb.add(btn("💎 Кристаллы", "crystals"), btn("🎯 Цели", "goals"))
    kb.add(btn("🏆 Рейтинги", "leaders"), btn("🌦 Сезон", "season"))
    kb.add(btn("🍔 Потребности", "needs"), btn("🎁 Раптор донат", "donat"))
    kb.add(btn("⚙️ Ещё", "more"))
    kb.add(btn("❓ Вопрос", "report"))
    return text, kb


def tips(pairs):
    """Мелкая инструкция под экраном: что делает каждая кнопка."""
    if not pairs:
        return ""
    return "\n━━━━━━━━━━━━━━━━━━━\n<b>Что здесь:</b>\n" + "\n".join(
        "· " + name + " — " + what for name, what in pairs)


HUBS = {
    "social": {
        "title": "🗣 <b>Социальное</b>",
        "text": "Люди, организации и общественная жизнь города.",
                "tips": [("🎫 Паспорт", "твоя карточка: ФИО, город, работа, деньги, здоровье"), ("👥 Семья", "создать семью, дети, общий бюджет"), ("🏛 Организации", "вступить в организацию или создать свою"), ("🏆 Топ", "игроки и организации по деньгам и уровню"), ("🎖 Достижения", "награды за события и рекорды"), ("🤝 Партнёрка", "пригласить друга — обоим 50 000 ₽ и 50 XP"),
        ("❓ Вопрос", "написать администрации")],
"rows": [
            [("🎫 Паспорт", "passport"), ("👥 Семья", "family")],
            [("🏛 Организации", "clans"), ("🏆 Топ", "top")],
            [("🤝 Партнёрка", "partner")],
            [("🎖 Достижения", "achievements"), ("❓ Вопрос", "report")],
        ],
    },
    "cities": {
        "title": "🏙 <b>Города</b>",
        "text": "Дороги Дальнего Востока и то, что вокруг них.",
        "rows": [
            [("🗺 Путь", "route"), ("🚌 Транспорт", "transport")],
            [("🌍 Город", "travel"), ("🏠 Жильё", "housing")],
            [("📍 Миссии города", "missions")],
            [("🏗 Прогресс города", "city_progress")],
        ],
    },
    "street": {
        "title": "🚗 <b>Улица</b>",
        "text": "Поездки, машины и дела на грани.",
                "tips": [("🚗 Гараж", "твои машины: выбрать, снаряжение, продать"), ("🛢 АЗС", "купить бензин для поездок на своей машине"), ("🚦 Автошкола", "получить права — без них машина не поедет"), ("🏁 Гонки", "заезды с другими игроками на скорость"), ("🕶 Криминал", "рискованный заработок: деньги или штраф"), ("🎉 Развлечения", "кино, кафе, боулинг — мораль и настроение"), ("🤝 Трейд", "обмен вещами и машинами с игроком"), ("🔨 Аукцион", "купить и выставить редкие вещи"),
        ("🛡 Страховка", "полис от пожара и поломки"),
        ("🚕 Такси", "заказы НПС и игроков на своей машине"),
        ("🎖 Армия", "призыв и военный билет"),],
"rows": [
            [("🚗 Гараж", "garage"), ("🛢 АЗС", "gas")],
            [("🚦 Автошкола", "driving"), ("🏁 Гонки", "race")],
            [("🕶 Криминал", "crime"), ("🎉 Развлечения", "fun")],
            [("🛡 Страховка", "insurance"), ("👥 Кто вокруг", "npcs")],
            [("🚕 Такси · заказы", "taxi"), ("🎖 Армия", "army")],
            [("🤝 Трейд", "trade"), ("🔨 Аукцион", "auction")],
        ],
    },
    "more": {
        "title": "⚙️ <b>Ещё</b>",
        "text": "Заработок, покупки и события.",
                "tips": [("🧾 Выручка", "доход бизнесов за последний день"), ("🎁 Кейсы", "платные и бесплатные кейсы с лутом"), ("⛏ Ферма", "пассивный заработок ресурсов"), ("🎄 События", "активные ивенты и билеты"), ("⚔️ Ставки", "арена 1 на 1 со ставкой"), ("🥊 Арена", "бой против живого игрока ±3 уровня"), ("📜 Квесты", "цепочки дел с наградой"), ("🧥 Инвентарь", "все вещи: одеть, продать, подарить"), ("🎟 RAPTOR PASS", "сезонные уровни и награды"), ("🏦 Банк", "вклад под процент и кредит"), ("💻 Удалёнка", "работа прямо из дома"), ("❄️ Зимние забавы", "рыбалка и ярмарка, декабрь–февраль"), ("🏘 Районы", "бизнес в конкретном районе города"), ("💰 Призы недели", "соревнование за неделю с призовым"), ("📰 Новости", "лента событий города"), ("⚡ Биткоин", "майнинг и продажа биткоина по курсу"),
        ("🏪 Скупщик", "сдаёт любые предметы за половину цены"),
        ("🔧 Износ и ремонт", "чинить машину и жильё, следить за процентом")],
"rows": [
            [("🧾 Выручка", "revenue"), ("🎁 Кейсы", "cases")],
            [("⛏ Ферма", "farm"), ("🎄 События", "events")],
            [("⚔️ Ставки", "pvp"), ("🥊 Арена", "arena")],
            [("📜 Квесты", "quests"), ("🧥 Инвентарь", "inv")],
            [("🎟 RAPTOR PASS", "pass"), ("🏦 Банк", "bank")],
            [("💻 Удалёнка", "remote")],
            [("❄️ Зимние забавы", "winter_fun"), ("🏘 Районы", "districts")],
            [("💰 Призы недели", "prize_earn_screen"), ("📰 Новости", "notices")],
            [("⚡ Биткоин", "mining"), ("🏪 Скупщик", "buyer")],
            [("🔧 Износ и ремонт", "wear"), ("🎪 Ярмарка", "winter_fun")],
        ],
    },
}


def hub_view(key):
    hub = HUBS[key]
    kb = types.InlineKeyboardMarkup(row_width=2)
    for row in hub["rows"]:
        kb.add(*[btn(t, d) for t, d in row])
    kb.add(btn("‹ В меню", "menu"))
    return (hub["title"] + "\n━━━━━━━━━━━━━━━━━━━━\n" + hub["text"]
            + tips(hub.get("tips"))), kb


def register_hubs():
    def cb_hub(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        data = c.data
        key = data.split(":", 1)[1] if ":" in data else data
        if key not in HUBS:
            return bot.answer_callback_query(c.id)
        send_or_edit(c, *hub_view(key))
        bot.answer_callback_query(c.id)

    bot.callback_query_handler(func=lambda c: c.data in HUBS)(cb_hub)


def chill_tick(p):
    """Минус ХП на улице без достаточной одежды. 0 — дома или одет."""
    homes = logic.housing_state(db, p)
    if homes:
        return p.get("health", 100), 0
    rate, temp, warmth = logic.cold_damage(p, db.worn_items(p["user_id"]))
    if not rate:
        return p.get("health", 100), 0
    hp = p.get("health", 100)
    hp = db.set_health(p["user_id"], hp - rate)
    return hp, rate


def menu_photo(c, p, text, kb):
    """Главный экран с картинкой города: фото+подпись вместо простого текста."""
    city = config.CITIES.get(p["city"], {})
    wt = (logic.outside_temp(p["city"]), logic.body_temp(p, db.worn_items(p["user_id"])))
    try:
        buf = cards.city_card(
            p["city"],
            city.get("emoji", "") + " " + city.get("name", "—"),
            f"{wt[0]}°C · {logic.money(p['balance'])} · ур. {logic.level_and_progress(p['xp'])[0]}",
            city.get("motto", ""),
        )
        buf.seek(0)
        bot.send_photo(c.message.chat.id, buf, caption=with_clock(text),
                       reply_markup=navbar.keyboard())
        try:
            bot.delete_message(c.message.chat.id, c.message.message_id)
        except Exception:
            pass
        return
    except Exception:
        pass
    bot.send_message(c.message.chat.id, with_clock(text),
                     reply_markup=navbar.keyboard())
    try:
        bot.delete_message(c.message.chat.id, c.message.message_id)
    except Exception:
        pass


def menu_home(c, notice=None):
    p = upd_from(c)
    hp, rate = chill_tick(p)
    if rate:
        notice = ((notice + "\n" if notice else "")
                  + "🥶 Холодно: −" + str(rate) + " ХП. Надень одежду или зайди в жильё.")
    p = upd_from(c)
    text, kb = home_view(p, notice)
    menu_photo(c, p, text, kb)


# ------------------------------------------------ нижняя клавиатура -----
# ------------------------------------------- вспомогательные функции -----
def ask_name(m):
    """Регистрация без /start: просто спросить имя."""
    snow = SEASON_EMOJI.get(config.SEASON, "")
    msg = bot.send_message(
        m.chat.id,
        "🎬 <b>НОВЫЙ ЖИТЕЛЬ ДАЛЬНЕГО ВОСТОКА</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Город за окном горит огнями, а снег идёт уже третьи сутки.\n\n"
        "<i>Как тебя зовут? Напиши имя и фамилию — так будет в паспорте.</i>",
        reply_markup=types.ForceReply(selective=False),
    )
    bot.register_next_step_handler(msg, _set_name)


def jobs_view(p):
    """Текст и кнопки списка работ — для нижней клавиатуры."""
    keys = logic.jobs_for_city(p["city"], p["org"], p["xp"])
    level = logic.level_and_progress(p["xp"])[0]
    kb = types.InlineKeyboardMarkup(row_width=1)
    lines = []
    if not keys:
        return "💼 <b>Работа</b>\n\nЗдесь пока нет вакансий для тебя.", kb
    for k in keys:
        job = config.JOBS[k]
        pay = logic.job_pay(k, p["city"])
        mark = " ✓" if (p["career"] or p["job"]) == k else ""
        if job.get("level", 1) > level:
            kb.add(btn("🔒 " + job["name"] + " · с " + str(job["level"]) + " ур.",
                       "joblock:" + k))
            continue
        kb.add(btn(f"{job['emoji']} {job['name']} · {logic.money(pay)}{mark}",
                   f"job:{k}"))
    kb.add(btn("‹ В меню", "menu"))
    text = ("💼 <b>Работа · " + city_label(p["city"]) + "</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Выбери вакансию — смена приносит деньги и опыт.\n"
            + tips([("💼 Название работы", "устроиться, зарплата в ₽ за смену"),
                    ("🔒 с N ур.", "откроется на этом уровне"),
                    ("✓", "ты уже здесь работаешь")]))
    return text, kb


def send_passport(m, p):
    """Отправляет паспорт-картинку по нажатию нижней кнопки."""
    homes = logic.housing_state(db, p)
    home_label = config.HOUSING[next(iter(homes))]["name"] if homes else "своего жилья нет"
    worn = db.worn_items(p["user_id"])
    try:
        buf = passport.passport_bytes(p, city_label(p["city"]), home_label,
                                      clothes=worn, person_image=scenes)
        bot.send_photo(
            m.chat.id, buf,
            caption=with_clock(passport_card(p, home_label, worn)),
            reply_markup=types.InlineKeyboardMarkup().add(
                btn("🎖 Достижения", "achievements")).add(btn("‹ В меню", "menu")),
        )
    except Exception as exc:
        bot.send_message(m.chat.id, "Не удалось нарисовать паспорт: " + str(exc))


def shop_card(p, idx=0, notice=None):
    """Карусель магазинов: одна карточка со стрелками вместо списка."""
    keys = config.shops_in_city(p["city"])
    if not keys:
        text = "🏢 В этом городе пока нет магазинов."
        return text, types.InlineKeyboardMarkup().add(btn("‹ В меню", "menu"))
    n = len(keys)
    idx = idx % n
    key = keys[idx]
    info = config.SHOPINFO.get(key, {})
    own = db.counter(p["user_id"], "shop_own_" + key) > 0
    head = (notice + "\n\n") if notice else ""
    text = (head + "🏢 <b>МАГАЗИНЫ · " + city_label(p["city"]) + "</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            + info.get("emoji", "🏪") + " <b>" + info.get("name", key) + "</b>\n"
            + "<i>" + info.get("short", "") + " · " + str(info.get("rating", 3))
            + " ⭐</i>\n\n"
            + info.get("desc", "") + "\n\n"
            + "💼 Цена выкупа: <b>" + logic.money(
                config.SHOP_PRICE.get(key, 10_000_000)) + "</b>\n"
            + "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>"
            + ("\n✅ Это твой магазин" if own else ""))
    kb = types.InlineKeyboardMarkup(row_width=3)
    kb.row(btn("◀", "shop_page:" + str(idx - 1)),
           btn("🏪 " + str(idx + 1) + "/" + str(n), "noop"),
           btn("▶", "shop_page:" + str(idx + 1)))
    kb.row(btn("🚪 Зайти", "enter:" + key))
    price = config.SHOP_PRICE.get(key, 10_000_000)
    if own:
        kb.row(btn("✅ Твой магазин · выручка", "ownshop:" + key))
    else:
        kb.row(btn("💼 Купить магазин · " + logic.money(price),
                   "buyshop:" + key))
    kb.row(btn("‹ В меню", "menu"))
    return text, kb


def shop_view(m, p):
    """Каталог магазинов: открываем карточку, заменяя сообщение."""
    text, kb = shop_card(p)
    try:
        bot.delete_message(m.chat.id, m.message_id)
    except Exception:
        pass
    bot.send_message(m.chat.id, with_clock(text), reply_markup=kb)


def _page_query(data, message, from_user):
    """Готовый объект callback для вызова обработчика стрелок."""
    class _Q:
        id = "0"

        def __init__(self):
            self.data = data
            self.message = message
            self.from_user = from_user
            self.json = {"data": data}

    return _Q()


@bot.callback_query_handler(func=lambda c: c.data == "check_sub")
def cb_check_sub(c):
    uid = c.from_user.id
    chat_id = cb_chat(c)
    p = db.get_player(uid)
    if p:
        return bot.answer_callback_query(c.id, "Ты уже в игре", show_alert=True)
    if not _channel_ok(uid, strict=True):
        return bot.answer_callback_query(
            c.id, "Подписка не найдена. Подпишись и попробуй снова",
            show_alert=True)
    SUBSCRIBE_WAITING.pop(uid, None)
    bot.answer_callback_query(c.id, "Подписка подтверждена")
    cfg = config.CITIES[config.START_CITY]
    snow = SEASON_EMOJI.get(config.SEASON, "")
    msg = bot.send_message(
        chat_id,
        f"{snow} <b>ДОБРО ПОЖАЛОВАТЬ НА ДАЛЬНИЙ ВОСТОК</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"Город за окном горит огнями, а снег идёт уже третьи сутки.\n"
        f"Хабаровск встречает тебя не шарфом, а возможностями.\n\n"
        f"<i>Как тебя зовут? Напиши имя и фамилию — так будет в паспорте.</i>",
        reply_markup=types.ForceReply(selective=False),
    )
    bot.register_next_step_handler(msg, _set_name)


@bot.callback_query_handler(func=lambda c: c.data.startswith("shop_page:"))
def cb_shop_page(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    parts = c.data.split(":", 1)
    page = 0
    if len(parts) > 1 and parts[1].lstrip("-").isdigit():
        page = int(parts[1])
    text, kb = shop_card(p, page)
    send_or_edit(c, text, kb)
    bot.answer_callback_query(c.id)


def ask_question(m):
    """Кнопка «Вопрос»: то же, что старый экран жалобы, но по-человечески."""
    bot.send_message(
        m.chat.id,
        "❓ <b>Вопрос администрации</b>\n━━━━━━━━━━━━━━━━━━\n"
        "Напиши вопрос одним сообщением — ответ придёт сюда же.",
        parse_mode="HTML",
        reply_markup=types.ForceReply(selective=False),
    )
    bot.register_next_step_handler(
        type("M", (), {"chat": m.chat, "from_user": m.from_user, "text": ""})(), _save_report)



def _nav_callback(func_name, m, data):
    """Открывает экран существующим callback-обработчиком по нажатию нижней кнопки."""
    for h in bot.callback_query_handlers:
        if getattr(h.get("function"), "__name__", "") != func_name:
            continue

        class _Q:
            id = "0"

            def __init__(self, data, m):
                self.data = data
                self.message = m
                self.from_user = m.from_user
                self.json = {"data": data}

            def __getattr__(self, name):
                return None

        q = _Q(data, m)
        try:
            bot.delete_message(m.chat.id, m.message_id)
        except Exception:
            pass
        h["function"](q)
        return True
    return False


def nav_render(m, data):
    """Рисует экран вместо сообщения-кнопки: редактируем, а не спамим чат."""
    p = db.get_player(m.from_user.id)
    if not p:
        return ask_name(m)
    chat_id = m.chat.id

    def run(text, kb, photo=False):
        """Пробует заменить своё сообщение; иначе отвечает на кнопку."""
        try:
            bot.delete_message(chat_id, m.message_id)
        except Exception:
            pass
        if photo:
            return menu_photo_new(chat_id, p, text, kb)
        return bot.send_message(chat_id, with_clock(text), reply_markup=kb)

    if data == "menu":
        text, kb = home_view(p)
        return menu_photo_new(chat_id, p, text, kb)
    if data == "jobs":
        text, kb = jobs_view(p)
        return run(text, kb)
    if data == "shop":
        return shop_view(m, p)
    if data == "passport":
        return send_passport(m, p)
    if data == "nav_ask":
        return ask_question(m)
    if data == "cities":
        city = config.CITIES.get(p["city"], {})
        kb = types.InlineKeyboardMarkup(row_width=1)
        from extras import register_transport  # noqa: F401  (список городов)
        ok, left = logic.can_fly(p)
        lines = []
        for key in logic.open_cities(wave_limit=3):
            c = config.CITIES[key]
            if key == p["city"]:
                lines.append(c["emoji"] + " <b>" + c["name"] + "</b> · ты здесь")
                continue
            kinds = logic.transports_for(p["city"], key)
            cheap = min(logic.transport_price(k, p["city"], key) for k in kinds)
            lines.append(c["emoji"] + " <b>" + c["name"] + "</b> — " + c["motto"]
                         + "\n     от " + logic.money(cheap) + " · "
                         + ", ".join(config.TRANSPORT[k]["emoji"] for k in kinds))
            kb.add(btn(c["emoji"] + " " + c["name"], "city:" + key))
        wait = ("⏳ Следующая поездка через " + logic.human_time(left)
                if not ok else "🟢 Дорога открыта")
        text = ("🚏 <b>ГОРОДА</b>\n━━━━━━━━━━━━━━━━━━━\n"
                "📍 Ты сейчас: " + city.get("emoji", "") + " <b>"
                + city.get("name", "—") + "</b>\n"
                "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n"
                + wait + "\n\n" + "\n".join(lines)
                + tips([("🌆 Город", "открыть карточку и выбрать рейс"),
                        ("от N ₽ · 🚌", "минимальная цена билета и транспорт"),
                        ("🟢 / ⏳", "дорога открыта или ещё ждать")]))
        kb.add(btn("‹ В меню", "menu"))
        return run(text, kb)
    if data == "fun":
        return _nav_callback("cb_fun", m, data)
    if data == "needs":
        return _nav_callback("cb_needs", m, data)
    if data in HUBS:
        text, kb = hub_view(data)
        return run(text, kb)
    text, kb = home_view(p)
    return menu_photo_new(chat_id, p, text, kb)


def menu_photo_new(chat_id, p, text, kb):
    """Главный экран карточкой — с нижней клавиатурой."""
    city = config.CITIES.get(p["city"], {})
    wt = (logic.outside_temp(p["city"]), logic.body_temp(p, db.worn_items(p["user_id"])))
    try:
        buf = cards.city_card(
            p["city"],
            city.get("emoji", "") + " " + city.get("name", "—"),
            f"{wt[0]}°C · {logic.money(p['balance'])} · ур. {logic.level_and_progress(p['xp'])[0]}",
            city.get("motto", ""),
        )
        buf.seek(0)
        return bot.send_photo(chat_id, buf, caption=with_clock(text),
                              reply_markup=navbar.keyboard())
    except Exception:
        return bot.send_message(chat_id, with_clock(text),
                                reply_markup=navbar.keyboard())


@bot.message_handler(func=lambda m: navbar.data_for(m.text) is not None,
                     content_types=["text"])
def cmd_nav(m):
    nav_render(m, navbar.data_for(m.text))


# Слова, которые обрабатывают другие модули — их нельзя перехватывать
RESERVED_WORDS = ("найти", "искать", "ищу", "отмена", "cancel",
                  "промокод", "promo")


def _is_reserved(text):
    """Служебные слова — их обрабатывают свои модули, а не общий текст."""
    return (text or "").strip().lower().startswith(RESERVED_WORDS)


@bot.message_handler(
    func=lambda m: (not (m.text or "").startswith("/")) and not _is_reserved(m.text),
    content_types=["text"])
def cmd_any_text(m):
    p = db.get_player(m.from_user.id)
    if not p:
        return ask_name(m)
    text, kb = home_view(p)
    menu_photo_new(m.chat.id, p, text, kb)


SUBSCRIBE_WAITING = {}   # user_id -> True: ждёт проверки подписки


def _channel_ok(user_id, strict=False):
    """Состоит ли человек в канале.

    strict=True — при ошибке проверки доступ закрыт (не пускаем вслепую).
    """
    cid = getattr(config, "SUBSCRIBE_CHANNEL_ID", 0)
    if not cid:
        print("ПОДПИСКА: CHANNEL_ID не задан — проверка пропущена",
              flush=True)
        return True
    try:
        member = bot.get_chat_member(cid, user_id)
        ok = member.status in ("member", "administrator", "creator")
        print("ПОДПИСКА:", user_id, "статус", member.status,
              "->", "пускаем" if ok else "не подписан", flush=True)
        return ok
    except Exception as exc:
        print("ПОДПИСКА: ошибка проверки", user_id, type(exc).__name__,
              str(exc)[:160], flush=True)
        return not strict


def subscribe_screen(chat_id, notice=None):
    """Экран «подпишись на канал»."""
    head = (notice + "\n\n") if notice else ""
    name = getattr(config, "SUBSCRIBE_CHANNEL_NAME", "") or "канал"
    kb = types.InlineKeyboardMarkup(row_width=1)
    link = getattr(config, "SUBSCRIBE_CHANNEL_LINK", "")
    if link:
        kb.add(types.InlineKeyboardButton("📢 Подписаться на " + name, url=link))
    kb.add(btn("✅ Проверить подписку", "check_sub"))
    bot.send_message(
        chat_id,
        head + "🦅 <b>Один шаг до Дальнего Востока</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Чтобы играть, подпишись на наш канал — там новости, ивенты "
        "и раздачи.\n\n"
        "1️⃣ Нажми «📢 Подписаться на " + name + "»\n"
        "2️⃣ Вернись сюда и нажми «✅ Проверить подписку»\n\n"
        "<i>Без подписки вход в игру закрыт.</i>",
        reply_markup=kb,
    )


def upd_from(c):
    return db.get_player(c.from_user.id)


def need_player_msg(c):
    chat_id = cb_chat(c)
    if chat_id:
        bot.send_message(chat_id, "Сначала зарегистрируйся: /start")
    bot.answer_callback_query(c.id)


# --------------------------------------------------------- регистрация ----

INTRO_TEXT = (
    "{snow} <b>ДОБРО ПОЖАЛОВАТЬ НА ДАЛЬНИЙ ВОСТОК</b>\n"
    "━━━━━━━━━━━━━━━━━━\n\n"
    "Город за окном горит огнями, а снег идёт уже третьи сутки.\n"
    "Хабаровск встречает тебя не шарфом, а возможностями.\n\n"
    "Что тебе по силам?\n"
)



INVITES = {}
_BOT_USERNAME = ""


def _bot_username():
    """Username бота — нужен для партнёрской ссылки."""
    global _BOT_USERNAME
    if _BOT_USERNAME:
        return _BOT_USERNAME
    try:
        _BOT_USERNAME = bot.get_me().username or ""
    except Exception:
        _BOT_USERNAME = ""
    return _BOT_USERNAME


@bot.message_handler(commands=["start"])
def cmd_start(m):
    player = db.get_player(m.from_user.id)
    cfg = config.CITIES[config.START_CITY]
    # deep-link /start ref12345 — запоминаем, кто пригласил
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) == 2 and not player:
        ref_id = partners.parse_ref(parts[1])
        if ref_id and ref_id != m.from_user.id and db.get_player(ref_id):
            INVITES[m.from_user.id] = ref_id
    snow = SEASON_EMOJI.get(config.SEASON, "")
    if player:
        text, kb = home_view(player)
        bot.send_message(m.chat.id, text, reply_markup=navbar.keyboard())
        return
    if not _channel_ok(m.from_user.id, strict=True):
        SUBSCRIBE_WAITING[m.from_user.id] = True
        return subscribe_screen(m.chat.id)
    msg = bot.send_message(
        m.chat.id,
        f"{snow} <b>ДОБРО ПОЖАЛОВАТЬ НА ДАЛЬНИЙ ВОСТОК</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"Город за окном горит огнями, а снег идёт уже третьи сутки.\n"
        f"Хабаровск встречает тебя не шарфом, а возможностями.\n\n"
        f"<i>Как тебя зовут? Напиши имя и фамилию — так будет в паспорте.</i>",
        reply_markup=types.ForceReply(selective=False),
    )
    bot.register_next_step_handler(msg, _set_name)


def _set_name(m):
    name = " ".join((m.text or "").split())
    if len(name) < 2 or len(name) > 32 or name.startswith("/"):
        msg = bot.send_message(
            m.chat.id,
            "Имя — от 2 до 32 символов, без команд. Попробуй ещё раз.",
            reply_markup=types.ForceReply(selective=False),
        )
        bot.register_next_step_handler(msg, _set_name)
        return
    p = db.create_player(
        m.from_user.id, m.from_user.username, name,
        config.START_CITY, config.START_BALANCE,
    )
    inviter_id = INVITES.pop(m.from_user.id, None)
    partner_line = ""
    if inviter_id:
        db.set_inviter(m.from_user.id, inviter_id)
        inviter = partners.pay_pair(db, inviter_id, m.from_user.id)
        if inviter:
            partner_line = (
                "\n\n🤝 <b>Партнёрский бонус!</b>\n"
                "Ты пришёл по приглашению " + inviter["rp_name"] + ".\n"
                "Вам обоим начислено "
                + logic.money(partners.BONUS_MONEY) + " и +"
                + str(partners.BONUS_XP) + " XP.")
            try:
                bot.send_message(
                    inviter_id,
                    "🤝 <b>Партнёрский бонус!</b>\n"
                    "По твоей ссылке пришёл <b>" + p["rp_name"] + "</b>.\n"
                    "Ты получил " + logic.money(partners.BONUS_MONEY)
                    + " и +" + str(partners.BONUS_XP) + " XP.",
                )
            except Exception:
                pass
    snow = SEASON_EMOJI.get(config.SEASON, "")
    db.bump(m.from_user.id, "start")
    bot.send_message(
        m.chat.id,
        snow + " <b>" + p["rp_name"] + "</b>, паспорт оформлен.\n"
        "━━━━━━━━━━━━━━━━━━━\n\n"
        "🎬 <b>СЮЖЕТ: «Первая зима на Дальнем Востоке»</b>\n\n"
        "Ты сошёл с поезда в Хабаровске с сумкой и "
        + logic.money(config.START_BALANCE)
        + " «подъёмных».\n"
        "До конца декабря надо: найти работу, угол над головой, "
        "своё небольшое дело и людей, на которых можно опереться.\n\n"
        "📜 5 глав сюжета — каждая с наградами.\n\n"
        "<i>Совет: начни с «Работы», потом жильё и бизнес.</i>"
        + partner_line,
        reply_markup=types.InlineKeyboardMarkup(row_width=1).add(
            btn("📜 Начать сюжет", "quests")
        ).add(btn("🏙 Осмотреться", "menu")),
    )


# ------------------------------------------------------------ навигация ---
@bot.callback_query_handler(func=lambda c: c.data == "menu")
def cb_menu(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    send_or_edit(c, *home_view(p))
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data == "top")
def cb_top(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    rows = db.top_earners(p["city"], 10)
    body = "\n".join(
        f"{i}. {r['rp_name']} — {logic.money(r['balance'])}  · ур. "
        f"{logic.level_and_progress(r['xp'])[0]}"
        for i, r in enumerate(rows, 1)
    ) or "Пока пусто."
    kb = types.InlineKeyboardMarkup().add(btn("← В меню", "menu"))
    send_or_edit(
        c,
        f"📊 <b>Топ по городу {city_label(p['city'])}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n{body}",
        kb,
    )
    bot.answer_callback_query(c.id)


# ------------------------------------------------------------- паспорт ----
def passport_card(p, home_label, worn=None):
    """Карточка под фото: уровень, одежда, имущество."""
    level, prog, need = logic.level_and_progress(p["xp"])
    city = config.CITIES.get(p["city"], {})
    job = config.JOBS.get(p["career"] or p["job"] or "", {})
    homes = logic.housing_state(db, p)
    owned_home = sum(1 for v in homes.values() if v == "owned")
    rented_home = sum(1 for v in homes.values() if v == "rented")
    worn = worn or []
    clothes = (
        ", ".join(config.CLOTHES[k]["name"] for k in worn)
        if worn else "без верхней одежды"
    )
    age = max(0, int((time.time() - (p.get("created_at") or time.time())) // 86400))
    biz = db.businesses_of(p["user_id"])

    return (
        "ПАСПОРТ · Дальний Восток\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        "👤 <b>" + p["rp_name"] + "</b> · ID " + str(p["user_id"]) + "\n"
        "📅 " + logic.dv_date_long() + " · " + logic.dv_clock() + " (Хабаровск)\n\n"
        "⭐ Уровень: <b>" + str(level) + "</b> [ " + str(prog) + " / " + str(need) + " XP ]\n"
        "📆 С нами дней: " + str(age) + "\n"
        "⚡ Силы: " + str(logic.energy_now(p)) + "%\n\n"
        "🌐 " + city.get("emoji", "") + " " + city.get("name", "—") + "\n"
        "🔧 " + job.get("emoji", "💼") + " " + job.get("name", "Безработный") + "\n"
        "🏠 Дом: " + ("нет" if not (owned_home + rented_home)
                      else str(owned_home) + " своё, " + str(rented_home) + " съём") + "\n"
        "🏪 Бизнесы: " + (", ".join(config.BUSINESSES[b["kind"]]["name"]
                                     for b in biz if b["kind"] in config.BUSINESSES) or "нет") + "\n"
        "🏢 Магазины: " + (str(len(db.shops_of(p["user_id"]))) + " шт." if db.shops_of(p["user_id"]) else "нет") + "\n"
        "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>\n"
        "🎖 Статус: " + achievements.status_of(db, p) + "\n\n"
        "👕 <b>Надето:</b> " + clothes
    )


def rep_title(rep):
    if rep >= 200:
        return "Свой человек"
    if rep >= 100:
        return "Уважаемый"
    if rep >= 30:
        return "Земляк"
    return "Новичок"


@bot.callback_query_handler(func=lambda c: c.data == "passport")
def cb_passport(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    homes = logic.housing_state(db, p)
    home_label = config.HOUSING[next(iter(homes))]["name"] if homes else "своего жилья нет"
    worn = db.worn_items(p["user_id"])
    try:
        buf = passport.passport_bytes(p, city_label(p["city"]), home_label,
                                      clothes=worn, person_image=scenes)
        caption = with_clock(passport_card(p, home_label, worn))
        bot.send_photo(
            c.message.chat.id, buf,
            caption=caption,
            reply_markup=types.InlineKeyboardMarkup().add(
                btn("🎖 Достижения", "achievements")).add(btn("‹ В меню", "menu")),
        )
    except Exception as exc:
        bot.send_message(c.message.chat.id, f"Не удалось собрать паспорт: {exc}")
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data == "jobs")
def cb_jobs(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    keys = logic.jobs_for_city(p["city"], p["org"], p["xp"])
    if not keys:
        return bot.answer_callback_query(c.id, "Здесь нет работы для тебя", show_alert=True)
    level = logic.level_and_progress(p["xp"])[0]
    kb = types.InlineKeyboardMarkup(row_width=1)
    for k in keys:
        job = config.JOBS[k]
        mark = " ✓" if (p["career"] or p["job"]) == k else ""
        pay = logic.job_pay(k, p["city"])
        if job.get("level", 1) > level:
            kb.add(btn("🔒 " + job["name"] + " · с " + str(job["level"]) + " ур.", "joblock:" + k))
            continue
        kb.add(btn(f"{job['emoji']} {job['name']} · {logic.money(pay)}{mark}", f"job:{k}"))
    kb.add(btn("← В меню", "menu"))
    send_or_edit(
        c,
        "💼 <b>Работа · " + city_label(p["city"]) + "</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"⭐ Твой уровень: <b>{level}</b>\n"
        "Открыто профессий: "
        f"<b>{sum(1 for k in keys if config.JOBS[k].get('level', 1) <= level)}</b>"
        "\n<i>Смена стоит 8% сил. Работы выше уровня закрыты.</i>",
        kb,
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("job:"))
def cb_job(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    job = config.JOBS.get(key)
    if not job or key not in logic.jobs_for_city(p["city"], p["org"]):
        return bot.answer_callback_query(c.id, "Недоступно", show_alert=True)
    db.set_job(p["user_id"], key)
    pay = logic.job_pay(key, p["city"])
    net = logic.net_salary(pay)
    kb = types.InlineKeyboardMarkup()
    kb.add(btn(f"▶️ Начать смену", f"shift:{key}"))
    kb.add(btn("← Работы", "jobs"))
    send_or_edit(
        c,
        f"{job['emoji']} <b>{job['name']}</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"{job['desc']}\n\n"
        f"💰 Оплата: <b>{logic.money(pay)}</b>\n"
        f"🧾 Налог 13%: −{logic.money(logic.salary_tax(pay))}\n"
        f"💵 На руки: <b>{logic.money(net)}</b>",
        kb,
    )
    bot.answer_callback_query(c.id)


# --------------------------------------------------------- мини-игра ------
# Смена и поле 5×5 живут в shifts.py, подключаем их здесь.
shifts.register(bot, db, btn, send_or_edit, upd_from, need_player_msg)

extras.register_transport(bot, db, btn, send_or_edit, upd_from, need_player_msg)
extras.register_quests(bot, db, btn, send_or_edit, upd_from, need_player_msg)
extras.register_inventory(bot, db, btn, send_or_edit, upd_from, need_player_msg)
extras.register_clothes(bot, db, btn, send_or_edit, upd_from, need_player_msg)
extras.register_cases(bot, db, btn, send_or_edit, upd_from, need_player_msg)
shops.register_shop(bot, db, btn, send_or_edit, upd_from, need_player_msg)
shops.register_clothes(bot, db, btn, send_or_edit, upd_from, need_player_msg)
drops.register_drops(bot, db, btn, send_or_edit, upd_from, need_player_msg)
banks.register_banks(bot, db, btn, send_or_edit, upd_from, need_player_msg)
home.register_home(bot, db, btn, send_or_edit, upd_from, need_player_msg)
business.register_business(bot, db, btn, send_or_edit, upd_from, need_player_msg)
revenue.register_revenue(bot, db, btn, send_or_edit, upd_from, need_player_msg)
trade.register_trade(bot, db, btn, send_or_edit, upd_from, need_player_msg)
events.register_events(bot, db, btn, send_or_edit, upd_from, need_player_msg)
season_ui.register_season(bot, db, btn, send_or_edit, upd_from, need_player_msg)
festival.register_festival(bot, db, btn, send_or_edit, upd_from, need_player_msg)
prizes.register_prizes(bot, db, btn, send_or_edit, upd_from, need_player_msg)
chains.register_chains(bot, db, btn, send_or_edit, upd_from, need_player_msg)
wear.register_wear(bot, db, btn, send_or_edit, upd_from, need_player_msg)
districts.register_districts(bot, db, btn, send_or_edit, upd_from, need_player_msg)
crystals.register_crystals(bot, db, btn, send_or_edit, upd_from, need_player_msg)
notices.register_notices(bot, db, btn, send_or_edit, upd_from, need_player_msg)
groups.register_groups(bot, db, btn, send_or_edit, upd_from, need_player_msg, lambda: _bot_username())
# groups.start(bot, db)  # подсказки шлёт второй бот-инструктор
leaders.register_leaders(bot, db, btn, send_or_edit, upd_from, need_player_msg)
arena.register_arena(bot, db, btn, send_or_edit, upd_from, need_player_msg)
goals.register_goals(bot, db, btn, send_or_edit, upd_from, need_player_msg)
auction.register_auction(bot, db, btn, send_or_edit, upd_from, need_player_msg)
pvp.register_pvp(bot, db, btn, send_or_edit, upd_from, need_player_msg)
loans.register_loans(bot, db, btn, send_or_edit, upd_from, need_player_msg)
crime.register_crime(bot, db, btn, send_or_edit, upd_from, need_player_msg)
clans.register_clans(bot, db, btn, send_or_edit, upd_from, need_player_msg)
route.register_route(bot, db, btn, send_or_edit, upd_from, need_player_msg)
rare.register_rare(bot, db, btn, send_or_edit, upd_from, need_player_msg)
achievements.register_achievements(bot, db, btn, send_or_edit, upd_from, need_player_msg)
donat.register_donat(bot, db, btn, send_or_edit, upd_from, need_player_msg)
partners.register_partners(bot, db, btn, send_or_edit, upd_from, need_player_msg, lambda: _bot_username())
risks.register_risks(bot, db, btn, send_or_edit, upd_from, need_player_msg)
city_progress.register_city_progress(bot, db, btn, send_or_edit, upd_from, need_player_msg)
npcs.register_npcs(bot, db, btn, send_or_edit, upd_from, need_player_msg)
daily.register_daily(bot, db, btn, send_or_edit, upd_from, need_player_msg)
contest.register_contest(bot, db, btn, send_or_edit, upd_from, need_player_msg)
contest.start_auto(db, bot)
taxi.register_taxi(bot, db, btn, send_or_edit, upd_from, need_player_msg)
mining.register_mining(bot, db, btn, send_or_edit, upd_from, need_player_msg)
buyer.register_buyer(bot, db, btn, send_or_edit, upd_from, need_player_msg)
army.register_army(bot, db, btn, send_or_edit, upd_from, need_player_msg)
raptor_pass.register_pass(bot, db, btn, send_or_edit, upd_from, need_player_msg)
family.register_family(bot, db, btn, send_or_edit, upd_from, need_player_msg)
race.register_race(bot, db, btn, send_or_edit, upd_from, need_player_msg)
remote.register_remote(bot, db, btn, send_or_edit, upd_from, need_player_msg)
needs.register_needs(bot, db, btn, send_or_edit, upd_from, need_player_msg)
drive.register_drive(bot, db, btn, send_or_edit, upd_from, need_player_msg)
missions.register_missions(bot, db, btn, send_or_edit, upd_from, need_player_msg)
register_hubs()



# ---------------------------------------------------------------- жильё ---
def housing_rows(p, owned):
    rows = []
    for key, h in config.HOUSING.items():
        status = ("у тебя" if key in owned else "свободно")
        rows.append(
            h["emoji"] + " <b>" + h["name"] + "</b>\n"
            + "     " + config.HOUSING_ROOMS[key] + "\n"
            + "     🏷 " + logic.money(h["price"]) + " · ⭐ " + config.HOUSING_RATINGS[key]
            + " · " + status
        )
    return "\n\n".join(rows)


@bot.callback_query_handler(func=lambda c: c.data == "housing")
def cb_housing(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    owned = logic.housing_state(db, p)
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, h in config.HOUSING.items():
        mark = " · у тебя" if key in owned else ""
        kb.add(btn(h["emoji"] + " " + h["name"] + mark, "home:" + key))
    kb.add(btn("← В меню", "menu"))
    text = (
        "🏠 <b>ЖИЛЬЁ · " + city_label(p["city"]) + "</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "💳 У тебя: <b>" + logic.money(p["balance"]) + "</b>\n\n"
        + housing_rows(p, owned)
        + "\n\n<i>Нажми на вариант — откроется комната с ценой.</i>"
    )
    send_or_edit(c, text, kb)
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("home:"))
def cb_home(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    h = config.HOUSING.get(key)
    if not h:
        return bot.answer_callback_query(c.id, "Нет такого жилья", show_alert=True)
    owned = logic.housing_state(db, p)
    kb = types.InlineKeyboardMarkup()
    if key not in owned:
        kb.add(btn("💰 Купить · " + logic.money(h["price"]), "buyhome:" + key))
        kb.add(btn("🔑 Арендовать · " + logic.money(h["rent"] * config.HOUSING_RENT_DEPOSIT),
                   "renthome:" + key))
        kb.add(btn("❌ Не надо", "housing"))
    else:
        kb.add(btn("🚪 Съехать · +" + logic.money(h["price"] // 2), "sellhome:" + key))
        if owned.get(key) == "owned":
            kb.add(btn("🏷 Сдать в аренду · ❌ снять", "let:" + key))
    kb.add(btn("‹ Всё жильё", "housing"))
    caption = (
        h["emoji"] + " <b>" + h["name"] + "</b> · " + city_label(p["city"]) + "\n"
        "━━━━━━━━━━━━━━━━━━\n"
        + config.HOUSING_ROOMS[key] + "\n\n"
        + "⭐ Комфорт: " + config.HOUSING_RATINGS[key] + "\n"
        + "🏷 Купить: <b>" + logic.money(h["price"]) + "</b>\n"
        + "🔑 Аренда: " + logic.money(h["rent"]) + "/мес (залог "
        + logic.money(h["rent"] * config.HOUSING_RENT_DEPOSIT) + ")\n"
        + "🧾 Налог: " + logic.money(int(h["price"] * h["tax"])) + "/сутки\n\n"
        + "<i>" + h["desc"] + "</i>\n"
        + with_clock("")
    )
    show_photo(c, scenes.room_image(key), caption, kb)
    bot.answer_callback_query(c.id)


def show_photo(c, buf, caption, kb):
    """Пытаемся заменить текст на фото, иначе шлём новое сообщение."""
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
        bot.send_photo(c.message.chat.id, buf, caption=caption, reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("buyhome:"))
def cb_buyhome(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    h = config.HOUSING[key]
    if key in logic.housing_state(db, p):
        return bot.answer_callback_query(c.id, "У тебя уже есть", show_alert=True)
    if p["balance"] < h["price"]:
        return bot.answer_callback_query(
            c.id, "Не хватает " + logic.money(h["price"] - p["balance"]), show_alert=True)
    db.add_money(p["user_id"], -h["price"], "покупка жилья: " + key)
    db.add_housing(p["user_id"], key, p["city"], "owned")
    db.add_xp(p["user_id"], 40)
    db.bump(p["user_id"], "housing")
    bot.answer_callback_query(c.id, "Новоселье!")
    return cb_home(c)


@bot.callback_query_handler(func=lambda c: c.data.startswith("renthome:"))
def cb_renthome(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    h = config.HOUSING[key]
    cost = h["rent"] * config.HOUSING_RENT_DEPOSIT
    if key in logic.housing_state(db, p):
        return bot.answer_callback_query(c.id, "У тебя уже есть", show_alert=True)
    if p["balance"] < cost:
        return bot.answer_callback_query(
            c.id, "Не хватает " + logic.money(cost - p["balance"]), show_alert=True)
    db.add_money(p["user_id"], -cost, "залог за аренду: " + key)
    db.add_housing(p["user_id"], key, p["city"], "rented")
    db.bump(p["user_id"], "housing")
    bot.answer_callback_query(c.id, "Договор подписан")
    return cb_home(c)


@bot.callback_query_handler(func=lambda c: c.data.startswith("sellhome:"))
def cb_sellhome(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    if key not in logic.housing_state(db, p):
        return bot.answer_callback_query(c.id, "У тебя нет этого жилья", show_alert=True)
    h = config.HOUSING[key]
    back = h["price"] // 2
    db.remove_housing(p["user_id"], key, p["city"])
    db.add_money(p["user_id"], back, "продажа жилья: " + key)
    send_or_edit(
        c,
        "🚪 Ты съехал из «" + h["name"] + "».\nВозврат " + logic.money(back) + " на счёте.",
        types.InlineKeyboardMarkup().add(btn("← В меню", "menu")),
    )
    bot.answer_callback_query(c.id, "Съехал")


# -------------------------------------------------------------- бизнесы ---
def biz_limit_text():
    return "Один человек держит один бизнес"


# ---------------------------------------------------------- организации ---
@bot.callback_query_handler(func=lambda c: c.data == "orgs")
def cb_orgs(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, org in config.ORGS.items():
        mark = " · ты здесь" if p["org"] == key else ""
        kb.add(btn(f"{org['emoji']} {org['name']} ({db.count_org(key)}/{org['max_members']}){mark}",
                   f"org:{key}"))
    kb.add(btn("← В меню", "menu"))
    send_or_edit(c, "🏛 <b>Организации</b>\n━━━━━━━━━━━━━━━━━━", kb)
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("org:"))
def cb_org(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    org = config.ORGS.get(key)
    if not org:
        return bot.answer_callback_query(c.id, "Нет", show_alert=True)
    kb = types.InlineKeyboardMarkup()
    if p["org"] == key:
        kb.add(btn("Выйти", f"leave:{key}"))
    else:
        kb.add(btn("Подать заявку", f"apply:{key}"))
    kb.add(btn("← Организации", "orgs"))
    send_or_edit(
        c,
        f"{org['emoji']} <b>{org['name']}</b> · {city_label(org['city'])}\n"
        f"━━━━━━━━━━━━━━━━━━\n{org['desc']}\n\n"
        f"👥 {db.count_org(key)} из {org['max_members']}",
        kb,
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("apply:"))
def cb_apply(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    org = config.ORGS.get(key)
    if not org:
        return
    if db.count_org(key) >= org["max_members"]:
        return bot.answer_callback_query(c.id, "Мест нет", show_alert=True)
    db.create_request(p["user_id"], key)
    bot.answer_callback_query(c.id, "Заявка отправлена админу", show_alert=True)
    for admin in ADMIN_IDS:
        try:
            bot.send_message(admin, f"Заявка в «{org['name']}» от {p['rp_name']} (id {p['user_id']}). /requests")
        except Exception:
            pass


@bot.callback_query_handler(func=lambda c: c.data.startswith("leave:"))
def cb_leave(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    db.leave_org(p["user_id"], key)
    db.set_org(p["user_id"], None, None)
    bot.answer_callback_query(c.id, "Ты вышел из организации", show_alert=True)


# ------------------------------------------------------- магазин 24/7 -----
# ---------------------------------------------------------- развлечения ---
def fun_for_city(city):
    return [
        (k, e) for k, e in config.ENTERTAINMENT.items()
        if e.get("city") == city
    ]


@bot.callback_query_handler(func=lambda c: c.data == "fun")
def cb_fun(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    city = config.CITIES.get(p["city"], {})
    items = fun_for_city(p["city"])
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, e in items:
        price = "бесплатно" if not e["cost"] else logic.money(e["cost"])
        kb.add(btn(f"{e['emoji']} {e['name']} · {price}", f"play:{key}"))
    kb.add(btn("🎰 Казино", "casino"))
    kb.add(btn("🏙 Сменить город", "cities"))
    kb.add(btn("← В меню", "menu"))
    text = (
        f"🎉 <b>Развлечения</b> · {city.get('emoji', '')} {city.get('name', '—')}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"{city.get('fun_line', 'Отдых даёт силы и опыт.')}\n\n"
        f"⚡️ Сил сейчас: {logic.energy_now(p)}%\n"
        "──────────────────────"
    )
    for key, e in items:
        text += f"\n{e['emoji']} <b>{e['name']}</b>\n     {e['text']}"
    send_or_edit(c, text, kb)
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("play:"))
def cb_play(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    e = config.ENTERTAINMENT.get(key)
    if not e:
        return bot.answer_callback_query(c.id, "Нет такого", show_alert=True)
    if p["balance"] < e["cost"]:
        return bot.answer_callback_query(c.id, f"Не хватает {logic.money(e['cost'] - p['balance'])}", show_alert=True)
    if e["cost"]:
        db.add_money(p["user_id"], -e["cost"], f"развлечение: {key}")
    energy = min(logic.ENERGY_MAX, logic.energy_now(p) + e["energy"])
    db.touch(p["user_id"], energy=energy)
    send_or_edit(
        c,
        f"{e['emoji']} <b>{e['name']}</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"{e['text']}\n\n"
        f"⚡️ Силы: +{e['energy']} → {energy}%"
        + (f"\n💰 −{logic.money(e['cost'])}" if e["cost"] else ""),
        types.InlineKeyboardMarkup().add(btn("← В меню", "menu")),
    )
    bot.answer_callback_query(c.id, "Хорошо провёл время")


# ---------------------------------------------------------------- казино --
CASINO_BETS = (500, 1_000, 5_000, 25_000)
CASINO_MODE = {}
CASINO_MODES = {
    "slots": ("🎰", "Слоты", "три одинаковых символа"),
    "roulette": ("🎡", "Рулетка", "красное или чёрное"),
    "coin": ("🪙", "Монетка", "орёл или решка"),
    "dice": ("🎲", "Кости", "больше семи очков"),
    "wheel": ("☸️", "Колесо фортуны", "множитель 0–10×"),
    "jackpot": ("💎", "Джекпот", "крупный приз или пусто"),
}
JACKPOT = ["KPOT_JACKPOT"]


def _jackpot():
    return db.casino_sum()


def _casino_pay(p, bet, win, reason):
    """Списание ставки и выплата. Проигрыш целиком идёт в кассу казино."""
    db.add_money(p["user_id"], -bet, "казино: ставка")
    if win > 0:
        db.add_money(p["user_id"], win, "казино: " + reason)
    else:
        db.casino_add(bet, "проигрыш игрока")
    return db.get_player(p["user_id"])


def _casino_screen(c, p, text, bet, mode):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(btn("🔁 Ещё раз · " + logic.money(bet), "casino_roll:" + mode + ":" + str(bet)))
    kb.add(btn("🎰 Сменить ставку", "casino"), btn("← В меню", "menu"))
    send_or_edit(c, text + "\n\n💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>", kb)


def casino_slots(c, p, bet):
    icons = ("🍒", "🍋", "🔔", "⭐", "💎", "7️⃣")
    score = random.random() < 0.45
    if score:
        row = [random.choice(icons)] * 3
    else:
        row = [random.choice(icons) for _ in range(3)]
        while row[0] == row[1] == row[2]:
            row = [random.choice(icons) for _ in range(3)]
    win = bet * 2 if score else 0
    p2 = _casino_pay(p, bet, win, "выигрыш")
    if score:
        db.add_xp(p["user_id"], 2)
        text = ("🎉 <b>Выигрыш!</b>\n" + " ".join(row) + "\n\n"
                "💰 Ставка " + logic.money(bet) + " → <b>+" + logic.money(bet) + "</b>")
    else:
        text = ("😮‍💨 <b>Проигрыш</b>\n" + " ".join(row) + "\n\n"
                "💰 Потеряно: " + logic.money(bet))
    bot.answer_callback_query(c.id, "Выигрыш" if score else "Не повезло")
    _casino_screen(c, p2, text, bet, "slots")


def casino_roulette(c, p, bet, colour=None):
    choice = colour or random.choice(("red", "black"))
    red = (1, 3, 5, 7, 9, 12, 14, 16, 18)
    number = random.randint(0, 18)
    if number == 0:
        win = 0
        hit = "зеро"
    else:
        hit = "красное" if number in red else "чёрное"
        win = bet * 2 if hit == choice else 0
    p2 = _casino_pay(p, bet, win, "выигрыш рулетки")
    names = {"red": "красное", "black": "чёрное"}
    text = (
        "🎡 <b>Рулетка</b>\n━━━━━━━━━━━━━━\n"
        "Ставка на <b>" + names.get(choice, choice) + "</b>\n"
        "Выпало: <b>" + str(number) + " " + hit + "</b>\n\n"
    )
    text += ("🎉 +" + logic.money(win)) if win else ("😮‍💨 Потеряно: " + logic.money(bet))
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(btn("🔴 Красное", "casino_pick:roulette:red:" + str(bet)),
           btn("⚫️ Чёрное", "casino_pick:roulette:black:" + str(bet)))
    kb.add(btn("🔁 Ещё раз", "casino_roll:roulette:" + str(bet)))
    kb.add(btn("🎰 Сменить ставку", "casino"), btn("← В меню", "menu"))
    bot.answer_callback_query(c.id)
    send_or_edit(c, text + "\n\n💳 Кошелёк: <b>" + logic.money(p2["balance"]) + "</b>", kb)


def casino_coin(c, p, bet):
    score = random.random() < 0.5
    side = "🟡 орёл" if score else "⚪️ решка"
    win = bet * 2 if score else 0
    p2 = _casino_pay(p, bet, win, "выигрыш монетки")
    text = ("🪙 <b>Монетка</b>\n━━━━━━━━━━━━━━\n"
            "Подброшено: <b>" + side + "</b>\n\n"
            + (("🎉 +" + logic.money(win)) if win else ("😮‍💨 Потеряно: " + logic.money(bet))))
    bot.answer_callback_query(c.id, "Орёл" if score else "Решка")
    _casino_screen(c, p2, text, bet, "coin")


def casino_dice(c, p, bet):
    a, b = random.randint(1, 6), random.randint(1, 6)
    total = a + b
    win = bet * 2 if total > 7 else 0
    if total == 7 and random.random() < 0.5:
        win = bet
    p2 = _casino_pay(p, bet, win, "выигрыш костей")
    text = ("🎲 <b>Кости</b>\n━━━━━━━━━━━━━━\n"
            "Выпало: <b>" + str(a) + " + " + str(b) + " = " + str(total) + "</b>\n"
            "Нужно больше семи.\n\n"
            + (("🎉 +" + logic.money(win - bet)) if win > bet else
               ("↩️ Ставка возвращена" if win else ("😮‍💨 Потеряно: " + logic.money(bet)))))
    bot.answer_callback_query(c.id, "Больше 7" if total > 7 else "Меньше")
    _casino_screen(c, p2, text, bet, "dice")


def casino_wheel(c, p, bet):
    sectors = (0, 0, 1, 2, 3, 5, 10)
    idx = random.randrange(len(sectors))
    mult = sectors[idx]
    win = bet * mult
    p2 = _casino_pay(p, bet, win, "выигрыш колеса")
    text = ("☸️ <b>Колесо фортуны</b>\n━━━━━━━━━━━━━━\n"
            "Сектор: <b>×" + str(mult) + "</b>\n\n"
            + (("🎉 +" + logic.money(win)) if win else ("😮‍💨 Потеряно: " + logic.money(bet))))
    bot.answer_callback_query(c.id, "×" + str(mult))
    _casino_screen(c, p2, text, bet, "wheel")


def casino_jackpot(c, p, bet):
    jackpot = _jackpot()
    if bet > jackpot:
        return bot.answer_callback_query(
            c.id, "В джекпоте пока " + logic.money(jackpot) + ". Ставка больше банка.",
            show_alert=True)
    roll = random.random()
    if roll < 0.02:
        db.add_money(p["user_id"], -bet, "казино: ставка")
        db.add_money(p["user_id"], jackpot, "казино: джекпот")
        db.casino_add(-jackpot, "выплата джекпота")
        p2 = db.get_player(p["user_id"])
        text = ("💎 <b>ДЖЕКПОТ!</b>\n━━━━━━━━━━━━━━\n"
                "Главный приз выпал именно тебе.\n\n"
                "💰 <b>+" + logic.money(jackpot) + "</b> из кассы казино")
        db.add_xp(p["user_id"], 20)
        bot.answer_callback_query(c.id, "Джекпот!")
        return _casino_screen(c, p2, text, bet, "jackpot")
    if roll < 0.30:
        win = bet * 2
        p2 = _casino_pay(p, bet, win, "выигрыш джекпота")
        text = ("💠 <b>Малый приз</b>\n━━━━━━━━━━━━━━\n"
                "💰 +" + logic.money(bet) + "\n\n"
                "Ещё попытка?")
    else:
        p2 = _casino_pay(p, bet, 0, "джекпот")
        text = ("💎 <b>Пусто</b>\n━━━━━━━━━━━━━━\n"
                "Барабан не остановился на парных.\n\n"
                "💰 Потеряно: " + logic.money(bet))
    bot.answer_callback_query(c.id)
    _casino_screen(c, p2, text, bet, "jackpot")


CASINO_ROLLERS = {
    "slots": casino_slots,
    "roulette": casino_roulette,
    "coin": casino_coin,
    "dice": casino_dice,
    "wheel": casino_wheel,
    "jackpot": casino_jackpot,
}


@bot.callback_query_handler(func=lambda c: c.data == "casino")
def cb_casino(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    kb = types.InlineKeyboardMarkup(row_width=2)
    for key, (emoji, name, hint) in CASINO_MODES.items():
        kb.add(btn(emoji + " " + name, "casino_mode:" + key))
    kb.add(btn("← В меню", "menu"))
    send_or_edit(
        c,
        "🎰 <b>КАЗИНО «ЗОЛОТАЯ РУЛЕТКА»</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Выбери режим и ставку. Проигрыш уходит в кассу казино, "
        "с него же платится джекпот.\n\n"
        "💎 Джекпот в банке: <b>" + logic.money(_jackpot()) + "</b>\n\n"
        "💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>",
        kb,
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("casino_mode:"))
def cb_casino_mode(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    mode = c.data.split(":", 1)[1]
    spec = CASINO_MODES.get(mode)
    if not spec:
        return bot.answer_callback_query(c.id, "Режим недоступен",
                                         show_alert=True)
    emoji, name, hint = spec
    kb = types.InlineKeyboardMarkup(row_width=2)
    for bet in CASINO_BETS:
        kb.add(btn("🪙 " + logic.money(bet), "casino_roll:" + mode + ":" + str(bet)))
    kb.add(btn("🎲 На всё · " + logic.money(p["balance"]), "casino_all:" + mode))
    kb.add(btn("‹ Режимы", "casino"), btn("← В меню", "menu"))
    extra = ""
    if mode == "jackpot":
        extra = "\n\n💎 Банк: <b>" + logic.money(_jackpot()) + "</b>"
    send_or_edit(
        c,
        emoji + " <b>" + name + "</b>\n━━━━━━━━━━━━━━━━━━\n"
        "Игра: " + hint + "." + extra +
        "\n\n💳 Кошелёк: <b>" + logic.money(p["balance"]) + "</b>",
        kb,
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("casino_roll:"))
def cb_casino_roll(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    _, mode, raw = c.data.split(":", 2)
    bet = int(raw)
    if bet <= 0:
        return bot.answer_callback_query(c.id, "Нет денег на ставку", show_alert=True)
    if p["balance"] < bet:
        return bot.answer_callback_query(c.id, "Не хватает " + logic.money(bet - p["balance"]),
                                         show_alert=True)
    roller = CASINO_ROLLERS.get(mode, casino_slots)
    roller(c, p, bet)


@bot.callback_query_handler(func=lambda c: c.data.startswith("casino_pick:"))
def cb_casino_pick(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    _, mode, pick, raw = c.data.split(":", 3)
    bet = int(raw)
    if p["balance"] < bet:
        return bot.answer_callback_query(c.id, "Не хватает " + logic.money(bet - p["balance"]),
                                         show_alert=True)
    if mode == "roulette":
        return casino_roulette(c, p, bet, pick)


@bot.callback_query_handler(func=lambda c: c.data.startswith("casino_all:"))
def cb_casino_all(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    mode = c.data.split(":", 1)[1]
    if p["balance"] < 100:
        return bot.answer_callback_query(c.id, "Слишком мало денег", show_alert=True)
    CASINO_ROLLERS.get(mode, casino_slots)(c, p, p["balance"])


# --------------------------------------------------------------- события --
@bot.callback_query_handler(func=lambda c: c.data == "events")
def cb_events(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    last = db.last_regular_event()
    if last:
        body = f"🗓 Последнее событие: {int(last['ago_days'])} дн. назад."
        overdue = logic.report_threshold_days(last["at"])
        if overdue:
            body += f"\n⚠️ Пора новое — просрочка {overdue} дн."
    else:
        body = "🗓 Регулярных событий ещё не было."
    upcoming = "\n".join(
        f"{e['title']} · {city_label(e['city'])}" for e in config.EVENTS.values()
    )
    runs = drops.current_drops(db)
    if runs:
        drop_line = "🎁 Подарки сейчас разбросаны по городам."
    else:
        drop_line = ("🎁 Следующий дроп в " + logic.dv_stamp(drops.next_slot())[:5]
                     + ", длится " + str(config.DROP_LENGTH_MIN) + " мин.")
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(btn("🎁 Дроп подарков", "drops"))
    kb.add(btn("← В меню", "menu"))
    send_or_edit(
        c,
        f"🎄 <b>События</b>\n━━━━━━━━━━━━━━━━━━\n{body}\n\n"
        f"{drop_line}\n\n<i>Возможные сюжеты:</i>\n{upcoming}",
        kb,
    )
    bot.answer_callback_query(c.id)


# --------------------------------------------------------------- жалобы ---
@bot.callback_query_handler(func=lambda c: c.data == "report")
def cb_report(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    bot.answer_callback_query(c.id)
    msg = bot.send_message(
        cb_chat(c),
        "💬 <b>Вопрос администрации</b>\n━━━━━━━━━━━━━━━━━━\n"
        "Напиши вопрос одним сообщением — ответ придёт сюда же.",
        parse_mode="HTML",
        reply_markup=types.ForceReply(selective=False),
    )
    bot.register_next_step_handler(msg, _save_report)


def report_card(p, text, rid, when=None):
    level, prog, need = logic.level_and_progress(p.get("xp") or 0)
    city = config.CITIES.get(p.get("city"), {})
    uname = ("@" + p["username"]) if p.get("username") else "—"
    return (
        "❓ <b>Вопрос №" + str(rid) + "</b> · <i>ответить: кнопками ниже</i>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Игрок: <b>" + str(p.get("rp_name") or "—") + "</b>\n"
        "tg Telegram: " + str(p["user_id"]) + "\n"
        "@ Username: " + uname + "\n"
        "📍 Город: " + city.get("emoji", "") + " "
        + city.get("name", p.get("city") or "—") + "\n"
        "⭐️ Уровень: " + str(level) + " [" + str(prog) + "/" + str(need) + " XP]\n"
        "━━━━━━━━━━━━━━━━━━\n"
        + str(text)[:900]
        + ("\n\n🕒 <i>" + logic.dv_stamp(when) + "</i>" if when else "")
    )


def _save_report(m):
    text = (m.text or "").strip()
    if len(text) < 3:
        return bot.send_message(m.chat.id, "Слишком коротко. Напиши вопрос в двух словах.")
    p = db.get_player(m.from_user.id) or {}
    if not p.get("username") and getattr(m.from_user, "username", None):
        db.conn.execute("UPDATE players SET username = ? WHERE user_id = ?",
                        (m.from_user.username, m.from_user.id))
        db.conn.commit()
        p["username"] = m.from_user.username
    rid = db.create_report(m.from_user.id, None, text[:900])
    bot.send_message(m.chat.id, "✅ Вопрос №" + str(rid)
                     + " отправлен. Ответ придёт сюда.")
    kb = types.InlineKeyboardMarkup().add(
        btn("💬 Ответить", "reply:" + str(rid)),
        btn("✅ Закрыть", "close:" + str(rid)),
    )
    card = report_card(p, text, rid, int(time.time()))
    for admin in ADMIN_IDS:
        try:
            bot.send_message(admin, card, parse_mode="HTML", reply_markup=kb)
        except Exception:
            pass


@bot.callback_query_handler(func=lambda c: c.data.startswith("reply:"))
def cb_reply(c):
    if not admin_guard(c):
        return
    rid = int(c.data.split(":", 1)[1])
    row = db.conn.execute("SELECT * FROM reports WHERE id = ?", (rid,)).fetchone()
    if not row:
        return bot.answer_callback_query(c.id, "Вопроса нет", show_alert=True)
    bot.answer_callback_query(c.id)
    msg = bot.send_message(
        c.message.chat.id,
        "✍️ Напиши ответ для игрока #" + str(row["reporter"]) + ".",
        reply_markup=types.ForceReply(selective=False),
    )
    bot.register_next_step_handler(msg, _send_reply, rid, row["reporter"])


def _send_reply(m, rid, uid):
    text = (m.text or "").strip()
    if not text:
        return bot.send_message(m.chat.id, "Ответ пустой — отменено.")
    try:
        bot.send_message(uid, "💬 <b>Ответ на твой вопрос №" + str(rid) + "</b>\n"
                         "━━━━━━━━━━━━━━━━━━\n" + text[:900], parse_mode="HTML")
    except Exception:
        return bot.send_message(m.chat.id, "Не удалось доставить: игрок закрыл бота.")
    db.close_report(rid)
    bot.send_message(m.chat.id, "✅ Ответ отправлен, вопрос закрыт.")



# ---------------------------------------------------------------- админ ---
def admin_guard(c):
    if not is_admin(c.from_user.id):
        bot.answer_callback_query(c.id, "Только для администрации", show_alert=True)
        return False
    return True


def admin_home_view(now=None):
    now = int(now or time.time())
    requests_n = len(db.pending_requests())
    reports_n = len(db.new_reports())
    players_n = db.conn.execute("SELECT COUNT(*) AS n FROM players").fetchone()["n"]
    online = db.conn.execute(
        "SELECT COUNT(*) AS n FROM players WHERE ? - last_work < 3600", (now,)
    ).fetchone()["n"]
    econ = db.economy_breakdown()
    money_total = econ["total"]
    homes_n = db.conn.execute("SELECT COUNT(*) AS n FROM housing").fetchone()["n"]
    last_ev = db.last_regular_event(now)
    if last_ev:
        days = int(last_ev["ago_days"])
        ev_line = f"последнее — {days} дн. назад" + ("  ⚠️" if days > 7 else "  ✅")
    else:
        ev_line = "ещё не было  ⚠️"
    alert = ""
    if requests_n or reports_n:
        alert = f"\n🔔 Ждут решения: заявки {requests_n} · вопросы {reports_n}\n"

    text = (
        "⚙️ <b>АДМИН-ПАНЕЛЬ</b>\n"
        "╭──────────────────────╮\n"
        f"│ 🎭 Игроков всего: <b>{players_n}</b>\n"
        f"│ 🟢 Активных за час: <b>{online}</b>\n"
        f"│ 💰 Всего в экономике: <b>{logic.money(money_total)}</b>\n"
        f"│ \u2003на руках: {logic.money(econ['cash'])}\n"
        f"│ \u2003машины: {logic.money(econ['cars'])} ({econ['cars_n']})\n"
        f"│ \u2003бизнесы: {logic.money(econ['biz'])} ({econ['biz_n']})\n"
        f"│ \u2003жильё: {logic.money(econ['housing'])} ({econ['housing_n']})\n"
        f"│ \u2003магазины: {logic.money(econ['shops'])} ({econ['shops_n']})\n"
        f"│ \u2003техника: {logic.money(econ['tech'])} ({econ['tech_n']})\n"
        f"│ \u2003одежда: {logic.money(econ['clothes'])} ({econ['clothes_n']})\n"
        "╰──────────────────────╯\n"
        f"📅 Событие: {ev_line}{alert}\n"
        f"🕒 <i>{logic.dv_stamp(now)}</i>"
    )
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        btn(f"📨 Заявки ({requests_n})", "admin:requests"),
        btn(f"❓ Вопросы ({reports_n})", "admin:reports"),
    )
    kb.add(
        btn("👥 Игроки", "admin:players"),
        btn("🎄 События", "admin:events"),
    )
    kb.add(
        btn("🗺 Города", "admin:cities"),
        btn("📊 Статистика", "admin:stats"),
    )
    kb.add(btn("🔄 Обновить", "admin:refresh"), btn("💎 Отчёт доната", "admin:donlog"))
    kb.add(btn("📢 Рассылка всем", "admin:broadcast"),
           btn("💾 Бэкап базы", "admin:backup"))
    return text, kb


@bot.message_handler(commands=["admin", "adm"])
def cmd_admin(m):
    if not is_admin(m.from_user.id):
        return bot.send_message(m.chat.id, "⛔️ Эта команда только для администрации.")
    text, kb = admin_home_view()
    bot.send_message(m.chat.id, text, reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data in ("admin:refresh",))
def cb_admin_refresh(c):
    if not admin_guard(c):
        return
    send_or_edit(c, *admin_home_view())
    bot.answer_callback_query(c.id, "Обновлено")


@bot.callback_query_handler(func=lambda c: c.data == "admin:broadcast")
def cb_admin_broadcast(c):
    if not admin_guard(c):
        return
    players = db.all_players()
    bot.answer_callback_query(c.id)
    msg = bot.send_message(
        c.message.chat.id,
        "📢 <b>Рассылка всем игрокам</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Получателей: <b>{len(players)}</b>\n\n"
        "Напиши сообщение — оно уйдёт каждому, кто запускал бота.\n"
        "Можно с разметкой: <b>жирный</b>, <i>курсив</i>, "
        "<a href='https://telegra.ph'>ссылки</a>.\n\n"
        "Напиши «отмена», чтобы выйти.",
        parse_mode="HTML",
    )
    bot.register_next_step_handler(msg, _admin_broadcast_step)


def _admin_broadcast_step(m):
    if not is_admin(m.from_user.id):
        return bot.send_message(m.chat.id, "⛔️ Эта команда только для администрации.")
    text = (m.text or "").strip()
    if text.lower() in ("отмена", "cancel", "/cancel"):
        return bot.send_message(m.chat.id, "Рассылка отменена.",
                                reply_markup=admin_back())
    if len(text) < 2:
        return bot.send_message(m.chat.id, "Слишком коротко. Попробуй ещё раз.")

    players = db.all_players()
    kb = types.InlineKeyboardMarkup().add(btn("🏙 В игру", "menu"))
    head = "📢 <b>ОБЪЯВЛЕНИЕ</b>\n━━━━━━━━━━━━━━━━━━\n\n"
    ok = fail = 0
    for row in players:
        uid = row["user_id"]
        try:
            bot.send_message(uid, head + text, parse_mode="HTML", reply_markup=kb)
            ok += 1
        except Exception:
            fail += 1
        time.sleep(0.04)

    bot.send_message(
        m.chat.id,
        "✅ <b>Рассылка завершена</b>\n"
        f"Доставлено: <b>{ok}</b>\n"
        f"Не доставлено: <b>{fail}</b> (не нажали /start или заблокировали бота)",
        reply_markup=admin_back(),
    )


def admin_back():
    return types.InlineKeyboardMarkup().add(btn("‹ ⚙️ В панель", "admin:refresh"))


@bot.callback_query_handler(func=lambda c: c.data == "admin:donlog")
def cb_admin_donlog(c):
    if not admin_guard(c):
        return
    rows = db.don_log_recent(20)
    if not rows:
        return send_or_edit(c, "💎 <b>Отчёт доната</b>\n━━━━━━━━━━━━━━━━━━\n"
                           "Операций пока нет.", admin_back())
    body = "💎 <b>Отчёт доната</b>\n━━━━━━━━━━━━━━━━━━\n"
    plus = minus = 0
    for r in rows:
        p = db.get_player(r["user_id"])
        who = (p.get("rp_name") if p else str(r["user_id"]))
        sign = "+" if r["amount"] > 0 else "−"
        if r["amount"] > 0:
            plus += r["amount"]
        else:
            minus += -r["amount"]
        body += (sign + logic.money(abs(r["amount"])) + " · " + str(who)[:16]
                 + " · " + str(r["reason"])[:24] + "\n")
    body += ("━━━━━━━━━━━━━━━━━━\n"
             "Зачислено: <b>" + logic.money(plus) + "</b>\n"
             "Списано за покупки: <b>" + logic.money(minus) + "</b>")
    send_or_edit(c, body, admin_back())
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data == "admin:backup")
def cb_admin_backup(c):
    if not admin_guard(c):
        return
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "backup_" + time.strftime("%Y%m%d_%H%M%S") + ".sqlite3")
    try:
        db.backup(path)
    except Exception as exc:
        log_error("admin:backup", exc)
        return bot.answer_callback_query(c.id, "Бэкап не удался", show_alert=True)
    bot.answer_callback_query(c.id, "Готово")
    try:
        with open(path, "rb") as fh:
            bot.send_document(c.message.chat.id, fh,
                              caption="💾 Бэкап базы · " + logic.dv_stamp())
    except Exception as exc:
        log_error("admin:backup-send", exc)


@bot.callback_query_handler(func=lambda c: c.data == "admin:requests")
def cb_admin_requests(c):
    if not admin_guard(c):
        return
    rows = db.pending_requests()
    if not rows:
        send_or_edit(c, "📨 <b>Заявки</b>\n━━━━━━━━━━━━━━━━━━\nОчередь пуста ✅", admin_back())
        return bot.answer_callback_query(c.id)
    for r in rows[:10]:
        pl = db.get_player(r["user_id"])
        org = config.ORGS.get(r["org"], {})
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(btn("✅ Принять", f"acc:{r['id']}"), btn("❌ Отказать", f"rej:{r['id']}"))
        bot.send_message(
            c.message.chat.id,
            f"📨 <b>Заявка #{r['id']}</b>\n"
            f"👤 {pl['rp_name'] if pl else r['user_id']}\n"
            f"🏛 {org.get('emoji', '')} {org.get('name', r['org'])}\n"
            f"🕒 <i>{logic.dv_stamp(r['at'])}</i>",
            reply_markup=kb,
        )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data == "admin:reports")
def cb_admin_reports(c):
    if not admin_guard(c):
        return
    rows = db.new_reports()
    if not rows:
        send_or_edit(c, "❓ <b>Вопросы</b>\n━━━━━━━━━━━━━━━━━━\nНовых нет ✅", admin_back())
        return bot.answer_callback_query(c.id)
    for r in rows[:10]:
        kb = types.InlineKeyboardMarkup().add(btn("✅ Закрыть", f"close:{r['id']}"))
        bot.send_message(
            c.message.chat.id,
            f"❓ <b>Вопрос #{r['id']}</b> от {r['reporter']}\n\n{r['text']}\n"
            f"🕒 <i>{logic.dv_stamp(r['at'])}</i>",
            reply_markup=kb,
        )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data == "admin:players")
def cb_admin_players(c):
    if not admin_guard(c):
        return
    rows = db.top_earners(None, 8)
    if not rows:
        return send_or_edit(c, "👥 <b>Игроки</b>\n━━━━━━━━━━━━━━━━━━\nПусто.", admin_back())
    kb = types.InlineKeyboardMarkup(row_width=1)
    lines = []
    for r in rows:
        pl = db.get_player(r["user_id"])
        lvl = logic.level_and_progress(pl["xp"])[0] if pl else 1
        lines.append(
            f"👤 <b>{r['rp_name']}</b> · ID {r['user_id']}\n"
            f"     {city_label(pl['city'])} · ур. {lvl} · {logic.money(r['balance'])}"
        )
        kb.add(btn(f"👤 {r['rp_name']}, {logic.money(r['balance'])}", f"admpl:{r['user_id']}"))
    kb.add(btn("‹ ⚙️ В панель", "admin:refresh"))
    send_or_edit(
        c, "👥 <b>Игроки</b> (по балансу)\n━━━━━━━━━━━━━━━━━━\n\n" + "\n".join(lines), kb
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("admpl:"))
def cb_admin_player(c):
    if not admin_guard(c):
        return
    uid = int(c.data.split(":", 1)[1])
    p = db.get_player(uid)
    if not p:
        return bot.answer_callback_query(c.id, "Нет такого игрока", show_alert=True)
    lvl, prog, need = logic.level_and_progress(p["xp"])
    kb = types.InlineKeyboardMarkup(row_width=3)
    kb.add(
        btn("➕ 1 000 ₽", f"admgive:{uid}:1000"),
        btn("➕ 10 000 ₽", f"admgive:{uid}:10000"),
        btn("➖ 1 000 ₽", f"admgive:{uid}:-1000"),
    )
    kb.add(btn("✏️ Ввести сумму", f"admamount:{uid}"))
    kb.add(btn("💎 Донат-баланс · "
               + logic.money(db.counter(uid, "don_balance")) + " ₽",
               f"admdon:{uid}"))
    kb.add(
        btn("➕ 100 XP", f"admxp:{uid}:100"),
        btn("⚡️ Силы 100", f"admenergy:{uid}"),
    )
    kb.add(btn("👢 Кикнуть из организации", f"admfire:{uid}"))
    kb.add(btn("‹ ⚙️ В панель", "admin:refresh"))
    send_or_edit(
        c,
        f"👤 <b>{p['rp_name']}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🆔 ID: {p['user_id']}\n"
        f"🌐 {city_label(p['city'])}\n"
        f"⭐️ Уровень {lvl} · {prog}/{need} XP\n"
        f"💳 Баланс: <b>{logic.money(p['balance'])}</b>\n"
        f"🔧 {config.JOBS.get(p['career'] or p['job'] or '', {}).get('name', '—')}\n"
        f"🏛 {config.ORGS.get(p['org'] or '', {}).get('name', '—')}\n"
        f"🏠 Жильё: {len(db.housing_of(uid))} · 💼 Магазины: {len(db.shops_of(uid))}\n"
        f"🕒 <i>{logic.dv_stamp()}</i>",
        kb,
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith(("admgive:", "admxp:", "admenergy:", "admfire:")))
def cb_admin_actions(c):
    if not admin_guard(c):
        return
    parts = c.data.split(":")
    act, uid = parts[0], int(parts[1])
    p = db.get_player(uid)
    if not p:
        return bot.answer_callback_query(c.id, "Игрок не найден", show_alert=True)
    if act == "admgive":
        amount = int(parts[2])
        db.add_money(uid, amount, "решение администрации")
        word = "начислено" if amount > 0 else "списано"
        bot.answer_callback_query(c.id, f"{word} {logic.money(abs(amount))}", show_alert=True)
        try:
            bot.send_message(uid, f"⚖️ Администрация изменила твой баланс на {logic.money(amount)}.")
        except Exception:
            pass
    elif act == "admxp":
        db.add_xp(uid, int(parts[2]))
        bot.answer_callback_query(c.id, "Опыт начислен", show_alert=True)
    elif act == "admenergy":
        db.touch(uid, energy=logic.ENERGY_MAX)
        bot.answer_callback_query(c.id, "Силы восстановлены", show_alert=True)
    elif act == "admfire":
        db.conn.execute("DELETE FROM orgs WHERE user_id = ?", (uid,))
        db.conn.commit()
        db.set_org(uid, None, None)
        db.set_job(uid, None)
        bot.answer_callback_query(c.id, "Из организации уволен", show_alert=True)
    cb_admin_player(c)


@bot.callback_query_handler(func=lambda c: c.data.startswith("admamount:"))
def cb_admin_amount(c):
    if not admin_guard(c):
        return
    uid = int(c.data.split(":", 1)[1])
    p = db.get_player(uid)
    if not p:
        return bot.answer_callback_query(c.id, "Игрок не найден", show_alert=True)
    bot.answer_callback_query(c.id)
    msg = bot.send_message(
        c.message.chat.id,
        "✏️ <b>Выдача валюты</b>\n"
        f"👤 Игрок: <b>{p['rp_name']}</b> (ID {uid})\n"
        f"💳 Сейчас: <b>{logic.money(p['balance'])}</b>\n\n"
        "Пришли сумму числом.\n"
        "Минус — чтобы списать (например <code>-50000</code>).\n"
        "Напиши «отмена», чтобы выйти.",
    )
    bot.register_next_step_handler(msg, _admin_amount_step, uid)


def _admin_amount_step(m, uid):
    if not is_admin(m.from_user.id):
        return bot.send_message(m.chat.id, "⛔️ Эта команда только для администрации.")
    raw = (m.text or "").strip().replace(" ", "").replace("₽", "")
    if raw.lower() in ("отмена", "cancel", "/cancel"):
        return bot.send_message(m.chat.id, "Отменено.", reply_markup=admin_back())
    if raw.lower() in ("всё", "все", "+всё"):
        target = db.get_player(uid)
        amount = 1_000_000
        return bot.send_message(
            m.chat.id,
            "Напиши число. Например <code>500000</code> или <code>-50000</code>.",
        )
    try:
        amount = int(raw)
    except ValueError:
        return bot.send_message(
            m.chat.id,
            "Не понял. Нужно целое число, например <code>500000</code> или "
            "<code>-25000</code>. Начни заново: /admin → 👥 Игроки.",
            parse_mode="HTML",
        )
    if amount == 0:
        return bot.send_message(m.chat.id, "Ноль — это ничего не изменит.")
    p = db.get_player(uid)
    if not p:
        return bot.send_message(m.chat.id, "Игрок не найден.", reply_markup=admin_back())
    before = p["balance"]
    db.add_money(uid, amount, "решение администрации")
    after = db.get_player(uid)["balance"]
    word = "начислено" if amount > 0 else "списано"
    icon = "➕" if amount > 0 else "➖"
    bot.send_message(
        m.chat.id,
        f"{icon} <b>Готово</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👤 {p['rp_name']} · ID {uid}\n"
        f"{word}: <b>{icon} {logic.money(abs(amount))}</b>\n"
        f"💳 Было: {logic.money(before)}\n"
        f"💳 Стало: <b>{logic.money(after)}</b>",
        reply_markup=admin_back(),
    )
    try:
        bot.send_message(
            uid,
            "⚖️ Администрация изменила твой баланс на "
            + logic.money(amount) + ".",
        )
    except Exception:
        pass


@bot.callback_query_handler(func=lambda c: c.data.startswith("admdon:"))
def cb_admin_don(c):
    if not admin_guard(c):
        return
    uid = int(c.data.split(":", 1)[1])
    p = db.get_player(uid)
    if not p:
        return bot.answer_callback_query(c.id, "Игрок не найден", show_alert=True)
    bot.answer_callback_query(c.id)
    bal = db.counter(uid, "don_balance")
    msg = bot.send_message(
        c.message.chat.id,
        "\U0001F48E <b>Донат-баланс</b>\n"
        f"\U0001F464 Игрок: <b>{p['rp_name']}</b> (ID {uid})\n"
        f"\U0001F4B0 Сейчас: <b>{logic.money(bal)} \u20bd</b>\n\n"
        "Пришли сумму в рублях, которую он перевёл.\n"
        "Минус — чтобы списать (например <code>-149</code>).\n"
        "Напиши «отмена», чтобы выйти.",
        parse_mode="HTML",
    )
    bot.register_next_step_handler(msg, _admin_don_step, uid)


def _admin_don_step(m, uid):
    if not is_admin(m.from_user.id):
        return bot.send_message(m.chat.id, "\u26d4\ufe0f Эта команда только для администрации.")
    raw = (m.text or "").strip().replace(" ", "").replace("\u20bd", "")
    if raw.lower() in ("отмена", "cancel", "/cancel"):
        return bot.send_message(m.chat.id, "Отменено.", reply_markup=admin_back())
    try:
        amount = int(raw)
    except ValueError:
        return bot.send_message(
            m.chat.id,
            "Не понял. Нужно целое число, например <code>149</code>.",
            parse_mode="HTML",
        )
    if amount == 0:
        return bot.send_message(m.chat.id, "Ноль — это ничего не изменит.")
    p = db.get_player(uid)
    if not p:
        return bot.send_message(m.chat.id, "Игрок не найден.", reply_markup=admin_back())
    before = db.counter(uid, "don_balance")
    db.bump(uid, "don_balance", amount)
    after = db.counter(uid, "don_balance")
    icon = "\u2795" if amount > 0 else "\u2796"
    bot.send_message(
        m.chat.id,
        f"{icon} <b>Донат-баланс обновлён</b>\n"
        "\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\n"
        f"\U0001F464 {p['rp_name']} · ID {uid}\n"
        f"\U0001F4B0 Было: {logic.money(before)} \u20bd\n"
        f"\U0001F4B0 Стало: <b>{logic.money(after)} \u20bd</b>",
        parse_mode="HTML",
        reply_markup=admin_back(),
    )
    try:
        bot.send_message(
            uid,
            "\U0001F48E Твой донат-баланс пополнен на "
            + logic.money(amount) + " \u20bd",
        )
    except Exception:
        pass


@bot.callback_query_handler(func=lambda c: c.data == "admin:events")
def cb_admin_events(c):
    if not admin_guard(c):
        return
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, ev in config.EVENTS.items():
        kb.add(btn(f"{ev['title']} · {city_label(ev['city'])} +{logic.money(ev['bonus'])}",
                   f"admev:{key}"))
    kb.add(btn("‹ ⚙️ В панель", "admin:refresh"))
    last = db.last_regular_event()
    when = f"последнее {int(last['ago_days'])} дн. назад" if last else "событий ещё не было"
    send_or_edit(
        c,
        "🎄 <b>События</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"{when}\n\nВыбери событие — оно пройдёт в своём городе, "
        "все игроки получат бонус и опыт.",
        kb,
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("admev:"))
def cb_admin_event(c):
    if not admin_guard(c):
        return
    key = c.data.split(":", 1)[1]
    ev = config.EVENTS.get(key)
    if not ev:
        return bot.answer_callback_query(c.id, "Нет такого", show_alert=True)
    db.log_event(key, ev["city"], c.from_user.id)
    for uid in db.players_in_city(ev["city"]):
        db.add_money(uid, ev["bonus"], "событие")
        db.add_xp(uid, config.XP_EVENT)
        try:
            bot.send_message(uid, f"🎄 Событие: {ev['title']}\n+{logic.money(ev['bonus'])}")
        except Exception:
            pass
    n = db.count_in_city(ev["city"])
    bot.edit_message_text(
        f"🎄 <b>{ev['title']}</b> · {city_label(ev['city'])}\n"
        f"━━━━━━━━━━━━━━━━━━\n{ev['text']}\n\n"
        f"Награждено игроков: <b>{n}</b>",
        c.message.chat.id, c.message.message_id,
        reply_markup=admin_back(),
    )
    bot.answer_callback_query(c.id, "Событие проведено")


@bot.callback_query_handler(func=lambda c: c.data == "admin:cities")
def cb_admin_cities(c):
    if not admin_guard(c):
        return
    lines = []
    for key, city in config.CITIES.items():
        n = db.count_in_city(key)
        lines.append(f"{city['emoji']} <b>{city['name']}</b> — {n} игроков, волна {city['wave']}")
    send_or_edit(
        c,
        "🗺 <b>Города</b>\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines) +
        f"\n\n<i>Шаги доехать: {', '.join(config.TRANSPORT[k]['name'] for k in config.TRANSPORT)}</i>",
        admin_back(),
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data == "admin:stats")
def cb_admin_stats(c):
    if not admin_guard(c):
        return
    n = db.conn.execute("SELECT COUNT(*) AS n FROM players").fetchone()["n"]
    shifts = db.conn.execute("SELECT COUNT(*) AS n FROM shifts").fetchone()["n"]
    cash = db.conn.execute("SELECT COALESCE(SUM(balance), 0) AS s FROM players").fetchone()["s"]
    avg = int(cash / n) if n else 0
    top = db.top_earners(None, 3)
    kb = types.InlineKeyboardMarkup().add(btn("‹ ⚙️ В панель", "admin:refresh"))
    send_or_edit(
        c,
        "📊 <b>Статистика</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"👥 Игроков: <b>{n}</b>\n"
        f"💼 Отработано смен: <b>{shifts}</b>\n"
        f"💰 Денег в экономике: <b>{logic.money(cash)}</b>\n"
        f"📈 Средний баланс: <b>{logic.money(avg)}</b>\n\n"
        "🏆 <b>Лидеры</b>\n"
        + ("\n".join(f"{i}. {r['rp_name']} — {logic.money(r['balance'])}" for i, r in enumerate(top, 1)) or "—"),
        kb,
    )
    bot.answer_callback_query(c.id)


@bot.message_handler(commands=["requests"])
def cmd_requests(m):
    if not is_admin(m.from_user.id):
        return
    rows = db.pending_requests()
    if not rows:
        return bot.send_message(m.chat.id, "Заявок нет.")
    for r in rows:
        player = db.get_player(r["user_id"])
        org = config.ORGS.get(r["org"], {}).get("name", r["org"])
        kb = types.InlineKeyboardMarkup()
        kb.add(btn("Принять", f"acc:{r['id']}"), btn("Отказать", f"rej:{r['id']}"))
        bot.send_message(
            m.chat.id,
            f"№{r['id']} · {org}\n{player['rp_name'] if player else r['user_id']}",
            reply_markup=kb,
        )


@bot.callback_query_handler(func=lambda c: c.data.startswith(("acc:", "rej:")))
def cb_decide(c):
    if not is_admin(c.from_user.id):
        return bot.answer_callback_query(c.id, "Только для админа", show_alert=True)
    act, rid = c.data.split(":")
    rid = int(rid)
    rows = [r for r in db.pending_requests() if r["id"] == rid]
    if not rows:
        return bot.answer_callback_query(c.id, "Заявка уже обработана")
    r = rows[0]
    if act == "acc":
        db.join_org(r["user_id"], r["org"], "member")
        db.set_org(r["user_id"], r["org"], "member")
        db.decide_request(rid, "accepted")
        try:
            bot.send_message(r["user_id"], f"Тебя приняли в «{config.ORGS[r['org']]['name']}».")
        except Exception:
            pass
    else:
        db.decide_request(rid, "rejected")
        try:
            bot.send_message(r["user_id"], "Заявку отклонили.")
        except Exception:
            pass
    bot.edit_message_text(c.message.text + " — ✔", c.message.chat.id, c.message.message_id)
    bot.answer_callback_query(c.id)


@bot.message_handler(commands=["event"])
def cmd_event(m):
    if not is_admin(m.from_user.id):
        return
    parts = m.text.split()
    if len(parts) < 2:
        return bot.send_message(m.chat.id, "Использование: /event <ключ>\nЕсть: " + ", ".join(config.EVENTS))
    key = parts[1]
    ev = config.EVENTS.get(key)
    if not ev:
        return bot.send_message(m.chat.id, "Нет такого события.")
    db.log_event(key, ev["city"], m.from_user.id)
    net = ev["bonus"]
    for uid in db.players_in_city(ev["city"]):
        db.add_money(uid, net, "событие")
        db.add_xp(uid, config.XP_EVENT)
    n = db.count_in_city(ev["city"])
    bot.send_message(
        m.chat.id,
        f"🎄 <b>{ev['title']}</b> · {city_label(ev['city'])}\n\n{ev['text']}\n\n"
        f"Все {n} игроков в городе получили {logic.money(net)} и {config.XP_EVENT} XP.",
    )


@bot.message_handler(commands=["reports"])
def cmd_reports(m):
    if not is_admin(m.from_user.id):
        return
    rows = db.new_reports()
    if not rows:
        return bot.send_message(m.chat.id, "Вопросов нет.")
    for r in rows:
        kb = types.InlineKeyboardMarkup().add(btn("Закрыть", f"close:{r['id']}"))
        bot.send_message(m.chat.id, f"Вопрос №{r['id']} от {r['reporter']}:\n{r['text']}", reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("close:"))
def cb_close(c):
    if not is_admin(c.from_user.id):
        return
    db.close_report(int(c.data.split(":")[1]))
    bot.edit_message_text(c.message.text + " — закрыто", c.message.chat.id, c.message.message_id)
    bot.answer_callback_query(c.id)


@bot.message_handler(commands=["top"])
def cmd_top(m):
    p = db.get_player(m.from_user.id)
    rows = db.top_earners(p["city"] if p else None, 10)
    if not rows:
        return bot.send_message(m.chat.id, "Пока пусто.")
    body = "\n".join(f"{i}. {r['rp_name']} — {logic.money(r['balance'])}" for i, r in enumerate(rows, 1))
    title = f"Топ по {city_label(p['city'])}" if p else "Топ"
    bot.send_message(m.chat.id, f"<b>{title}</b>\n{body}")


@bot.message_handler(commands=["help"])
def cmd_help(m):
    bot.send_message(
        m.chat.id,
        "/start — регистрация и меню\n/top — богатейшие\n/help — справка\n\n"
        "Для админа: /requests, /event <ключ>, /reports",
    )


PROMO_CODES = {
    "START": {"money": 500_000, "xp": 250, "title": "Стартовый бонус"},
}


@bot.message_handler(func=lambda m: (m.text or "").strip().upper() in PROMO_CODES,
                     content_types=["text"])
def cmd_promo(m):
    p = db.get_player(m.from_user.id)
    if not p:
        bot.send_message(m.chat.id, "Сначала зарегистрируйся: /start")
        return
    code = (m.text or "").strip().upper()
    promo = PROMO_CODES[code]
    if db.counter(p["user_id"], "promo_" + code):
        bot.send_message(m.chat.id, "🔁 Промокод " + code + " уже активирован.")
        return
    db.set_counter(p["user_id"], "promo_" + code, int(time.time()))
    db.add_money(p["user_id"], promo["money"], "промокод " + code)
    db.add_xp(p["user_id"], promo["xp"])
    fresh = db.get_player(p["user_id"])
    bot.send_message(
        m.chat.id,
        "🎟 <b>Промокод " + code + " активирован!</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "💰 Начислено: <b>" + logic.money(promo["money"]) + "</b>\n"
        "⭐ Опыт: <b>+" + str(promo["xp"]) + " XP</b>\n\n"
        "💳 Кошелёк: <b>" + logic.money(fresh["balance"]) + "</b>",
        reply_markup=types.InlineKeyboardMarkup().add(
            btn("🏙 В меню", "menu")),
    )


COOLDOWN = {}
COOLDOWN_SECONDS = 0.25


def spam_guard(message, data):
    """Не чаще одного нажатия в COOLDOWN_SECONDS с одного игрока."""
    uid = getattr(message, "from_user", None)
    uid = getattr(uid, "id", None)
    if not uid:
        return False
    now = time.time()
    last = COOLDOWN.get(uid, 0)
    if now - last < COOLDOWN_SECONDS:
        return True
    COOLDOWN[uid] = now
    return False


def log_error(where, exc):
    """Ошибки не глотаем молча — пишем в stderr и в лог-файл."""
    text = "[" + time.strftime("%Y-%m-%d %H:%M:%S") + "] " + where + ": " \
        + type(exc).__name__ + ": " + str(exc)
    sys.stderr.write(text + "\n")
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_errors.log"),
                  "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except Exception:
        pass


def install_middleware():
    try:
        @bot.middleware_handler(update_types=["callback_query"])
        def cooldown_mw(b, update):
            cq = getattr(update, "callback_query", None)
            if cq and spam_guard(cq, getattr(cq, "data", "")):
                try:
                    b.answer_callback_query(cq.id, "Не так быстро 🙂", show_alert=False)
                except Exception:
                    pass
                return
    except Exception as exc:
        log_error("install_middleware", exc)


def set_commands():
    """Меню команд в Telegram: только живые команды, без мусора."""
    try:
        bot.set_my_commands([
            types.BotCommand("start", "Меню и регистрация"),
            types.BotCommand("top", "Топ по деньгам"),
            types.BotCommand("help", "Справка"),
        ], scope=types.BotCommandScopeDefault())
        bot.delete_my_commands(scope=types.BotCommandScopeAllGroupChats())
        bot.delete_my_commands(scope=types.BotCommandScopeAllPrivateChats())
        print("Меню команд обновлено")
    except Exception as exc:
        print("Не удалось обновить меню команд:", exc)


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("Нет BOT_TOKEN. Создай бота у @BotFather и задай переменную окружения.")
    print("Бот запущен. Ctrl+C для остановки.")
    install_middleware()
    set_commands()
    bot.infinity_polling(skip_pending=True, timeout=10, long_polling_timeout=10)


# --------------------------------------------------- аренда жилья у игрока --
LET_SHARE = 0.8          # владельцу достаётся 80% арендной платы


def _housing_owner(db, key):
    """Кто сдаёт этот тип жилья (первый подходящий игрок)."""
    row = db.conn.execute(
        "SELECT user_id FROM housing WHERE kind = ? AND status = 'owned' "
        "ORDER BY bought_at LIMIT 1", (key,)
    ).fetchone()
    return row["user_id"] if row else None


@bot.callback_query_handler(func=lambda c: c.data.startswith("let:"))
def cb_let(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    h = config.HOUSING.get(key)
    if not h:
        return bot.answer_callback_query(c.id, "Нет такого жилья", show_alert=True)
    renting = db.counter(p["user_id"], "lets_" + key) > 0
    if renting:
        db.set_counter(p["user_id"], "lets_" + key, 0)
        return bot.answer_callback_query(c.id, "Объявление снято", show_alert=True)
    db.set_counter(p["user_id"], "lets_" + key, 1)
    bot.answer_callback_query(
        c.id, "Сдаёшь за " + logic.money(int(h["rent"] * LET_SHARE)) + "/сутки",
        show_alert=True)
    cb_home(c)


@bot.callback_query_handler(func=lambda c: c.data.startswith("rentplayer:"))
def cb_rent_player(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    key = c.data.split(":", 1)[1]
    h = config.HOUSING.get(key)
    if not h:
        return bot.answer_callback_query(c.id, "Нет такого жилья", show_alert=True)
    owner_id = _housing_owner(db, key)
    if not owner_id:
        return bot.answer_callback_query(
            c.id, "Никто не сдаёт это жильё", show_alert=True)
    if owner_id == p["user_id"]:
        return bot.answer_callback_query(
            c.id, "Это твоё жильё", show_alert=True)
    price = int(h["rent"] * LET_SHARE)
    if p["balance"] < price:
        return bot.answer_callback_query(
            c.id, "Нужно " + logic.money(price) + " за сутки", show_alert=True)
    db.add_money(p["user_id"], -price, "аренда у игрока")
    db.add_money(owner_id, price, "аренда от игрока")
    db.add_housing(p["user_id"], key, p["city"], status="rented")
    try:
        bot.send_message(owner_id, "🏠 Кто-то снял у тебя «" + h["name"]
                         + "» за " + logic.money(price) + " в сутки.")
    except Exception:
        pass
    bot.answer_callback_query(c.id, "Снял жильё на сутки")
    cb_home(c)


@bot.callback_query_handler(func=lambda c: c.data == "lets_list")
def cb_lets_list(c):
    p = upd_from(c)
    if not p:
        return need_player_msg(c)
    rows = []
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, h in config.HOUSING.items():
        if db.counter(p["user_id"], "lets_" + key) > 0:
            price = int(h["rent"] * LET_SHARE)
            rows.append("🏠 <b>" + h["name"] + "</b> — " + logic.money(price)
                        + ", снимают у тебя: " + str(db.counter(p["user_id"],
                                                                "tenants_" + key)))
            kb.add(btn("❌ Снять объявление · " + h["name"], "let:" + key))
    kb.add(btn("‹ В меню", "menu"))
    send_or_edit(
        c,
        "🏷 <b>МОЁ ЖИЛЬЁ В АРЕНДУ</b>\n━━━━━━━━━━━━━━━━━━\n"
        + ("\n".join(rows) if rows else "Пока ничего не сдаёшь.")
        + "\n\n<i>Другое жильё сдают другие игроки — они видят его "
          "в общем списке.</i>",
        kb)
    bot.answer_callback_query(c.id)

