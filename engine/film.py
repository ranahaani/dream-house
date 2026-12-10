"""The building film: the sketch on the ground, the house and its plot built on it from parts flying in from every
side, an orbit, a dive to the street, the gate swinging open, then a tour planned from the plan: up to the entrance
and room to room through shared doorways (--tour_rooms N limits it; --spin turns a full circle in the first room).

It runs build.py in film mode (walls as blocks, floor as tiles, the sketch as ground), keys every part's flight and
the camera, and renders frames (resuming: frames on disk are skipped). It also writes timeline.json for the sound.

Run:
  blender -b --factory-startup -P engine/film.py -- --plan work/plan.json --out work/film --res 1920x1080 --samples 24
      [--tour_rooms 3] [--spin] [--step 2] [--from 0 --to 27] [--no-blur] [--blend] [--no-render]
"""
import json
import math
import os
import random
import sys
import time

import bpy
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build.py")
if "--" not in sys.argv:
    sys.argv.append("--")
if "--film" not in sys.argv:
    sys.argv.append("--film")
G = {"__file__": BUILD, "__name__": "plan3d_build"}
exec(compile(open(BUILD, encoding="utf-8").read(), BUILD, "exec"), G)
scene, P, OPTS, H, M = G["scene"], G["P"], G["OPTS"], G["H"], G["M"]
t_start = time.time()

FPS = 30
OUTDIR_ = str(OPTS.get("out", os.path.join(os.environ.get("BLUEPRINT_OUT", "blueprint-out"), "house", "film")))
OUTDIR = OUTDIR_
os.makedirs(OUTDIR, exist_ok=True)


def F(t):
    return 1 + int(round(t * FPS))


def T(f):
    return (f - 1) / FPS


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smoother(x):
    x = clamp(x)
    return x * x * x * (x * (6 * x - 15) + 10)


def bez(p0, p1, p2, p3, u):
    v = 1 - u
    return p0 * v ** 3 + p1 * 3 * v * v * u + p2 * 3 * v * u * u + p3 * u ** 3


def V3(x, y, z):
    p = P(x, y)
    return Vector((p.x, p.y, z))


# ---------------------------------------------------------------- the camera
T_PLAN, T_TILT, T_ORBIT, T_DIVE, T_SETTLE = 1.8, 7.0, 12.4, 15.6, 16.0


def hermite(keys, t):
    """keys: [(t, value)], smooth through every key, zero speed at both ends."""
    ts = [k[0] for k in keys]
    vs = [k[1] for k in keys]
    if t <= ts[0]:
        return vs[0]
    if t >= ts[-1]:
        return vs[-1]
    i = max(j for j in range(len(ts) - 1) if ts[j] <= t)
    m = []
    for j in range(len(ts)):
        if j == 0 or j == len(ts) - 1:
            m.append(0.0)
        else:
            m.append((vs[j + 1] - vs[j - 1]) / (ts[j + 1] - ts[j - 1]))
    h = ts[i + 1] - ts[i]
    s = (t - ts[i]) / h
    h00, h10, h01, h11 = 2 * s ** 3 - 3 * s ** 2 + 1, s ** 3 - 2 * s ** 2 + s, -2 * s ** 3 + 3 * s ** 2, s ** 3 - s ** 2
    return h00 * vs[i] + h10 * h * m[i] + h01 * vs[i + 1] + h11 * h * m[i + 1]


