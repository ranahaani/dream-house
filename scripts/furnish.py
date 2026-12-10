"""Furnish a room by its type, so a plan with no furniture list still comes out fully furnished.

Each rule finds the room's walls, the openings on them, and the longest stretch of wall free of doors and windows,
then places pieces at real sizes with walking space kept clear (0.6 m beside a bed, 0.9 m in front of a wardrobe, a
door's swing never covered). The output is the engine's furniture list (types the engine knows: bed, nightstand,
wardrobe, dresser, sofa, tv_wall, tv_console, center_table, side_table, rug, dining_table, showcase, shower, toilet,
vanity, console, plant, fan, chandelier, ac, dressing_master, paint, panel_wall).
"""

CLEAR_DOOR = 0.95


def walls_of(rect):
    x0, y0, x1, y1 = rect
    return {"y0": (x0, x1, y0), "y1": (x0, x1, y1), "x0": (y0, y1, x0), "x1": (y0, y1, x1)}


def spans_on(rect, openings, wall, tol=0.35):
    """[a0, a1] stretches of a wall taken by openings (doors grow by their swing so nothing blocks them)."""
    x0, y0, x1, y1 = rect
    out = []
    for o in openings:
        ox0, oy0, ox1, oy1 = o["x0"], o["y0"], o["x1"], o["y1"]
        if wall in ("y0", "y1"):
            c = y0 if wall == "y0" else y1
            if o["axis"] == "x" and oy0 - tol <= c <= oy1 + tol and ox1 > x0 and ox0 < x1:
                g = 0.15 if o["kind"] == "window" else 0.1
                out.append((max(x0, ox0 - g), min(x1, ox1 + g), o["kind"]))
        else:
            c = x0 if wall == "x0" else x1
            if o["axis"] == "y" and ox0 - tol <= c <= ox1 + tol and oy1 > y0 and oy0 < y1:
                g = 0.15 if o["kind"] == "window" else 0.1
                out.append((max(y0, oy0 - g), min(y1, oy1 + g), o["kind"]))
    return sorted(out)


def free_runs(rect, openings, wall, kinds=("door", "window", "arch", "entrance")):
    a0, a1, _ = walls_of(rect)[wall]
    taken = [s for s in spans_on(rect, openings, wall) if s[2] in kinds]
    runs, cur = [], a0
    for s0, s1, _ in taken:
        if s0 > cur:
            runs.append((cur, s0))
        cur = max(cur, s1)
    if cur < a1:
        runs.append((cur, a1))
    return [r for r in runs if r[1] - r[0] > 0.3]


def best_run(rect, openings, walls=("x0", "x1", "y0", "y1"), kinds=("door", "window", "arch", "entrance")):
    best = None
    for w in walls:
        for r in free_runs(rect, openings, w, kinds):
            if best is None or r[1] - r[0] > best[2][1] - best[2][0]:
                best = (w, None, r)
    return (best[0], best[2]) if best else (None, None)


def door_walls(rect, openings):
    return {w for w in ("x0", "x1", "y0", "y1") if any(s[2] in ("door", "arch", "entrance") for s in spans_on(rect, openings, w))}


INTO = {"x0": "+x", "x1": "-x", "y0": "+y", "y1": "-y"}  # the direction pointing from a wall into the room
OPP = {"x0": "x1", "x1": "x0", "y0": "y1", "y1": "y0"}


def strip(rect, wall, a0, a1, depth):
    """a rectangle against a wall, from a0 to a1 along it, depth into the room"""
    x0, y0, x1, y1 = rect
    if wall == "x0":
        return [x0, a0, x0 + depth, a1]
    if wall == "x1":
        return [x1 - depth, a0, x1, a1]
    if wall == "y0":
        return [a0, y0, a1, y0 + depth]
    return [a0, y1 - depth, a1, y1]


def R(t, r, **kw):
    return {"type": t, "x0": round(r[0], 3), "y0": round(r[1], 3), "x1": round(r[2], 3), "y1": round(r[3], 3), **kw}


