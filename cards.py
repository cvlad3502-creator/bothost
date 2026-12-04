"""Картинки-карточки экранов: город, работа, сезон, бизнес.

Каждая карточка — горизонтальное фото-подобие (градиентное небо,
силуэты построек, снег/огоньки), нарисованное Pillow в памяти.
Нужна, чтобы геймплей не выглядел как один и тот же чат текста.
"""

import functools
import io
import math
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config

W, H = 1000, 420
CACHE = {}

FONT_PATHS = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\georgiab.ttf",
]


def _font(size):
    if ("f", size) in CACHE:
        return CACHE[("f", size)]
    for p in FONT_PATHS:
        try:
            CACHE[("f", size)] = ImageFont.truetype(p, size)
            return CACHE[("f", size)]
        except OSError:
            continue
    CACHE[("f", size)] = ImageFont.load_default()
    return CACHE[("f", size)]


PALETTES = {
    "khabarovsk": ((14, 22, 44), (58, 44, 88), (255, 176, 96)),
    "komsomolsk": ((18, 26, 36), (44, 58, 78), (240, 150, 70)),
    "vladivostok": ((10, 20, 40), (30, 70, 120), (120, 200, 235)),
    "blagoveshchensk": ((24, 18, 34), (86, 48, 74), (255, 140, 120)),
    "yakutsk": ((8, 16, 34), (34, 74, 120), (200, 240, 255)),
    "magadan": ((16, 20, 30), (56, 62, 84), (210, 220, 240)),
    "birobidzhan": ((14, 30, 24), (38, 76, 52), (150, 220, 160)),
    "nakhodka": ((12, 24, 38), (36, 74, 108), (190, 225, 245)),
    "ussuriysk": ((30, 24, 16), (92, 70, 40), (255, 200, 120)),
    "arkhangelsk": ((20, 22, 26), (66, 70, 78), (200, 205, 215)),
    "kamchatka": ((26, 14, 20), (96, 46, 40), (255, 120, 70)),
    "yuzhno": ((10, 28, 30), (30, 84, 88), (140, 230, 220)),
}
DEFAULT = ((16, 20, 34), (52, 62, 96), (170, 200, 240))


def _grad(top, bottom):
    base = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / (H - 1)
        base.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return base.resize((W, H))


def _skyline(img, seed, glow, snow=True):
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img, "RGBA")
    x = 0
    while x < W:
        w = rnd.randint(40, 110)
        h = rnd.randint(90, 230)
        y = H - h
        d.rectangle([x, y, x + w, H], fill=(8, 10, 18, 235))
        for wy in range(y + 14, H - 12, 26):
            for wx in range(x + 10, x + w - 12, 20):
                if rnd.random() < 0.45:
                    d.rectangle([wx, wy, wx + 7, wy + 10],
                                fill=(glow[0], glow[1], glow[2], rnd.randint(90, 220)))
        x += w + rnd.randint(6, 22)
    if snow:
        for _ in range(240):
            px, py = rnd.randint(0, W), rnd.randint(0, H)
            r = rnd.choice([1, 1, 2, 3])
            d.ellipse([px, py, px + r, py + r], fill=(255, 255, 255, rnd.randint(70, 190)))


def _vignette(img):
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([-W * 0.15, -H * 0.4, W * 1.15, H * 1.4], fill=255)
    dark = Image.new("RGB", (W, H), (0, 0, 0))
    return Image.composite(img, Image.blend(img, dark, 0.55), mask)


@functools.lru_cache(maxsize=32)
def city_card(city_key, title, line1, line2=""):
    pal = PALETTES.get(city_key, DEFAULT)
    img = _grad(pal[0], pal[1]).convert("RGB")
    _skyline(img, sum(map(ord, city_key)), pal[2])
    img = _vignette(img)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([26, 22, W - 26, H - 22], radius=18, outline=(255, 255, 255, 90), width=2)
    d.text((48, 44), title[:40], font=_font(52), fill=(255, 255, 255))
    d.text((50, 112), line1[:52], font=_font(30), fill=(240, 232, 220))
    if line2:
        d.text((50, 152), line2[:52], font=_font(26), fill=(210, 200, 190))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


@functools.lru_cache(maxsize=32)
def job_card(emoji, name, pay, city, level, moscow=False):
    pal = PALETTES.get(city, DEFAULT)
    img = _grad((18, 14, 26), pal[1]).convert("RGB")
    _skyline(img, sum(map(ord, name)), pal[2], snow=False)
    img = _vignette(img)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([26, 22, W - 26, H - 22], radius=18, outline=(255, 255, 255, 90), width=2)
    d.text((48, 40), emoji, font=_font(64), fill=(255, 255, 255))
    d.text((132, 48), name[:30], font=_font(44), fill=(255, 255, 255))
    d.text((50, 148), f"Смена: {pay} ₽   ·   ур. {level}", font=_font(32), fill=(255, 220, 160))
    d.text((50, 196), config.CITIES.get(city, {}).get("name", city), font=_font(26),
           fill=(220, 215, 210))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


@functools.lru_cache(maxsize=8)
def season_card(title, subtitle, emoji="🎄"):
    img = _grad((18, 10, 26), (72, 26, 48)).convert("RGB")
    _skyline(img, 4242, (255, 210, 120))
    img = _vignette(img)
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(18):
        pass
    d.rounded_rectangle([26, 22, W - 26, H - 22], radius=18, outline=(255, 200, 120, 110), width=2)
    d.text((48, 44), emoji + "  " + title[:30], font=_font(48), fill=(255, 230, 180))
    d.text((50, 112), subtitle[:56], font=_font(28), fill=(240, 220, 220))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


def preview(path):
    img = Image.open(path)
    return img.size


if __name__ == "__main__":
    for name, f in [
        ("_card_city.png", lambda: city_card("khabarovsk", "Хабаровск", "Столица Дальнего Востока", "−14°C · снег")),
        ("_card_job.png", lambda: job_card("🏪", "Продавец в киоске", 700, "khabarovsk", 1)),
        ("_card_season.png", lambda: season_card("Новый год на Амуре", "Событие до 7 января")),
    ]:
        data = f()
        open(name, "wb").write(data.getvalue())
        print(name, preview(name))