_HX0, _HY0, _HX1, _HY1 = G["PLAN"]["house"]
_PLOT = G["PLAN"]["site"]["plot"]
_CXP, _CYP = (_HX0 + _HX1) / 2, (_HY0 + _HY1) / 2
_K = max(_PLOT["x1"] - _PLOT["x0"], _PLOT["y1"] - _PLOT["y0"]) / 33.2  # the reference plot was 33 m deep
ORBIT = {  # elevation, azimuth (deg), distance, target x/y on the plan, lens
    "el": [(0, 90.0), (T_PLAN, 90.0), (T_TILT, 55.0), (T_ORBIT, 46.0)],
    "az": [(0, 270.0), (T_PLAN, 270.0), (T_TILT, 232.0), (T_ORBIT, 228.0)],  # 270: the sketch reads upright from above
    "dist": [(0, 42.0 * _K), (T_PLAN, 40.0 * _K), (T_TILT, 43.0 * _K), (T_ORBIT, 37.0 * _K)],
    "tx": [(0, _CXP), (T_PLAN, _CXP), (T_TILT, _CXP), (T_ORBIT, _CXP)],
    "ty": [(0, _CYP), (T_PLAN, _CYP), (T_TILT, _CYP + 0.06 * (_HY1 - _HY0)), (T_ORBIT, _CYP + 0.18 * (_HY1 - _HY0))],
    "lens": [(0, 40.0), (T_PLAN, 40.0), (T_TILT, 46.0), (T_ORBIT, 46.0)],
}


def look(loc, tgt, roll=0.0):
    f = (tgt - loc).normalized()
    hz = Vector((f.x, f.y, 0))
    up = Vector((0, 0, 1)) + (hz.normalized() * 0.05 if hz.length > 1e-6 else Vector((0, 0.05, 0)))
    r = f.cross(up).normalized()
    u = r.cross(f).normalized()
    m = Matrix((r, u, -f)).transposed()
    q = m.to_quaternion()
    if roll:
        q = q @ Quaternion((0, 0, 1), roll)
    return q


def orbit(t):
    el = math.radians(min(hermite(ORBIT["el"], t), 89.99))  # the spline overshoots 90 on the way in: never tip over the top
    az = math.radians(hermite(ORBIT["az"], t))
    dist = hermite(ORBIT["dist"], t)
    tgt = V3(hermite(ORBIT["tx"], t), hermite(ORBIT["ty"], t), 0.0)
    off = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * dist
    return tgt + off, tgt, hermite(ORBIT["lens"], t)


EYE = 1.62
SZ, STZ, RL, FY = G["SITE_Z"], G["STREET_Z"], G["RAMP_L"], G["PLAN"]["site"]["plot"]["y1"]
STEP_Y0, STEP_Y1 = G["HY1"] + 0.6, G["HY1"] + 1.5


def ground_z(x, y):
    """floor height under the walker: the house, three steps down to the yard, the ramp down to the street."""
    if y <= STEP_Y0:
        return 0.0
    if y <= STEP_Y1:
        return SZ * (y - STEP_Y0) / (STEP_Y1 - STEP_Y0)
    if y <= FY:
        return SZ
    if y <= FY + RL:
        return SZ + (STZ - SZ) * (y - FY) / RL
    return STZ


GXC = (G["gx0"] + G["gx1"]) / 2 + 0.6  # the walk passes through the main leaf's half of the gate
EXC = G["_ec"]  # the entrance's centre along the front
LAND_XY = (GXC, FY + RL + 1.6)  # the tour starts on the street, facing the closed gate
LAND = V3(*LAND_XY, EYE + STZ)
D_P0, D_T0, _ = orbit(T_ORBIT)
D_P1, D_P2 = V3(GXC, FY + 14.0, 9.0), V3(GXC, FY + 6.0, 2.0 + STZ)
GATE_AIM = (GXC - 0.5, FY - 0.2, SZ + 1.15)
D_T1, D_T2, D_T3 = V3(GXC, FY + 2.0, STZ), V3(GXC - 0.2, FY + 0.8, SZ + 0.8), V3(*GATE_AIM)

def catmull(pts, n=24):
    """centripetal Catmull-Rom through the points, densely sampled."""
    P_ = [Vector(p) for p in pts]
    P_ = [P_[0] * 2 - P_[1]] + P_ + [P_[-1] * 2 - P_[-2]]
    out = []
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        t0 = 0.0
        t1 = t0 + max((p1 - p0).length ** 0.5, 1e-4)
        t2 = t1 + max((p2 - p1).length ** 0.5, 1e-4)
        t3 = t2 + max((p3 - p2).length ** 0.5, 1e-4)
        for k in range(n):
            t = t1 + (t2 - t1) * k / n
            a1 = p0 * ((t1 - t) / (t1 - t0)) + p1 * ((t - t0) / (t1 - t0))
            a2 = p1 * ((t2 - t) / (t2 - t1)) + p2 * ((t - t1) / (t2 - t1))
            a3 = p2 * ((t3 - t) / (t3 - t2)) + p3 * ((t - t2) / (t3 - t2))
            b1 = a1 * ((t2 - t) / (t2 - t0)) + a2 * ((t - t0) / (t2 - t0))
            b2 = a2 * ((t3 - t) / (t3 - t1)) + a3 * ((t - t1) / (t3 - t1))
            out.append(b1 * ((t2 - t) / (t2 - t1)) + b2 * ((t - t1) / (t2 - t1)))
    out.append(P_[-2])
    return out


