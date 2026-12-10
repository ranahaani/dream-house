"""Textures drawn in code: two Persian-style rugs and two calligraphy panels.

Writes house/tex/rug_red.jpg, rug_blue.jpg, callig_mashallah.jpg, callig_bismillah.jpg.
Run: .venv/bin/python house/gen_textures.py
"""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "tex")
os.makedirs(OUT, exist_ok=True)


def rosette(d, cx, cy, r, petals, c_out, c_in, c_dot):
    for k in range(petals):
        a = 2 * math.pi * k / petals
        px, py = cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a)
        d.ellipse((px - r * 0.42, py - r * 0.42, px + r * 0.42, py + r * 0.42), fill=c_out)
    d.ellipse((cx - r * 0.5, cy - r * 0.5, cx + r * 0.5, cy + r * 0.5), fill=c_in)
    d.ellipse((cx - r * 0.18, cy - r * 0.18, cx + r * 0.18, cy + r * 0.18), fill=c_dot)


def diamond(d, cx, cy, rx, ry, fill):
    d.polygon([(cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)], fill=fill)


def rug(name, field, border, accent, cream, gold, seed):
    rng = random.Random(seed)
    W, H = 2400, 1700
    im = Image.new("RGB", (W, H), field)
    d = ImageDraw.Draw(im)
    b = 150
    for i in range(b + 70, W - b - 40, 110):  # field lattice of small diamonds and flowers
        for j in range(b + 70, H - b - 40, 110):
            jj = j + (55 if ((i - b) // 110) % 2 else 0)
            if jj > H - b - 50:
                continue
            diamond(d, i, jj, 26, 34, accent)
            rosette(d, i, jj, 16, 6, gold, cream, accent)
    cx, cy = W / 2, H / 2  # the central medallion
    for rx, ry, col in ((560, 430, cream), (520, 395, border), (470, 355, accent), (400, 300, gold),
                        (350, 262, border), (250, 190, accent), (150, 115, cream)):
        diamond(d, cx, cy, rx, ry, col)
    for k in range(16):
        a = 2 * math.pi * k / 16
        rosette(d, cx + 300 * math.cos(a), cy + 225 * math.sin(a), 30, 8, cream, gold, border)
    rosette(d, cx, cy, 80, 12, gold, border, cream)
    for sx in (-1, 1):  # corner spandrels, cut off by the border drawn over them
        for sy in (-1, 1):
            x0, y0 = (b if sx < 0 else W - b), (b if sy < 0 else H - b)
            d.ellipse((x0 - 300, y0 - 240, x0 + 300, y0 + 240), fill=accent)
            d.ellipse((x0 - 250, y0 - 195, x0 + 250, y0 + 195), fill=border)
            rosette(d, x0 - sx * 110, y0 - sy * 90, 44, 10, gold, cream, accent)
    for r_ in ((0, 0, W, b), (0, H - b, W, H), (0, 0, b, H), (W - b, 0, W, H)):
        d.rectangle(r_, fill=border)
    d.rectangle((b * 0.25, b * 0.25, W - b * 0.25, H - b * 0.25), outline=cream, width=10)
    for i in range(int(b * 1.0), W - int(b * 0.9), 90):  # border vine of rosettes
        rosette(d, i, b * 0.62, 34, 8, accent, gold, cream)
        rosette(d, i, H - b * 0.62, 34, 8, accent, gold, cream)
    for j in range(int(b * 1.0), H - int(b * 0.9), 90):
        rosette(d, b * 0.62, j, 34, 8, accent, gold, cream)
        rosette(d, W - b * 0.62, j, 34, 8, accent, gold, cream)
    d.rectangle((b, b, W - b, H - b), outline=cream, width=8)
    d.rectangle((b + 22, b + 22, W - b - 22, H - b - 22), outline=gold, width=5)
    im = im.filter(ImageFilter.GaussianBlur(1.6))
    px = im.load()  # wool: per-knot noise
    for y in range(0, H, 2):
        for x in range(0, W, 2):
            n = rng.randint(-14, 10)
            r, g, bb = px[x, y]
            px[x, y] = (max(0, r + n), max(0, g + n), max(0, bb + n))
    im.save(os.path.join(OUT, name), quality=92)


rug("rug_red.jpg", field=(122, 22, 30), border=(28, 32, 64), accent=(170, 60, 40), cream=(226, 205, 168), gold=(196, 150, 70), seed=3)
rug("rug_blue.jpg", field=(214, 196, 160), border=(32, 46, 86), accent=(80, 98, 140), cream=(240, 228, 204), gold=(176, 120, 64), seed=5)

# an Arabic font for the calligraphy panels: macOS ships DecoType Naskh; elsewhere set DREAM_HOUSE_ARABIC_FONT to a .ttf
# (Amiri, SIL Open Font License, works well). Without one the calligraphy textures are skipped.
NASKH = next((f for f in (os.environ.get("DREAM_HOUSE_ARABIC_FONT", ""), "/System/Library/Fonts/Supplemental/DecoTypeNaskh.ttc",
                          os.path.join(HERE, "fonts", "Amiri-Regular.ttf")) if f and os.path.exists(f)), None)


def callig(name, text, size, bg, ink, W=1600, H=900):
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    d.rectangle((30, 30, W - 30, H - 30), outline=ink, width=6)
    d.rectangle((52, 52, W - 52, H - 52), outline=ink, width=2)
    f = ImageFont.truetype(NASKH, size, layout_engine=ImageFont.Layout.RAQM)
    bb = d.textbbox((0, 0), text, font=f, direction="rtl", language="ar")
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((W - tw) / 2 - bb[0], (H - th) / 2 - bb[1]), text, font=f, fill=ink, direction="rtl", language="ar")
    im.save(os.path.join(OUT, name), quality=94)


if NASKH:
    callig("callig_mashallah.jpg", "ما شاء الله", 330, bg=(18, 52, 40), ink=(214, 172, 92))
    callig("callig_bismillah.jpg", "بسم الله الرحمن الرحيم", 250, bg=(14, 14, 16), ink=(214, 172, 92), W=2000, H=700)
print("textures in", OUT)



def grey_marble(name="floor_grey_marble.jpg", period_m=2.4, tile_m=0.6, px=2048, seed=11):
    """Grey marble with streaky veins (direction alternating tile to tile) and short black inlay bars on the joints."""
    import numpy as np
    rng = np.random.default_rng(seed)
    ppm = px / period_m
    t = int(round(tile_m * ppm))
    n = int(round(period_m / tile_m))

    def smooth(res, size):
        a = rng.random((res, res)).astype(np.float32)
        return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((size, size), Image.BICUBIC), np.float32) / 255

    img = np.zeros((px, px, 3), np.float32)
    yy, xx = np.mgrid[0:t, 0:t].astype(np.float32) / t
    for i in range(n):
        for j in range(n):
            ang = np.radians(35 if (i + j) % 2 else -35) + rng.normal(0, 0.12)
            u = xx * np.cos(ang) + yy * np.sin(ang)
            warp = smooth(5, t) * 2.2 + smooth(12, t) * 0.6
            streak = np.sin(2 * np.pi * (u * rng.uniform(1.6, 2.6)) + warp)
            fine = np.sin(2 * np.pi * (u * rng.uniform(9, 13)) + warp * 2.2)
            light = np.clip(streak, 0, 1) ** 10 * 0.11 + np.clip(fine, 0, 1) ** 18 * 0.04
            dark = np.clip(-streak, 0, 1) ** 4 * 0.05
            cloud = smooth(4, t) * 0.12
            v = 0.5 + light - dark + cloud - 0.06 + rng.normal(0, 0.02)
            tile = np.stack([v * 0.93, v * 0.97, v * 1.03], -1)
            img[j * t:(j + 1) * t, i * t:(i + 1) * t] = tile
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for k in range(n + 1):
        d.line([(k * t, 0), (k * t, px)], fill=(62, 66, 72), width=2)
        d.line([(0, k * t), (px, k * t)], fill=(62, 66, 72), width=2)
    bl, bw = int(0.16 * ppm), int(0.035 * ppm)
    for i in range(n):
        for j in range(n):
            if (i + j) % 2 == 0:
                cx, cy = i * t + t // 2, j * t
                d.rectangle((cx - bl // 2, cy - bw // 2, cx + bl // 2, cy + bw // 2), fill=(18, 18, 20))
            else:
                cx, cy = i * t, j * t + t // 2
                d.rectangle((cx - bw // 2, cy - bl // 2, cx + bw // 2, cy + bl // 2), fill=(18, 18, 20))
    im.save(os.path.join(OUT, name), quality=93)


def greek_key(name="greek_key.jpg", px=512):
    """One square repeat of a black-and-grey meander for the floor borders."""
    im = Image.new("RGB", (px, px), (16, 16, 18))
    d = ImageDraw.Draw(im)
    u = px / 8
    ink = (150, 154, 160)
    w = int(u * 0.75)
    pts = [(1, 7), (1, 1), (7, 1), (7, 5), (3, 5), (3, 3), (5, 3)]
    d.line([(x * u, y * u) for x, y in pts], fill=ink, width=w, joint="curve")
    d.line([(1 * u, 7 * u), (8 * u, 7 * u)], fill=ink, width=w)
    d.line([(0, 7 * u), (1 * u, 7 * u)], fill=ink, width=w)
    im.save(os.path.join(OUT, name), quality=94)


def white_marble(name="white_marble_slab.jpg", px=2048, seed=5):
    """White slab marble with long grey veins, for the gloss wardrobe fronts ."""
    import numpy as np
    rng = np.random.default_rng(seed)

    def smooth(res):
        a = rng.random((res, res)).astype(np.float32)
        return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((px, px), Image.BICUBIC), np.float32) / 255

    yy, xx = np.mgrid[0:px, 0:px].astype(np.float32) / px
    v = 0.93 + smooth(6) * 0.04
    for ang, f, w, a in ((62, 1.3, 0.035, 0.42), (70, 2.1, 0.02, 0.3), (-35, 3.0, 0.012, 0.18), (55, 6.5, 0.008, 0.12)):
        r = np.radians(ang + rng.normal(0, 4))
        u = xx * np.cos(r) + yy * np.sin(r) + smooth(4) * 0.35 + smooth(14) * 0.06
        s_ = np.sin(2 * np.pi * u * f)
        v -= np.exp(-(s_ / w) ** 2) * a * (0.5 + smooth(5))
    v = np.clip(v, 0, 1)
    im = np.stack([v * 0.99, v * 0.99, v * 1.0], -1)
    Image.fromarray((im * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)).save(os.path.join(OUT, name), quality=93)


def sign_mashallah(name="sign_mashallah.png", text="ماشاءالله", W=1600, H=560):
    """Brushed-steel letters on a clear ground, for the porch parapet ."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(NASKH, 330, layout_engine=ImageFont.Layout.RAQM)
    bb = d.textbbox((0, 0), text, font=f, direction="rtl", language="ar")
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((W - tw) / 2 - bb[0], (H - th) / 2 - bb[1]), text, font=f, fill=(214, 216, 220, 255), direction="rtl", language="ar",
           stroke_width=3, stroke_fill=(214, 216, 220, 255))
    im.save(os.path.join(OUT, name))


grey_marble()
white_marble()
if NASKH:
    sign_mashallah()
greek_key()
print("floor textures in", OUT)


def mosaic_niche(name="niche_iyyaka.jpg", text="إِيَّاكَ نَعْبُدُ وَإِيَّاكَ نَسْتَعِينُ", W=2400, H=1150, cell=10, seed=7):
    """Amber stone mosaic with a black band and the verse in cream tesserae, like a framed lobby niche."""
    import numpy as np
    rng = np.random.default_rng(seed)
    im = Image.new("RGB", (W, H), (40, 30, 22))
    dr = ImageDraw.Draw(im)
    band0, band1 = int(H * 0.38), int(H * 0.64)
    for y in range(0, H, cell):
        for x in range(0, W, cell):
            if band0 <= y < band1:
                base = np.array([30, 32, 34])
            else:
                base = np.array([182, 98, 34]) if rng.random() > 0.25 else np.array([150, 78, 28])
            c = np.clip(base + rng.normal(0, 14, 3), 0, 255).astype(int)
            dr.rectangle((x, y, x + cell - 1, y + cell - 1), fill=tuple(c))
    size = 700
    while True:
        f = ImageFont.truetype(NASKH, size, layout_engine=ImageFont.Layout.RAQM)
        bb = dr.textbbox((0, 0), text, font=f, direction="rtl", language="ar", stroke_width=size // 40)
        if bb[2] - bb[0] <= W * 0.9 and bb[3] - bb[1] <= H * 0.85:
            break
        size -= 20
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    dr.text(((W - tw) / 2 - bb[0], (H - th) / 2 - bb[1]), text, font=f, fill=(236, 226, 204), direction="rtl", language="ar",
            stroke_width=size // 40, stroke_fill=(236, 226, 204))
    for x in range(0, W, cell):
        dr.line([(x, 0), (x, H)], fill=(55, 45, 38), width=1)
    for y in range(0, H, cell):
        dr.line([(0, y), (W, y)], fill=(55, 45, 38), width=1)
    im.save(os.path.join(OUT, name), quality=93)


if NASKH:
    mosaic_niche()
print("niche texture in", OUT)
