"""Постоянная нижняя клавиатура: все разделы под рукой, без /start."""

from telebot import types

NAV = [
    ("🏙 Город", "menu"),
    ("💼 Работа", "jobs"),
    ("🏢 Магазин", "shop"),
    ("🏛 Фракции", "social"),
    ("🚗 Улица", "street"),
    ("🌍 Города", "cities"),
    ("🎉 Развлечения", "fun"),
    ("⚙️ Ещё", "more"),
    ("👤 Паспорт", "passport"),
    ("🍔 Нужды", "needs"),
    ("❓ Вопрос", "nav_ask"),
]


def keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, is_persistent=True)
    kb.row(types.KeyboardButton("🏙 Город"), types.KeyboardButton("💼 Работа"),
           types.KeyboardButton("🏢 Магазин"))
    kb.row(types.KeyboardButton("🏛 Фракции"), types.KeyboardButton("🚗 Улица"),
           types.KeyboardButton("🌍 Города"))
    kb.row(types.KeyboardButton("🎉 Развлечения"), types.KeyboardButton("⚙️ Ещё"),
           types.KeyboardButton("👤 Паспорт"))
    kb.row(types.KeyboardButton("🍔 Нужды"),
           types.KeyboardButton("❓ Вопрос"))
    return kb


BUTTON_DATA = {
    "🏙 Город": "menu",
    "💼 Работа": "jobs",
    "🏢 Магазин": "shop",
    "🏛 Фракции": "social",
    "🚗 Улица": "street",
    "🌍 Города": "cities",
    "🎉 Развлечения": "fun",
    "⚙️ Ещё": "more",
    "👤 Паспорт": "passport",
    "🍔 Нужды": "needs",
    "❓ Вопрос": "nav_ask",
}
# Текст без эмодзи — на случай, если клиент срезает символы
PLAIN = {
    "город": "menu", "меню": "menu", "работа": "jobs", "магазин": "shop",
    "фракции": "social", "улица": "street", "города": "cities",
    "развлечения": "fun", "ещё": "more", "еще": "more",
    "паспорт": "passport", "нужды": "needs", "потребности": "needs",
    "вопрос": "nav_ask", "жалоба": "nav_ask",
}


def data_for(text):
    """Какое действие открывает нажатая кнопка низа."""
    raw = (text or "").strip()
    if raw in BUTTON_DATA:
        return BUTTON_DATA[raw]
    return PLAIN.get(raw.lower())
