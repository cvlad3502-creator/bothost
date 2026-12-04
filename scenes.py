"""Картинки: комнаты жилья, вещи из магазина, аватар персонажа в одежде.

Только Pillow, без сети: всё рисуется из геометрии, так что файлы не нужны.
Каждая функция возвращает PNG в BytesIO — его отправляет bot.send_photo.
"""

import io
import os
import random

from PIL import Image, ImageDraw, ImageFont

import config

W, H = 800, 800

FONTS = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]

_CACHE = {}


def _font(size, bold=False):
    key = (size, bold)
    if key in _CACHE:
        return _CACHE[key]
    paths = FONTS[:2] if bold else FONTS[2:]
    for path in paths:
        if os.path.exists(path):
            try:
                _CACHE[key] = ImageFont.truetype(path, size)
                return _CACHE[key]
            except OSError:
                continue
    _CACHE[key] = ImageFont.load_default()
    return _CACHE[key]


def _shade(color, delta):
    return tuple(max(0, min(255, c + delta)) for c in color)


def _canvas(top, bottom):
    img = Image.new("RGB", (W, H), top)
    draw = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        draw.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))
    return img


def _rounded(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _snow(img, count=120, seed=7):
    draw = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(seed)
    for _ in range(count):
        x, y = rng.randrange(W), rng.randrange(H)
        r = rng.choice((1, 1, 2, 2, 3))
        draw.ellipse([x, y, x + r, y + r], fill=(255, 255, 255, rng.randint(80, 200)))
    return img


def _frame(draw):
    _rounded(draw, (22, 22, W - 22, H - 22), 28, outline=(255, 255, 255), width=5)
    _rounded(draw, (34, 34, W - 34, H - 34), 22, outline=(255, 255, 255), width=1)


def _to_bytes(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


# ------------------------------------------------------------------ жильё --
ROOM = {
    "hostel": {
        "sky": ((28, 38, 62), (58, 74, 110)),
        "wall": (216, 198, 170),
        "floor": (152, 114, 80),
        "items": ["bunks"],
    },
    "studio": {
        "sky": ((20, 34, 62), (86, 122, 170)),
        "wall": (234, 228, 216),
        "floor": (176, 142, 104),
        "items": ["window", "bed", "ring"],
    },
    "apartment": {
        "sky": ((14, 26, 58), (120, 86, 150)),
        "wall": (238, 234, 236),
        "floor": (108, 96, 88),
        "items": ["panorama", "sofa", "tree"],
    },
    "house": {
        "sky": ((12, 24, 50), (74, 60, 110)),
        "wall": (188, 150, 110),
        "floor": (122, 88, 60),
        "items": ["window", "fireplace", "sofa", "tree"],
    },
}


def _window(draw, box, sky):
    top, bottom = sky
    x0, y0, x1, y1 = box
    _rounded(draw, box, 14, fill=(26, 30, 44))
    inner = (x0 + 8, y0 + 8, x1 - 8, y1 - 8)
    height = max(1, inner[3] - inner[1])
    for i in range(height):
        k = i / height
        draw.line([(inner[0], inner[1] + i), (inner[2], inner[1] + i)],
                  fill=tuple(int(top[j] + (bottom[j] - top[j]) * k) for j in range(3)))
    rng = random.Random(3)
    ground = inner[1] + int((inner[3] - inner[1]) * 0.72)
    for _ in range(28):
        sx = rng.randrange(inner[0], inner[2])
        sy = rng.randrange(inner[1], ground)
        r = rng.choice((1, 2, 2))
        draw.ellipse([sx, sy, sx + r, sy + r], fill=(255, 255, 240))
    draw.rectangle([inner[0], ground, inner[2], inner[3]], fill=(226, 236, 250))
    mid = (inner[0] + inner[2]) // 2
    draw.rectangle([mid - 4, inner[1], mid + 4, inner[3]], fill=(30, 34, 48))


def room_image(kind):
    cfg = ROOM.get(kind, ROOM["studio"])
    img = _canvas(cfg["wall"], cfg["wall"])
    draw = ImageDraw.Draw(img)
    floor = cfg["floor"]

    floor_y = int(H * 0.62)
    draw.rectangle([0, floor_y, W, H], fill=floor)
    for x in range(-200, W + 200, 70):
        draw.line([(x, floor_y), (x - 80, H)], fill=_shade(floor, -16), width=2)
    draw.rectangle([0, floor_y - 6, W, floor_y + 2], fill=(250, 250, 250))

    items = cfg["items"]
    if "bunks" in items:
        for bx in (96, 440):
            for by in (250, 430):
                _rounded(draw, (bx, by, bx + 252, by + 132), 12, fill=(96, 72, 54))
                _rounded(draw, (bx + 8, by + 14, bx + 244, by + 112), 10, fill=(226, 226, 236))
                _rounded(draw, (bx + 14, by + 18, bx + 122, by + 50), 10, fill=(248, 248, 252))
        draw.rectangle([356, 250, 372, 566], fill=(70, 54, 40))
        draw.rectangle([240, 566, 404, 580], fill=(70, 54, 40))
    if "window" in items:
        _window(draw, (150, 116, 470, 358), cfg["sky"])
        for i in range(0, 320, 22):
            draw.ellipse([150 + i, 356, 161 + i, 369], fill=(250, 206, 88))
    if "panorama" in items:
        _window(draw, (66, 96, 624, 424), cfg["sky"])
        _rounded(draw, (58, 88, 632, 432), 18, outline=(40, 40, 50), width=8)
    if "bed" in items:
        _rounded(draw, (110, 430, 436, 584), 14, fill=(88, 68, 92))
        _rounded(draw, (120, 438, 426, 472), 12, fill=(248, 246, 250))
    if "sofa" in items:
        _rounded(draw, (330, 464, 726, 664), 28, fill=(70, 96, 132))
        _rounded(draw, (346, 486, 710, 588), 22, fill=(96, 128, 168))
        _rounded(draw, (330, 440, 470, 492), 18, fill=(88, 116, 156))
        _rounded(draw, (588, 440, 726, 492), 18, fill=(88, 116, 156))
    if "fireplace" in items:
        draw.rectangle([86, 300, 300, 662], fill=(96, 78, 68))
        draw.rectangle([118, 386, 270, 630], fill=(38, 30, 28))
        for i, h in enumerate((64, 96, 78)):
            dx = 140 + i * 34
            draw.polygon([(dx, 618), (dx + 20, 618 - h), (dx + 40, 618)], fill=(250, 158, 58))
    if "ring" in items:
        _rounded(draw, (498, 148, 644, 242), 14, fill=(30, 36, 52))
        for i in range(6):
            draw.ellipse([510 + i * 20, 156, 517 + i * 20, 163], fill=(250, 198, 88))
    if "tree" in items:
        draw.polygon([(642, 292), (540, 560), (744, 560)], fill=(28, 102, 72))
        draw.polygon([(642, 396), (558, 604), (726, 604)], fill=(36, 122, 86))
        draw.rectangle([628, 604, 656, 646], fill=(110, 76, 50))
        rng = random.Random(11)
        for _ in range(24):
            bx = rng.randrange(556, 728)
            by = rng.randrange(316, 598)
            draw.ellipse([bx, by, bx + 9, by + 9], fill=(250, 208, 86))

    _snow(img, 90, seed=5)
    _frame(ImageDraw.Draw(img))
    return _to_bytes(img)


# --------------------------------------------------------------- одежда ---
def _slot_color(slot):
    """Цвет по умолчанию, если у вещи он не задан."""
    return {
        "coat": (44, 62, 96),
        "sweater": (110, 54, 58),
        "hat": (86, 62, 44),
        "scarf": (32, 96, 74),
        "mitts": (120, 74, 46),
        "boots": (52, 50, 46),
        "suit": (32, 34, 44),
        "pants": (40, 40, 46),
    }.get(slot, (70, 74, 84))



CLOTHES = {k: {"name": v["name"],
                "color": v.get("color") or _slot_color(v.get("slot")),
                "kind": v.get("kind") or v.get("slot"),
                "accent": v.get("accent")}
           for k, v in config.CLOTHES.items()}

LAYERS = ["boots", "coat", "suit", "sweater", "scarf", "mittens", "hat"]


def _human(draw, cx, top, clothes, scale=1.0):
    """Персонаж по грудь в надетых вещах. scale сжимает рисунок под рамку фото."""
    k = scale

    def wx(v):
        return cx + v * k

    def wy(v):
        return top + v * k

    skin = (232, 196, 168)
    hair = (66, 48, 40)
    worn = [key for key in LAYERS if key in clothes]

    draw.ellipse([wx(-62), wy(0), wx(62), wy(124)], fill=skin)
    draw.chord([wx(-66), wy(-12), wx(66), wy(78)], 180, 360, fill=hair)
    draw.rectangle([wx(-30), wy(106), wx(30), wy(140)], fill=skin)

    for key in worn:
        spec = CLOTHES[key]
        color, kind = spec["color"], spec["kind"]
        if kind == "suit":
            draw.polygon([(wx(-132), wy(148)), (wx(132), wy(148)),
                          (wx(116), wy(500)), (wx(-116), wy(500))], fill=color)
            draw.polygon([(wx(-58), wy(148)), (wx(58), wy(148)), (wx(0), wy(236))],
                         fill=(250, 250, 252))
            draw.polygon([(wx(-24), wy(150)), (wx(24), wy(150)), (wx(0), wy(236))],
                         fill=(150, 30, 44))
        if kind == "coat":
            draw.polygon([(wx(-136), wy(146)), (wx(136), wy(146)),
                          (wx(118), wy(500)), (wx(-118), wy(500))], fill=color)
            draw.rectangle([wx(-9), wy(146), wx(9), wy(500)], fill=_shade(color, -28))
            for y in (240, 320, 400, 478):
                draw.line([(wx(-116), wy(y)), (wx(116), wy(y))],
                          fill=_shade(color, 22), width=max(1, int(4 * k)))
            for sx in (-1, 1):
                draw.ellipse([wx(sx * 128 - 26), wy(168), wx(sx * 128 + 26), wy(440)],
                             fill=_shade(color, 8))
        if kind == "sweater":
            draw.polygon([(wx(-128), wy(150)), (wx(128), wy(150)),
                          (wx(116), wy(420)), (wx(-116), wy(420))], fill=color)
            for sx in (-1, 1):
                draw.ellipse([wx(sx * 120 - 26), wy(168), wx(sx * 120 + 26), wy(400)], fill=color)
            for y in (210, 276, 342):
                draw.polygon([(wx(-56), wy(y + 46)), (wx(-28), wy(y)), (wx(0), wy(y + 46))],
                             fill=(172, 62, 52))
                draw.ellipse([wx(22), wy(y - 4), wx(46), wy(y + 20)], fill=(66, 46, 40))
        if kind == "hat":
            draw.chord([wx(-72), wy(-88), wx(72), wy(34)], 180, 360, fill=color)
            draw.ellipse([wx(-86), wy(-22), wx(86), wy(44)], fill=color)
            draw.rectangle([wx(-78), wy(8), wx(78), wy(34)], fill=_shade(color, -20))
            draw.ellipse([wx(-88), wy(6), wx(-70), wy(24)], fill=(172, 62, 52))
        if kind == "scarf":
            draw.ellipse([wx(-70), wy(114), wx(70), wy(172)], fill=color)
            draw.polygon([(wx(28), wy(156)), (wx(66), wy(156)),
                          (wx(62), wy(340)), (wx(26), wy(318))], fill=color)
            for y in (196, 248, 300):
                draw.polygon([(wx(32), wy(y + 30)), (wx(60), wy(y + 10)), (wx(58), wy(y + 34))],
                             fill=(30, 104, 74))
        if kind == "mitts":
            for sx in (-1, 1):
                draw.ellipse([wx(sx * 136 - 28), wy(402), wx(sx * 136 + 28), wy(464)],
                             fill=color)
        if kind == "boots":
            for sx in (-1, 1):
                draw.rectangle([wx(sx * 48 - 32), wy(470), wx(sx * 48 + 32), wy(560)],
                               fill=color)


def person_bytes(clothes, size):
    """Портрет в одежде для рамки photo_box: по грудь и по пояс, лицо крупно."""
    Wp, Hp = int(size * 0.60), int(size * 1.67)
    big = 1200
    img = Image.new("RGB", (int(Wp / Hp * big), big), (243, 234, 235))
    d = ImageDraw.Draw(img)
    cx = img.size[0] // 2
    k = img.size[0] / 250.0
    top = int(big * 0.03)
    _human(d, cx, top, set(clothes), scale=k)
    img = img.resize((Wp, Hp))
    return _to_bytes(img)


def avatar_image(clothes):
    """Фото для паспорта: персонаж в надетых вещах на фоне города."""
    img = _canvas((30, 40, 66), (108, 96, 130))
    draw = ImageDraw.Draw(img)

    horizon = int(H * 0.52)
    draw.rectangle([0, horizon, W, H], fill=(68, 84, 118))
    rng = random.Random(4)
    for _ in range(26):
        bw = rng.randrange(30, 70)
        bh = rng.randrange(60, 200)
        bx = rng.randrange(0, W - bw)
        draw.rectangle([bx, horizon - bh, bx + bw, horizon], fill=(46, 56, 84))
        for wy in range(horizon - bh + 12, horizon - 10, 24):
            for wx in range(bx + 8, bx + bw - 8, 18):
                if rng.random() > 0.45:
                    draw.rectangle([wx, wy, wx + 8, wy + 10], fill=(252, 208, 120))
    draw.rectangle([0, horizon, W, H], fill=(206, 216, 234))

    _human(draw, W // 2, 210, set(clothes))
    _snow(img, 120, seed=9)
    _frame(draw)
    return _to_bytes(img)


def clothes_image(key):
    """Вещь отдельной картинкой для магазина одежды."""
    spec = CLOTHES[key]
    img = _canvas((246, 248, 253), (222, 230, 244))
    draw = ImageDraw.Draw(img)
    color = spec.get("color") or _slot_color(spec.get("slot"))
    accent = spec.get("accent") or _shade(color, -60)
    kind = spec.get("kind") or spec.get("slot")
    cx, top = W // 2, 200

    if kind in ("coat", "suit"):
        draw.polygon([(cx - 150, top + 70), (cx + 150, top + 70), (cx + 130, top + 480),
                      (cx - 130, top + 480)], fill=color)
        draw.polygon([(cx - 44, top + 70), (cx, top + 150), (cx + 44, top + 70)], fill=(250, 250, 252))
        for sx in (-1, 1):
            draw.ellipse([cx + sx * 160 - 34, top + 80, cx + sx * 160 + 34, top + 300], fill=color)
        if kind == "suit":
            draw.polygon([(cx - 26, top + 72), (cx + 26, top + 72), (cx, top + 170)],
                         fill=(150, 30, 44))
    elif kind == "sweater":
        draw.polygon([(cx - 158, top + 80), (cx + 158, top + 80), (cx + 146, top + 410),
                      (cx - 146, top + 410)], fill=color)
        for sx in (-1, 1):
            draw.ellipse([cx + sx * 150 - 38, top + 90, cx + sx * 150 + 38, top + 300], fill=color)
        for y in (180, 250, 320):
            draw.polygon([(cx - 60, y + 50), (cx - 30, y), (cx, y + 50)], fill=(172, 62, 52))
            draw.ellipse([cx + 20, y - 4, cx + 44, y + 20], fill=(66, 46, 40))
    elif kind == "hat":
        draw.ellipse([cx - 192, top + 130, cx + 192, top + 252], fill=color)
        draw.chord([cx - 150, top - 20, cx + 150, top + 240], 180, 360, fill=color)
        draw.rectangle([cx - 154, top + 128, cx + 154, top + 178], fill=_shade(color, -20))
    elif kind == "scarf":
        for i, y in enumerate((top + 41, top + 91, top + 141)):
            draw.rounded_rectangle([cx - 220, y, cx + 220, y + 40], 18,
                                   fill=_shade(color, i * 12))
            for dx in range(-208, 200, 60):
                draw.polygon([(cx + dx, y + 40), (cx + dx + 24, y + 8), (cx + dx + 48, y + 40)],
                             fill=(30, 104, 74))
    elif kind == "mitts":
        for sx in (-1, 1):
            mx = cx + sx * 150
            draw.ellipse([mx - 92, top + 110, mx + 92, top + 352], fill=color)
            thumb = mx + (46 if sx > 0 else -46)
            draw.ellipse([thumb - 44, top + 150, thumb + 44, top + 262], fill=_shade(color, 18))
    elif kind == "tee":
        draw.polygon([(cx - 150, top + 90), (cx - 60, top + 40), (cx + 60, top + 40),
                      (cx + 150, top + 90), (cx + 128, top + 150), (cx + 96, top + 132),
                      (cx + 96, top + 430), (cx - 96, top + 430), (cx - 96, top + 132),
                      (cx - 128, top + 150)], fill=color)
        draw.chord([cx - 62, top + 20, cx + 62, top + 84], 0, 180, fill=_shade(color, -28))
    elif kind in ("hoodie", "sweater"):
        draw.polygon([(cx - 158, top + 90), (cx + 158, top + 90), (cx + 146, top + 430),
                      (cx - 146, top + 430)], fill=color)
        for sx in (-1, 1):
            draw.ellipse([cx + sx * 152 - 36, top + 100, cx + sx * 152 + 36, top + 320],
                         fill=_shade(color, -8))
        if kind == "hoodie":
            draw.chord([cx - 110, top + 8, cx + 110, top + 150], 180, 360,
                       fill=_shade(color, -18))
            draw.rounded_rectangle([cx - 92, top + 300, cx + 92, top + 372], 22,
                                   fill=_shade(color, -24))
            for sx in (-1, 1):
                draw.line([(cx + sx * 26, top + 330), (cx + sx * 26, top + 420)],
                          fill=(240, 240, 244), width=6)
        else:
            for y in (200, 260, 320):
                draw.polygon([(cx - 40, y + 40), (cx - 14, y), (cx + 12, y + 40)],
                             fill=accent)
    elif kind == "pants":
        for sx in (-1, 1):
            px = cx + sx * 62
            draw.rounded_rectangle([px - 60, top + 40, px + 60, top + 470], 16, fill=color)
        draw.rectangle([cx - 124, top + 24, cx + 124, top + 96], fill=_shade(color, -14))
        draw.line([(cx, top + 96), (cx, top + 470)], fill=_shade(color, -22), width=5)
    elif kind == "sneakers":
        for sx in (-1, 1):
            bx = cx + sx * 150
            draw.rounded_rectangle([bx - 118, top + 190, bx + 118, top + 316], 34, fill=color)
            draw.rounded_rectangle([min(bx - 132, bx + 132), top + 300,
                                    max(bx - 132, bx + 132), top + 348], 20, fill=accent)
            draw.line([(bx - 60, top + 214), (bx - 6, top + 268)], fill=accent, width=9)
            draw.line([(bx + 6, top + 214), (bx + 60, top + 268)], fill=accent, width=9)
    elif kind == "boots":
        for sx in (-1, 1):
            bx = cx + sx * 150
            draw.rectangle([bx - 82, top, bx + 82, top + 300], fill=color)
            toe = bx + (140 if sx > 0 else -140)
            draw.rectangle([min(bx - 82, toe), top + 262, max(bx + 82, toe), top + 336],
                           fill=(38, 40, 48))

    _snow(img, 60, seed=13)
    _frame(draw)
    return _to_bytes(img)

def shop_image(key, w=900, h=560):
    """Витрина магазина: фасад, вывеска и большая эмблема. Рисуется геометрией."""
    import config

    palettes = {
        "car": ((24, 28, 40), (74, 86, 112)),
        "car_low": ((150, 52, 52), (108, 60, 60)),
        "car_mid": ((36, 52, 80), (70, 96, 130)),
        "clothes": ((44, 34, 62), (128, 96, 136)),
        "fuel": ((238, 244, 250), (196, 214, 234)),
        "food": ((252, 234, 214), (232, 176, 112)),
        "market": ((228, 244, 232), (140, 200, 162)),
        "plane": ((20, 34, 62), (96, 140, 196)),
        "heli": ((30, 38, 54), (110, 132, 156)),
        "boat": ((16, 42, 72), (52, 124, 176)),
        "goods": ((244, 244, 248), (204, 210, 224)),
    }
    kind = config.SHOPINFO.get(key, {}).get("art", "goods")
    top, bottom = palettes.get(key) or palettes.get(kind) or palettes["goods"]
    img = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))

    # пол и навес
    d.rectangle([0, int(h * 0.80), w, h], fill=(38, 34, 40))
    d.rectangle([0, int(h * 0.80), w, int(h * 0.815)], fill=(250, 210, 120))

    # большая эмблема в круге
    cx, cy = w // 2, int(h * 0.44)
    r = int(h * 0.26)
    d.ellipse([cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6], fill=(248, 244, 238))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(32, 30, 38))
    ic = config.SHOPINFO.get(key, {}).get("emoji", "\U0001F6D2")
    try:
        f = ImageFont.truetype(r"C:\Windows\Fonts\seguiemj.ttf", int(r * 1.00))
        d.text((cx, cy), ic, font=f, anchor="mm")
    except Exception:
        d.text((cx, cy), config.SHOPINFO.get(key, {}).get("short", "?")[:10],
               font=_font(int(r * 0.5), True), fill=(240, 240, 245), anchor="mm")

    # гирлянда по верху
    for i in range(0, w, 40):
        d.ellipse([i - 4, 18, i + 4, 26], fill=(250, 220, 130))
    _frame(d)
    return _to_bytes(img)