def prof(x, a=0.13, b=0.22):
    """trapezoid speed: speed up, walk, slow down; returns (distance fraction, speed fraction)."""
    x = clamp(x)
    vmax = 1 / (1 - a / 2 - b / 2)
    if x < a:
        return vmax * x * x / (2 * a), x / a
    if x < 1 - b:
        return vmax * (a / 2 + (x - a)), 1.0
    y = 1 - x
    return 1 - vmax * y * y / (2 * b), y / b


STEP = 0.6
SPEED = 0.8
WALK_PITCH = -0.06
# the tour, planned from the plan: in at the gate, up to the entrance, then room to room through shared doorways
ROOMS = G["PLAN"]["rooms"]
TYPES = G["PLAN"].get("room_types", {})
SKIP = ("corridor", "hall", "lobby", "store", "toilet", "bath", "stair", "dress")


def rooms_at(o, pad=0.35):
    out = []
    for n, r in ROOMS.items():
        if min(o["x1"], r["x1"] + pad) > max(o["x0"], r["x0"] - pad) and min(o["y1"], r["y1"] + pad) > max(o["y0"], r["y0"] - pad):
            out.append(n)
    return out


def room_of(x, y):
    return next((n for n, r in ROOMS.items() if r["x0"] <= x <= r["x1"] and r["y0"] <= y <= r["y1"]), None)


def crossing(o, frm):
    """the two points either side of a doorway, the one in room `frm` first"""
    cx, cy = (o["x0"] + o["x1"]) / 2, (o["y0"] + o["y1"]) / 2
    a, b = ((cx, o["y0"] - 0.55), (cx, o["y1"] + 0.55)) if o["axis"] == "x" else ((o["x0"] - 0.55, cy), (o["x1"] + 0.55, cy))
    return (a, b) if room_of(*a) == frm else (b, a)


def centre(n, k=0.0):
    r = ROOMS[n]
    return ((r["x0"] + r["x1"]) / 2, (r["y0"] + r["y1"]) / 2 + k)


HERO = ("sofa", "bed", "dining_table", "tv_wall", "showcase", "center_table", "wardrobe", "dresser", "dressing_master", "panel_wall")


def looks(n):
    """the room's own pieces worth seeing (sofa, bed, table, TV wall, panelled wall), else its far corners"""
    r = ROOMS[n]
    out = []
    for f in G["PLAN"]["furniture"]:
        if f["type"] not in HERO:
            continue
        if f.get("room") == n and f["type"] == "panel_wall":
            w_ = f["wall"]
            x = r[w_] if w_ in ("x0", "x1") else (r["x0"] + r["x1"]) / 2
            y = r[w_] if w_ in ("y0", "y1") else (r["y0"] + r["y1"]) / 2
            out.append(((x, y, 1.5), 2.6))
        elif "x0" in f and r["x0"] <= (f["x0"] + f["x1"]) / 2 <= r["x1"] and r["y0"] <= (f["y0"] + f["y1"]) / 2 <= r["y1"]:
            out.append((((f["x0"] + f["x1"]) / 2, (f["y0"] + f["y1"]) / 2, 0.9), 2.4))
    if "kitchen" in TYPES.get(n, n).lower() and "kitchen" in G["PLAN"]:
        K = G["PLAN"]["kitchen"]
        if "galley" in K:
            out.append(((K["galley"]["x0"] + 0.3, (K["galley"]["y0"] + K["galley"]["y1"]) / 2, 1.0), 2.6))
        else:
            out.append((((K["top"][0] + K["top"][1]) / 2, K["top"][2] + 0.3, 1.0), 2.6))
    if not out:
        cs = [(r["x0"] + 0.4, r["y0"] + 0.4), (r["x1"] - 0.4, r["y0"] + 0.4), (r["x1"] - 0.4, r["y1"] - 0.4)]
        out = [((x, y, 1.1), 2.2) for x, y in cs]
    return out[:3]


