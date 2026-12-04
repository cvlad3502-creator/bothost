"""Партнёрская программа: пригласил друга — оба получили 50 000 ₽ и 50 XP.

Ссылка вида https://t.me/<бот>?start=ref<user_id> ловится в /start.
Пригласивший и приглашённый получают подарок один раз — при регистрации
нового игрока. Старые профили приглашение не сдвигают.
"""

from telebot import types

import config
import logic

BONUS_MONEY = 50_000
BONUS_XP = 50
REF_PREFIX = "ref"


def parse_ref(arg):
    """Достаёт id пригласившего из deep-link: ref123456 -> 123456."""
    arg = (arg or "").strip()
    if not arg.lower().startswith(REF_PREFIX):
        return None
    tail = arg[len(REF_PREFIX):]
    return int(tail) if tail.isdigit() else None


def ref_link(username, user_id):
    name = username() if callable(username) else username
    if not name:
        return ""
    name = str(name).lstrip("@")
    return "https://t.me/" + name + "?start=" + REF_PREFIX + str(user_id)


def pay_pair(db, inviter_id, newcomer_id):
    """Начисляет бонус обоим. Возвращает пригласившего или None."""
    inviter = db.get_player(inviter_id)
    if not inviter:
        return None
    db.add_money(inviter_id, BONUS_MONEY, "партнёрка · приглашение")
    db.add_xp(inviter_id, BONUS_XP)
    db.bump(inviter_id, "invited")
    db.add_money(newcomer_id, BONUS_MONEY, "партнёрка · по приглашению")
    db.add_xp(newcomer_id, BONUS_XP)
    return inviter


def register_partners(bot, db, btn, send_or_edit, upd_from, need_player_msg,
                      bot_username_getter=None):

    def me_username():
        if bot_username_getter:
            try:
                name = bot_username_getter()
                if name:
                    return name
            except Exception:
                pass
        return getattr(bot, "username", None) or ""

    @bot.callback_query_handler(func=lambda c: c.data == "partner")
    def cb_partner(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        link = ref_link(me_username(), p["user_id"])
        count = db.invited_count(p["user_id"])
        money = count * BONUS_MONEY
        rows = db.invited_list(p["user_id"], 10)
        who = "\n".join(
            "· " + (r["rp_name"] or "игрок") + " — " + logic.money(BONUS_MONEY)
            for r in rows
        ) or "пока никого. Отправь ссылку другу — начнёте вдвоём."
        text = (
            "🤝 <b>ПАРТНЁРСКАЯ ПРОГРАММА</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "Пригласи друга — <b>каждый</b> получит "
            + logic.money(BONUS_MONEY) + " и +" + str(BONUS_XP) + " XP.\n\n"
            "Твоя ссылка:\n<code>" + link + "</code>\n\n"
            "Приглашено: <b>" + str(count) + "</b> · заработано <b>"
            + logic.money(money) + "</b>\n\n"
            + who
        )
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("📤 Поделиться ссылкой", "partner_share"))
        kb.add(btn("‹ В меню", "menu"))
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)

    @bot.callback_query_handler(func=lambda c: c.data == "partner_share")
    def cb_partner_share(c):
        p = upd_from(c)
        if not p:
            return need_player_msg(c)
        link = ref_link(me_username(), p["user_id"])
        text = (
            "📤 <b>Поделись ссылкой</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "<code>" + link + "</code>\n\n"
            "<i>Скопируй ссылку или отправь другу вручную — "
            "за переход оба получите "
            + logic.money(BONUS_MONEY) + " и +" + str(BONUS_XP) + " XP.</i>"
        )
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(btn("‹ Назад", "partner"))
        send_or_edit(c, text, kb)
        bot.answer_callback_query(c.id)
