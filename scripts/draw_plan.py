"""Draw plan.json as a clean architectural plan (PNG), alone or over the user's sketch, and score the match.

The drawing is what the user confirms before anything is built: rooms labelled with their size in metres and feet,
walls in black, doors with their swing arcs, windows in blue, furniture as outlines. With --sketch (and the plan's
"image" calibration: origin_px and px_per_m) it draws the walls in red over the sketch and prints a match score:
the share of the plan's wall pixels that land on dark sketch ink (within 0.12 m), and the share of the sketch's
dark wall ink that the plan explains. Both near 1.0 means the reading is right.

Run: python3 scripts/draw_plan.py plan.json walls.json --out plan.png [--sketch sketch.jpg]
"""
import argparse
import json
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOM_TINT = {"bed": (232, 222, 246), "master": (232, 222, 246), "bath": (214, 236, 246), "toilet": (214, 236, 246),
             "kitchen": (250, 236, 210), "living": (226, 242, 222), "lounge": (226, 242, 222), "drawing": (242, 232, 216),
             "dining": (246, 226, 222), "dress": (240, 230, 244), "hall": (238, 238, 238), "corridor": (238, 238, 238),
             "store": (230, 230, 226), "stair": (228, 228, 236)}


def font(size):
    for f in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def tint(t):
    t = t.lower()
    return next((c for k, c in ROOM_TINT.items() if k in t), (240, 240, 240))


def draw(plan, walls, ppm=60, margin=1.0, base=None, calib=None):
    hx0, hy0, hx1, hy1 = plan["house"]
    if base is not None:
        (ox, oy), (sx, sy) = calib["origin_px"], calib["px_per_m"]
        im = base.convert("RGB").copy()
        T = lambda x, y: (ox + x * sx, oy + y * sy)  # noqa: E731
        k = (sx + sy) / 2
    else:
        W, H = int((hx1 - hx0 + 2 * margin) * ppm), int((hy1 - hy0 + 2 * margin) * ppm)
        im = Image.new("RGB", (W, H), (255, 255, 255))
        T = lambda x, y: ((x - hx0 + margin) * ppm, (y - hy0 + margin) * ppm)  # noqa: E731
        k = ppm
    d = ImageDraw.Draw(im, "RGBA")
    f1, f2 = font(max(10, int(k * 0.28))), font(max(9, int(k * 0.2)))
    types = plan.get("room_types", {})
    if base is None:
        for n, r in plan["rooms"].items():
            d.rectangle([*T(r["x0"], r["y0"]), *T(r["x1"], r["y1"])], fill=tint(types.get(n, n)))
        for f in plan.get("furniture", []):
            if "x0" in f and f["type"] not in ("paint", "panel_wall", "moulding"):
                col = (150, 150, 150, 90) if f["type"] == "rug" else (90, 90, 90, 255)
                d.rectangle([*T(f["x0"], f["y0"]), *T(f["x1"], f["y1"])], outline=col, width=max(1, int(k * 0.025)))
    wcol = (200, 30, 30, 170) if base is not None else (20, 20, 20, 255)
    for w in walls["walls"]:
        d.rectangle([*T(w["x0"], w["y0"]), *T(w["x1"], w["y1"])], fill=wcol)
    for dg in plan.get("diag", []):
        if dg["kind"] in ("wall", "pier"):
            d.line([T(*dg["a"]), T(*dg["b"])], fill=wcol, width=max(2, int(k * 0.2)))
    for o in plan["openings"]:
        box = [*T(o["x0"], o["y0"]), *T(o["x1"], o["y1"])]
        if o["kind"] == "window":
            d.rectangle(box, fill=(70, 140, 230, 220))
        for lf in o.get("leaves", [o["leaf"]] if o.get("leaf") else []):
            (hx, hy), (tx, ty) = lf["hinge"], lf["to"]
            r_ = math.hypot(tx - hx, ty - hy)
            d.line([T(hx, hy), T(tx, ty)], fill=(30, 30, 30, 255), width=max(1, int(k * 0.03)))
            a_to = math.degrees(math.atan2(ty - hy, tx - hx))
            jamb = (o["x1"] if abs(hx - o["x0"]) < abs(hx - o["x1"]) else o["x0"], hy) if o["axis"] == "x" else (hx, o["y1"] if abs(hy - o["y0"]) < abs(hy - o["y1"]) else o["y0"])
            a_cl = math.degrees(math.atan2(jamb[1] - hy, jamb[0] - hx))
            lo, hi = sorted((a_to, a_cl))
            if hi - lo > 180:
                lo, hi = hi, lo + 360
            cx, cy = T(hx, hy)
            rr = r_ * k
            d.arc([cx - rr, cy - rr, cx + rr, cy + rr], lo, hi, fill=(120, 120, 120, 255), width=max(1, int(k * 0.015)))
    for n, r in plan["rooms"].items():
        cx, cy = T((r["x0"] + r["x1"]) / 2, (r["y0"] + r["y1"]) / 2)
        w_, h_ = r["x1"] - r["x0"], r["y1"] - r["y0"]
        lab = n.replace("_", " ")
        dim = f"{w_:.2f} x {h_:.2f} m  ({w_ / 0.3048:.1f}' x {h_ / 0.3048:.1f}')"
        for txt, ff, dy in ((lab, f1, -k * 0.18), (dim, f2, k * 0.18)):
            bb = d.textbbox((0, 0), txt, font=ff)
            d.text((cx - (bb[2] - bb[0]) / 2, cy + dy - (bb[3] - bb[1]) / 2), txt, font=ff,
                   fill=(20, 20, 20, 255) if base is None else (180, 0, 0, 255))
    return im


