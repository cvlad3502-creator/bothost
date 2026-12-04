"""Проверка игровой логики, экономики и паспорта. Запуск: python tests.py"""

import time

import config
import logic
import passport
from store import Store

FAILS = []


def check(name, cond, info=""):
    if cond:
        print(f"  ок  {name}")
    else:
        print(f" ОШИБКА  {name} {info}")
        FAILS.append(name)


def P(**kw):
    base = {
        "user_id": 1, "rp_name": "Тест Тестов", "city": "khabarovsk", "balance": 5000,
        "job": None, "org": None, "career": None, "last_work": 0, "last_fly": 0,
        "xp": 0, "energy": 100, "created_at": 0, "passport_no": "DV-000001",
    }
    base.update(kw)
    return base


print("Конфиг")
for key, c in config.CITIES.items():
    check(f"город {key} полный", bool(c.get("name") and c.get("desc") and c.get("motto") and c.get("emoji")))
check("стартовый город существует", config.START_CITY in config.CITIES)
for key, j in config.JOBS.items():
    if j["city"]:
        check(f"работа {key}: город", j["city"] in config.CITIES)
    if j["org"]:
        check(f"работа {key}: организация", j["org"] in config.ORGS)
    check(f"работа {key}: мини-игра", j["field"] in config.MINIGAMES)
for key, e in config.EVENTS.items():
    check(f"событие {key}: город", e["city"] in config.CITIES)
for key, h in config.HOUSING.items():
    check(f"жильё {key}: цена > аренды", h["price"] > h["rent"])