def plan_tour(limit):
    doors = [o for o in G["PLAN"]["openings"] if o["kind"] in ("door", "arch")]
    graph = {}
    for o in doors:
        rs = rooms_at(o)
        for a_ in rs:
            for b_ in rs:
                if a_ != b_:
                    graph.setdefault(a_, []).append((b_, o))
    ent = max((o for o in G["PLAN"]["openings"] if o["kind"] == "entrance"), key=lambda o: o["y1"], default=None)
    start = room_of(EXC, (ent["y0"] - 0.6) if ent else _HY1 - 0.8) or next(iter(ROOMS))
    tour = [("look", [(GATE_AIM, 1.2), ((EXC, FY - 6.0, SZ + 1.4), 1.8)]),  # the main gate swings open
            ("walk", [(GXC, FY + 1.6), (GXC, FY - 0.4), ((GXC + EXC) / 2, FY - 2.4), (EXC, STEP_Y1 + 0.2), (EXC, STEP_Y0 - 0.2)]
             + ([(EXC, ent["y1"] + 0.5), (EXC, ent["y0"] - 1.0)] if ent else [(EXC, _HY1 - 0.7)]), None)]
    seen, cur, visited = {start}, start, 0
    if OPTS.get("spin"):  # walk to the middle of the first room and turn a full circle
        cx_, cy_ = centre(start)
        tour.append(("walk", [(cx_, cy_ + 0.3)], None))
        a0 = math.atan2(-(cy_ - (_HY1 - 0.7)), 0.0)
        tour.append(("look", [((cx_ + 3 * math.cos(a0 + math.radians(k * 60)), cy_ - 3 * math.sin(a0 + math.radians(k * 60)), 1.25), 0.85)
                              for k in range(1, 7)]))
        visited += 1
    elif not any(k in TYPES.get(start, start).lower() for k in SKIP):
        tour.append(("look", looks(start)))
        visited += 1
    order = [start]
    while visited < limit:  # breadth-first from the current room: the nearest unseen room worth showing
        frontier, prev = [cur], {cur: None}
        found = None
        while frontier and not found:
            nxt = []
            for u in frontier:
                for v, o in graph.get(u, []):
                    if v not in prev:
                        prev[v] = (u, o)
                        if v not in seen and not any(k in TYPES.get(v, v).lower() for k in SKIP):
                            found = v
                            break
                        nxt.append(v)
                if found:
                    break
            frontier = nxt
        if not found:
            break
        path, v = [], found
        while prev[v]:
            u, o = prev[v]
            path.append((u, o))
            v = u
        pts = []
        for u, o in reversed(path):
            pts += list(crossing(o, u))
        pts.append(centre(found))
        tour.append(("walk", pts, None))
        tour.append(("look", looks(found)))
        seen.add(found)
        order.append(found)
        cur = found
        visited += 1
    print("tour rooms:", " > ".join(order))
    return tour


TOUR = plan_tour(int(OPTS.get("tour_rooms", 99)))


def near(a, ref):
    while a - ref > math.pi:
        a -= 2 * math.pi
    while a - ref < -math.pi:
        a += 2 * math.pi
    return a


def aim_angles(p, tgt):
    e = Vector((tgt[0] - p.x, tgt[1] - p.y))
    yaw = math.atan2(-e.y, e.x)  # world yaw: plan y is flipped
    return yaw, math.atan2(tgt[2] - EYE - ground_z(p.x, p.y), max(0.1, e.length))


