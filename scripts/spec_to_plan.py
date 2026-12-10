"""spec.json (what the intake interview and the sketch reading produce) -> plan.json + walls.json (what the engine builds).

The spec speaks the user's language: rooms with a type, a rectangle (or just a size when there is no sketch), a floor,
a wall colour, a ceiling, curtains, doors and windows. This script turns it into the engine's numbers:

- walls: the house box minus every room, every void and every opening, on a 1 cm grid, merged into rectangles;
- openings: each door or window snapped across the wall it sits in, with its swing and leaf;
- floors, false ceilings, curtains, accent walls and panelling from the room choices;
- a kitchen and a stair laid out from their rooms;
- furniture: the spec's own list for a room, otherwise furnish.py fills it by room type.

Coordinates: metres, x right, y down, origin at the house's top-left outer corner, the street at the largest y.
Run: python3 scripts/spec_to_plan.py spec.json --out <dir>
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from furnish import furnish  # noqa: E402
from layout import WALL, auto_layout, corridor_doors  # noqa: E402

RES = 0.01
FT = 0.3048
FLOOR_MAT = {"wood": "wood_floor", "tile": "bath_tile", "kitchen_tile": "kitchen_tile", "marble": None, "carpet": None}


def scale_spec(spec):
    """feet in, metres out: every number under rooms/openings/house/voids/diag/site is multiplied once."""
    if spec.get("units", "m") != "ft":
        return spec

    def mul(v):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return round(v * FT, 4)
        if isinstance(v, list):
            return [mul(x) for x in v]
        if isinstance(v, dict):
            return {k: (mul(x) if k not in ("sill", "head") else round(x * FT, 4) if isinstance(x, (int, float)) else x) for k, x in v.items()}
        return v
    out = dict(spec)
    for k in ("rooms", "openings", "house", "voids", "diag", "site"):
        if k in out:
            out[k] = mul(out[k])
    for k in ("height", "wall"):
        if k in out:
            out[k] = round(out[k] * FT, 4)
    out["units"] = "m"
    return out


def idx(v):
    return int(round(v / RES))


def fit_openings(spec_openings, solid, NX, NY):
    """snap each opening across the wall it is drawn in, cut it out of the wall grid, give doors their leaf"""
    out = []
    for o in spec_openings:
        x0, y0, x1, y1 = o["rect"]
        q = {"x0": min(x0, x1), "y0": min(y0, y1), "x1": max(x0, x1), "y1": max(y0, y1)}
        axis = o.get("axis") or ("x" if q["x1"] - q["x0"] >= q["y1"] - q["y0"] else "y")
        ys = slice(max(0, idx(q["y0"]) - 15), min(NY, idx(q["y1"]) + 15))
        xs = slice(max(0, idx(q["x0"]) - 15), min(NX, idx(q["x1"]) + 15))
        if axis == "x":
            sub = solid[ys, max(0, idx(q["x0"])):min(NX, idx(q["x1"]))]
            rows = np.nonzero(sub.any(axis=1))[0]
            if len(rows):
                q["y0"], q["y1"] = round((ys.start + rows.min()) * RES, 3), round((ys.start + rows.max() + 1) * RES, 3)
        else:
            sub = solid[max(0, idx(q["y0"])):min(NY, idx(q["y1"])), xs]
            cols = np.nonzero(sub.any(axis=0))[0]
            if len(cols):
                q["x0"], q["x1"] = round((xs.start + cols.min()) * RES, 3), round((xs.start + cols.max() + 1) * RES, 3)
        solid[idx(q["y0"]):idx(q["y1"]), idx(q["x0"]):idx(q["x1"])] = 0
        kind = o["kind"]
        rec = {"kind": kind, "name": o.get("room", o.get("name", kind)), **q, "axis": axis}
        if kind == "window":
            rec["sill"] = o.get("sill", 0.9)
        if kind == "door" and o.get("swing"):
            sw = o["swing"]
            sgn = 1 if sw[0] == "+" else -1
            w = (q["x1"] - q["x0"]) if axis == "x" else (q["y1"] - q["y0"])
            if o.get("double"):
                rec["leaves"] = []
                for end in (0, 1):
                    if axis == "x":
                        hx, hy = (q["x0"] if end == 0 else q["x1"]), (q["y0"] if sgn < 0 else q["y1"])
                        rec["leaves"].append({"hinge": [hx, hy], "to": [hx, hy + sgn * w / 2]})
                    else:
                        hx, hy = (q["x0"] if sgn < 0 else q["x1"]), (q["y0"] if end == 0 else q["y1"])
                        rec["leaves"].append({"hinge": [hx, hy], "to": [hx + sgn * w / 2, hy]})
            else:
                end = o.get("hinge_end")
                if axis == "x":
                    hx, hy = (q["x1"] if end else q["x0"]), (q["y0"] if sgn < 0 else q["y1"])
                    rec["leaf"] = {"hinge": [hx, hy], "to": [hx, hy + sgn * w]}
                else:
                    hx, hy = (q["x0"] if sgn < 0 else q["x1"]), (q["y1"] if end else q["y0"])
                    rec["leaf"] = {"hinge": [hx, hy], "to": [hx + sgn * w, hy]}
        out.append(rec)
    return out


def to_rects(m):
    out, live = [], {}
    for y in range(m.shape[0] + 1):
        runs = set()
        if y < m.shape[0]:
            xs_ = np.nonzero(m[y])[0]
            if len(xs_):
                br = np.nonzero(np.diff(xs_) > 1)[0]
                runs = set(zip(np.r_[xs_[0], xs_[br + 1]].tolist(), (np.r_[xs_[br] + 1, xs_[-1] + 1]).tolist()))
        for rr in list(live):
            if rr not in runs:
                out.append((rr[0], live.pop(rr), rr[1], y))
        for rr in runs:
            live.setdefault(rr, y)
    return [{"x0": round(a * RES, 3), "y0": round(b * RES, 3), "x1": round(c * RES, 3), "y1": round(d * RES, 3)}
            for a, b, c, d in out if c - a >= 2 and d - b >= 2]


def kitchen_of(rect):
    """an L of base units on the room's back (y0) and left (x0) walls, a tall fridge unit at the end, an island if
    the room is big enough. The engine builds the L in this orientation."""
    x0, y0, x1, y1 = rect
    w, d = x1 - x0, y1 - y0
    top = [x0, x1, y0, y0 + 0.6]
    fridge = [x1 - 0.78, x1]
    hob = round(x0 + 0.6 + (fridge[0] - x0 - 0.6) * 0.5, 3)
    left_end = min(y1 - 1.0, y0 + 0.6 + max(1.2, d * 0.55))
    k = {"top": [round(v, 3) for v in top], "left": [round(x0, 3), round(x0 + 0.6, 3), round(y0 + 0.6, 3), round(left_end, 3)],
         "fridge": [round(v, 3) for v in fridge], "hob": hob, "sink_y": round((y0 + 0.6 + left_end) / 2, 3),
         "uppers": [[round(x0 + 0.65, 3), round(hob - 0.5, 3)]] if hob - 0.5 - (x0 + 0.65) > 0.5 else [],
         "splash": True, "micro": round(fridge[0] - 0.35, 3)}
    if w >= 3.4 and d >= 3.4:
        k["island"] = [round(x0 + 1.55, 3), round(x1 - 1.0, 3), round(y0 + 1.75, 3), round(min(y1 - 1.0, y0 + 2.45), 3)]
    else:
        k["island"] = [x0 + 0.01, x0 + 0.02, y0 + 0.01, y0 + 0.02]
    return k


def stair_of(rect):
    """a dog-leg stair: a landing strip along the left wall, the up flight along the back, the down flight along the front"""
    x0, y0, x1, y1 = rect
    mid = (y0 + y1) / 2
    land = min(1.0, (x1 - x0) * 0.25)
    return {"room": {"x0": x0, "y0": y0, "x1": x1, "y1": y1},
            "upper": {"x0": round(x0 + land, 3), "y0": y0, "x1": x1, "y1": round(mid - 0.05, 3)},
            "landing": {"x0": x0, "y0": y0, "x1": round(x0 + land, 3), "y1": y1},
            "lower": {"x0": round(x0 + land, 3), "y0": round(mid + 0.05, 3), "x1": x1, "y1": y1}}


def default_site(house, ops, site):
    """a plot round the house: 6.5 m front yard with a car porch, the gate in line with the entrance, a quarter-circle
    lawn in the other front corner, a 3 m back garden, 1.2 m side passages, a street outside. Spec keys override."""
    hx0, hy0, hx1, hy1 = house
    front, back, side, bt = site.get("front", 6.5), site.get("back", 3.0), site.get("side", 1.2), 0.241
    plot = {"x0": round(hx0 - side - bt, 3), "y0": round(hy0 - back - bt, 3), "x1": round(hx1 + side + bt, 3), "y1": round(hy1 + front + bt, 3)}
    ent = max((o for o in ops if o["kind"] in ("entrance", "arch") and o["axis"] == "x"), key=lambda o: o["y1"], default=None)
    ex = (ent["x0"] + ent["x1"]) / 2 if ent else (hx0 + hx1) / 2
    left = ex < (hx0 + hx1) / 2
    gw = 4.6
    g0 = min(max(plot["x0"] + bt + 0.6, ex - gw / 2), plot["x1"] - bt - 0.6 - gw)
    out = {"plot": plot, "boundary_t": bt, "boundary_h": 1.8, "gate": [round(g0, 3), round(g0 + gw, 3)],
           "steps": [round(ex - 1.3, 3), round(ex + 1.3, 3)], "street": True, "street_decor": True}
    py1 = round(hy1 + min(4.8, front - 1.2), 3)
    if left:
        out["porch"] = {"x0": plot["x0"] + bt, "x1": round(ex - 1.5, 3), "y1": py1}
        out["lawn_centre"], out["lawn_r"] = [plot["x1"] - bt, plot["y1"] - bt], round(min(front - 0.5, (hx1 - ex) * 0.8), 3)
    else:
        out["porch"] = {"x0": round(ex + 1.5, 3), "x1": plot["x1"] - bt, "y1": py1}
        out["lawn_centre"], out["lawn_r"] = [plot["x1"] - bt, plot["y1"] - bt], 0.0
    if out["porch"]["x1"] - out["porch"]["x0"] < 3.2:
        out.pop("porch")
    if not out.get("lawn_r"):
        out.pop("lawn_centre")
        out.pop("lawn_r")
    out["drive"] = [plot["x0"] + bt, round(out["gate"][1] + 0.08, 3)]
    if back >= 2.0:
        out["garden"] = {"x0": round(hx0 + 1.0, 3), "y0": round(plot["y0"] + bt + 1.0, 3), "x1": round(hx1 - 1.0, 3), "y1": round(hy0 - 0.6, 3)}
    out.update({k: v for k, v in site.items() if k not in ("front", "back", "side")})
    return out


def hex_ok(c):
    return isinstance(c, str) and len(c) == 7 and c[0] == "#"


def build(spec):
    spec = scale_spec(spec)
    rooms = spec.get("rooms", [])
    openings = list(spec.get("openings", []))
    if rooms and all("rect" not in r for r in rooms):
        rooms, house = auto_layout(rooms, spec.get("site", {}).get("plot_w"))
        openings += corridor_doors(rooms)
        if not any(o["kind"] == "entrance" for o in openings):
            front = max((r for r in rooms if r["rect"][3] > house[3] - 0.5), key=lambda r: r["rect"][2] - r["rect"][0])
            fx = (front["rect"][0] + front["rect"][2]) / 2
            openings.append({"kind": "entrance", "room": front["name"], "rect": [fx - 0.75, house[3] - 0.3, fx + 0.75, house[3]]})
        for r in rooms:  # a stacked small room that misses the corridor opens into its neighbour
            x0, y0, x1, y1 = r["rect"]
            if any(o.get("room") == r["name"] for o in openings):
                continue
            nb = next((n for n in rooms if n is not r and abs(n["rect"][2] + WALL - x0) < 0.05 and n["rect"][1] < y1 and n["rect"][3] > y0), None)
            if nb:
                m = (max(y0, nb["rect"][1]) + min(y1, nb["rect"][3])) / 2
                openings.append({"kind": "door", "room": r["name"], "rect": [x0 - WALL - 0.05, m - 0.4, x0 + 0.05, m + 0.4], "swing": "+x"})
        for r in rooms:  # windows on outer walls, 1.8 m wide, centred
            x0, y0, x1, y1 = r["rect"]
            if r.get("type") in ("hall",) or "bath" in r.get("type", ""):
                continue
            for edge, rect_ in ((y0 <= WALL + 0.01, [(x0 + x1) / 2 - 0.9, 0, (x0 + x1) / 2 + 0.9, WALL]),
                                (x0 <= WALL + 0.01, [0, (y0 + y1) / 2 - 0.9, WALL, (y0 + y1) / 2 + 0.9]),
                                (x1 >= house[2] - WALL - 0.01, [house[2] - WALL, (y0 + y1) / 2 - 0.9, house[2], (y0 + y1) / 2 + 0.9]),
                                (y1 >= house[3] - WALL - 0.01 and not any(o["kind"] == "entrance" and o.get("room") == r["name"] for o in openings),
                                 [(x0 + x1) / 2 - 0.9, house[3] - WALL, (x0 + x1) / 2 + 0.9, house[3]])):
                if edge and min(x1 - x0, y1 - y0) > 2.0:
                    openings.append({"kind": "window", "room": r["name"], "rect": rect_, "sill": 0.9})
                    break
    else:
        house = spec.get("house") or [0, 0, max(r["rect"][2] for r in rooms) + WALL, max(r["rect"][3] for r in rooms) + WALL]
    HW, HD = house[2] - house[0], house[3] - house[1]
    NX, NY = idx(HW), idx(HD)
    solid = np.ones((NY, NX), np.uint8)
    for r in rooms:
        x0, y0, x1, y1 = r["rect"]
        solid[max(0, idx(y0)):idx(y1), max(0, idx(x0)):idx(x1)] = 0
    for v in spec.get("voids", []):
        solid[max(0, idx(v[1])):idx(v[3]), max(0, idx(v[0])):idx(v[2])] = 0
    ops = fit_openings(openings, solid, NX, NY)
    walls = to_rects(solid)

    floors, coves, drapes, trays, furniture = [], [], {}, [], []
    kitchen, stair = None, None
    for r in rooms:
        x0, y0, x1, y1 = r["rect"]
        t = r.get("type", r["name"]).lower()
        rr = {"x0": x0, "y0": y0, "x1": x1, "y1": y1}
        fl = r.get("floor") or ("bath_tile" if "bath" in t else "kitchen_tile" if "kitchen" in t else "wood" if "bed" in t or "dress" in t else "marble")
        mat = FLOOR_MAT.get(fl, fl)
        if mat:
            floors.append({"name": r["name"], "material": mat, **rr})
        if fl == "carpet":
            furniture.append({"type": "rug", **rr, "material": "carpet_grey"})
        ceil = r.get("ceiling", "cove" if any(k in t for k in ("living", "drawing", "dining", "master", "lounge")) else "plain")
        if ceil in ("cove", "tray_diamond") and min(x1 - x0, y1 - y0) > 3.0:
            coves.append(r["name"])
            if ceil == "tray_diamond":
                trays.append(r["name"])
        if r.get("curtains"):
            drapes[r["name"]] = r["curtains"]
        elif any(k in t for k in ("bed", "living", "drawing", "dining", "lounge", "guest")):
            drapes[r["name"]] = "drape_beige"
        acc = r.get("accent")
        if acc:
            furniture.append({"type": "paint", "at": [0, 0], "room": r["name"], "wall": acc["wall"], "color": acc["color"]})
            if acc.get("panels") == "full":
                a0, a1 = (y0, y1) if acc["wall"] in ("x0", "x1") else (x0, x1)
                n = max(3, round((a1 - a0) / 1.1)) | 1
                step = (a1 - a0 - 0.2) / n
                cols = [[round(a0 + 0.1 + k * step + 0.06, 2), round(a0 + 0.1 + (k + 1) * step - 0.06, 2)] for k in range(n)]
                furniture.append({"type": "panel_wall", "at": [0, 0], "room": r["name"], "wall": acc["wall"], "color": acc["color"], "dado": [0.95, 1.0],
                                  "rows": [{"z": [1.08, 2.62], "inset": 0.15, "cols": cols}, {"z": [0.16, 0.88], "inset": 0.15, "cols": cols}]})
        if "kitchen" in t:
            if r.get("kitchen") == "galley":  # one run along the left wall, for narrow kitchens with doors at the ends
                kitchen = {"galley": {"x0": x0, "y0": y0 + 0.05, "y1": round(y1 - 1.0, 3)}}
            else:
                kitchen = r.get("kitchen") or kitchen_of(r["rect"])
        if "stair" in t:
            stair = stair_of(r["rect"])
        if r.get("furniture"):
            furniture += r["furniture"]
    auto = [r for r in rooms if not r.get("furniture") and r.get("furnish", "auto") == "auto" and "kitchen" not in r.get("type", "") and "stair" not in r.get("type", "")]
    furniture += furnish(auto, ops, spec.get("style", {}))
    plan = {"_about": f"{spec.get('name', 'house')}: built from spec.json by dream-house. Metres, x right, y down, origin at the house's top-left outer corner.",
            "height": spec.get("height", 3.05), "door_head": spec.get("door_head", 2.13), "arch_head": spec.get("arch_head", 2.45),
            "window_head": spec.get("window_head", 2.2), "house": [round(v, 3) for v in house],
            "rooms": {r["name"]: {"x0": r["rect"][0], "y0": r["rect"][1], "x1": r["rect"][2], "y1": r["rect"][3]} for r in rooms},
            "room_types": {r["name"]: r.get("type", r["name"]) for r in rooms},
            "openings": ops, "diag": spec.get("diag", []), "floors": floors, "coves": coves, "trays": trays, "drapes": drapes,
            "furniture": furniture, "palette": spec.get("palette", {}), "style": spec.get("style", {})}
    if kitchen:
        plan["kitchen"] = kitchen
    if stair:
        plan["stair"] = stair
    plan["site"] = spec["site"] if spec.get("site", {}).get("plot") else default_site(plan["house"], ops, spec.get("site", {}))
    if spec.get("sketch"):
        sk = dict(spec["sketch"])
        if "w" not in sk:
            try:
                from PIL import Image
                base = os.path.dirname(os.path.abspath(spec.get("_path", ".")))
                sk["w"], sk["h"] = Image.open(os.path.join(base, sk["file"])).size
            except OSError:
                pass
        plan["image"] = sk
    return plan, {"walls": walls, "floor": [{"x0": 0, "y0": 0, "x1": round(HW, 3), "y1": round(HD, 3)}]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    spec["_path"] = a.spec
    out = a.out or os.path.dirname(os.path.abspath(a.spec))
    os.makedirs(out, exist_ok=True)
    plan, walls = build(spec)
    json.dump(plan, open(os.path.join(out, "plan.json"), "w"), indent=1)
    json.dump(walls, open(os.path.join(out, "walls.json"), "w"), indent=1)
    print(f"{len(plan['rooms'])} rooms, {len(walls['walls'])} wall rects, {len(plan['openings'])} openings, "
          f"{len(plan['furniture'])} furniture items, house {plan['house'][2]:.2f} x {plan['house'][3]:.2f} m")


if __name__ == "__main__":
    main()
