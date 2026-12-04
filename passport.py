"""Генератор картинки паспорта (как в образце): фото слева, поля справа,
печать, голограмма, новогодняя рамка. Только Pillow, без сети.
"""

import colorsys
import io
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import config
import logic

W, H = 900, 520
MARGIN = 26

# Розово-пергаментная палитра образца
PAPER_TOP = (247, 226, 226)
PAPER_BOTTOM = (232, 205, 205)
INK = (60, 40, 40)
INK_SOFT = (128, 100, 100)
INK_TITLE = (120, 80, 80)
ACCENT = (170, 60, 60)
ROSE = (214, 160, 165)
FROST = (232, 244, 255)

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\georgiab.ttf",
    r"C:\Windows\Fonts\georgia.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]
FONT_CANDIDATES_SERIF = [
    r"C:\Windows\Fonts\georgia.ttf",
    r"C:\Windows\Fonts\times.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]
CACHE = {}


def _font(size, serif=True):
    key = (size, serif)
    if key in CACHE:
        return CACHE[key]
    paths = FONT_CANDIDATES_SERIF if serif else FONT_CANDIDATES
    for p in paths:
        if os.path.exists(p):
            try:
                CACHE[key] = ImageFont.truetype(p, size)
                return CACHE[key]
            except OSError:
                continue
    CACHE[key] = ImageFont.load_default()
    return CACHE[key]


def _vertical_gradient(size, top, bottom):
    w, h = size
    base = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        base.putpixel(
            (0, y),
            tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)),
        )
    return base.resize((w, h))


def _text(draw, xy, text, size, fill=INK, serif=True, anchor="la"):
    draw.text(xy, text, font=_font(size, serif), fill=fill, anchor=anchor)


def _spaced(draw, xy, text, size, fill, spacing=4, serif=True):
    """Текст с разрядкой — как в образце для подписей полей."""
    x, y = xy
    f = _font(size, serif)
    for ch in text:
        draw.text((x, y), ch, font=f, fill=fill)
        x += draw.textlength(ch, font=f) + spacing


def _paper():
    img = _vertical_gradient((W, H), PAPER_TOP, PAPER_BOTTOM)
    # лёгкая «бумажная» зернистость
    noise = Image.effect_noise((W, H), 26).convert("L")
    tint = Image.new("RGB", (W, H), (245, 220, 220))
    img = Image.composite(tint, img, noise.point(lambda v: 255 if v > 232 else 0))
    # пятна пергамента
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(26):
        x = (i * 137) % W
        y = (i * 89) % H
        r = 40 + (i * 17) % 70
        d.ellipse((x - r, y - r, x + r, y + r), fill=(210, 175, 175, 9))
    return img


def _frame(draw):
    # внешняя двойная рамка
    draw.rounded_rectangle(
        (MARGIN, MARGIN, W - MARGIN, H - MARGIN), radius=16,
        outline=(190, 140, 145), width=3,
    )
    draw.rounded_rectangle(
        (MARGIN + 9, MARGIN + 9, W - MARGIN - 9, H - MARGIN - 9), radius=12,
        outline=(214, 170, 175), width=1,
    )
    # уголки-украшения
    for cx, cy, sx, sy in [
        (MARGIN + 16, MARGIN + 16, 1, 1),
        (W - MARGIN - 16, MARGIN + 16, -1, 1),
        (MARGIN + 16, H - MARGIN - 16, 1, -1),
        (W - MARGIN - 16, H - MARGIN - 16, -1, -1),
    ]:
        draw.line((cx, cy, cx + 34 * sx, cy), fill=ACCENT, width=2)
        draw.line((cx, cy, cx, cy + 24 * sy), fill=ACCENT, width=2)


def _ornament(draw, cx, y):
    """Ромбики и линии по центру над заголовком."""
    draw.line((cx - 150, y, cx - 24, y), fill=ROSE, width=1)
    draw.line((cx + 24, y, cx + 150, y), fill=ROSE, width=1)
    for dx in (-22, 0, 22):
        draw.polygon(
            [(cx + dx, y - 5), (cx + dx + 5, y), (cx + dx, y + 5), (cx + dx - 5, y)],
            outline=ROSE,
        )