def tour_samples():
    """per-frame (plan position, yaw, pitch, walked distance, speed fraction) from T_SETTLE on"""
    d0 = D_T3 - LAND
    cur, yaw, pitch = Vector(LAND_XY), math.atan2(d0.y, d0.x), math.atan2(d0.z, Vector((d0.x, d0.y)).length)
    out, walked = [], 0.0
    for seg in TOUR:
        if seg[0] == "look":
            keys_t, keys_y, keys_p, tt = [0.0], [yaw], [pitch], 0.0
            for tgt, dur in seg[1]:
                tt += dur
                yw, pt = aim_angles(cur, tgt)
                keys_t.append(tt)
                keys_y.append(near(yw, keys_y[-1]))
                keys_p.append(pt)
            n = int(round(tt * FPS))
            for k in range(n):
                t = k / FPS
                out.append((cur.copy(), hermite(list(zip(keys_t, keys_y)), t), hermite(list(zip(keys_t, keys_p)), t), walked, 0.0))
            yaw, pitch = keys_y[-1], keys_p[-1]
            continue
        _, pts, aim = seg
        dense = [Vector(p) for p in catmull([tuple(cur)] + list(pts))]
        cum = [0.0]
        for a_, b_ in zip(dense, dense[1:]):
            cum.append(cum[-1] + (b_ - a_).length)
        L = cum[-1]

        def at(sv):
            sv = clamp(sv, 0, L)
            i = next((k for k in range(len(cum) - 1) if cum[k + 1] >= sv), len(cum) - 2)
            sg = cum[i + 1] - cum[i]
            return dense[i].lerp(dense[i + 1], (sv - cum[i]) / sg if sg > 0 else 0)

        dur = L / SPEED + 1.0
        ab = min(0.35, 1.0 / dur)
        n = int(round(dur * FPS))
        y_start, p_start = yaw, pitch
        for k in range(n + 1):
            frac, sp = prof(k / n, ab, ab)
            sv = frac * L
            p = at(sv)
            if aim:
                yw, pt = aim_angles(p, aim)
            else:
                q = at(sv + 1.0) if sv + 1.0 <= L else at(L) + (at(L) - at(L - 0.3)).normalized() * (sv + 1.0 - L)
                yw, pt = math.atan2(-(q.y - p.y), q.x - p.x), WALK_PITCH
            yw = near(yw, yaw)
            kb = smoother(k / FPS / 1.1)
            yaw = y_start + (near(yw, y_start) - y_start) * kb if kb < 1 else yw
            pitch = p_start + (pt - p_start) * kb
            out.append((p.copy(), yaw, pitch, walked + sv, sp))
        walked += L
        cur = Vector(pts[-1])
    return out


TS = tour_samples()
_ent = max((o for o in G["PLAN"]["openings"] if o["kind"] == "entrance"), key=lambda o: o["y1"], default=None)
if _ent:
    _k = next((i for i, a_ in enumerate(TS) if a_[0].y < _ent["y0"]), None)
    if _k is not None:
        print(f"camera passes the entrance at {T_SETTLE + _k / FPS:.2f} s")
json.dump([[round(a[0].x, 3), round(a[0].y, 3)] for a in TS], open(os.path.join(HERE, "tour_path.json"), "w"))
T_WALK_END = T_SETTLE + len(TS) / FPS
T_END = T_WALK_END + 0.5
NF = int(round(T_END * FPS))
print(f"tour {len(TS) / FPS:.1f} s, film {T_END:.1f} s, {NF} frames")


def cam_at(t):
    """location, rotation, lens at time t"""
    if t <= T_ORBIT:
        loc, tgt, lens = orbit(t)
        return loc, look(loc, tgt), lens, 0.0
    if t <= T_DIVE:
        u = smoother((t - T_ORBIT) / (T_DIVE - T_ORBIT))
        loc = bez(D_P0, D_P1, D_P2, LAND, u)
        tgt = bez(D_T0, D_T1, D_T2, D_T3, u)
        lens = 46 + (20 - 46) * smoother(u * 1.15 - 0.1)
        return loc, look(loc, tgt), lens, 0.0
    if t <= T_SETTLE:
        return LAND, look(LAND, D_T3), 20.0, 0.0
    p2, yw, pt, s, sp = TS[min(len(TS) - 1, int(round((t - T_SETTLE) * FPS)))]
    pos = V3(p2.x, p2.y, EYE + ground_z(p2.x, p2.y))
    d = Vector((math.cos(yw), math.sin(yw), 0))
    tgt = pos + Vector((d.x * math.cos(pt), d.y * math.cos(pt), math.sin(pt))) * 3.0
    ph = s / STEP
    r = d.cross(Vector((0, 0, 1))).normalized()
    pos = pos + Vector((0, 0, 0.012 * math.sin(2 * math.pi * ph) * sp)) + r * (0.008 * math.sin(math.pi * ph) * sp)
    roll = math.radians(0.4) * math.sin(math.pi * ph) * sp
    return pos, look(pos, tgt, roll), 20.0, s