CAR_PALETTE = {
    "car_low": ((150, 46, 52), (96, 98, 108), (62, 108, 74), (170, 140, 60), (46, 84, 140), (120, 120, 124)),
    "car_mid": ((28, 30, 34), (176, 178, 184), (40, 62, 110), (96, 34, 40), (60, 62, 66), (140, 150, 160)),
    "car": ((22, 22, 26), (200, 200, 206), (120, 18, 22), (40, 70, 120), (86, 70, 40), (160, 140, 90)),
}


def car_image(key, salon="car_mid"):
    """Кадр машины для карточки: шоурум, подсветка, сама машина в профиль."""
    import config

    w, h = 900, 560
    pal = CAR_PALETTE.get(salon, CAR_PALETTE["car_mid"])
    body = pal[sum(ord(c) for c in key) % len(pal)]

    # стены шоурума
    img = Image.new("RGB", (w, h), (30, 32, 40))
    d = ImageDraw.Draw(img)
    for y in range(int(h * 0.70)):
        k = y / (h * 0.70)
        d.line([(0, y), (w, y)], fill=(int(30 + 26 * k), int(32 + 28 * k), int(40 + 34 * k)))
    d.rectangle([0, int(h * 0.70), w, h], fill=(214, 214, 220))
    d.rectangle([0, int(h * 0.70), w, int(h * 0.715)], fill=(246, 246, 250))

    # витринные окна и подвесные лампы
    for wx in (60, 330, 600, 870):
        d.rectangle([wx - 60, 40, wx + 60, 240], fill=(96, 116, 150))
        d.rectangle([wx - 52, 48, wx + 52, 232], fill=(130, 160, 196))
    for lx in (180, 450, 720):
        d.line([(lx, 0), (lx, 70)], fill=(200, 200, 210), width=3)
        d.ellipse([lx - 26, 66, lx + 26, 92], fill=(255, 244, 200))
        d.ellipse([lx - 70, 96, lx + 70, 210], fill=(255, 248, 225))

    # машина
    x0, x1 = 110, w - 110
    roof_y = int(h * 0.30)
    belt = int(h * 0.50)
    wheel_y = int(h * 0.70)
    d.rounded_rectangle([x0, belt, x1, wheel_y], radius=34, fill=body)
    d.polygon([(x0 + 150, belt + 4), (x0 + 250, roof_y), (x1 - 330, roof_y), (x1 - 180, belt + 4)],
              fill=body)
    glass = (168, 196, 220)
    d.polygon([(x0 + 172, belt - 6), (x0 + 262, roof_y + 12), (x1 - 340, roof_y + 12), (x1 - 200, belt - 6)],
              fill=glass)
    d.line([(x0 + 330, belt - 4), (x0 + 300, roof_y + 10)], fill=_shade(body, -26), width=7)
    d.rounded_rectangle([x0 + 20, belt + 26, x0 + 74, belt + 58], radius=10, fill=_shade(body, 40))
    d.rounded_rectangle([x1 - 82, belt + 26, x1 - 28, belt + 58], radius=10, fill=_shade(body, 40))
    d.ellipse([x1 - 118, belt + 20, x1 - 62, belt + 54], fill=(255, 240, 170))
    for cx in (x0 + 210, x1 - 210):
        d.ellipse([cx - 74, wheel_y - 74, cx + 74, wheel_y + 74], fill=(28, 28, 32))
        d.ellipse([cx - 38, wheel_y - 38, cx + 38, wheel_y + 38], fill=(170, 172, 180))
    # отражение на полу
    d.ellipse([x0 + 60, wheel_y + 62, x1 - 60, wheel_y + 92], fill=(190, 192, 200))

    # подпись салона на картинке
    label = config.SHOPINFO.get(salon, {}).get("short", "")
    if label:
        d.text((34, h - 52), label.upper(), font=_font(30, True), fill=(250, 250, 252))
    _frame(d)
    return _to_bytes(img)


def product_image(gkey, emoji="🛍"):
    """Карточка товара: фон и большой символ."""
    w, h = 900, 520
    img = Image.new("RGB", (w, h), (246, 244, 240))
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / h
        d.line([(0, y), (w, y)], fill=(int(250 - 20 * k), int(248 - 18 * k), int(244 - 16 * k)))
    cx, cy, r = w // 2, int(h * 0.5), int(h * 0.30)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255), outline=(226, 220, 214), width=4)
    try:
        f = ImageFont.truetype(r"C:\Windows\Fonts\seguiemj.ttf", int(r * 1.05))
        d.text((cx, cy), emoji, font=f, anchor="mm")
    except Exception:
        d.text((cx, cy), "?", font=_font(80, True), fill=(60, 60, 70), anchor="mm")
    _frame(d)
    return _to_bytes(img)