def A(t, x, y, **kw):
    return {"type": t, "at": [round(x, 3), round(y, 3)], **kw}


def bedroom(name, rect, ops, style):
    x0, y0, x1, y1 = rect
    out = []
    dws = door_walls(rect, ops)
    cand = [w for w in ("x0", "x1", "y0", "y1") if w not in dws] or ["x0", "x1", "y0", "y1"]
    wall, run = best_run(rect, ops, cand, kinds=("door", "window", "arch"))
    if wall is None:
        wall, run = best_run(rect, ops)
    short = min(x1 - x0, y1 - y0)
    bw, bl = (1.95, 2.1) if short >= 3.4 else ((1.6, 2.05) if short >= 2.8 else (1.0, 2.0))
    mid = (run[0] + run[1]) / 2
    bed = strip(rect, wall, mid - bw / 2, mid + bw / 2, bl)
    out.append(R("bed", bed, head={"x0": "-x", "x1": "+x", "y0": "-y", "y1": "+y"}[wall], fabric=style.get("bed_fabric", "velvet_taupe"),
                 **({"headboard": "wood"} if style.get("wood_bed") else {})))
    for s in (-1, 1):
        a = mid + s * (bw / 2 + 0.3)
        if run[0] + 0.25 < a < run[1] - 0.25:
            ns = strip(rect, wall, a - 0.22, a + 0.22, 0.42)
            out.append(A("nightstand", (ns[0] + ns[2]) / 2, (ns[1] + ns[3]) / 2))
    rug = strip(rect, wall, mid - bw / 2 - 0.5, mid + bw / 2 + 0.5, bl + 0.6)
    out.append(R("rug", [max(rug[0], x0 + 0.1), max(rug[1], y0 + 0.1), min(rug[2], x1 - 0.1), min(rug[3], y1 - 0.1)], material="rug"))
    rest = [w for w in ("x0", "x1", "y0", "y1") if w not in (wall, OPP[wall])] + [OPP[wall]]
    ww, wr = best_run(rect, ops, rest, kinds=("door", "window", "arch"))
    if ww and wr[1] - wr[0] >= 1.2:
        L = min(2.4, wr[1] - wr[0] - 0.1)
        out.append(R("wardrobe", strip(rect, ww, wr[0] + 0.05, wr[0] + 0.05 + L, 0.6)))
    out.append(A("fan", (x0 + x1) / 2, (y0 + y1) / 2))
    out.append(A("ac", 0, 0, room=name, wall=wall, a0=round(mid - 0.45, 3), a1=round(mid + 0.45, 3)))
    if style.get("accent"):
        out.append(A("paint", 0, 0, room=name, wall=wall, color=style["accent"]))
    return out


def living(name, rect, ops, style, tv=True):
    x0, y0, x1, y1 = rect
    out = []
    wall, run = best_run(rect, ops, kinds=("door", "window", "arch", "entrance"))
    if wall is None:
        return out
    L = min(2.6, (run[1] - run[0]) * 0.8)
    mid = (run[0] + run[1]) / 2
    out.append(R("sofa", strip(rect, wall, mid - L / 2, mid + L / 2, 0.95), face=INTO[wall], fabric=style.get("sofa_fabric", "velvet_taupe")))
    depth = (x1 - x0) if wall in ("x0", "x1") else (y1 - y0)
    if depth > 3.0:
        out.append(R("center_table", band(rect, wall, mid - 0.6, mid + 0.6, 1.35, 2.15)))
        out.append(R("rug", strip(rect, wall, mid - L / 2 - 0.2, mid + L / 2 + 0.2, min(depth - 0.6, 3.0)), material=style.get("rug", "rug_blue")))
    for s in (-1, 1):
        a = mid + s * (L / 2 + 0.32)
        if run[0] + 0.3 < a < run[1] - 0.3:
            st = strip(rect, wall, a - 0.26, a + 0.26, 0.6)
            out.append(A("side_table", (st[0] + st[2]) / 2, (st[1] + st[3]) / 2, r=0.26, h=0.6, lamp=True))
    if tv:
        ow = OPP[wall]
        tr = [r for r in free_runs(rect, ops, ow) if r[1] - r[0] > 1.6]
        if tr:
            t0, t1 = max(tr, key=lambda r: r[1] - r[0])
            tm = (t0 + t1) / 2
            out.append(R("tv_wall", strip(rect, ow, tm - 1.1, tm + 1.1, 0.04), face=INTO[ow]))
    out.append(A("chandelier" if style.get("chandelier") else "fan", (x0 + x1) / 2, (y0 + y1) / 2, **({"model": "Chandelier_03", "size": 1.0} if style.get("chandelier") else {})))
    out.append(A("plant", x0 + 0.35, y0 + 0.35, model="potted_plant_02", size=1.2))
    return out