cd = bpy.data.cameras.new("film_cam")
cd.sensor_width = 36
cd.clip_start = 0.04
cd.clip_end = 300
cam = bpy.data.objects.new("film_cam", cd)
scene.collection.objects.link(cam)
cam.rotation_mode = "QUATERNION"
scene.camera = cam
CAM = [cam_at(T(f)) for f in range(1, NF + 1)]
prev = None
for f, (loc, q, lens, _) in zip(range(1, NF + 1), CAM):
    if prev is not None and prev.dot(q) < 0:
        q = -q
    prev = q
    cam.location = loc
    cam.rotation_quaternion = q
    cd.lens = lens
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_quaternion", frame=f)
    cd.keyframe_insert("lens", frame=f)
cam_z = [c[0].z for c in CAM]
f_inside = next(f for f in range(1, NF + 1) if T(f) > T_ORBIT and cam_z[f - 1] < 2.6)
print(f"tour {T_WALK_END - T_SETTLE:.1f} s, inside at {T(f_inside):.2f} s")

# ---------------------------------------------------------------- the build: every part flies in from somewhere around
rng = random.Random(61)
WAVES = {"site": (0.9, 2.6), "floor": (1.5, 3.0), "boundary": (3.2, 5.6), "servant": (4.2, 5.9), "openings": (6.0, 7.6),
         "rug": (6.5, 7.2), "builtin": (6.7, 8.6), "furniture": (7.4, 9.5), "garden": (8.0, 9.8), "decor": (8.8, 10.2)}
parts = [(o, st) for o, st in G["PARTS"] if st in WAVES or st == "walls"]
groups = {}
for o, st in parts:
    groups.setdefault(st, []).append(o)
sched = []
for st, objs in groups.items():
    if st == "walls":
        for o in objs:
            c = o.get("course", 0)
            ts = 2.2 + c * 0.66 + (-o.location.y + 12) / 24 * 0.6 + rng.random() * 0.35
            sched.append((o, st, ts, 0.8 + rng.random() * 0.45))
        continue
    a, b = WAVES[st]
    objs = sorted(objs, key=lambda o: -o.location.y + rng.uniform(-1.5, 1.5))
    for i, o in enumerate(objs):
        ts = a + (b - a) * (i / max(1, len(objs) - 1)) + rng.uniform(-0.12, 0.12)
        dur = (0.7 + rng.random() * 0.35) if st == "floor" else (0.9 + rng.random() * 0.5)
        sched.append((o, st, max(0.6, ts), dur))


def back(u, s=1.15):
    return 1 + (s + 1) * (u - 1) ** 3 + s * (u - 1) ** 2