def _photo_frame(draw, box, letter, clothes=None, person_image=None):
    x0, y0, x1, y1 = box
    draw.rounded_rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), radius=6, fill=(255, 252, 252))
    draw.rounded_rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), radius=6,
                           outline=(196, 150, 155), width=2)
    # силуэт
    bg = _vertical_gradient((x1 - x0, y1 - y0), (243, 232, 233), (219, 200, 202))
    img = Image.new("RGB", (x1 - x0, y1 - y0))
    img.paste(bg, (0, 0))
    if person_image is not None:
        person = Image.open(person_image.person_bytes(clothes or [], y1 - y0)).convert("RGB")
        person = person.resize((x1 - x0, y1 - y0))
        img.paste(person, (0, 0))
        return img
    ph = ImageDraw.Draw(img, "RGBA")
    w, h = img.size
    ph.ellipse((w / 2 - w * 0.20, h * 0.17, w / 2 + w * 0.20, h * 0.17 + w * 0.40),
               fill=(206, 186, 188, 255))
    ph.ellipse((w / 2 - w * 0.44, h * 0.60, w / 2 + w * 0.44, h * 1.25),
               fill=(206, 186, 188, 255))
    # большая буква
    ph.text((w / 2, h / 2 + 8), letter, font=_font(int(h * 0.55), serif=True),
            fill=(255, 255, 255, 90), anchor="mm")
    return img


def _hologram(size, letter):
    """Переливающийся овал-голограмма с буквой."""
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    pix = img.load()
    for y in range(s):
        for x in range(s):
            dx, dy = (x - s / 2) / (s / 2), (y - s / 2) / (s / 2)
            if dx * dx + dy * dy > 1:
                continue
            hue = (math.atan2(dy, dx) / (2 * math.pi) + 0.5 + y / (s * 2)) % 1
            r, g, b = colorsys.hsv_to_rgb(hue, 0.42, 0.99)
            dist = math.hypot(dx, dy)
            alpha = int(150 * (1 - dist ** 3))
            pix[x, y] = (int(r * 255), int(g * 255), int(b * 255), max(0, alpha))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    d = ImageDraw.Draw(img)
    d.ellipse((3, 3, s - 3, s - 3), outline=(255, 255, 255, 200), width=2)
    d.text((s / 2, s / 2 + 2), letter, font=_font(int(s * 0.5), serif=True),
           fill=(255, 255, 255, 235), anchor="mm")
    return img


def _stamp(size=132):
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, s - 2, s - 2), outline=(178, 62, 74, 170), width=3)
    d.ellipse((10, 10, s - 10, s - 10), outline=(178, 62, 74, 120), width=1)
    d.text((s / 2, s / 2 - 12), "ДАЛЬНИЙ", font=_font(13, False), fill=(178, 62, 74, 190), anchor="mm")
    d.text((s / 2, s / 2 + 2), "ВОСТОК", font=_font(13, False), fill=(178, 62, 74, 190), anchor="mm")
    d.line((s * 0.24, s / 2 + 15, s * 0.76, s / 2 + 15), fill=(178, 62, 74, 150), width=1)
    d.text((s / 2, s / 2 + 30), "● ● ●", font=_font(11, False), fill=(178, 62, 74, 170), anchor="mm")
    img = img.rotate(-12, resample=Image.BICUBIC, expand=False)
    return img


