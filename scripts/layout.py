"""Lay rooms out when the user has no sketch: a room list with sizes becomes rectangles in metres.

The layout follows how most single-storey homes are planned. A street front band holds the public rooms (drawing,
living, dining, entrance), a corridor runs through the middle, and the private rooms (bedrooms with their baths and
dressing rooms) sit at the back. Service rooms (kitchen, store, laundry) take the side band nearest the dining room.
Each band is packed left to right; rooms keep their asked area and are stretched to the band depth, so the walls line
up and every room touches the corridor (each one gets a door to it).

Coordinates: metres, x right, y down, y grows towards the street (the front of the house is the largest y).
"""
import math

PUBLIC = ("drawing", "living", "lounge", "dining", "entrance", "foyer", "lobby", "majlis", "family", "garage", "stair")
SERVICE = ("kitchen", "store", "laundry", "pantry", "utility", "servant")
PRIVATE = ("bedroom", "master", "bath", "toilet", "dressing", "study", "prayer", "guest", "kids")
WALL = 0.23
CORRIDOR = 1.4


def band_of(room):
    t = room.get("type", room["name"]).lower()
    if any(k in t for k in SERVICE):
        return "service"
    if any(k in t for k in PUBLIC):
        return "public"
    return "private"


SMALL = ("bath", "toilet", "dressing", "store", "laundry", "pantry", "wc")


def is_small(r):
    t = r.get("type", r["name"]).lower()
    return any(k in t for k in SMALL)


def pack(rooms, x0, depth, y0, k=1.0):
    """rooms side by side from x0, each as wide as its area / depth asks (at least 1.2 m); runs of small rooms
    (bath, dressing, store) share one column, stacked front to back, so a bath stays a bath-sized room."""
    cols, cur = [], []
    for r in rooms:
        if is_small(r):
            cur.append(r)
            continue
        if cur:
            cols.append(cur)
            cur = []
        cols.append([r])
    if cur:
        cols.append(cur)
    out, x = [], x0
    for col in cols:
        if len(col) == 1 and not is_small(col[0]):
            r = col[0]
            w = max(1.2, r["w"] * r["d"] / depth) * k
            out.append({**r, "rect": [round(x, 3), round(y0, 3), round(x + w, 3), round(y0 + depth, 3)]})
        else:
            w = max(max(min(r["w"], r["d"]) for r in col), 1.2) * k
            total = sum(r["w"] * r["d"] for r in col)
            y, avail = y0, depth - WALL * (len(col) - 1)
            for i, r in enumerate(col):
                h = avail * r["w"] * r["d"] / total
                y1 = y0 + depth if i == len(col) - 1 else y + h
                out.append({**r, "rect": [round(x, 3), round(y, 3), round(x + w, 3), round(y1, 3)]})
                y = y1 + WALL
        x += w + WALL
    return out, x - WALL


def auto_layout(room_list, plot_w=None):
    """room_list: [{name, type, w, d}] in metres (clear floor). Returns (rooms with rect, house [x0, y0, x1, y1])."""
    groups = {"public": [], "service": [], "private": []}
    for r in room_list:
        groups[band_of(r)].append(r)
    back = groups["private"]
    front = groups["public"] + groups["service"]
    d_back = max([r["d"] for r in back] or [3.6])
    d_front = max([r["d"] for r in front] or [4.0])
    y_back = WALL
    y_corr = y_back + d_back + WALL
    y_front = y_corr + CORRIDOR + WALL
    back_r, xb = pack(back, WALL, d_back, y_back)
    front_r, xf = pack(front, WALL, d_front, y_front)
    width = max(xb, xf) + WALL
    if plot_w and width > plot_w - 1.0:
        raise ValueError(f"the rooms need {width:.1f} m of width; the plot allows {plot_w - 1.0:.1f} m. Ask the user "
                         "which rooms can shrink, or plan a second storey.")
    for i, (row, xe, rr, d, y) in enumerate(((back_r, xb, back, d_back, y_back), (front_r, xf, front, d_front, y_front))):
        if row and xe < width - WALL - 0.01:  # widen every room of the shorter row in proportion, not just the last one
            n_walls = len(set(r["rect"][0] for r in row)) - 1
            k = (width - 2 * WALL - n_walls * WALL) / (xe - WALL - n_walls * WALL)
            row[:], xe2 = pack(rr, WALL, d, y, k)
            row[-1]["rect"][2] = round(width - WALL, 3)
    corridor = {"name": "corridor", "type": "hall", "rect": [WALL, round(y_corr, 3), round(width - WALL, 3), round(y_corr + CORRIDOR, 3)]}
    rooms = back_r + [corridor] + front_r
    house = [0.0, 0.0, round(width, 3), round(y_front + d_front + WALL, 3)]
    return rooms, house


def corridor_doors(rooms):
    """one door from every room to the corridor, 0.9 m wide, near the room's corridor-side middle."""
    corr = next(r for r in rooms if r["name"] == "corridor")
    cy0, cy1 = corr["rect"][1], corr["rect"][3]
    doors = []
    for r in rooms:
        if r is corr:
            continue  # a stacked small room that does not touch the corridor opens into its neighbour (see spec_to_plan)
        x0, y0, x1, y1 = r["rect"]
        mid = (x0 + x1) / 2
        a0, a1 = mid - 0.45, mid + 0.45
        if abs(y1 + WALL - cy0) < 0.05:
            doors.append({"kind": "door", "room": r["name"], "rect": [round(a0, 3), round(y1 - 0.05, 3), round(a1, 3), round(cy0 + 0.05, 3)], "swing": "-y"})
        elif abs(y0 - WALL - cy1) < 0.05:
            doors.append({"kind": "door", "room": r["name"], "rect": [round(a0, 3), round(cy1 - 0.05, 3), round(a1, 3), round(y0 + 0.05, 3)], "swing": "+y"})
    return doors


if __name__ == "__main__":
    demo = [{"name": "bed1", "type": "bedroom", "w": 4.0, "d": 4.2}, {"name": "bath1", "type": "bath", "w": 2.2, "d": 1.8},
            {"name": "bed2", "type": "bedroom", "w": 3.6, "d": 4.2}, {"name": "living", "type": "living", "w": 5.0, "d": 4.5},
            {"name": "kitchen", "type": "kitchen", "w": 3.2, "d": 3.0}]
    rooms, house = auto_layout(demo)
    for r in rooms:
        print(r["name"], r["rect"])
    print("house", house, "doors", len(corridor_doors(rooms)), "area", round(math.prod((house[2], house[3])), 1))
