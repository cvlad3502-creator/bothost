"""Сезон, события и недельные лидерборды.

- SEASON: текущий сезон по календарю (весна/лето/осень/зима) с бонусом и скидкой.
- EVENT: календарное событие месяца с заданием и наградой.
- LEADERS: рейтинги за неделю по доходу, XP, PvP и закупкам.
"""
import time

import config
import logic

SEASONS = {
    "winter": {"name": "Зима", "emoji": "❄️", "bonus": 0.10, "work": "снег расчищают, зато платят больше",
               "fuel": 0.08},
    "spring": {"name": "Весна", "emoji": "🌱", "bonus": 0.05, "work": "распутица на дорогах",
               "fuel": 0.0},
    "summer": {"name": "Лето", "emoji": "☀️", "bonus": 0.12, "work": "сезон портов и рыбалки",
               "fuel": 0.05},
    "autumn": {"name": "Осень", "emoji": "🍂", "bonus": 0.07, "work": "листья и дожди",
               "fuel": 0.0},
}

EVENTS = {
    1: {"key": "ice", "name": "Ледовая переправа", "emoji": "🧊",
        "goal": "отработать 5 смен", "target": 5,
        "reward": {"money": 25_000, "xp": 300}, "field": "shifts"},
    2: {"key": "frost", "name": "Морозная битва", "emoji": "🥶",
        "goal": "пережить 3 смены на улице", "target": 3,
        "reward": {"money": 30_000, "xp": 350}, "field": "shifts"},
    3: {"key": "thaw", "name": "Оттепель", "emoji": "🌊",
        "goal": "проехать 300 км", "target": 300,
        "reward": {"money": 20_000, "xp": 250}, "field": "km"},
    4: {"key": "port", "name": "Открытие навигации", "emoji": "⚓️",
        "goal": "заработать 400 000 ₽", "target": 400_000,
        "reward": {"money": 40_000, "xp": 400}, "field": "earned"},
    5: {"key": "field", "name": "Полевые работы", "emoji": "🌾",
        "goal": "сдать 12 заданий города", "target": 12,
        "reward": {"money": 35_000, "xp": 380}, "field": "missions"},
    6: {"key": "white_nights", "name": "Белые ночи", "emoji": "🌙",
        "goal": "победить 5 раз на арене", "target": 5,
        "reward": {"money": 45_000, "xp": 450}, "field": "arena"},
    7: {"key": "fish", "name": "Путина", "emoji": "🐟",
        "goal": "отработать 8 смен", "target": 8,
        "reward": {"money": 50_000, "xp": 500}, "field": "shifts"},
    8: {"key": "harvest", "name": "Урожай", "emoji": "🧺",
        "goal": "заработать 600 000 ₽", "target": 600_000,
        "reward": {"money": 55_000, "xp": 550}, "field": "earned"},
    9: {"key": "school", "name": "Первый звонок", "emoji": "🎒",
        "goal": "провести 4 сделки", "target": 4,
        "reward": {"money": 40_000, "xp": 420}, "field": "trades"},
    10: {"key": "typhoon", "name": "Тайфун", "emoji": "🌪",
         "goal": "пережить 6 смен", "target": 6,
         "reward": {"money": 60_000, "xp": 600}, "field": "shifts"},
    11: {"key": "first_snow", "name": "Первый снег", "emoji": "🌨",
         "goal": "проехать 500 км", "target": 500,
         "reward": {"money": 50_000, "xp": 520}, "field": "km"},
    12: {"key": "newyear", "name": "Новый год на Амуре", "emoji": "🎄",
         "goal": "заработать 800 000 ₽", "target": 800_000,
         "reward": {"money": 100_000, "xp": 900}, "field": "earned"},
}

LEADER_BOARDS = {
    "earned": ("💰 Доход за неделю", "earned"),
    "xp": ("📊 Опыт за неделю", "xp_week"),
    "arena": ("⚔️ Победы на арене", "arena"),
    "trade": ("🤝 Оборот сделок", "trade"),
}


def season_key(ts=None):
    m = time.gmtime(ts or time.time()).tm_mon
    if m in (12, 1, 2):
        return "winter"
    if m in (3, 4, 5):
        return "spring"
    if m in (6, 7, 8):
        return "summer"
    return "autumn"


def season(ts=None):
    k = season_key(ts)
    d = dict(SEASONS[k])
    d["key"] = k
    return d


def event(ts=None):
    m = time.gmtime(ts or time.time()).tm_mon
    return EVENTS[m]


def week_key(ts=None):
    return int((ts or time.time()) // (7 * 86400))


def week_left(ts=None):
    now = ts or time.time()
    left = 7 * 86400 - (int(now) % (7 * 86400))
    return left


def event_done(p, ev=None):
    ev = ev or event()
    return (p.get("event_month") or 0) == time.gmtime().tm_mon and \
        (p.get("event_month_key") or "") == ev["key"]


def event_progress(p, ev=None):
    ev = ev or event()
    field = ev["field"]
    if field == "earned":
        return int(p.get("week_earned") or 0)
    if field == "xp":
        return int(p.get("xp_week") or 0)
    if field == "km":
        return int(p.get("km_week") or 0)
    if field == "shifts":
        return int(p.get("shifts_week") or 0)
    if field == "missions":
        return int(p.get("missions_week") or 0)
    if field == "arena":
        return int(p.get("arena_week") or 0)
    if field == "trades":
        return int(p.get("trades_week") or 0)
    return 0


def season_bonus():
    return season()["bonus"]

# ------------------------------------------------- сезонные занятия ----
SEASON_ACTIVITY = {
    "winter": {"key": "ice_fish", "name": "Подлёдный лов", "emoji": "🎣",
               "cost": 0, "money": (6_000, 14_000), "xp": 60,
               "text": "Лунка, мороз и термос. Улов — чистая случайность."},
    "spring": {"key": "mud", "name": "Вытаскивать машины", "emoji": "🚜",
               "cost": 800, "money": (9_000, 18_000), "xp": 80,
               "text": "Распутица: к вечеру в грязи сидит кто-то с другим номером."},
    "summer": {"key": "port", "name": "Разгрузка в порту", "emoji": "⚓️",
               "cost": 500, "money": (12_000, 22_000), "xp": 90,
               "text": "Смена на причале: тросы, соль и крик крановщика."},
    "autumn": {"key": "mushrooms", "name": "Тихая охота", "emoji": "🍄",
               "cost": 300, "money": (7_000, 15_000), "xp": 70,
               "text": "Сопки в тумане, корзина и вечное: а это съедобное?"},
}


def seasonal_activity(ts=None):
    """Чем заняться в текущем сезоне."""
    act = dict(SEASON_ACTIVITY[season_key(ts)])
    act["season"] = season(ts)["name"]
    return act


def season_weather(key):
    """Что погода делает с дорогой в этот сезон."""
    return {
        "winter": "гололёд: поездки осторожнее, расход топлива выше",
        "spring": "распутица: машины застревают на грунтовках",
        "summer": "жара: топливо испаряется чуть быстрее",
        "autumn": "дожди и туман: по трассе едут медленнее",
    }.get(key, "")