def band(rect, wall, a0, a1, d0, d1):
    """a rectangle from a0 to a1 along a wall, between depths d0 and d1 into the room"""
    o, i = strip(rect, wall, a0, a1, d1), strip(rect, wall, a0, a1, d0)
    if wall == "x0":
        return [i[2], o[1], o[2], o[3]]
    if wall == "x1":
        return [o[0], o[1], i[0], o[3]]
    if wall == "y0":
        return [o[0], i[3], o[2], o[3]]
    return [o[0], o[1], o[2], i[1]]


def dining(name, rect, ops, style):
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, d = x1 - x0, y1 - y0
    along_x = w >= d
    L = min(2.2, (w if along_x else d) - 1.6)
    W = 1.0
    out = [R("dining_table", [cx - L / 2, cy - W / 2, cx + L / 2, cy + W / 2] if along_x else [cx - W / 2, cy - L / 2, cx + W / 2, cy + L / 2], top=style.get("table_top", "glass"))]
    wall, run = best_run(rect, ops, kinds=("door", "window", "arch", "entrance"))
    if wall and run[1] - run[0] > 1.5 and ((wall in ("x0", "x1")) != along_x or min(w, d) > 3.4):
        m = (run[0] + run[1]) / 2
        out.append(R("showcase", strip(rect, wall, m - 1.0, m + 1.0, 0.45), face=INTO[wall]))
    out.append(A("chandelier", cx, cy, model="Chandelier_01", size=0.9))
    return out


def bath(name, rect, ops, style):
    x0, y0, x1, y1 = rect
    out = []
    corners = [("x0", "y0"), ("x1", "y0"), ("x0", "y1"), ("x1", "y1")]
    dws = door_walls(rect, ops)
    sx, sy = next(((a, b) for a, b in corners if a not in dws and b not in dws), corners[0])
    s = 0.9
    sh = [x0 if sx == "x0" else x1 - s, y0 if sy == "y0" else y1 - s, x0 + s if sx == "x0" else x1, y0 + s if sy == "y0" else y1]
    out.append(R("shower", sh, glass=OPP[sx]))
    wall, run = best_run(rect, ops, [w for w in ("x0", "x1", "y0", "y1") if w not in dws] or ["x0"], kinds=("door", "arch"))
    if wall:
        m = run[1] - 0.45 if run[1] - run[0] > 1.4 else (run[0] + run[1]) / 2
        p = strip(rect, wall, m - 0.2, m + 0.2, 0.7)
        out.append(A("toilet", (p[0] + p[2]) / 2, (p[1] + p[3]) / 2, face=INTO[wall]))
    vw, vr = best_run(rect, ops, [w for w in ("x0", "x1", "y0", "y1") if w != wall], kinds=("door", "arch"))
    if vw and vr[1] - vr[0] > 0.8:
        m = (vr[0] + vr[1]) / 2
        out.append(R("vanity", strip(rect, vw, m - 0.4, m + 0.4, 0.48), face=INTO[vw]))
    return out