def passport_bytes(player, city_label, housing_label, now=None, clothes=None, person_image=None):
    """Собирает PNG паспорта и возвращает bytes."""
    img = _paper()
    draw = ImageDraw.Draw(img)

    name = (player.get("rp_name") or "—").strip()
    parts = name.split()
    surname = parts[0] if parts else "—"
    given = " ".join(parts[1:]) if len(parts) > 1 else "—"
    passport_no = player.get("passport_no") or f"DV-{player['user_id'] % 1_000_000:06d}"
    city_key = player.get("city", config.START_CITY)
    city = config.CITIES.get(city_key, {})
    level, prog, need = logic.level_and_progress(player.get("xp", 0))
    energy = int(player.get("energy", 100))
    letter = (surname or name)[:1].upper()

    # голограммы за контентом
    img.paste(_hologram(210, letter), (W - 285, H - 250), _hologram(210, letter))
    img.paste(_hologram(120, letter), (60, H - 190), _hologram(120, letter))
    draw = ImageDraw.Draw(img)

    # новогодние снежинки
    for i in range(18):
        x = (i * 173 + 40) % (W - 80) + 30
        y = (i * 97 + 24) % (H - 80) + 30
        r = 2 + (i % 3)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 165))

    city_label = city_label
    _text(draw, (W / 2, MARGIN + 26), "★  РЕСПУБЛИКА ДАЛЬНЕГО ВОСТОКА  ★",
          15, ACCENT, anchor="ma")
    _ornament(draw, W // 2, MARGIN + 54)
    _text(draw, (W / 2, MARGIN + 66), "П А С П О Р Т   Г Р А Ж Д А Н И Н А",
          30, INK_TITLE, anchor="ma")
    _ornament(draw, W // 2, MARGIN + 108)
    if config.SEASON == "новогодний":
        _text(draw, (W / 2, MARGIN + 114), "❄   новый год   ❄", 14, ACCENT, anchor="ma")

    # фото
    photo_box = (MARGIN + 46, MARGIN + 140, MARGIN + 246, MARGIN + 390)
    photo = _photo_frame(draw, photo_box, letter, clothes, person_image)
    img.paste(photo, (photo_box[0], photo_box[1]))
    draw = ImageDraw.Draw(img)

    # печать
    stamp = _stamp(140)
    img.paste(stamp, (photo_box[2] - 52, photo_box[3] - 46), stamp)
    draw = ImageDraw.Draw(img)

    # кнопка «фото» под снимком (как в образце: рамка с надписью ФОТО)
    bx0, by0 = photo_box[0] - 2, photo_box[3] + 10
    draw.rounded_rectangle((bx0, by0, bx0 + 120, by0 + 26), radius=5,
                           outline=(196, 150, 155), fill=(255, 250, 250))
    _text(draw, (bx0 + 60, by0 + 13), "ФОТО", 13, INK_SOFT, anchor="mm")

    # поля справа: две колонки
    col1_x = 360
    col2_x = 620
    row0 = MARGIN + 146
    row_h = 62

    fields_left = [
        ("ФАМИЛИЯ", surname),
        ("ИМЯ", given),
        ("ЗДОРОВЬЕ", f"{energy}%"),
        ("КОШЕЛЁК", logic.money(player.get("balance", 0))),
    ]
    fields_right = [
        ("ГОРОД", city.get("name", city_label)),
        ("ПРОФЕССИЯ", config.JOBS.get(player.get("career") or player.get("job") or "", {}).get("name", "Безработный")),
        ("ЖИЛЬЁ", housing_label),
        ("СТАТУС", f"{level} ур. · {prog}/{need} XP"),
    ]

    def field(x, y, label, value, value_size=19):
        draw.line((x - 10, y + 4, x - 10, y + 46), fill=(206, 172, 176), width=2)
        _spaced(draw, (x, y), label, 10, INK_SOFT, spacing=2, serif=False)
        _text(draw, (x, y + 18), value[:26], value_size, INK)

    for i, (label, value) in enumerate(fields_left):
        field(col1_x, row0 + i * row_h, label, value)
    for i, (label, value) in enumerate(fields_right):
        field(col2_x, row0 + i * row_h, label, value,
              19 if len(str(value)) < 22 else 16)

    # нижняя линия с номером и датой
    draw.line((360, H - 108, W - MARGIN - 30, H - 108), fill=(206, 172, 176), width=1)
    _spaced(draw, (360, H - 98), "НОМЕР ПАСПОРТА", 10, INK_SOFT, spacing=2, serif=False)
    _text(draw, (360, H - 80), passport_no, 18, INK)
    _spaced(draw, (620, H - 98), "РЕГИОН", 10, INK_SOFT, spacing=2, serif=False)
    _text(draw, (620, H - 80), city.get("seed", "") or city.get("emoji", "") + " " + city.get("name", ""), 18, INK)

    _frame(draw)
    draw = ImageDraw.Draw(img)

    # новогодняя шапка-снег по верхней кромке
    for i in range(0, W, 9):
        r = 4 + (i * 7) % 6
        draw.ellipse((i, MARGIN - 6 + (i % 3), i + r, MARGIN - 6 + r + (i % 3)),
                     fill=(255, 255, 255, 200))

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf
