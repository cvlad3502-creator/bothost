"""Подсказки в общих чатах: бот вступает в группу и раз в 10 минут
кидает короткую подсказку по игре.

Отдельный бот не нужен — работает этот же: добавляешь его в чат, он
сам запоминает группу и начинает подсказывать. /tips_off отключает.
"""

import random
import threading
import time

from telebot import types

import config
import logic

STEP = 10 * 60              # как часто подсказывать
GROUP_KEY_PREFIX = "group_"  # счётчик-метка «чат известен»

# Каждая подсказка: (раздел, заголовок, текст)
TIPS = [
    ("Работа и деньги", "Начать смену",
     "Кнопка «💼 Работа» в нижнем меню ведёт к списку вакансий. "
     "Выбери профессию и жми на неё — откроется смена."),
    ("Работа и деньги", "Зарплата",
     "Деньги за смену приходят сразу после её завершения, без лишних кнопок. "
     "Налог 13% уходит в казну города."),
    ("Работа и деньги", "Удалёнка",
     "«⚙️ Ещё» → «💻 Удалёнка»: работа прямо из дома, без поездок по городу."),
    ("Работа и деньги", "Биткоин",
     "«⚙️ Ещё» → «⚡ Биткоин»: ферма копит BTC, курс плавает. "
     "Продавай на пике — но пик угадать сложно."),
    ("Машины", "Первая машина",
     "«🚗 Улица» → «Гараж». Купить можно в автосалоне: от ВАЗ-2107 за 90 000 ₽ "
     "до Bugatti Chiron за 210 000 000 ₽."),
    ("Машины", "Права",
     "«🚗 Улица» → «🚦 Автошкола». Два занятия теории и экзамен. "
     "Без прав за руль не сядешь."),
    ("Машины", "Бензин",
     "Бак пустеет после каждой поездки. АЗС — в «Улице», там же канистра."),
    ("Машины", "Ремонт",
     "Изношенная машина теряет скорость. «СТО» показывает состояние, "
     "«Техцентр» прокачивает мощность, «Стайлинг» красит."),
    ("Машины", "Такси",
     "Устроился таксистом — в «Улице» появится лента заказов: кто едет, "
     "куда и за сколько. Доставка тоже оплачивается."),
    ("Дорога", "Между городами",
     "«🌍 Города» → город → «Выбрать рейс». Трамвай, автобус, поезд, машина, "
     "самолёт — время 5 минут у любого."),
    ("Дорога", "Повороты",
     "В дороге нужно повторить маршрут по кнопкам. Ошибся — не страшно, "
     "но премия за чистый проезд будет меньше."),
    ("Жильё", "Где жить",
     "«🌍 Города» → «🏠 Жильё». Без своего угла на улице морозно: "
     "силы уходят быстрее."),
    ("Бизнес", "Первый бизнес",
     "«⚙️ Ещё» → «Бизнесы». Ларёк стоит 120 000 ₽ и приносит 3 500 ₽ в сутки."),
    ("Бизнес", "Задания бизнеса",
     "Каждые 4 часа владельцу приходит задание. Пропустишь три подряд — "
     "дело уйдёт государству."),
    ("Фракции", "Организации",
     "«🏛 Фракции» → «Организации». Вступил — надбавка к зарплате растёт "
     "с каждым участником."),
    ("Соревнования", "Арена",
     "«⚙️ Ещё» → «🥊 Арена»: бой против живого игрока близкого уровня. "
     "Перезарядка 3 минуты."),
    ("Соревнования", "Конкурс недели",
     "По доходу за неделю: 5 000 000 ₽ первому, 2 500 000 ₽ второму, "
     "1 000 000 ₽ третьему."),
    ("Армия", "Призыв",
     "«🚗 Улица» → «🎖 Армия». Нужен 4 уровень и 15 000 ₽. "
     "Пять этапов службы, потом военный билет."),
    ("Подарки", "Подарок города",
     "Каждые 4 часа в городе лежит подарок. Напиши в чат с ботом «найти» — "
     "ищи, пока не забрали."),
    ("Партнёрка", "Пригласи друга",
     "«🏛 Фракции» → «🤝 Партнёрка». По твоей ссылке друг получит 50 000 ₽ "
     "и ты тоже."),
    ("Инвентарь", "Скупщик",
     "«⚙️ Ещё» → «🏪 Скупщик»: берёт любые предметы за 50% от цены."),
    ("Помощь", "Вопрос администрации",
     "Кнопка «❓ Вопрос» в боте. Напиши одним сообщением — ответ придёт сюда же."),
]



def _known(chat_id):
    return GROUP_KEY_PREFIX + str(abs(chat_id))


def is_group(chat_id):
    """Группы и супергруппы всегда с минусом. Личка игроков — нет."""
    return int(chat_id) < 0


def stop_all(db):
    """Выключает подсказки везде, кроме настоящих групп."""
    rows = db.conn.execute(
        "SELECT key FROM counters WHERE user_id = 0 AND key LIKE ? "
        "AND value > 0", (GROUP_KEY_PREFIX + "%",)).fetchall()
    out = []
    for r in rows:
        key = r["key"]
        if key.endswith("_title"):
            continue
        sid = key[len(GROUP_KEY_PREFIX):]
        if not sid.isdigit() or is_group(int(sid)):
            continue
        db.set_counter(0, key, -1)
        out.append(int(sid))
    return out


def remember(db, chat_id, title=None):
    """Включает подсказки в чате (в том числе после «выключить»)."""
    if not is_group(chat_id):
        return
    key = _known(chat_id)
    db.set_counter(0, key, 1)
    if title:
        db.set_counter(0, key + "_title", len(title))


def forget(db, chat_id):
    db.set_counter(0, _known(chat_id), -1)


def groups(db):
    """Все живые группы."""
    rows = db.conn.execute(
        "SELECT key FROM counters WHERE user_id = 0 AND key LIKE ? AND value > 0",
        (GROUP_KEY_PREFIX + "%",),
    ).fetchall()
    out = []
    for r in rows:
        key = r["key"]
        if key.endswith("_title"):
            continue
        sid = key[len(GROUP_KEY_PREFIX):]
        if sid.isdigit() and is_group(int(sid)):
            out.append(int(sid))
    return out


def pick(seed=None):
    """Случайная подсказка в формате карточки: раздел, заголовок, текст."""
    rng = random.Random(seed)
    section, title, text = rng.choice(TIPS)
    return ("💡 <b>" + section + "</b>\n"
            "➤ " + title + "\n\n"
            + text + "\n\n"
            "<i>Подсказка по боту · /tips_off чтобы выключить</i>")


def register_groups(bot, db, btn, send_or_edit, upd_from, need_player_msg,
                    bot_username_getter=None):

    @bot.message_handler(content_types=["new_chat_members"])
    def on_join(m):
        me = None
        try:
            me = bot.get_me().username
        except Exception:
            pass
        added = any(u.is_bot and me and u.username == me
                    for u in (m.new_chat_members or []))
        if not added:
            return
        remember(db, m.chat.id, m.chat.title)
        link = "https://t.me/" + (me or "") if me else ""
        kb = types.InlineKeyboardMarkup().add(
            types.InlineKeyboardButton("🦅 Играть", url=link)) if link else None
        bot.send_message(
            m.chat.id,
            "🦅 <b>Привет! Это РП-бот «Дальний Восток».</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Буду раз в 10 минут подсказывать, что тут устроено.\n\n"
            "🎮 Открыть бота: " + (link or "@бот")
            + "\n🔕 Выключить подсказки: /tips_off",
            reply_markup=kb)

    @bot.my_chat_member_handler()
    def on_my_member(upd):
        """Бота добавили в группу — запоминаем и здороваемся."""
        try:
            chat = upd.chat
            status = upd.new_chat_member.status
        except Exception:
            return
        if chat.type not in ("group", "supergroup"):
            return
        if status not in ("member", "administrator", "creator"):
            return
        if db.counter(0, _known(chat.id)) > 0:
            return
        remember(db, chat.id, chat.title)
        me = None
        try:
            me = bot.get_me().username
        except Exception:
            pass
        link = ("https://t.me/" + me) if me else ""
        kb = None
        if link:
            kb = types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("🦅 Играть", url=link))
        try:
            bot.send_message(
                chat.id,
                "🦅 <b>Привет! Это РП-бот «Дальний Восток».</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Буду раз в 10 минут подсказывать, что тут устроено.\n\n"
                "🎮 Открыть бота: " + (link or "@бот")
                + "\n🔕 Выключить подсказки: /tips_off",
                reply_markup=kb)
        except Exception:
            pass

    @bot.message_handler(commands=["tips_off"])
    def cmd_off(m):
        if m.chat.type not in ("group", "supergroup"):
            return
        forget(db, m.chat.id)
        bot.send_message(m.chat.id, "🔕 Подсказки выключены.")

    @bot.message_handler(commands=["tips_on"])
    def cmd_on(m):
        forget(db, m.chat.id)
        remember(db, m.chat.id, m.chat.title)
        bot.send_message(m.chat.id, "🔔 Подсказки включены, раз в 10 минут.")


def worker(bot, db, repeat=True):
    """Подсказка в каждую живую группу.

    repeat=False — один проход: так подсказки рассылает второй бот,
    чтобы в чат не прилетало по две штуки.
    """
    db.conn.execute(
        "CREATE TABLE IF NOT EXISTS tips_sent "
        "(chat_id INTEGER, slot INTEGER, PRIMARY KEY (chat_id, slot))")
    db.conn.commit()
    while True:
        try:
            chats = [c for c in groups(db) if is_group(c)]
            now = int(time.time())
            slot = now // STEP
            for cid in chats:
                seed = int(cid) + slot
                try:
                    done = db.conn.execute(
                        "SELECT 1 FROM tips_sent WHERE chat_id=? AND slot=?",
                        (cid, slot)).fetchone()
                    if done:
                        continue
                    db.conn.execute(
                        "INSERT OR IGNORE INTO tips_sent (chat_id, slot) "
                        "VALUES (?, ?)", (cid, slot))
                    db.conn.commit()
                    bot.send_message(cid, pick(seed))
                except Exception:
                    pass
        except Exception:
            pass
        if not repeat:
            return
        time.sleep(STEP)


def start(bot, db):
    t = threading.Thread(target=worker, args=(bot, db, False), daemon=True)
    t.start()
    return t
