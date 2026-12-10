"""The MET bungalow plan (samples/raw/bungalow_met.jpg, CC0) read into spec.json, the way the skill reads a sketch.

Pixel rectangles of each room's clear floor, doors and windows, read off the full-size scan on a 100 px grid. The
scale comes from the labels: bedrooms 16'-0", 14'-0", 13'-0" wide and 13'-0" deep give about 118 px per metre across
and 117 down (a hand drawing stretches one axis a little). Origin: the house's outer top-left corner, the larder's top.
The street (the verandah and the hall's front door) is at the bottom, where the engine expects it.
Run: python3 samples/bungalow/make_spec.py  -> samples/bungalow/spec.json
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OX, OY, SX, SY = 692, 520, 118.0, 117.0


def m(r):
    return [round((r[0] - OX) / SX, 3), round((r[1] - OY) / SY, 3), round((r[2] - OX) / SX, 3), round((r[3] - OY) / SY, 3)]


ROOMS = [
    ("bed1", "master bedroom", (722, 608, 1300, 1078), {"ceiling": "tray_diamond", "accent": {"wall": "x1", "color": "#9fb3b5", "panels": "full"}, "style": {"wood_bed": True}}),
    ("bed2", "bedroom", (1330, 608, 1830, 1078), {"accent": {"wall": "y0", "color": "#b9a58c"}}),
    ("bed3", "guest bedroom", (1850, 608, 2325, 1078), {}),
    ("passage", "corridor", (722, 1108, 2300, 1245), {"floor": "marble"}),
    ("kitchen", "kitchen", (2350, 720, 2750, 1205), {}),
    ("larder", "store", (2355, 525, 2595, 700), {}),
    ("living", "living", (722, 1275, 1305, 1745), {"accent": {"wall": "x0", "color": "#8fa077", "panels": "full"}}),
    ("hall", "entrance hall", (1340, 1275, 1665, 1745), {}),
    ("study", "drawing", (1695, 1275, 2200, 1745), {"accent": {"wall": "x1", "color": "#a58f7a"}}),
    ("lobby", "hall", (2225, 1245, 2500, 1420), {}),
    ("stores", "store", (2225, 1440, 2330, 1745), {}),
    ("wc", "toilet", (2515, 1295, 2750, 1410), {}),
    ("bath", "bath", (2390, 1440, 2750, 1745), {}),
]
OPENINGS = [
    ("door", "bed1", (800, 1070, 905, 1116), {"swing": "-y"}),
    ("door", "bed2", (1655, 1070, 1760, 1116), {"swing": "-y", "hinge_end": True}),
    ("door", "bed3", (1870, 1070, 1975, 1116), {"swing": "-y"}),
    ("door", "kitchen", (2318, 1100, 2362, 1200), {"swing": "+x"}),
    ("door", "living", (1195, 1237, 1300, 1283), {"swing": "+y", "hinge_end": True}),
    ("arch", "hall", (1440, 1237, 1560, 1283), {}),
    ("door", "study", (1660, 1500, 1700, 1600), {"swing": "+x"}),
    ("door", "living_hall", (1300, 1550, 1345, 1650), {"swing": "-x"}),
    ("arch", "lobby", (2230, 1237, 2300, 1283), {}),
    ("door", "stores", (2235, 1415, 2320, 1445), {"swing": "+y"}),
    ("door", "bath", (2395, 1415, 2500, 1445), {"swing": "+y"}),
    ("door", "wc", (2495, 1310, 2520, 1395), {"swing": "+x"}),
    ("door", "larder", (2400, 695, 2500, 725), {"swing": "-y"}),
    ("entrance", "hall", (1440, 1740, 1560, 1785), {}),
    ("window", "bed1", (780, 570, 860, 612), {"sill": 0.9}),
    ("window", "bed1", (1180, 570, 1250, 612), {"sill": 0.9}),
    ("window", "bed1", (688, 720, 728, 900), {"sill": 0.9}),
    ("window", "bed2", (1500, 570, 1660, 612), {"sill": 0.9}),
    ("window", "bed3", (2000, 570, 2170, 612), {"sill": 0.9}),
    ("window", "kitchen", (2745, 860, 2780, 1010), {"sill": 1.0}),
    ("window", "living", (688, 1320, 728, 1420), {"sill": 0.9}),
    ("window", "living", (885, 1740, 1150, 1785), {"sill": 0.9}),
    ("window", "study", (1820, 1740, 2050, 1785), {"sill": 0.9}),
    ("window", "bath", (2500, 1740, 2670, 1785), {"sill": 1.4}),
]
VOIDS = [(OX, OY, 2350, 575), (2600, OY, 2780, 700)]  # above the bedrooms and the open porch: outside the house

spec = {
    "name": "Bungalow (MET plan, CC0)",
    "units": "m",
    "height": 3.05,
    "house": m((OX, OY, 2780, 1785)),
    "style": {"region": "south_asia", "sofa_fabric": "velvet_taupe", "chandelier": True},
    "sketch": {"file": "../raw/bungalow_met.jpg", "origin_px": [OX, OY], "px_per_m": [SX, SY]},
    "rooms": [{"name": n, "type": t, "rect": m(r), **x} for n, t, r, x in ROOMS],
    "openings": [{"kind": k, "room": n, "rect": m(r), **x} for k, n, r, x in OPENINGS],
    "voids": [m(v) for v in VOIDS],
}
json.dump(spec, open(os.path.join(HERE, "spec.json"), "w"), indent=1)
print(f"{len(ROOMS)} rooms, {len(OPENINGS)} openings, house {spec['house'][2]:.2f} x {spec['house'][3]:.2f} m")