def hall(name, rect, ops, style):
    x0, y0, x1, y1 = rect
    out = []
    wall, run = best_run(rect, ops)
    if wall and run[1] - run[0] > 1.4 and min(x1 - x0, y1 - y0) > 1.6:
        m = (run[0] + run[1]) / 2
        out.append(R("console", strip(rect, wall, m - 0.55, m + 0.55, 0.35), h=0.85))
        p = strip(rect, wall, run[1] - 0.45, run[1] - 0.1, 0.35)
        out.append(A("plant", (p[0] + p[2]) / 2, (p[1] + p[3]) / 2, model="potted_plant_04", size=0.7))
    return out


def store(name, rect, ops, style):
    wall, run = best_run(rect, ops, kinds=("door", "arch"))
    if wall and run[1] - run[0] > 0.8:
        return [R("wardrobe", strip(rect, wall, run[0] + 0.03, run[1] - 0.03, 0.5))]
    return []


def dressing(name, rect, ops, style):
    return [A("dressing_master", 0, 0, room=name)]


RULES = {"bedroom": bedroom, "master": bedroom, "guest": bedroom, "kids": bedroom, "living": living, "lounge": living,
         "family": living, "drawing": lambda n, r, o, s: living(n, r, o, s, tv=False), "majlis": lambda n, r, o, s: living(n, r, o, s, tv=False),
         "dining": dining, "bath": bath, "toilet": bath, "wc": bath, "hall": hall, "lobby": hall, "entrance": hall, "foyer": hall,
         "corridor": hall, "store": store, "laundry": store, "pantry": store, "dressing": dressing}


SOFT = ("rug", "paint", "panel_wall", "moulding", "picture", "ac", "fan", "chandelier", "pendant", "dressing_master")
TRIMMABLE = ("wardrobe", "showcase", "console", "sofa", "vanity", "tv_wall")


def swings(openings):
    from validate_plan import swing_box
    return [swing_box(o, lf) for o in openings for lf in o.get("leaves", [o["leaf"]] if o.get("leaf") else [])]


def hits(a, b, tol=0.03):
    return min(a["x1"], b["x1"]) - max(a["x0"], b["x0"]) > tol and min(a["y1"], b["y1"]) - max(a["y0"], b["y0"]) > tol


def keep_clear(item, zones):
    """trim a long piece back from any door swing it reaches into; drop a piece that cannot be kept clear"""
    if item["type"] in SOFT:
        return item
    if "x0" in item:
        r = {k: item[k] for k in ("x0", "y0", "x1", "y1")}
    else:
        x, y = item["at"]
        h = 0.3 if item["type"] == "toilet" else 0.25
        r = {"x0": x - h, "y0": y - h, "x1": x + h, "y1": y + h}
    for z in zones:
        if not hits(r, z):
            continue
        if item["type"] not in TRIMMABLE:
            return None
        along_x = (r["x1"] - r["x0"]) >= (r["y1"] - r["y0"])
        lo, hi = ("x0", "x1") if along_x else ("y0", "y1")
        full = r[hi] - r[lo]
        if z[lo] - 0.03 <= r[lo]:  # the swing covers the start: start after it
            r[lo] = z[hi] + 0.03
        else:
            r[hi] = z[lo] - 0.03
        if r[hi] - r[lo] < 0.6 * full or r[hi] - r[lo] < 0.5:
            return None
    if "x0" in item:
        item = {**item, **{k: round(v, 3) for k, v in r.items()}}
    return item


def furnish(rooms, openings, style):
    out = []
    zones = swings(openings)
    for r in rooms:
        t = r.get("type", r["name"]).lower()
        rule = next((f for k, f in RULES.items() if k in t), None)
        if rule and r.get("furnish", "auto") == "auto":
            for item in rule(r["name"], r["rect"], openings, {**style, **r.get("style", {})}):
                kept = keep_clear(item, zones)
                if kept:
                    out.append(kept)
    return out