events = []
t_key = time.time()
for o, st, ts, dur in sched:
    rest_l, rest_r, rest_s = o.location.copy(), o.rotation_euler.copy(), o.scale.copy()
    land = ts + dur
    cam_pos = CAM[min(NF, F(land)) - 1][0]
    heavy = o.type == "EMPTY" or st in ("site", "boundary")
    if rng.random() < 0.12 and not heavy:
        off = (cam_pos - rest_l) * rng.uniform(0.45, 0.75)
    else:
        az = rng.uniform(0, 2 * math.pi)
        el = rng.uniform(0.1, 1.1)
        off = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * rng.uniform(9, 24)
    lift = Vector((0, 0, rng.uniform(1.2, 3.5)))
    axis = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
    spin = axis * rng.uniform(0.6, 1.4)
    f0, f1 = F(ts), F(land)
    o.scale = (0, 0, 0)
    o.location = rest_l + off
    o.keyframe_insert("scale", frame=f0 - 1)
    o.keyframe_insert("location", frame=f0 - 1)
    for f in range(f0, f1 + 1):
        u = clamp((T(f) - ts) / dur)
        w = 1 - back(u)
        o.location = rest_l + off * (w * w) + lift * (2 * w * (1 - w))
        o.rotation_euler = (rest_r.x + spin.x * w, rest_r.y + spin.y * w, rest_r.z + spin.z * w)
        k = 0.55 + 0.45 * (1 - w)
        o.scale = (rest_s.x * k, rest_s.y * k, rest_s.z * k)
        o.keyframe_insert("location", frame=f)
        o.keyframe_insert("rotation_euler", frame=f)
        o.keyframe_insert("scale", frame=f)
    o.location, o.rotation_euler, o.scale = rest_l, rest_r, rest_s
    events.append({"t": round(land, 3), "launch": round(ts, 3), "stage": st, "name": o.name.split(".")[0],
                   "size": round(max(o.dimensions) if o.type == "MESH" else 0.8, 3)})
print(f"keyed {len(sched)} parts in {time.time() - t_key:.1f} s")

# ---------------------------------------------------------------- the main gate swings open as the tour starts
hinge = bpy.data.objects.new("gate_hinge", None)
scene.collection.objects.link(hinge)
hinge.location = V3(G["gx1"] - 0.2, (G["GY0"] + G["GY1"]) / 2, 0.0)
bpy.context.view_layer.update()
for o in [o for o in bpy.data.objects if o.get("gate_leaf") == "main"]:
    o.parent = hinge
    o.matrix_parent_inverse = hinge.matrix_world.inverted()
for tt, ang in ((T_SETTLE + 0.25, 0.0), (T_SETTLE + 2.6, -92.0)):
    hinge.rotation_euler = (0, 0, math.radians(ang))
    hinge.keyframe_insert("rotation_euler", frame=F(tt))

# ---------------------------------------------------------------- the ceiling closes over the camera as it drops in
ceil = G["ceiling"]
for o, st in G["PARTS"]:
    if st == "ceiling" and o is not ceil and o.parent is None:
        o.parent = ceil
        o.matrix_parent_inverse = ceil.matrix_world.inverted()
for f in range(1, NF + 1):
    t = T(f)
    z = cam_z[f - 1]
    show = t > T_ORBIT and z < 7.5
    ceil.location = (0, 0, max(0.0, z - H + 0.45) if show else 30.0)
    ceil.scale = (1, 1, 1) if show else (0, 0, 0)
    ceil.keyframe_insert("location", frame=f)
    ceil.keyframe_insert("scale", frame=f)