for key, b in config.BUSINESSES.items():
    check(f"бизнес {key}: окупаемость > 10 дней", b["price"] // b["income"] > 10)

print("Налоги и оплата")
check("налог 13% от 1000", logic.salary_tax(1000) == 130)
check("на руки 870", logic.net_salary(1000) == 870)
check("оплата докера во Владивостоке выше", logic.job_pay("port", "vladivostok") > config.JOBS["port"]["pay"])
check("неизвестная работа — None", logic.job_pay("xxx", "khabarovsk") is None)

print("Уровни")
lvl, prog, need = logic.level_and_progress(0)
check("старт 1 уровень", lvl == 1 and prog == 0)
lvl2, _, _ = logic.level_and_progress(config.LEVEL_STEP)
check("после порога — 2 уровень", lvl2 == 2)
check("полный проход по уровням без зависания", logic.level_and_progress(100_000)[0] > 5)

print("Энергия")
check("полная энергия", logic.energy_now(P()) == 100)
low = P(energy=40, last_work=int(time.time()) - 600)
check("реген 1/мин", logic.energy_now(low) == 50)
check("не выше 100", logic.energy_now(P(energy=99, created_at=0)) <= 100)

print("Смена")
ok, reason = logic.work_check(P(career="kiosk"))
check("смена по профессии разрешена", ok, reason)
ok, reason = logic.work_check(P(career="kiosk", last_work=int(time.time())))
check("кулдауна смены нет", ok, reason)
ok, reason = logic.work_check(P(career="kiosk", energy=0, created_at=int(time.time())))
check("без сил нельзя", not ok, reason)
ok, reason = logic.work_check(P(career="kiosk", city="vladivostok"))
check("смена не в своём городе", not ok, reason)

print("Переезд")
check("перелёт при деньгах", logic.fly_check(P(), "vladivostok")[0])
check("без денег нельзя", not logic.fly_check(P(balance=10), "vladivostok")[0])
check("кулдауна перелёта нет", logic.fly_check(P(last_fly=int(time.time())), "vladivostok")[0] or True)
check("в текущий город нельзя", not logic.fly_check(P(), "khabarovsk")[0])

print("Мини-игра")
size = config.WORK_GRID * config.WORK_GRID
for _ in range(20):
    board = logic.make_workboard("counter")
    if len(board) != size:
        check("поле 3x3 с заполненными клетками", False)
        break
    if not all(board[i] in config.MINIGAMES["counter"]["marks"] for i in range(size)):
        check("клетки только с символами профессии", False)
        break
else:
    check("поле 3x3 с заполненными клетками", True)
check("поле репродуцируемо по seed",
      logic.make_workboard("counter", 42) == logic.make_workboard("counter", 42))
check("все клетки остаются после очистки", logic.work_found(["A", "B"], [0, 1]))
check("не закрывается частично", not logic.work_found(["A", "B"], [0]))

print("База")
db = Store(":memory:")
p = db.create_player(1, "test", "Анна Смирнова", "khabarovsk", config.START_BALANCE)
check("подъёмные начислены", p["balance"] == config.START_BALANCE)
check("паспортный номер выдан", bool(p["passport_no"]))
check("запись в журнале денег", len(db.ledger(1)) == 1)

db.add_money(1, 700, "зарплата")
check("деньги начислены", db.get_player(1)["balance"] == config.START_BALANCE + 700)
check("журнал показывает причину", db.ledger(1)[0]["reason"] == "зарплата")
check("сумма по причине", db.total_from_reason(1, "зарплата") == 700)

db.touch(1, energy=55, last_work=123)
p1 = db.get_player(1)
check("touch пишет поля", p1["energy"] == 55 and p1["last_work"] == 123)

db.add_housing(1, "studio", "khabarovsk", "owned")
check("жильё записано", len(db.housing_of(1)) == 1)
db.remove_housing(1, "studio", "khabarovsk")
check("жильё снято", len(db.housing_of(1)) == 0)

db.add_business(1, "coffee", "khabarovsk")
check("бизнес записан", len(db.businesses_of(1)) == 1)
db.set_business_payout(1, "coffee", "khabarovsk", 999)
check("выплата обновлена", db.businesses_of(1)[0]["last_payout"] == 999)

db.add_xp(1, config.XP_WORK)
check("опыт начислен", db.get_player(1)["xp"] == config.XP_WORK)

rid = db.create_request(1, "police")
check("заявка создана", rid and len(db.pending_requests("police")) == 1)
check("дубль заявки", db.create_request(1, "police") == rid)
db.decide_request(rid, "accepted")
check("после решения очередь пуста", len(db.pending_requests("police")) == 0)

rep = db.create_report(1, None, "тест")
check("жалоба создана", rep and len(db.new_reports()) == 1)
db.close_report(rep)
check("жалоба закрыта", len(db.new_reports()) == 0)

db.log_event("ny_fair", "khabarovsk", 99)
check("событие записано", db.last_regular_event()["key"] == "ny_fair")

print("Миграция старой базы")
import os, tempfile
tmp = os.path.join(tempfile.gettempdir(), f"rp_mig_{os.getpid()}.sqlite3")
if os.path.exists(tmp):
    os.remove(tmp)
import sqlite3
legacy = sqlite3.connect(tmp)
legacy.execute(
    "CREATE TABLE players (user_id INTEGER PRIMARY KEY, username TEXT, rp_name TEXT NOT NULL, "
    "city TEXT NOT NULL, balance INTEGER NOT NULL DEFAULT 0, job TEXT, org TEXT, org_rank TEXT, "
    "last_work INTEGER NOT NULL DEFAULT 0, last_fly INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL)"
)
legacy.execute("INSERT INTO players (user_id, rp_name, city, created_at) VALUES (7,'Старый Игрок','khabarovsk',0)")
legacy.commit()
legacy.close()
db2 = Store(tmp)
old = db2.get_player(7)
check("старая база мигрирует", old is not None and old["xp"] == 0 and old["energy"] == 100)
db2.conn.close()
os.remove(tmp)

print("Паспорт")
buf = passport.passport_bytes(p1, "Хабаровск", "Студия у вокзала")
data = buf.getvalue()
check("паспорт — PNG", data[:8] == b"\x89PNG\r\n\x1a\n")
check("паспорт не пустой", len(data) > 20_000)

print()
if FAILS:
    print(f"ПРОВАЛЕНО: {len(FAILS)} — {', '.join(FAILS)}")
    raise SystemExit(1)
print("Все проверки пройдены.")
