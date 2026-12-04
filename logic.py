"""Игровая логика без сети. Всё, что можно проверить тестом, — здесь."""

import colorsys
import datetime
import os
import random
import time

import config

WORK_COOLDOWN = 0                # кулдауна смены нет
FLY_COOLDOWN = 5 * 60            # между поездками — 5 минут
BUSINESS_COOLDOWN = 30 * 60      # доход бизнеса раз в 30 минут
MINIGAME_TRIES = 2               # попыток найти метку на поле
ENERGY_MAX = 100
ENERGY_PER_SHIFT = 8
ENERGY_REGEN_PER_MIN = 1
ENERGY_REGEN_CAP = 6 * 60        # регенерация за 6 часов


def money(n):
    return f"{int(n):,}".replace(",", " ") + " ₽"


def human_time(seconds):
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600)
    m, rem2 = divmod(rem, 60)
    if h:
        return f"{h} ч {m} мин"
    if m:
        return f"{m} мин"
    return f"{max(1, rem2)} сек"


# ------------------------------------------- дальневосточное время --------
try:
    from zoneinfo import ZoneInfo
    DV_TZ = ZoneInfo("Asia/Vladivostok")
except Exception:
    DV_TZ = None

MONTHS = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]
WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def dv_now(now=None):
    """Текущее время по Хабаровску (UTC+10)."""
    if now is None:
        return datetime.datetime.now(DV_TZ) if DV_TZ else datetime.datetime.utcnow() + datetime.timedelta(hours=10)
    if isinstance(now, datetime.datetime):
        return now.astimezone(DV_TZ) if DV_TZ else now
    return datetime.datetime.fromtimestamp(now, DV_TZ)


def dv_clock(now=None):
    """18:42 — для шапки экранов."""
    t = dv_now(now)
    return t.strftime("%H:%M")


def dv_date_long(now=None):
    """2 декабря 2026 г."""
    t = dv_now(now)
    return f"{t.day} {MONTHS[t.month - 1]} {t.year} г."


def dv_stamp(now=None):
    """Короткая метка для строки экрана: ср, 2 декабря · 18:42 (Хабаровск)."""
    t = dv_now(now)
    return f"{WEEKDAYS[t.weekday()]}, {t.day} {MONTHS[t.month - 1]} · {t:%H:%M} (Хабаровск)"


NEW_YEAR_LINES = {
    "morning": [
        "Утро. Над Хабаровском висит мороз и пахнет мандаринами.",
        "Рассвет приходит поздно, а город уже шуршит по снегу.",
        "Утро начинается с горячего чая и чужого смеха в подъезде.",
    ],
    "day": [
        "День короткий, но город успевает жить на полную.",
        "Солнце сквозь снег — на час, и этого хватает.",
        "Улицы в гирляндах, а до праздника осталось совсем немного.",
    ],
    "evening": [
        "Вечер. Витрины горят тёплым, а ноги просят отдыха.",
        "Ночь приходит рано и засыпает город снегом.",
        "Огни ёлок, шаги по насту и чей-то запах кофе.",
    ],
}


def greeting_dv(now=None):
    """Сюжетная строка экрана, зависящая от времени Хабаровска."""
    t = dv_now(now)
    hour = t.hour
    if hour < 5:
        part = "night"
    elif hour < 12:
        part = "morning"
    elif hour < 17:
        part = "day"
    else:
        part = "evening"
    bank = NEW_YEAR_LINES.get(part) or NEW_YEAR_LINES["day"]
    return bank[t.timetuple().tm_yday % len(bank)]


# ------------------------------------------------------------- деньги ------
def salary_tax(gross):
    return int(round(gross * config.TAX_RATE_SALARY))


def net_salary(gross):
    return gross - salary_tax(gross)


