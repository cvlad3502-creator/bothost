"""Семья как в мобильных РП: клан с тегом, заявками, казной и доходом."""

import random
import time

from telebot import types

import config
import logic

CREATE_COST = 150_000
MIN_NAME = 3
MAX_NAME = 18
MAX_TAG = 6
MAX_MEMBERS = 20
DEPOSIT_STEP = 50_000
DAILY_RATE = 0.004
LEVEL_STEP = 500


def level_of(clan):
    return max(1, int(clan.get("points", 0)) // LEVEL_STEP + 1)


def next_level_left(clan):
    return LEVEL_STEP - int(clan.get("points", 0)) % LEVEL_STEP


def income_of(clan):
    fund = int(clan.get("fund", 0))
    lvl = level_of(clan)
    return max(int(fund * DAILY_RATE), lvl * 500)


def register_family(bot, db, btn, send_or_edit, upd_from, need_player_msg):

    def role_label(role):
        return {"head": "👑 Глава", "deputy": "🛡 Зам", "member": "👤 Боец"}.get(role, role)

    def head_of(clan):
        return clan["owner"]

    def is_staff(uid, clan):
        return uid == head_of(clan) or db.clan_role(uid) == "deputy"

    def find_player(raw):
        raw = (raw or "").strip().lstrip("@")
        if not raw:
            return None
        if raw.isdigit():
            return db.get_player(int(raw))
        row = db.conn.execute(
            "SELECT * FROM players WHERE lower(username) = lower(?)", (raw,)
        ).fetchone()
        return dict(row) if row else None

    def clan_screen(c, p, notice=None):
        uid = p["user_id"]
        clan = db.clan_of(uid)
        head = (notice + "\n\n") if notice else ""
        kb = types.InlineKeyboardMarkup(row_width=2)
        if not clan:
            body = (head + "👪 <b>СЕМЬЯ</b>\n━━━━━━━━━━━━━━━━━━\n"
                    "Ты пока сам по себе.\n\n"
                    "Семья — это команда: общий тег, казна и ежемесячный доход.\n"
                    "Создание — <b>" + logic.money(CREATE_COST) + "</b>, до "
                    + str(MAX_MEMBERS) + " человек.\n")
            kb.add(btn("✨ Создать семью", "fam_new"))
            kb.add(btn("🔍 Семейные списки", "fam_list"))
            kb.add(btn("📥 Мои заявки", "fam_myapps"))
        else:
            lvl = level_of(clan)
            members = db.clan_members(clan["id"])
            applies = db.clan_app_count(clan["id"])
            body = (head + "👪 <b>СЕМЬЯ «" + clan["name"] + "»</b>\n"
                    "Тег: <b>[" + clan["tag"] + "]</b>\n━━━━━━━━━━━━━━━━━━\n"
                    "⭐ Уровень: <b>" + str(lvl) + "</b> ("
                    + str(clan["points"]) + " / "
                    + str(lvl * LEVEL_STEP) + " очков)\n"
                    "👥 Состав: <b>" + str(len(members)) + " / " + str(MAX_MEMBERS) + "</b>\n"
                    "🏦 Казна: <b>" + logic.money(clan["fund"]) + "</b>\n"
                    "📈 Доход: <b>" + logic.money(income_of(clan)) + "</b> в сутки\n"
                    "📥 Заявок: <b>" + str(applies) + "</b>\n\n"
                    "<i>" + role_label(db.clan_role(uid)) + "</i>")
            kb.add(btn("👥 Состав", "fam_members"))
            kb.add(btn("🏦 Казна", "fam_fund"))
            if applies:
                kb.add(btn("📥 Заявки · " + str(applies), "fam_apps"))
            if is_staff(uid, clan):
                kb.add(btn("✉️ Позвать", "fam_invite"))
            if uid == head_of(clan):
                kb.add(btn("⚙️ Управление", "fam_manage"))
            kb.add(btn("🚪 Выйти", "fam_leave"))
        kb.add(btn("🏆 Топ семей", "fam_top"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "family")
    def cb_family(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan_screen(c, p)

    # ------------------------------------------------------------- создание
    @bot.callback_query_handler(func=lambda c: c.data == "fam_new")
    def cb_new(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        if db.clan_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Ты уже в семье", show_alert=True)
        if p["balance"] < CREATE_COST:
            return bot.answer_callback_query(
                c.id, "Нужно " + logic.money(CREATE_COST), show_alert=True)
        msg = bot.send_message(
            c.message.chat.id,
            "✨ Введи название семьи (" + str(MIN_NAME) + "–" + str(MAX_NAME)
            + " букв). Пример: <code>Восход</code>",
            reply_markup=types.ForceReply(selective=False),
        )
        bot.register_next_step_handler(msg, _name_step, p)
        bot.answer_callback_query(c.id)

    def _name_step(m, p):
        name = (m.text or "").strip()
        if not MIN_NAME <= len(name) <= MAX_NAME:
            return bot.send_message(m.chat.id, "Название — от " + str(MIN_NAME)
                                   + " до " + str(MAX_NAME) + " букв. Попробуй ещё раз.")
        msg = bot.send_message(
            m.chat.id,
            "🔖 Теперь тег — до " + str(MAX_TAG) + " латинских букв, без пробелов.\n"
            "Пример: <code>VOS</code>",
            reply_markup=types.ForceReply(selective=False),
        )
        bot.register_next_step_handler(msg, _tag_step, p, name)

    def _tag_step(m, p, name):
        tag = (m.text or "").strip().lstrip("[").rstrip("]").upper()
        if not tag.isalnum() or not 2 <= len(tag) <= MAX_TAG:
            return bot.send_message(m.chat.id, "Тег — 2–" + str(MAX_TAG)
                                   + " латинских букв или цифр. Попробуй ещё раз.")
        if db.clan_by_tag(tag):
            return bot.send_message(m.chat.id, "Тег занят, придумай другой.")
        cur = db.get_player(p["user_id"])
        if cur["balance"] < CREATE_COST:
            return bot.send_message(m.chat.id, "Не хватает денег на создание.")
        db.add_money(p["user_id"], -CREATE_COST, "создание семьи «" + name + "»")
        clan_id = db.create_clan(p["user_id"], name, tag, p["city"])
        if not clan_id:
            return bot.send_message(m.chat.id, "Не получилось. Попробуй позже.")
        clan_screen(type("C", (), {"id": m.message_id, "message": m,
                                   "data": "family"})(),
                    db.get_player(p["user_id"]),
                    "✨ Семья «" + name + "» создана. Тег [" + tag + "]")

    # --------------------------------------------------------------- списки
    @bot.callback_query_handler(func=lambda c: c.data == "fam_list")
    def cb_list(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rows = db.clan_top(15)
        body = "🔍 <b>Семьи региона</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=2)
        if not rows:
            body += "Семей пока нет — будь первым."
        for r in rows:
            body += ("[" + r["tag"] + "] <b>" + r["name"] + "</b> · ур. "
                     + str(level_of(r)) + " · " + str(r["members"]) + " чел.\n")
            kb.add(btn("[" + r["tag"] + "] " + r["name"], "fam_open:" + str(r["id"])))
        kb.add(btn("‹ Семья", "family"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fam_open:"))
    def cb_open(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        cid = int(c.data.split(":", 1)[1])
        clan = db.clan_by_id(cid)
        if not clan:
            return bot.answer_callback_query(c.id, "Семья распалась", show_alert=True)
        members = db.clan_members(cid)
        body = ("👪 <b>" + clan["name"] + "</b>  [" + clan["tag"] + "]\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "⭐ Уровень: <b>" + str(level_of(clan)) + "</b>\n"
                "👥 Состав: <b>" + str(len(members)) + " / " + str(MAX_MEMBERS) + "</b>\n"
                "🏦 Казна: <b>" + logic.money(clan["fund"]) + "</b>\n"
                "🌍 Город: " + (clan.get("city") or "—") + "\n\n")
        for m in members[:10]:
            body += "• " + role_label(m["role"]) + " " + (
                m.get("rp_name") or str(m["user_id"])) + "\n"
        kb = types.InlineKeyboardMarkup(row_width=2)
        mine = db.clan_of(p["user_id"])
        if not mine and len(members) < MAX_MEMBERS:
            kb.add(btn("📬 Подать заявку", "fam_apply:" + str(cid)))
        kb.add(btn("‹ Семьи", "fam_list"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fam_apply:"))
    def cb_apply(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        cid = int(c.data.split(":", 1)[1])
        clan = db.clan_by_id(cid)
        if not clan:
            return bot.answer_callback_query(c.id, "Семья распалась", show_alert=True)
        if db.clan_of(p["user_id"]):
            return bot.answer_callback_query(c.id, "Ты уже в семье", show_alert=True)
        if db.clan_count(cid) >= MAX_MEMBERS:
            return bot.answer_callback_query(c.id, "Мест нет", show_alert=True)
        if not db.apply_clan(cid, p["user_id"]):
            return bot.answer_callback_query(c.id, "Заявка уже подана", show_alert=True)
        try:
            bot.send_message(clan["owner"], "📬 Заявка в семью от "
                             + p.get("rp_name", str(p["user_id"])))
        except Exception:
            pass
        bot.answer_callback_query(c.id, "Заявка отправлена")
        clan_screen(c, p, "📬 Заявка в семью «" + clan["name"] + "» отправлена.")

    @bot.callback_query_handler(func=lambda c: c.data == "fam_myapps")
    def cb_myapps(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rows = db.conn.execute(
            "SELECT a.*, c.name, c.tag FROM clan_apps a JOIN clans c ON c.id = a.clan_id "
            "WHERE a.user_id = ? AND a.status = 'new'", (p["user_id"],)
        ).fetchall()
        body = "📥 <b>Мои заявки</b>\n━━━━━━━━━━━━━━━━━━\n"
        if not rows:
            body += "Активных заявок нет."
        for r in rows:
            body += "[" + r["tag"] + "] " + r["name"] + " — на рассмотрении\n"
        kb = types.InlineKeyboardMarkup().add(btn("‹ Семья", "family"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    # -------------------------------------------------------------- заявки
    @bot.callback_query_handler(func=lambda c: c.data == "fam_apps")
    def cb_apps(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or not is_staff(p["user_id"], clan):
            return bot.answer_callback_query(c.id, "Только глава и замы", show_alert=True)
        rows = db.clan_apps(clan["id"])
        body = "📥 <b>Заявки в семью</b>\n━━━━━━━━━━━━━━━━━━\n"
        kb = types.InlineKeyboardMarkup(row_width=2)
        if not rows:
            body += "Заявок нет."
        for r in rows:
            body += ("• " + (r.get("rp_name") or str(r["user_id"]))
                     + " · ур. " + str(r.get("level") or 1) + "\n")
            kb.add(btn("✅ " + (r.get("rp_name") or str(r["user_id"])), "fam_acc:" + str(r["id"])))
            kb.add(btn("❌ Отказ", "fam_rej:" + str(r["id"])))
        kb.add(btn("‹ Семья", "family"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fam_acc:"))
    def cb_acc(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or not is_staff(p["user_id"], clan):
            return bot.answer_callback_query(c.id, "Только глава и замы", show_alert=True)
        aid = int(c.data.split(":", 1)[1])
        if db.clan_count(clan["id"]) >= MAX_MEMBERS:
            return bot.answer_callback_query(c.id, "Мест нет", show_alert=True)
        joined = db.join_clan(aid)
        if not joined:
            return bot.answer_callback_query(c.id, "Заявка неактуальна", show_alert=True)
        row = db.conn.execute(
            "SELECT user_id FROM clan_apps WHERE id = ?", (aid,)).fetchone()
        if row:
            try:
                bot.send_message(row["user_id"], "✅ Тебя приняли в семью «"
                                 + clan["name"] + "» [" + clan["tag"] + "]")
            except Exception:
                pass
        clan_screen(c, db.get_player(p["user_id"]), "✅ Участник принят в семью.")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fam_rej:"))
    def cb_rej(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or not is_staff(p["user_id"], clan):
            return bot.answer_callback_query(c.id, "Только глава и замы", show_alert=True)
        db.decline_clan(int(c.data.split(":", 1)[1]))
        clan_screen(c, db.get_player(p["user_id"]), "❌ Заявка отклонена.")

    # ------------------------------------------------------------- приглашение
    @bot.callback_query_handler(func=lambda c: c.data == "fam_invite")
    def cb_invite(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or not is_staff(p["user_id"], clan):
            return bot.answer_callback_query(c.id, "Только глава и замы", show_alert=True)
        msg = bot.send_message(
            c.message.chat.id,
            "✉️ Введи Telegram ID или @username игрока.",
            reply_markup=types.ForceReply(selective=False),
        )
        bot.register_next_step_handler(msg, _invite_step, p)
        bot.answer_callback_query(c.id)

    def _invite_step(m, p):
        target = find_player(m.text)
        clan = db.clan_of(p["user_id"])
        if not target:
            return bot.send_message(m.chat.id, "Не нашёл такого игрока.")
        if target["user_id"] == p["user_id"]:
            return bot.send_message(m.chat.id, "Ты уже в семье.")
        if db.clan_of(target["user_id"]):
            return bot.send_message(m.chat.id, "Этот игрок уже в семье.")
        if db.clan_count(clan["id"]) >= MAX_MEMBERS:
            return bot.send_message(m.chat.id, "Мест в семье нет.")
        app_id = db.apply_clan(clan["id"], target["user_id"])
        if not app_id:
            return bot.send_message(m.chat.id, "Заявка уже есть.")
        bot.send_message(m.chat.id, "✉️ Приглашение отправлено.")
        try:
            bot.send_message(target["user_id"],
                             "✉️ Тебя зовут в семью «" + clan["name"] + "» ["
                             + clan["tag"] + "]")
        except Exception:
            pass

    # -------------------------------------------------------------- состав
    @bot.callback_query_handler(func=lambda c: c.data == "fam_members")
    def cb_members(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan:
            return bot.answer_callback_query(c.id, "Ты не в семье", show_alert=True)
        members = db.clan_members(clan["id"])
        body = ("👥 <b>Состав семьи</b>\n━━━━━━━━━━━━━━━━━━\n"
                + str(len(members)) + " / " + str(MAX_MEMBERS) + "\n\n")
        for m in members:
            body += (role_label(m["role"]) + " <b>" + (m.get("rp_name") or str(m["user_id"]))
                     + "</b> · ур. " + str(m.get("level") or 1) + "\n")
        kb = types.InlineKeyboardMarkup()
        if is_staff(p["user_id"], clan):
            kb.add(btn("⚙️ Управление", "fam_manage"))
        kb.add(btn("‹ Семья", "family"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "fam_manage")
    def cb_manage(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or not is_staff(p["user_id"], clan):
            return bot.answer_callback_query(c.id, "Только глава и замы", show_alert=True)
        members = db.clan_members(clan["id"])
        body = ("⚙️ <b>Управление семьёй</b>\n━━━━━━━━━━━━━━━━━━\n"
                "Выбери участника, чтобы исключить (главу убрать нельзя).\n")
        kb = types.InlineKeyboardMarkup(row_width=2)
        for m in members:
            if m["user_id"] == clan["owner"]:
                continue
            kb.add(btn("🚫 " + (m.get("rp_name") or str(m["user_id"])),
                       "fam_kick:" + str(m["user_id"])))
        if clan["owner"] == p["user_id"]:
            kb.add(btn("🛡 Назначить зама", "fam_deputy"))
        kb.add(btn("‹ Семья", "family"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fam_kick:"))
    def cb_kick(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or not is_staff(p["user_id"], clan):
            return bot.answer_callback_query(c.id, "Только глава и замы", show_alert=True)
        victim = int(c.data.split(":", 1)[1])
        if victim == clan["owner"]:
            return bot.answer_callback_query(c.id, "Главу нельзя исключить", show_alert=True)
        if victim == p["user_id"]:
            return bot.answer_callback_query(c.id, "Себя нельзя", show_alert=True)
        db.kick_clan(victim)
        try:
            bot.send_message(victim, "🚪 Тебя исключили из семьи «" + clan["name"] + "»")
        except Exception:
            pass
        clan_screen(c, db.get_player(p["user_id"]), "🚪 Участник исключён.")

    @bot.callback_query_handler(func=lambda c: c.data == "fam_deputy")
    def cb_deputy(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or clan["owner"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Только глава", show_alert=True)
        members = [m for m in db.clan_members(clan["id"])
                   if m["user_id"] != p["user_id"] and m["role"] != "deputy"]
        if not members:
            return bot.answer_callback_query(c.id, "Некого назначить", show_alert=True)
        kb = types.InlineKeyboardMarkup(row_width=2)
        for m in members:
            kb.add(btn((m.get("rp_name") or str(m["user_id"])),
                       "fam_setdep:" + str(m["user_id"])))
        kb.add(btn("‹ Семья", "family"))
        send_or_edit(c, "🛡 <b>Кому дать роль зама?</b>", kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fam_setdep:"))
    def cb_setdep(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or clan["owner"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Только глава", show_alert=True)
        dep = int(c.data.split(":", 1)[1])
        db.set_clan_role(dep, "deputy")
        try:
            bot.send_message(dep, "🛡 Ты теперь зам главы семьи «" + clan["name"] + "»")
        except Exception:
            pass
        clan_screen(c, db.get_player(p["user_id"]), "🛡 Роль зама выдана.")

    # ---------------------------------------------------------------- казна
    @bot.callback_query_handler(func=lambda c: c.data == "fam_fund")
    def cb_fund(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan:
            return bot.answer_callback_query(c.id, "Ты не в семье", show_alert=True)
        fund = db.conn.execute("SELECT fund, last_take FROM clans WHERE id = ?",
                               (clan["id"],)).fetchone()
        body = ("🏦 <b>Казна семьи</b>\n━━━━━━━━━━━━━━━━━━\n"
                "💰 В казне: <b>" + logic.money(fund["fund"]) + "</b>\n"
                "👤 Твой кэш: <b>" + logic.money(p["balance"]) + "</b>\n"
                "📈 Доход семьи: <b>" + logic.money(income_of(clan)) + "</b> в сутки\n"
                "⭐ Уровень <b>" + str(level_of(clan)) + "</b> · до следующего: "
                + str(next_level_left(clan)) + " очков\n\n"
                "<i>Каждые 24 часа любой участник может забрать накопленный доход.</i>")
        kb = types.InlineKeyboardMarkup(row_width=2)
        for amount in (DEPOSIT_STEP, DEPOSIT_STEP * 4):
            if p["balance"] >= amount:
                kb.add(btn("📥 Внести " + logic.money(amount), "fam_put:" + str(amount)))
        done = int(fund["last_take"] or 0)
        if time.time() - done >= 86_400 and income_of(clan) > 0:
            kb.add(btn("📤 Забрать доход · " + logic.money(income_of(clan)), "fam_collect"))
        elif done:
            left = 86_400 - (time.time() - done)
            kb.add(btn("⏳ Доход через " + logic.human_time(left), "fam_fund"))
        if is_staff(p["user_id"], clan) and fund["fund"] > 0:
            kb.add(btn("📤 Снять 10% казны", "fam_take"))
        kb.add(btn("‹ Семья", "family"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fam_put:"))
    def cb_put(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan:
            return bot.answer_callback_query(c.id, "Ты не в семье", show_alert=True)
        amount = int(c.data.split(":", 1)[1])
        if p["balance"] < amount:
            return bot.answer_callback_query(c.id, "Не хватает денег", show_alert=True)
        db.add_money(p["user_id"], -amount, "вклад в казну семьи")
        db.add_clan_fund(clan["id"], amount)
        db.bump_clan_points(clan["id"], amount // 10_000)
        bot.answer_callback_query(c.id, "Внесено " + logic.money(amount))
        cb_fund(c)

    @bot.callback_query_handler(func=lambda c: c.data == "fam_take")
    def cb_take(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or not is_staff(p["user_id"], clan):
            return bot.answer_callback_query(c.id, "Только глава и замы", show_alert=True)
        take = int(clan["fund"] * 0.1)
        if take <= 0:
            return bot.answer_callback_query(c.id, "Казна пуста", show_alert=True)
        db.add_clan_fund(clan["id"], -take)
        db.add_money(p["user_id"], take, "снятие с казны семьи")
        bot.answer_callback_query(c.id, "Снято " + logic.money(take))
        cb_fund(c)

    @bot.callback_query_handler(func=lambda c: c.data == "fam_collect")
    def cb_collect(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan:
            return bot.answer_callback_query(c.id, "Ты не в семье", show_alert=True)
        row = db.conn.execute("SELECT * FROM clans WHERE id = ?", (clan["id"],)).fetchone()
        if time.time() - int(row["last_take"] or 0) < 86_400:
            return bot.answer_callback_query(c.id, "Доход уже забрали", show_alert=True)
        amount = income_of(dict(row))
        db.add_money(p["user_id"], amount, "доход семьи «" + row["name"] + "»")
        db.conn.execute("UPDATE clans SET last_take = ? WHERE id = ?",
                        (int(time.time()), clan["id"]))
        db.conn.commit()
        bot.answer_callback_query(c.id, "Получено " + logic.money(amount))
        cb_fund(c)

    # ----------------------------------------------------------------- топ
    @bot.callback_query_handler(func=lambda c: c.data == "fam_top")
    def cb_top(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        rows = db.clan_top(10)
        body = "🏆 <b>Топ семей</b>\n━━━━━━━━━━━━━━━━━━\n"
        if not rows:
            body += "Семей пока нет."
        for i, r in enumerate(rows, 1):
            body += (str(i) + ". [" + r["tag"] + "] <b>" + r["name"] + "</b> · ур. "
                     + str(level_of(r)) + " · " + str(r["points"]) + " очк. · "
                     + str(r["members"]) + " чел.\n")
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(btn("🔍 Все семьи", "fam_list"))
        kb.add(btn("‹ Семья", "family"))
        send_or_edit(c, body, kb)
        bot.answer_callback_query(c.id)

    # --------------------------------------------------------------- выход
    @bot.callback_query_handler(func=lambda c: c.data == "fam_leave")
    def cb_leave(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan:
            return bot.answer_callback_query(c.id, "Ты не в семье", show_alert=True)
        if clan["owner"] == p["user_id"]:
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(btn("✅ Да, распустить", "fam_dissolve"),
                   btn("‹ Назад", "family"))
            send_or_edit(c, "👑 Ты глава семьи «" + clan["name"] + "».\n"
                         "Выход распустит семью, казна распределится участникам.",
                         kb)
            return bot.answer_callback_query(c.id)
        db.leave_clan(p["user_id"])
        clan_screen(c, db.get_player(p["user_id"]), "🚪 Ты вышел из семьи.")

    @bot.callback_query_handler(func=lambda c: c.data == "fam_dissolve")
    def cb_dissolve(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        clan = db.clan_of(p["user_id"])
        if not clan or clan["owner"] != p["user_id"]:
            return bot.answer_callback_query(c.id, "Только глава", show_alert=True)
        members = db.clan_members(clan["id"])
        fund = clan["fund"]
        share = fund // max(1, len(members))
        for m in members:
            if share > 0:
                db.add_money(m["user_id"], share, "доля казны семьи")
            if m["user_id"] != p["user_id"]:
                try:
                    bot.send_message(m["user_id"], "💔 Семья «" + clan["name"]
                                     + "» распущена. Доля казны: "
                                     + logic.money(share))
                except Exception:
                    pass
        db.conn.execute("DELETE FROM clan_members WHERE clan_id = ?", (clan["id"],))
        db.conn.execute("DELETE FROM clan_apps WHERE clan_id = ?", (clan["id"],))
        db.conn.execute("DELETE FROM clans WHERE id = ?", (clan["id"],))
        db.conn.commit()
        clan_screen(c, db.get_player(p["user_id"]), "💔 Семья распущена.")