# ---------------------------------------------------------------- light: from the dollhouse's high sun to the low afternoon sun inside
ground, aim_sun, sun, bg, studio_bg = G["ground"], G["aim_sun"], G["sun"], G["bg"], G["studio"]
G["backdrop"](False)
scene.render.film_transparent = False
M["shade"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 3.0
for f in range(1, NF + 1):
    t = T(f)
    k = smoother((6.0 - cam_z[f - 1]) / 4.2) if t > T_ORBIT else 0.0
    aim_sun(228 + 10 * k, 47 - 28 * k)
    G["so"].keyframe_insert("rotation_euler", frame=f)
    sun.energy = 4.6 + 0.4 * k
    sun.keyframe_insert("energy", frame=f)
    bg.inputs["Strength"].default_value = 0.55 + 0.3 * k
    bg.inputs["Strength"].keyframe_insert("default_value", frame=f)
    scene.view_settings.exposure = 0.55 * k
    studio_bg.inputs["Strength"].default_value = 0.3 + 0.05 * k
    studio_bg.inputs["Strength"].keyframe_insert("default_value", frame=f)
    scene.view_settings.keyframe_insert("exposure", frame=f)
ground.hide_render = False
ground.keyframe_insert("hide_render", frame=1)
ground.hide_render = True
ground.keyframe_insert("hide_render", frame=f_inside)

# ---------------------------------------------------------------- timeline for the sound
steps = []
last = 0
for f in range(1, NF + 1):
    s = CAM[f - 1][3]
    n = int(s / STEP)
    if n > last:
        steps.append(round(T(f), 3))
        last = n
TL = {"duration": T_END, "fps": FPS, "T": {"plan": T_PLAN, "tilt": T_TILT, "orbit": T_ORBIT, "dive": T_DIVE, "settle": T_SETTLE,
                                          "walk_end": T_WALK_END, "inside": round(T(f_inside), 3)},
      "parts": sorted(events, key=lambda e: e["t"]), "steps": steps}
json.dump(TL, open(os.path.join(HERE, "timeline.json"), "w"), indent=0)
print(f"timeline: {len(events)} landings, {len(steps)} steps")

# ---------------------------------------------------------------- render
scene.render.fps = FPS
scene.frame_start = 1
scene.frame_end = NF
if "from" in OPTS:
    scene.frame_start = F(float(OPTS["from"]))
if "to" in OPTS:
    scene.frame_end = min(NF, F(float(OPTS["to"])))
scene.frame_step = int(OPTS.get("step", 1))
scene.render.use_motion_blur = not OPTS.get("no-blur")  # --no-blur: much faster on scenes with many moving parts
scene.render.motion_blur_shutter = 0.5
scene.render.use_persistent_data = True
scene.render.use_overwrite = False  # resume: frames already on disk are skipped
scene.render.film_transparent = False
scene.render.filepath = os.path.join(OUTDIR, "f_")
scene.render.image_settings.file_format = "PNG"
print(f"set up in {time.time() - t_start:.1f} s; frames {scene.frame_start}-{scene.frame_end} step {scene.frame_step}")
if OPTS.get("blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUTDIR, "film.blend"))
if OPTS.get("debug-cam"):
    for tt in (0.3, 1.0, 2.6, 4.0):
        scene.frame_set(F(tt))
        mw = cam.matrix_world
        print("cam", tt, "loc", tuple(round(v, 2) for v in mw.translation), "up", tuple(round(v, 3) for v in mw.to_3x3() @ Vector((0, 1, 0))),
              "fwd", tuple(round(v, 3) for v in mw.to_3x3() @ Vector((0, 0, -1))))
if OPTS.get("no-ground"):
    bpy.data.objects.remove(ground, do_unlink=True)
if OPTS.get("debug-ray"):
    # what sits under a pixel: --debug-ray "t:u:v,t:u:v" with u, v in 0..1 from the top-left
    dg = bpy.context.evaluated_depsgraph_get()
    for spec in str(OPTS["debug-ray"]).split(","):
        tt, uu, vv = map(float, spec.split(":"))
        scene.frame_set(F(tt))
        dg = bpy.context.evaluated_depsgraph_get()
        mw = cam.matrix_world
        fr = [mw @ c for c in cam.data.view_frame(scene=scene)]  # top-right, bottom-right, bottom-left, top-left
        top = fr[3].lerp(fr[0], uu)
        bot = fr[2].lerp(fr[1], uu)
        tgt_ = top.lerp(bot, vv)
        org = mw.translation
        dirv = (tgt_ - org).normalized()
        chain = []
        for _ in range(6):  # step through glass to the first opaque thing
            hit, loc_, nor_, idx_, ob_, _ = scene.ray_cast(dg, org, dirv)
            if not hit:
                chain.append("sky")
                break
            chain.append(f"{ob_.name}@{tuple(round(v, 2) for v in loc_)}")
            if "glass" not in ob_.name:
                break
            org = loc_ + dirv * 0.002
        print("ray", spec, " -> ".join(chain))
if OPTS.get("stills"):
    for tt in str(OPTS["stills"]).split(","):
        scene.frame_set(F(float(tt)))
        scene.render.filepath = os.path.join(OUTDIR, f"still_{float(tt):05.2f}.png")
        bpy.ops.render.render(write_still=True)
    print(f"stills in {time.time() - t_start:.1f} s")
elif not OPTS.get("no-render"):
    bpy.ops.render.render(animation=True)
    print(f"rendered in {time.time() - t_start:.1f} s")