# --------------------------------------------------------------- энергия ---
def energy_now(player, now=None):
    now = int(now or time.time())
    stored = max(0, min(ENERGY_MAX, player.get("energy", ENERGY_MAX)))
    if stored >= ENERGY_MAX:
        return ENERGY_MAX
    last = player.get("last_energy_at") or player.get("last_work") or player.get("created_at") or now
    minutes = min(ENERGY_REGEN_CAP, max(0, (now - last) // 60))
    return min(ENERGY_MAX, stored + minutes * ENERGY_REGEN_PER_MIN)


# --------------------------------------------------------------- уровень ---
def xp_to_next(level):
    return config.LEVEL_STEP + (level - 1) * 100


def level_and_progress(xp):
    level, need, acc = 1, xp_to_next(1), 0
    while xp - acc >= need:
        acc += need
        level += 1
        need = xp_to_next(level)
    return level, xp - acc, need


# ---------------------------------------------------------------- города ---
def travel_cost(city_key):
    city = config.CITIES.get(city_key)
    return city["cost"] if city else 0


def open_cities(wave_limit=1):
    return [k for k, v in config.CITIES.items() if v["wave"] <= wave_limit]


def city_name(key):
    return config.CITIES.get(key, {}).get("name", key)


# ---------------------------------------------------------------- работы ---
def job_pay(job_key, city_key):
    job = config.JOBS.get(job_key)
    if not job:
        return None
    mult = config.PAY_MULTIPLIER.get(city_key, 1.0)
    return int(round(job["pay"] * mult))


def jobs_for_city(city_key, org=None, xp=0):
    """Работы города: открытые по уровню идут первыми, закрытые — в конце."""
    level = level_and_progress(xp)[0]
    open_keys, locked = [], []
    for key, job in config.JOBS.items():
        if job["city"] not in (None, city_key):
            continue
        if job["org"] and job["org"] != org:
            continue
        if job.get("level", 1) <= level:
            open_keys.append(key)
        else:
            locked.append(key)
    return open_keys + locked


def can_work(player, now=None):
    now = int(now or time.time())
    left = WORK_COOLDOWN - (now - player["last_work"])
    return (True, 0) if left <= 0 else (False, left)


def can_fly(player, now=None):
    now = int(now or time.time())
    left = FLY_COOLDOWN - (now - player["last_fly"])
    return (True, 0) if left <= 0 else (False, left)


def transports_for(city_a, city_b):
    """Доступные виды транспорта между городами — любые, куда бы ни ехал.

    До дальних городов добираться дольше и дороже, но выбор есть всегда.
    """
    return ["tram", "bus", "train", "car", "plane"]


def transport_price(kind, city_a, city_b):
    """Билет: базовая цена типа транспорта × расстояние + доплата за рейс.

    Ближние направления — плюс 5 000 ₽, дальние — плюс 10 000 ₽: дорога
    стала дороже, как и всё на Дальнем Востоке.
    """
    t = config.TRANSPORT[kind]
    km = city_km(city_a, city_b)
    # 1.0 на ~500 км, до 2.6 на дальних маршрутах
    k = min(2.6, 0.6 + km / 1200.0)
    if city_a == "khabarovsk" or city_b == "khabarovsk":
        k *= 1.1
    extra = config.TRIP_SURCHARGE_FAR if km >= 1000 else config.TRIP_SURCHARGE_NEAR
    return int(t["price"] * k // 50 * 50) + extra


# Расстояния между городами, км (по трассам Дальнего Востока, округлённо)
CITY_KM = {
    ("khabarovsk", "komsomolsk"): 400,
    ("khabarovsk", "vladivostok"): 760,
    ("khabarovsk", "blagoveshchensk"): 390,
    ("khabarovsk", "birobidzhan"): 170,
    ("khabarovsk", "ussuriysk"): 680,
    ("khabarovsk", "nakhodka"): 850,
    ("khabarovsk", "arkhangelsk"): 480,
    ("khabarovsk", "yakutsk"): 2200,
    ("khabarovsk", "magadan"): 3900,
    ("khabarovsk", "kamchatka"): 2900,
    ("khabarovsk", "yuzhno"): 1100,
    ("vladivostok", "ussuriysk"): 100,
    ("vladivostok", "nakhodka"): 200,
    ("vladivostok", "komsomolsk"): 1150,
    ("ussuriysk", "nakhodka"): 150,
}
KM_DEFAULT = 900  # если прямой линии нет — средняя пересадка


def city_km(a, b):
    """Расстояние между городами в километрах."""
    if a == b:
        return 0
    return CITY_KM.get((a, b)) or CITY_KM.get((b, a)) or KM_DEFAULT


def _avg_speed(kind):
    """Средняя путевая скорость по транспорту, км/ч."""
    return config.TRANSPORT.get(kind, {}).get("speed", 60)


def transport_minutes(kind, city_a, city_b, car_key=None):
    """Любая поездка между городами — ровно 5 минут, независимо от транспорта."""
    return config.TRIP_MINUTES


def travel_check(player, target_city, kind, now=None):
    """Проверка поездки: (можно, причина/пусто)."""
    if target_city not in config.CITIES:
        return False, "Такого города нет."
    if player["city"] == target_city:
        return False, "Ты уже здесь."
    if kind not in config.TRANSPORT:
        return False, "Неизвестный транспорт."
    if kind not in transports_for(player["city"], target_city):
        return False, "Этот транспорт сюда не ходит."
    ok, left = can_fly(player, now)
    if not ok:
        return False, f"Ты только что в дороге. Следующая поездка через {human_time(left)}."
    price = transport_price(kind, player["city"], target_city)
    if player["balance"] < price:
        return False, f"Не хватает денег: билет стоит {money(price)}."
    return True, ""


# ------------------------------------------------------- мини-игра «дорога» --
def make_road(seed=None):
    """Последовательность поворотов, которые нужно повторить.

    Индексы 0/1/2 — ровно те значения, которые шлют кнопки «turn:N».
    """
    rng = random.Random(seed)
    moves = list(range(len(config.ROAD_TURNS)))
    seq = [rng.choice(moves) for _ in range(config.ROAD_DIFFICULTY)]
    if len(set(seq)) == 1:  # не даём четыре одинаковых подряд
        others = [m for m in moves if m != seq[-1]]
        seq[-1] = rng.choice(others)
        seq[-2] = rng.choice(others)
    return seq


def road_bonus(mistakes):
    """Премия за чистый проезд: меньше ошибок — больше денег."""
    if mistakes > config.ROAD_DIFFICULTY:
        return 0
    span = config.ROAD_REWARD_MAX - config.ROAD_REWARD_MIN
    share = max(0.0, 1 - mistakes / config.ROAD_DIFFICULTY)
    return int(round(config.ROAD_REWARD_MIN + span * share))


def road_text(seq):
    icons = [m[0] for m in config.ROAD_TURNS]
    return "  ".join(icons[int(x)] for x in seq)


def road_step_index(value):
    """Приводит шаг маршрута к индексу 0/1/2 (старые сохранения хранили слова)."""
    if isinstance(value, int):
        return value
    for i, m in enumerate(config.ROAD_TURNS):
        if value == m[1]:
            return i
    return 1


def can_collect_business(last_payout, now=None):
    now = int(now or time.time())
    left = BUSINESS_COOLDOWN - (now - last_payout)
    return (True, 0) if left <= 0 else (False, left)


def fly_check(player, target_city, now=None):
    if target_city not in config.CITIES:
        return False, "Такого города нет."
    if player["city"] == target_city:
        return False, "Ты уже здесь."
    ok, left = can_fly(player, now)
    if not ok:
        return False, f"Самолёт только через {human_time(left)}."
    cost = travel_cost(target_city)
    if player["balance"] < cost:
        return False, f"Не хватает денег: билет стоит {money(cost)}."
    return True, ""


def work_check(player, now=None):
    if player.get("career") is None and not player["job"]:
        return False, "Сначала устройся на работу."
    job_key = player["career"] or player["job"]
    job = config.JOBS.get(job_key)
    if not job:
        return False, "Профессия больше недоступна."
    if job["org"] and player["org"] != job["org"]:
        return False, "Эта работа только для сотрудников организации."
    if job["city"] not in (None, player["city"]):
        return False, "Работа в другом городе."
    ok, left = can_work(player, now)
    if not ok:
        return False, f"Смена начнётся через {human_time(left)}."
    if energy_now(player, now) < ENERGY_PER_SHIFT:
        return False, "Нет сил: отдохни на развлечениях или подожди."
    return True, ""


# ---------------------------------------------------------- мини-игра -----
def make_workboard(field, seed=None):
    """Поле 5x5: у каждой клетки свой символ профессии (25 строк)."""
    size = config.WORK_GRID
    marks = config.MINIGAMES[field]["marks"]
    rng = random.Random(seed)
    board = [marks[i % len(marks)] for i in range(size * size)]
    rng.shuffle(board)
    return board


def work_found(board, picked):
    return len(set(picked)) >= len(board)


# ------------------------------------------------------------- жильё ------
def housing_state(db, player):
    """Возвращает {kind: status} — owned / rented по всем городам."""
    out = {}
    for h in db.housing_of(player["user_id"]):
        out[h["kind"]] = h["status"]
    return out


def housing_buy_price(kind):
    return config.HOUSING[kind]["price"]


def housing_rent_cost(kind):
    h = config.HOUSING[kind]
    return h["rent"] * config.HOUSING_RENT_DEPOSIT


# ------------------------------------------------------------ бизнесы -----
def business_income(kind, hours=1):
    b = config.BUSINESSES[kind]
    gross = int(b["income"] * max(1, hours))
    return gross, int(round(gross * b["tax"]))


# ------------------------------------------------------------ погода ------
def outside_temp(city):
    """Текущая температура на улице: ночью холоднее."""
    base = config.CITY_TEMP.get(city, -20)
    hour = dv_now().hour
    swing = -3 if hour < 6 or hour > 22 else (2 if 11 <= hour <= 16 else 0)
    return base + swing


def body_temp(p, clothes_keys):
    """Температура тела в градусах C: от -1 до +1 относительно нормы."""
    warmth = 0
    for key in clothes_keys:
        warmth += config.CLOTHES.get(key, {}).get("warmth", 0)
    return round(36.6 - 0.9 + 0.35 * min(warmth, 6), 1)


def warmth_total(clothes_keys):
    return sum(config.CLOTHES.get(k, {}).get("warmth", 0) for k in clothes_keys)


def cold_damage(p, clothes_keys):
    """Сколько ХП снимается за минуту на улице. 0 — если одет достаточно."""
    temp = outside_temp(p["city"])
    warmth = warmth_total(clothes_keys)
    need = 3 if temp > -15 else (5 if temp > -25 else 7)
    if warmth >= need:
        return 0, temp, warmth
    rate = (need - warmth) * (1 if temp > -25 else 2)
    return rate, temp, warmth


# ---------------------------------------------------- бизнес: аренда ------
BUSINESS_LIFETIME = 15 * 86400
BUSINESS_COOLDOWN_AFTER = 15 * 86400


def business_days_left(bought_at, now=None):
    """Сколько суток осталось у лицензии на бизнес."""
    now = int(now or time.time())
    left = BUSINESS_LIFETIME - (now - bought_at)
    return max(0, left // 86400), max(0, left)


def business_expired(bought_at, now=None):
    return business_days_left(bought_at, now)[1] <= 0