def score(plan, walls, sketch, calib, tol_m=0.12):
    """(precision, recall): plan walls on sketch ink, sketch ink explained by plan walls"""
    g = np.asarray(sketch.convert("L"), np.float32)
    ink = g < np.percentile(g, 12)
    (ox, oy), (sx, sy) = calib["origin_px"], calib["px_per_m"]
    m = Image.new("L", sketch.size, 0)
    dm = ImageDraw.Draw(m)
    for w in walls["walls"]:
        dm.rectangle([ox + w["x0"] * sx, oy + w["y0"] * sy, ox + w["x1"] * sx, oy + w["y1"] * sy], fill=255)
    for dg in plan.get("diag", []):
        if dg["kind"] in ("wall", "pier"):
            dm.line([(ox + dg["a"][0] * sx, oy + dg["a"][1] * sy), (ox + dg["b"][0] * sx, oy + dg["b"][1] * sy)], fill=255, width=max(2, int(0.2 * sx)))
    pw = np.asarray(m) > 0
    rad = max(1, int(tol_m * (sx + sy) / 2))
    near_ink = np.asarray(Image.fromarray((ink * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * rad + 1))) > 0
    near_plan = np.asarray(m.filter(ImageFilter.MaxFilter(2 * rad + 1))) > 0
    hx0, hy0, hx1, hy1 = plan["house"]
    box = np.zeros_like(ink)
    box[max(0, int(oy + hy0 * sy) - rad):int(oy + hy1 * sy) + rad, max(0, int(ox + hx0 * sx) - rad):int(ox + hx1 * sx) + rad] = True
    prec = float((pw & near_ink).sum() / max(1, pw.sum()))
    rec = float((ink & box & near_plan).sum() / max(1, (ink & box).sum()))
    return round(prec, 3), round(rec, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("walls")
    ap.add_argument("--out", default="plan.png")
    ap.add_argument("--sketch")
    a = ap.parse_args()
    plan, walls = json.load(open(a.plan)), json.load(open(a.walls))
    draw(plan, walls).save(a.out)
    print("plan drawing:", a.out)
    if a.sketch:
        calib = plan.get("image")
        if not calib:
            raise SystemExit("plan.json has no 'image' calibration (origin_px, px_per_m): add it from the sketch reading")
        sk = Image.open(a.sketch)
        ov = a.out.rsplit(".", 1)[0] + "_overlay.png"
        draw(plan, walls, base=sk, calib=calib).save(ov)
        p, r = score(plan, walls, sk, calib)
        print(f"overlay: {ov}  match: precision {p} (plan walls on sketch ink), recall {r} (sketch ink explained)")


if __name__ == "__main__":
    main()
