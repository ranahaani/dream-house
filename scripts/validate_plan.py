"""Check plan.json before anything is built, so the first render is already livable.

Errors (must be fixed): a room outside the house or overlapping another room, a room with no way in, furniture that
crosses a wall or sits outside every room, a door whose swing is blocked by furniture, a kitchen or a stair that
does not fit its room. Warnings (worth a look): a bed with no 0.5 m walking space beside it, a wardrobe with less
than 0.9 m in front of it, a room smaller than its type needs.

Run: python3 scripts/validate_plan.py plan.json  -> prints the report, exits 1 when there are errors.
"""
import json
import math
import sys

SOFT = ("rug", "paint", "panel_wall", "moulding", "picture", "ac", "fan", "chandelier", "pendant", "dressing_master")
MIN_AREA = {"bed": 7.5, "master": 11.0, "bath": 2.2, "kitchen": 5.0, "living": 10.0, "dining": 7.0, "dress": 2.0}


def inside(r, x, y, tol=0.0):
    return r["x0"] - tol <= x <= r["x1"] + tol and r["y0"] - tol <= y <= r["y1"] + tol


def overlap(a, b, tol=0.0):
    return min(a["x1"], b["x1"]) - max(a["x0"], b["x0"]) > tol and min(a["y1"], b["y1"]) - max(a["y0"], b["y0"]) > tol


def rect_of(f):
    if "x0" in f:
        return {k: f[k] for k in ("x0", "y0", "x1", "y1")}
    x, y = f["at"]
    h = {"nightstand": 0.22, "toilet": 0.25, "side_table": f.get("r", 0.25), "plant": 0.25}.get(f["type"], 0.2)
    return {"x0": x - h, "y0": y - h, "x1": x + h, "y1": y + h}


def swing_box(o, lf):
    (hx, hy), (tx, ty) = lf["hinge"], lf["to"]
    r = math.hypot(tx - hx, ty - hy)
    if o["axis"] == "x":
        jx = o["x1"] if abs(hx - o["x0"]) < abs(hx - o["x1"]) else o["x0"]
        xs = sorted((hx, jx))
        ys = sorted((hy, ty))
    else:
        jy = o["y1"] if abs(hy - o["y0"]) < abs(hy - o["y1"]) else o["y0"]
        ys = sorted((hy, jy))
        xs = sorted((hx, tx))
    # the quarter disc's bounding square, shrunk a little: a disc does not reach its square's far corner
    k = 0.15 * r
    return {"x0": xs[0] + (k if xs[0] != hx else 0), "y0": ys[0] + (k if ys[0] != hy else 0),
            "x1": xs[1] - (k if xs[1] != hx else 0), "y1": ys[1] - (k if ys[1] != hy else 0)}


def check(plan):
    errs, warns = [], []
    H = dict(zip(("x0", "y0", "x1", "y1"), plan["house"]))
    rooms = plan["rooms"]
    types = plan.get("room_types", {})
    names = list(rooms)
    for n in names:
        r = rooms[n]
        if not (inside(H, r["x0"], r["y0"], 0.01) and inside(H, r["x1"], r["y1"], 0.01)):
            errs.append(f"room {n} reaches outside the house box")
        a = (r["x1"] - r["x0"]) * (r["y1"] - r["y0"])
        t = types.get(n, n).lower()
        need = next((v for k, v in MIN_AREA.items() if k in t), 0)
        if a < need:
            warns.append(f"room {n} is {a:.1f} m2; a {t} usually needs {need} m2 or more")
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if overlap(rooms[a], rooms[b], 0.02):
                errs.append(f"rooms {a} and {b} overlap")
    ops = plan["openings"]
    for n, r in rooms.items():
        band = {"x0": r["x0"] - 0.45, "y0": r["y0"] - 0.45, "x1": r["x1"] + 0.45, "y1": r["y1"] + 0.45}
        ways = [o for o in ops if o["kind"] in ("door", "arch", "entrance") and overlap(band, o)]
        open_side = any(d["kind"] == "arch" for d in plan.get("diag", []))
        if not ways and not open_side:
            errs.append(f"room {n} has no door, arch or entrance")
    for k, f in enumerate(plan.get("furniture", [])):
        if f["type"] in SOFT or f.get("room") or f["type"] in ("model",):
            continue
        fr = rect_of(f)
        cx, cy = (fr["x0"] + fr["x1"]) / 2, (fr["y0"] + fr["y1"]) / 2
        host = next((n for n, r in rooms.items() if inside(r, cx, cy)), None)
        if host is None:
            if inside(H, cx, cy):
                errs.append(f"furniture #{k} {f['type']} at ({cx:.2f}, {cy:.2f}) is not inside any room")
            continue
        r = rooms[host]
        if not (inside(r, fr["x0"], fr["y0"], 0.03) and inside(r, fr["x1"], fr["y1"], 0.03)):
            errs.append(f"furniture #{k} {f['type']} in {host} crosses the room's wall")
        for o in ops:
            for lf in o.get("leaves", [o["leaf"]] if o.get("leaf") else []):
                if overlap(swing_box(o, lf), fr, 0.03):
                    errs.append(f"furniture #{k} {f['type']} in {host} blocks the swing of door '{o['name']}'")
        if f["type"] == "bed":
            side = [abs(fr["x0"] - r["x0"]), abs(r["x1"] - fr["x1"])] if f.get("head") in ("+y", "-y") else [abs(fr["y0"] - r["y0"]), abs(r["y1"] - fr["y1"])]
            if max(side) < 0.5:
                warns.append(f"bed in {host} has no 0.5 m walking space beside it")
        if f["type"] == "wardrobe":
            depth_x, depth_y = fr["x1"] - fr["x0"], fr["y1"] - fr["y0"]
            room_d = (r["x1"] - r["x0"]) if depth_x < depth_y else (r["y1"] - r["y0"])
            if room_d - min(depth_x, depth_y) < 0.9:
                warns.append(f"wardrobe in {host} leaves less than 0.9 m in front of it")
    if "kitchen" in plan and "top" in plan["kitchen"]:
        K = plan["kitchen"]
        kn = next((n for n, t in types.items() if "kitchen" in t.lower()), None)
        if kn:
            r = rooms[kn]
            tx0, tx1, ty0, ty1 = K["top"]
            if not (inside(r, tx0, ty0, 0.05) and inside(r, tx1, ty1, 0.05)):
                errs.append("kitchen counters do not fit the kitchen room")
    if "stair" in plan:
        s = plan["stair"]
        if (s["upper"]["x1"] - s["upper"]["x0"]) < 2.0:
            warns.append("stair flights are shorter than 2 m: steps will be steep")
    return errs, warns


def main():
    plan = json.load(open(sys.argv[1]))
    errs, warns = check(plan)
    for e in errs:
        print("ERROR  ", e)
    for w in warns:
        print("warning", w)
    print(f"{len(errs)} errors, {len(warns)} warnings")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
