"""Данные: SQLite, без внешних зависимостей.

Таблицы:
  players   — игрок (паспорт, деньги, город, работа, жильё, XP)
  shifts    — журнал смен
  orgs      — членство в организациях
  requests  — заявки в организации
  events    — проведённые события
  reports   — жалобы
  housing   — недвижимость игроков (собственная или аренда)
  businesses — бизнесы игроков
  ledger    — журнал денег: откуда пришло и куда ушло
"""

import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    user_id       INTEGER PRIMARY KEY,
    username      TEXT,
    rp_name       TEXT NOT NULL,
    city          TEXT NOT NULL,
    balance       INTEGER NOT NULL DEFAULT 0,
    job           TEXT,
    org           TEXT,
    org_rank      TEXT,
    last_work     INTEGER NOT NULL DEFAULT 0,
    last_fly      INTEGER NOT NULL DEFAULT 0,
    created_at    INTEGER NOT NULL,
    xp            INTEGER NOT NULL DEFAULT 0,
    energy        INTEGER NOT NULL DEFAULT 100,
    passport_no   TEXT,
    tax_due_at    INTEGER NOT NULL DEFAULT 0,
    career        TEXT
);

CREATE TABLE IF NOT EXISTS drop_runs (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    slot    INTEGER NOT NULL,
    city    TEXT NOT NULL,
    prize   TEXT NOT NULL,
    found_at INTEGER,
    at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS drop_claims (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id  INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    city    TEXT NOT NULL,
    at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS casino_cash (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    amount  INTEGER NOT NULL,
    reason  TEXT,
    at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS shifts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    job         TEXT NOT NULL,
    city        TEXT NOT NULL,
    pay         INTEGER NOT NULL,
    at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS orgs (
    user_id     INTEGER NOT NULL,
    org         TEXT NOT NULL,
    rank        TEXT NOT NULL,
    at          INTEGER NOT NULL,
    PRIMARY KEY (user_id, org)
);

CREATE TABLE IF NOT EXISTS requests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    org         TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key         TEXT NOT NULL,
    city        TEXT NOT NULL,
    admin_id    INTEGER NOT NULL,
    at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS reports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    reporter    INTEGER NOT NULL,
    target      INTEGER,
    text        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'new',
    at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS housing (
    user_id     INTEGER NOT NULL,
    kind        TEXT NOT NULL,
    city        TEXT NOT NULL,
    status      TEXT NOT NULL,          -- owned | rented
    bought_at   INTEGER NOT NULL,
    PRIMARY KEY (user_id, kind, city)
);

CREATE TABLE IF NOT EXISTS wear (
    user_id     INTEGER NOT NULL,
    slot        TEXT NOT NULL,
    kind        TEXT NOT NULL,
    pct         INTEGER NOT NULL DEFAULT 100,
    updated_at  INTEGER NOT NULL,
    PRIMARY KEY (user_id, slot, kind)
);

CREATE TABLE IF NOT EXISTS city_district (
    city        TEXT NOT NULL,
    district    TEXT NOT NULL,
    kind        TEXT NOT NULL,
    user_id     INTEGER NOT NULL,
    at          INTEGER NOT NULL,
    PRIMARY KEY (city, district, kind)
);

CREATE TABLE IF NOT EXISTS crystals_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount  INTEGER NOT NULL,
    reason  TEXT NOT NULL,
    at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS businesses (
    user_id     INTEGER NOT NULL,
    kind        TEXT NOT NULL,
    city        TEXT NOT NULL,
    bought_at   INTEGER NOT NULL,
    last_payout INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, kind, city)
);

CREATE TABLE IF NOT EXISTS ledger (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    amount      INTEGER NOT NULL,
    reason      TEXT NOT NULL,
    at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    item        TEXT NOT NULL,
    at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS clothes (
    user_id     INTEGER NOT NULL,
    item        TEXT NOT NULL,
    slot        TEXT NOT NULL,
    worn        INTEGER NOT NULL DEFAULT 0,
    at          INTEGER NOT NULL,
    PRIMARY KEY (user_id, item)
);

CREATE TABLE IF NOT EXISTS quests (
    user_id     INTEGER NOT NULL,
    key         TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'done',
    at          INTEGER NOT NULL,
    PRIMARY KEY (user_id, key)
);

CREATE TABLE IF NOT EXISTS cars (
    user_id     INTEGER NOT NULL,
    kind        TEXT NOT NULL,
    at          INTEGER NOT NULL,
    PRIMARY KEY (user_id, kind)
);

CREATE TABLE IF NOT EXISTS auction (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    seller      INTEGER NOT NULL,
    tag         TEXT NOT NULL,
    label       TEXT NOT NULL,
    price       INTEGER NOT NULL,
    bid         INTEGER NOT NULL,
    bidder      INTEGER,
    status      TEXT NOT NULL DEFAULT 'open',
    at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS loans (
    user_id     INTEGER PRIMARY KEY,
    principal   INTEGER NOT NULL,
    left        INTEGER NOT NULL,
    due         INTEGER NOT NULL,
    at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS clan_chest (
    org         TEXT NOT NULL,
    amount      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (org)
);

CREATE TABLE IF NOT EXISTS achievements (
    user_id     INTEGER NOT NULL,
    key         TEXT NOT NULL,
    at          INTEGER NOT NULL,
    PRIMARY KEY (user_id, key)
);

CREATE TABLE IF NOT EXISTS counters (
    user_id     INTEGER NOT NULL,
    key         TEXT NOT NULL,
    value       INTEGER NOT NULL DEFAULT 0,
    at          INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, key)
);

CREATE INDEX IF NOT EXISTS idx_shifts_user ON shifts(user_id, at);
CREATE INDEX IF NOT EXISTS idx_requests_status ON requests(status);
CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status);
CREATE INDEX IF NOT EXISTS idx_ledger_user ON ledger(user_id, at);
CREATE TABLE IF NOT EXISTS families (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    a_user      INTEGER NOT NULL,
    b_user      INTEGER NOT NULL,
    married_at  INTEGER NOT NULL,
    kids        INTEGER NOT NULL DEFAULT 0,
    last_kid    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS proposals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    from_user   INTEGER NOT NULL,
    to_user     INTEGER NOT NULL,
    at          INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'new'
);

CREATE TABLE IF NOT EXISTS don_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    amount      INTEGER NOT NULL,
    reason      TEXT NOT NULL,
    at          INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_don_log_user ON don_log(user_id, at);

CREATE INDEX IF NOT EXISTS idx_inventory_user ON inventory(user_id, at);

CREATE TABLE IF NOT EXISTS clans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    tag         TEXT NOT NULL,
    owner       INTEGER NOT NULL,
    city        TEXT,
    fund        INTEGER NOT NULL DEFAULT 0,
    level       INTEGER NOT NULL DEFAULT 1,
    points      INTEGER NOT NULL DEFAULT 0,
    created_at  INTEGER NOT NULL,
    last_take   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS clan_members (
    user_id     INTEGER PRIMARY KEY,
    clan_id     INTEGER NOT NULL,
    role        TEXT NOT NULL DEFAULT 'member',
    joined_at   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS clan_apps (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    clan_id     INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    at          INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'new'
);

CREATE INDEX IF NOT EXISTS idx_clan_apps_clan ON clan_apps(clan_id, status);
CREATE INDEX IF NOT EXISTS idx_clan_members_clan ON clan_members(clan_id);

CREATE TABLE IF NOT EXISTS city_progress (
    city        TEXT PRIMARY KEY,
    fund        INTEGER NOT NULL DEFAULT 0,
    updated_at  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_cars_user ON cars(user_id);
"""

# Колонки, добавленные после первой версии: для старых баз выполняем ALTER.
MIGRATIONS = [
    ("players", "xp", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "energy", "INTEGER NOT NULL DEFAULT 100"),
    ("players", "passport_no", "TEXT"),
    ("players", "tax_due_at", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "career", "TEXT"),
    ("players", "health", "INTEGER NOT NULL DEFAULT 100"),
    ("players", "chill_at", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "bank", "TEXT"),
    ("players", "week_earned", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "xp_week", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "shifts_week", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "km_week", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "arena_week", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "trades_week", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "missions_week", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "week_no", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "event_month", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "event_month_key", "TEXT"),
    ("players", "arena_wins", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "arena_losses", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "goals_done", "TEXT"),
    ("players", "city_fund", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "mayor", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "last_arena", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "wear_car", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "wear_home", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "quest_key", "TEXT"),
    ("players", "quest_step", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "quest_day", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "crystals", "INTEGER NOT NULL DEFAULT 0"),
    ("players", "last_notice", "INTEGER NOT NULL DEFAULT 0"),
    ("counters", "at", "INTEGER NOT NULL DEFAULT 0"),
]


class Store:
    def __init__(self, path="rp_bot.sqlite3"):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()
        self._migrate_invited()
        self.conn.commit()

    def _migrate_invited(self):
        """Колонка пригласившего."""
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(players)")]
        if "invited_by" not in cols:
            self.conn.execute("ALTER TABLE players ADD COLUMN invited_by INTEGER DEFAULT 0")
            self.conn.commit()

    def _migrate(self):
        for table, column, decl in MIGRATIONS:
            cols = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            if column not in cols:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")

    # ------------------------------------------------------------ игроки --
    def get_player(self, user_id):
        row = self.conn.execute(
            "SELECT * FROM players WHERE user_id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row else None

    def create_player(self, user_id, username, rp_name, city, balance=0, now=None):
        now = now or int(time.time())
        passport = f"DV-{user_id % 1_000_000:06d}"
        self.conn.execute(
            "INSERT OR REPLACE INTO players "
            "(user_id, username, rp_name, city, balance, created_at, passport_no) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, username, rp_name, city, balance, now, passport),
        )
        self.conn.commit()
        if balance:
            self._ledger(user_id, balance, "стартовые подъёмные", now)
        return self.get_player(user_id)

    # --------------------------------------------------------- партнёрка --
    def set_inviter(self, user_id, inviter_id):
        """Запоминает, кто пригласил игрока (только один раз)."""
        self.conn.execute(
            "UPDATE players SET invited_by = ? WHERE user_id = ? "
            "AND (invited_by IS NULL OR invited_by = 0)",
            (int(inviter_id), user_id),
        )
        self.conn.commit()

    def invited_by(self, user_id):
        row = self.conn.execute(
            "SELECT invited_by FROM players WHERE user_id = ?", (user_id,)
        ).fetchone()
        return row["invited_by"] if row and row["invited_by"] else None

    def invited_count(self, inviter_id):
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM players WHERE invited_by = ?",
            (int(inviter_id),),
        ).fetchone()
        return row["n"] if row else 0

    def invited_list(self, inviter_id, limit=10):
        return [dict(r) for r in self.conn.execute(
            "SELECT user_id, rp_name, city, created_at FROM players "
            "WHERE invited_by = ? ORDER BY created_at DESC LIMIT ?",
            (int(inviter_id), limit),
        ).fetchall()]


    def set_city(self, user_id, city, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "UPDATE players SET city = ?, last_fly = ? WHERE user_id = ?",
            (city, now, user_id),
        )
        self.conn.commit()

    def set_job(self, user_id, job, career=None):
        self.conn.execute(
            "UPDATE players SET job = ?, career = ? WHERE user_id = ?",
            (job, career or job, user_id),
        )
        self.conn.commit()

    def set_org(self, user_id, org, rank):
        self.conn.execute(
            "UPDATE players SET org = ?, org_rank = ? WHERE user_id = ?",
            (org, rank, user_id),
        )
        self.conn.commit()

    def touch(self, user_id, **fields):
        if not fields:
            return
        keys = ", ".join(f"{k} = ?" for k in fields)
        self.conn.execute(
            f"UPDATE players SET {keys} WHERE user_id = ?",
            (*fields.values(), user_id),
        )
        self.conn.commit()

    def add_xp(self, user_id, amount):
        self.conn.execute(
            "UPDATE players SET xp = xp + ? WHERE user_id = ?", (amount, user_id)
        )
        self.conn.commit()

    # ------------------------------------------------------------- деньги --
    def _ledger(self, user_id, amount, reason, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT INTO ledger (user_id, amount, reason, at) VALUES (?, ?, ?, ?)",
            (user_id, amount, reason, now),
        )
        self.conn.commit()

    def add_money(self, user_id, amount, reason="операция", now=None):
        if amount > 0:
            self.conn.execute(
                "UPDATE players SET balance = balance + ?, "
                "week_earned = week_earned + ? WHERE user_id = ?",
                (amount, amount, user_id),
            )
        else:
            self.conn.execute(
                "UPDATE players SET balance = balance + ? WHERE user_id = ?",
                (amount, user_id),
            )
        self._ledger(user_id, amount, reason, now)

    # ------------------------------------------------------- дроп подарков --
    # ------------------------------------------------ счётчики недели -------
    WEEK_FIELDS = ("shifts_week", "km_week", "arena_week", "trades_week", "missions_week")

    def bump_week(self, user_id, field, amount=1):
        if field not in self.WEEK_FIELDS:
            return
        self.conn.execute(
            "UPDATE players SET " + field + " = " + field + " + ? WHERE user_id = ?",
            (amount, user_id),
        )

    def reset_week(self, user_id, week_no):
        self.conn.execute(
            "UPDATE players SET week_earned = 0, xp_week = 0, shifts_week = 0, "
            "km_week = 0, arena_week = 0, trades_week = 0, missions_week = 0, "
            "week_no = ? WHERE user_id = ?",
            (week_no, user_id),
        )

    def arena_record(self, user_id, win):
        if win:
            self.conn.execute(
                "UPDATE players SET arena_wins = arena_wins + 1 WHERE user_id = ?",
                (user_id,))
        else:
            self.conn.execute(
                "UPDATE players SET arena_losses = arena_losses + 1 WHERE user_id = ?",
                (user_id,))

    def top_week(self, field, limit=10):
        if field not in ("week_earned", "xp_week", "arena_week", "trades_week"):
            return []
        rows = self.conn.execute(
            "SELECT user_id, rp_name, city, " + field + " AS score FROM players "
            "WHERE " + field + " > 0 ORDER BY " + field + " DESC LIMIT ?",
            (limit,)).fetchall()
        return [dict(r) for r in rows]

    def active_players(self, limit=40):
        rows = self.conn.execute(
            "SELECT user_id, rp_name, city, xp, balance FROM players "
            "ORDER BY xp DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def drop_start(self, slot, city, prize, at):
        self.conn.execute(
            "INSERT INTO drop_runs (slot, city, prize, at) VALUES (?, ?, ?, ?)",
            (slot, city, prize, at))
        self.conn.commit()

    def drop_active(self, since):
        rows = self.conn.execute(
            "SELECT * FROM drop_runs WHERE at >= ? AND found_at IS NULL ORDER BY id",
            (since,)).fetchall()
        return [dict(r) for r in rows]

    def drop_find(self, run_id, now):
        self.conn.execute(
            "UPDATE drop_runs SET found_at = ? WHERE id = ? AND found_at IS NULL",
            (now, run_id))
        self.conn.commit()

    def drop_claimed(self, run_id, user_id):
        row = self.conn.execute(
            "SELECT 1 FROM drop_claims WHERE run_id = ? AND user_id = ?",
            (run_id, user_id)).fetchone()
        return bool(row)

    def drop_claim(self, run_id, user_id, city, now):
        self.conn.execute(
            "INSERT INTO drop_claims (run_id, user_id, city, at) VALUES (?, ?, ?, ?)",
            (run_id, user_id, city, now))
        self.conn.commit()

    def all_players(self):
        rows = self.conn.execute("SELECT user_id, city FROM players").fetchall()
        return [dict(r) for r in rows]

    def set_health(self, user_id, value, now=None):
        value = max(0, min(100, int(value)))
        self.conn.execute("UPDATE players SET health = ? WHERE user_id = ?",
                          (value, user_id))
        self.conn.commit()
        return value

    def set_energy(self, user_id, value, now=None):
        value = max(0, min(100, int(value)))
        self.conn.execute(
            "UPDATE players SET energy = ? WHERE user_id = ?", (value, user_id))
        self.conn.commit()
        return value

    def casino_add(self, amount, reason="проигрыш игрока", now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT INTO casino_cash (amount, reason, at) VALUES (?, ?, ?)",
            (amount, reason, now),
        )
        self.conn.commit()

    def casino_sum(self):
        row = self.conn.execute("SELECT COALESCE(SUM(amount), 0) AS s FROM casino_cash").fetchone()
        return row["s"]

    def ledger_recent(self, user_id, prefix, limit=12):
        rows = self.conn.execute(
            "SELECT amount, reason, at FROM ledger WHERE user_id = ? AND reason LIKE ? "
            "ORDER BY id DESC LIMIT ?",
            (user_id, prefix + "%", limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def counter_at(self, user_id, key):
        row = self.conn.execute(
            "SELECT at FROM counters WHERE user_id = ? AND key = ?", (user_id, key)
        ).fetchone()
        return row["at"] if row else 0

    def ledger(self, user_id, limit=8):
        rows = self.conn.execute(
            "SELECT amount, reason, at FROM ledger WHERE user_id = ? "
            "ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def total_from_reason(self, user_id, reason):
        row = self.conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM ledger "
            "WHERE user_id = ? AND reason = ?",
            (user_id, reason),
        ).fetchone()
        return row["s"]

    # ------------------------------------------------------------ журнал --
    def log_shift(self, user_id, job, city, pay, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT INTO shifts (user_id, job, city, pay, at) VALUES (?, ?, ?, ?, ?)",
            (user_id, job, city, pay, now),
        )
        self.conn.commit()

    def find_player(self, raw):
        """Найти игрока по паспорту или Telegram ID."""
        raw = (raw or "").strip().replace("@", "")
        if not raw:
            return None
        row = self.conn.execute(
            "SELECT * FROM players WHERE passport_no = ? COLLATE NOCASE", (raw,)
        ).fetchone()
        if not row and raw.isdigit():
            row = self.conn.execute(
                "SELECT * FROM players WHERE user_id = ?", (int(raw),)
            ).fetchone()
        return dict(row) if row else None

    def top_earners(self, city=None, limit=10):
        if city:
            rows = self.conn.execute(
                "SELECT user_id, rp_name, balance, xp FROM players "
                "WHERE city = ? ORDER BY balance DESC LIMIT ?",
                (city, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT user_id, rp_name, balance, xp FROM players "
                "ORDER BY balance DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def count_in_city(self, city):
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM players WHERE city = ?", (city,)
        ).fetchone()
        return row["n"]

    def players_in_city(self, city):
        rows = self.conn.execute(
            "SELECT user_id FROM players WHERE city = ?", (city,)
        ).fetchall()
        return [r["user_id"] for r in rows]

    # ------------------------------------------------------- организации --
    def count_org(self, org):
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM orgs WHERE org = ?", (org,)
        ).fetchone()
        return row["n"]

    def join_org(self, user_id, org, rank="member", now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT OR REPLACE INTO orgs (user_id, org, rank, at) VALUES (?, ?, ?, ?)",
            (user_id, org, rank, now),
        )
        self.conn.commit()

    def leave_org(self, user_id, org):
        self.conn.execute("DELETE FROM orgs WHERE user_id = ? AND org = ?", (user_id, org))
        self.conn.commit()

    # ------------------------------------------------------------ заявки --
    def create_request(self, user_id, org, now=None):
        now = now or int(time.time())
        existing = self.conn.execute(
            "SELECT id FROM requests WHERE user_id = ? AND org = ? AND status = 'pending'",
            (user_id, org),
        ).fetchone()
        if existing:
            return existing["id"]
        cur = self.conn.execute(
            "INSERT INTO requests (user_id, org, status, at) VALUES (?, ?, 'pending', ?)",
            (user_id, org, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def pending_requests(self, org=None):
        if org:
            rows = self.conn.execute(
                "SELECT * FROM requests WHERE status = 'pending' AND org = ? ORDER BY at",
                (org,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM requests WHERE status = 'pending' ORDER BY at"
            ).fetchall()
        return [dict(r) for r in rows]

    def decide_request(self, req_id, status):
        self.conn.execute("UPDATE requests SET status = ? WHERE id = ?", (status, req_id))
        self.conn.commit()

    # ------------------------------------------------------------ жильё ---
    def housing_of(self, user_id):
        rows = self.conn.execute(
            "SELECT * FROM housing WHERE user_id = ? ORDER BY bought_at", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def add_housing(self, user_id, kind, city, status="owned", now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT INTO housing (user_id, kind, city, status, bought_at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id, kind, city) DO UPDATE SET status = excluded.status",
            (user_id, kind, city, status, now),
        )
        self.conn.commit()

    def remove_housing(self, user_id, kind, city):
        self.conn.execute(
            "DELETE FROM housing WHERE user_id = ? AND kind = ? AND city = ?",
            (user_id, kind, city),
        )
        self.conn.commit()

    # ---------------------------------------------------------- бизнесы ---
    def businesses_of(self, user_id):
        rows = self.conn.execute(
            "SELECT * FROM businesses WHERE user_id = ? ORDER BY bought_at", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def add_business(self, user_id, kind, city, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT INTO businesses (user_id, kind, city, bought_at, last_payout) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, kind, city, now, now),
        )
        self.conn.commit()

    def shops_of_all(self):
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM counters WHERE key LIKE 'shop_own_%' AND value > 0"
        ).fetchone()
        return row["n"] if row else 0

    def shops_of(self, user_id):
        rows = self.conn.execute(
            "SELECT key FROM counters WHERE user_id = ? AND key LIKE 'shop_own_%' AND value > 0",
            (user_id,)).fetchall()
        return [r["key"][len("shop_own_"):] for r in rows]

    def remove_business(self, user_id, kind):
        self.conn.execute(
            "DELETE FROM businesses WHERE user_id = ? AND kind = ?", (user_id, kind))
        self.conn.commit()

    def set_business_payout(self, user_id, kind, city, ts):
        self.conn.execute(
            "UPDATE businesses SET last_payout = ? WHERE user_id = ? AND kind = ? AND city = ?",
            (ts, user_id, kind, city),
        )
        self.conn.commit()

    # ------------------------------------------------------------ кланы ---
    def clan_of(self, user_id):
        row = self.conn.execute(
            "SELECT c.* FROM clan_members m JOIN clans c ON c.id = m.clan_id "
            "WHERE m.user_id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    def clan_by_id(self, clan_id):
        row = self.conn.execute("SELECT * FROM clans WHERE id = ?", (clan_id,)).fetchone()
        return dict(row) if row else None

    def clan_role(self, user_id):
        row = self.conn.execute(
            "SELECT role FROM clan_members WHERE user_id = ?", (user_id,)
        ).fetchone()
        return row["role"] if row else None

    def clan_members(self, clan_id):
        rows = self.conn.execute(
            "SELECT m.*, p.rp_name, p.xp FROM clan_members m "
            "LEFT JOIN players p ON p.user_id = m.user_id "
            "WHERE m.clan_id = ? ORDER BY "
            "CASE m.role WHEN 'head' THEN 0 WHEN 'deputy' THEN 1 ELSE 2 END, "
            "p.xp DESC",
            (clan_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def clan_count(self, clan_id):
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM clan_members WHERE clan_id = ?", (clan_id,)
        ).fetchone()
        return row["n"] if row else 0

    def clan_by_tag(self, tag):
        row = self.conn.execute(
            "SELECT * FROM clans WHERE upper(tag) = upper(?)", (tag,)
        ).fetchone()
        return dict(row) if row else None

    def create_clan(self, owner, name, tag, city, fund=0, now=None):
        now = now or int(time.time())
        if self.clan_of(owner) or self.clan_by_tag(tag):
            return None
        cur = self.conn.execute(
            "INSERT INTO clans (name, tag, owner, city, fund, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, tag.upper(), owner, city, fund, now),
        )
        clan_id = cur.lastrowid
        self.conn.execute(
            "INSERT INTO clan_members (user_id, clan_id, role, joined_at) "
            "VALUES (?, ?, 'head', ?)",
            (owner, clan_id, now),
        )
        self.conn.commit()
        return clan_id

    def apply_clan(self, clan_id, user_id, now=None):
        now = now or int(time.time())
        if self.clan_of(user_id):
            return None
        old = self.conn.execute(
            "SELECT id FROM clan_apps WHERE clan_id = ? AND user_id = ? AND status = 'new'",
            (clan_id, user_id),
        ).fetchone()
        if old:
            return None
        cur = self.conn.execute(
            "INSERT INTO clan_apps (clan_id, user_id, at) VALUES (?, ?, ?)",
            (clan_id, user_id, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def clan_apps(self, clan_id):
        rows = self.conn.execute(
            "SELECT a.*, p.rp_name, p.xp FROM clan_apps a "
            "LEFT JOIN players p ON p.user_id = a.user_id "
            "WHERE a.clan_id = ? AND a.status = 'new' ORDER BY a.at",
            (clan_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def clan_app_count(self, clan_id):
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM clan_apps WHERE clan_id = ? AND status = 'new'",
            (clan_id,),
        ).fetchone()
        return row["n"] if row else 0

    def join_clan(self, app_id, now=None):
        now = now or int(time.time())
        row = self.conn.execute(
            "SELECT * FROM clan_apps WHERE id = ? AND status = 'new'", (app_id,)
        ).fetchone()
        if not row:
            return None
        if self.clan_of(row["user_id"]):
            self.conn.execute(
                "UPDATE clan_apps SET status = 'declined' WHERE id = ?", (app_id,)
            )
            self.conn.commit()
            return None
        self.conn.execute(
            "INSERT OR REPLACE INTO clan_members (user_id, clan_id, role, joined_at) "
            "VALUES (?, ?, 'member', ?)",
            (row["user_id"], row["clan_id"], now),
        )
        self.conn.execute("UPDATE clan_apps SET status = 'accepted' WHERE id = ?", (app_id,))
        self.conn.execute(
            "UPDATE clans SET points = points + 10 WHERE id = ?", (row["clan_id"],)
        )
        self.conn.commit()
        return row["clan_id"]

    def decline_clan(self, app_id):
        self.conn.execute("UPDATE clan_apps SET status = 'declined' WHERE id = ?", (app_id,))
        self.conn.commit()

    def set_clan_role(self, user_id, role):
        self.conn.execute(
            "UPDATE clan_members SET role = ? WHERE user_id = ?", (role, user_id)
        )
        self.conn.commit()

    def add_clan_fund(self, clan_id, amount):
        self.conn.execute(
            "UPDATE clans SET fund = fund + ? WHERE id = ?", (amount, clan_id)
        )
        self.conn.commit()

    def take_clan_fund(self, clan_id):
        row = self.conn.execute(
            "SELECT fund FROM clans WHERE id = ?", (clan_id,)
        ).fetchone()
        fund = row["fund"] if row else 0
        self.conn.execute("UPDATE clans SET fund = 0 WHERE id = ?", (clan_id,))
        self.conn.commit()
        return fund

    def bump_clan_points(self, clan_id, amount):
        self.conn.execute(
            "UPDATE clans SET points = points + ? WHERE id = ?", (amount, clan_id)
        )
        self.conn.execute(
            "UPDATE clans SET level = 1 + points / 500 WHERE id = ?", (clan_id,)
        )
        self.conn.commit()

    def leave_clan(self, user_id):
        row = self.conn.execute(
            "SELECT * FROM clan_members WHERE user_id = ?", (user_id,)
        ).fetchone()
        if not row:
            return None
        clan_id = row["clan_id"]
        self.conn.execute("DELETE FROM clan_members WHERE user_id = ?", (user_id,))
        if row["role"] == "head":
            nxt = self.conn.execute(
                "SELECT user_id FROM clan_members WHERE clan_id = ? "
                "ORDER BY CASE role WHEN 'deputy' THEN 0 ELSE 1 END, joined_at LIMIT 1",
                (clan_id,),
            ).fetchone()
            if nxt:
                self.conn.execute(
                    "UPDATE clan_members SET role = 'head' WHERE user_id = ?",
                    (nxt["user_id"],),
                )
                self.conn.execute(
                    "UPDATE clans SET owner = ? WHERE id = ?", (nxt["user_id"], clan_id)
                )
            else:
                self.conn.execute("DELETE FROM clans WHERE id = ?", (clan_id,))
                clan_id = None
        self.conn.commit()
        return clan_id

    def kick_clan(self, user_id):
        self.conn.execute("DELETE FROM clan_members WHERE user_id = ?", (user_id,))
        self.conn.commit()

    def clan_top(self, limit=10):
        rows = self.conn.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM clan_members m WHERE m.clan_id = c.id) AS members "
            "FROM clans c ORDER BY c.points DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ----------------------------------------------------------- события --
    def log_event(self, key, city, admin_id, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT INTO events (key, city, admin_id, at) VALUES (?, ?, ?, ?)",
            (key, city, admin_id, now),
        )
        self.conn.commit()

    def last_regular_event(self, now=None):
        now = now or int(time.time())
        row = self.conn.execute(
            "SELECT key, at FROM events ORDER BY at DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        return {"key": row["key"], "at": row["at"], "ago_days": (now - row["at"]) / 86400}

    # ------------------------------------------------------------ жалобы --
    # ------------------------------------------------------------ семья --
    def family_of(self, user_id):
        row = self.conn.execute(
            "SELECT * FROM families WHERE a_user = ? OR b_user = ?",
            (user_id, user_id),
        ).fetchone()
        return dict(row) if row else None

    def partner_of(self, user_id):
        fam = self.family_of(user_id)
        if not fam:
            return None
        return fam["b_user"] if fam["a_user"] == user_id else fam["a_user"]

    def propose(self, from_user, to_user, now=None):
        now = now or int(time.time())
        if self.family_of(from_user) or self.family_of(to_user):
            return None
        if from_user == to_user:
            return None
        cur = self.conn.execute(
            "INSERT INTO proposals (from_user, to_user, at) VALUES (?, ?, ?)",
            (from_user, to_user, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def proposal_for(self, to_user):
        row = self.conn.execute(
            "SELECT * FROM proposals WHERE to_user = ? AND status = 'new' "
            "ORDER BY at DESC", (to_user,),
        ).fetchone()
        return dict(row) if row else None

    def proposal_by_id(self, pid):
        row = self.conn.execute("SELECT * FROM proposals WHERE id = ?", (pid,)).fetchone()
        return dict(row) if row else None

    def accept_proposal(self, pid, now=None):
        now = now or int(time.time())
        prop = self.proposal_by_id(pid)
        if not prop or prop["status"] != "new":
            return None
        a, b = prop["from_user"], prop["to_user"]
        if self.family_of(a) or self.family_of(b):
            return None
        self.conn.execute("UPDATE proposals SET status = 'accepted' WHERE id = ?", (pid,))
        cur = self.conn.execute(
            "INSERT INTO families (a_user, b_user, married_at) VALUES (?, ?, ?)",
            (a, b, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def decline_proposal(self, pid):
        self.conn.execute("UPDATE proposals SET status = 'declined' WHERE id = ?", (pid,))
        self.conn.commit()

    def divorce(self, user_id):
        fam = self.family_of(user_id)
        if not fam:
            return False
        self.conn.execute("DELETE FROM families WHERE id = ?", (fam["id"],))
        self.conn.commit()
        return True

    def add_kid(self, user_id, now=None):
        now = now or int(time.time())
        fam = self.family_of(user_id)
        if not fam:
            return None
        kids = self.conn.execute(
            "UPDATE families SET kids = kids + 1, last_kid = ? WHERE id = ? RETURNING kids",
            (now, fam["id"]),
        ).fetchone()
        self.conn.commit()
        return kids["kids"] if kids else None

    # ---------------------------------------------------- донат-баланс ---
    def set_don_balance(self, user_id, delta, reason="операция", now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT INTO counters (user_id, key, value) VALUES (?, 'don_balance', ?) "
            "ON CONFLICT(user_id, key) DO UPDATE SET value = value + ?",
            (user_id, int(delta), int(delta)),
        )
        self.conn.execute(
            "INSERT INTO don_log (user_id, amount, reason, at) VALUES (?, ?, ?, ?)",
            (user_id, int(delta), reason, now),
        )
        self.conn.commit()
        return self.counter(user_id, "don_balance")

    def don_balance_offset(self, user_id):
        row = self.conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM don_log WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return int(row["s"] or 0)

    def don_log_recent(self, limit=15):
        rows = self.conn.execute(
            "SELECT * FROM don_log ORDER BY at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def backup(self, dest):
        """Копия базы через API SQLite — безопасно на живой базе."""
        target = sqlite3.connect(dest)
        with target:
            self.conn.backup(target)
        target.close()
        return dest

    def create_report(self, reporter, target, text, now=None):
        now = now or int(time.time())
        cur = self.conn.execute(
            "INSERT INTO reports (reporter, target, text, status, at) VALUES (?, ?, ?, 'new', ?)",
            (reporter, target, text, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def new_reports(self):
        rows = self.conn.execute(
            "SELECT * FROM reports WHERE status = 'new' ORDER BY at"
        ).fetchall()
        return [dict(r) for r in rows]

    def close_report(self, report_id):
        self.conn.execute("UPDATE reports SET status = 'closed' WHERE id = ?", (report_id,))
        self.conn.commit()

    # --------------------------------------------------------- инвентарь --
    def inventory_of(self, user_id):
        rows = self.conn.execute(
            "SELECT id, item, at FROM inventory WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def add_item(self, user_id, item, count=1, now=None):
        now = now or int(time.time())
        for _ in range(count):
            self.conn.execute(
                "INSERT INTO inventory (user_id, item, at) VALUES (?, ?, ?)",
                (user_id, item, now),
            )
        self.conn.commit()

    def use_item(self, user_id, position):
        """Удаляет предмет по номеру (1 — первая строка списка)."""
        rows = self.inventory_of(user_id)
        if position < 1 or position > len(rows):
            return None
        row = rows[position - 1]
        self.conn.execute("DELETE FROM inventory WHERE id = ?", (row["id"],))
        self.conn.commit()
        return row["item"]

    # ------------------------------------------------------------ одежда --
    def clothes_of(self, user_id):
        rows = self.conn.execute(
            "SELECT item, slot, worn FROM clothes WHERE user_id = ? ORDER BY at", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def own_clothes(self, user_id, item):
        row = self.conn.execute(
            "SELECT 1 FROM clothes WHERE user_id = ? AND item = ?", (user_id, item)
        ).fetchone()
        return bool(row)

    def add_clothes(self, user_id, item, slot, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT OR IGNORE INTO clothes (user_id, item, slot, worn, at) VALUES (?, ?, ?, 0, ?)",
            (user_id, item, slot, now),
        )
        self.conn.commit()

    def wear_clothes(self, user_id, item, slot):
        self.conn.execute(
            "UPDATE clothes SET worn = 0 WHERE user_id = ? AND slot = ?", (user_id, slot)
        )
        self.conn.execute(
            "UPDATE clothes SET worn = 1 WHERE user_id = ? AND item = ?", (user_id, item)
        )
        self.conn.commit()

    def take_off(self, user_id, item):
        self.conn.execute(
            "UPDATE clothes SET worn = 0 WHERE user_id = ? AND item = ?", (user_id, item)
        )
        self.conn.commit()

    def worn_items(self, user_id):
        rows = self.conn.execute(
            "SELECT item FROM clothes WHERE user_id = ? AND worn = 1", (user_id,)
        ).fetchall()
        return [r["item"] for r in rows]

    # ------------------------------------------------------------ квесты --
    def quest_done(self, user_id, key):
        row = self.conn.execute(
            "SELECT 1 FROM quests WHERE user_id = ? AND key = ?", (user_id, key)
        ).fetchone()
        return bool(row)

    def mark_quest(self, user_id, key, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT OR REPLACE INTO quests (user_id, key, status, at) VALUES (?, ?, 'done', ?)",
            (user_id, key, now),
        )
        self.conn.commit()

    def done_quests(self, user_id):
        rows = self.conn.execute(
            "SELECT key FROM quests WHERE user_id = ?", (user_id,)
        ).fetchall()
        return [r["key"] for r in rows]

    # ----------------------------------------------------------- счётчики --
    def bump(self, user_id, key, amount=1):
        self.conn.execute(
            "INSERT INTO counters (user_id, key, value, at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, key) DO UPDATE SET value = value + excluded.value",
            (user_id, key, amount, int(time.time())),
        )
        self.conn.commit()

    def set_counter(self, user_id, key, value):
        self.conn.execute(
            "INSERT INTO counters (user_id, key, value, at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value, at = excluded.at",
            (user_id, key, int(value), int(time.time())),
        )
        self.conn.commit()

    def counter(self, user_id, key):
        row = self.conn.execute(
            "SELECT value FROM counters WHERE user_id = ? AND key = ?", (user_id, key)
        ).fetchone()
        return row["value"] if row else 0

    # ------------------------------------------------------------- машины --
    # ------------------------------------------------------------- трейд ---
    # ---------------------------------------------------------- аукцион ---
    def auction_open(self):
        rows = self.conn.execute(
            "SELECT * FROM auction WHERE status = 'open' ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]

    def auction_add(self, seller, tag, label, price, now=None):
        now = now or int(time.time())
        cur = self.conn.execute(
            "INSERT INTO auction (seller, tag, label, price, bid, bidder, at) "
            "VALUES (?, ?, ?, ?, ?, NULL, ?)",
            (seller, tag, label, price, price, now))
        self.conn.commit()
        return cur.lastrowid

    def auction_bid(self, aid, bidder, amount):
        self.conn.execute(
            "UPDATE auction SET bid = ?, bidder = ? WHERE id = ? AND status = 'open'",
            (amount, bidder, aid))
        self.conn.commit()

    def auction_get(self, aid):
        row = self.conn.execute("SELECT * FROM auction WHERE id = ?", (aid,)).fetchone()
        return dict(row) if row else None

    def auction_close(self, aid, status):
        self.conn.execute("UPDATE auction SET status = ? WHERE id = ?", (status, aid))
        self.conn.commit()

    def auction_of(self, user_id):
        rows = self.conn.execute(
            "SELECT * FROM auction WHERE seller = ? AND status = 'open'", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    # --------------------------------------------------------- кредиты ----
    def loan_of(self, user_id):
        row = self.conn.execute("SELECT * FROM loans WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    def loan_take(self, user_id, principal, debt, due):
        self.conn.execute(
            "INSERT OR REPLACE INTO loans (user_id, principal, left, due, at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, principal, debt, due, int(time.time())))
        self.conn.commit()

    def loan_pay(self, user_id, amount):
        row = self.conn.execute("SELECT left FROM loans WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            return
        left = max(0, row["left"] - amount)
        if left == 0:
            self.conn.execute("DELETE FROM loans WHERE user_id = ?", (user_id,))
        else:
            self.conn.execute("UPDATE loans SET left = ? WHERE user_id = ?", (left, user_id))
        self.conn.commit()

    def loan_default(self, user_id):
        self.conn.execute("DELETE FROM loans WHERE user_id = ?", (user_id,))
        self.conn.commit()

    # ------------------------------------------------- клановый склад -----
    def chest_of(self, org):
        row = self.conn.execute("SELECT amount FROM clan_chest WHERE org = ?", (org,)).fetchone()
        return row["amount"] if row else 0

    def chest_add(self, org, amount):
        self.conn.execute(
            "INSERT INTO clan_chest (org, amount) VALUES (?, ?) "
            "ON CONFLICT(org) DO UPDATE SET amount = MAX(0, amount + ?)",
            (org, max(0, amount), amount))
        self.conn.commit()

    def org_members(self, org):
        rows = self.conn.execute(
            "SELECT user_id, rank FROM orgs WHERE org = ? ORDER BY at", (org,)).fetchall()
        return [dict(r) for r in rows]

    def org_of(self, user_id):
        row = self.conn.execute(
            "SELECT org, rank FROM orgs WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    # ----------------------------------------------------- достижения -----
    def achievements_of(self, user_id):
        rows = self.conn.execute(
            "SELECT key, at FROM achievements WHERE user_id = ? ORDER BY at", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def add_achievement(self, user_id, key, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT OR IGNORE INTO achievements (user_id, key, at) VALUES (?, ?, ?)",
            (user_id, key, now))
        self.conn.commit()

    def has_achievement(self, user_id, key):
        row = self.conn.execute(
            "SELECT 1 FROM achievements WHERE user_id = ? AND key = ?", (user_id, key)
        ).fetchone()
        return bool(row)

    def sell_car(self, user_id, kind):
        """Убирает машину из гаража вместе со всеми счётчиками."""
        self.conn.execute(
            "DELETE FROM cars WHERE user_id = ? AND kind = ?", (user_id, kind))
        for key in ("fuel_", "wear_", "rust_", "garage_", "tune_", "paint_",
                    "insure_car_"):
            self.conn.execute(
                "DELETE FROM counters WHERE user_id = ? AND key = ?",
                (user_id, key + kind))
        self.conn.commit()

    def move_car(self, src, dst, kind):
        self.conn.execute("DELETE FROM cars WHERE user_id = ? AND kind = ?", (src, kind))
        self.conn.execute(
            "INSERT OR IGNORE INTO cars (user_id, kind, at) VALUES (?, ?, ?)",
            (dst, kind, int(time.time())))
        self.conn.commit()

    def move_clothes(self, src, dst, item):
        row = self.conn.execute(
            "SELECT slot FROM clothes WHERE user_id = ? AND item = ?", (src, item)
        ).fetchone()
        if not row:
            return False
        self.conn.execute("DELETE FROM clothes WHERE user_id = ? AND item = ?", (src, item))
        self.conn.execute(
            "INSERT OR IGNORE INTO clothes (user_id, item, slot, worn, at) "
            "VALUES (?, ?, ?, 0, ?)", (dst, item, row["slot"], int(time.time())))
        self.conn.commit()
        return True

    def move_business(self, src, dst, kind, city=""):
        row = self.conn.execute(
            "SELECT city, bought_at FROM businesses WHERE user_id = ? AND kind = ?",
            (src, kind)).fetchone()
        if not row:
            return False
        self.conn.execute("DELETE FROM businesses WHERE user_id = ? AND kind = ?", (src, kind))
        self.conn.execute(
            "INSERT OR IGNORE INTO businesses (user_id, kind, city, bought_at, last_payout) "
            "VALUES (?, ?, ?, ?, ?)",
            (dst, kind, city or row["city"], row["bought_at"], int(time.time())))
        self.conn.commit()
        return True

    def cars_of(self, user_id):
        rows = self.conn.execute(
            "SELECT kind FROM cars WHERE user_id = ? ORDER BY at", (user_id,)
        ).fetchall()
        return [r["kind"] for r in rows]

    def add_car(self, user_id, kind, now=None):
        now = now or int(time.time())
        self.conn.execute(
            "INSERT OR IGNORE INTO cars (user_id, kind, at) VALUES (?, ?, ?)",
            (user_id, kind, now),
        )
        self.conn.commit()
