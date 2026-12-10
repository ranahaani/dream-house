# spec.json

What the interview and the sketch reading produce; `scripts/spec_to_plan.py` turns it into the engine's plan.
Units: metres, or `"units": "ft"` and every length in feet (converted once). Axes: x to the right, y down the page,
origin at the house's top-left outer corner, **the street side at the largest y**.

```json
{
  "name": "Sara's house",
  "units": "ft",
  "height": 10, "wall": 0.75,
  "house": [0, 0, 40, 60],
  "style": {"region": "south_asia", "sofa_fabric": "velvet_taupe", "chandelier": true, "wood_bed": true},
  "palette": {"walls": "#ddd0b3", "exterior": "#b5bcc4", "trim": "#17191c"},
  "sketch": {"file": "sketch.jpg", "origin_px": [80, 120], "px_per_m": [40.0, 40.0]},
  "rooms": [
    {"name": "master", "type": "master bedroom", "rect": [24, 0.75, 39.25, 16],
     "floor": "carpet", "ceiling": "tray_diamond", "curtains": "drape_champagne",
     "accent": {"wall": "x1", "color": "#a9b8ba", "panels": "full"}},
    {"name": "kitchen", "type": "kitchen", "rect": [0.75, 20, 14, 30]}
  ],
  "openings": [
    {"kind": "door", "room": "master", "rect": [22.5, 13, 24.5, 16], "swing": "+x", "hinge_end": true},
    {"kind": "window", "room": "master", "rect": [29, -0.1, 35, 0.8], "sill": 1.25},
    {"kind": "entrance", "room": "hall", "rect": [18, 59.2, 23, 60]},
    {"kind": "door", "room": "lounge", "rect": [18, 40, 22, 40.8], "swing": "-y", "double": true}
  ],
  "voids": [[16, 38, 18.5, 40]],
  "diag": [{"kind": "wall", "a": [16, 40], "b": [18.5, 37.5]},
           {"kind": "arch", "a": [16, 50], "b": [16.5, 51]}],
  "site": {"plot": {"x0": -5, "y0": -12, "x1": 45, "y1": 82}, "gate": [2, 18], "boundary_h": 1.8}
}
```

## rooms

- `name`: unique, lower case. `type`: free text; the words in it pick the furnishing rule and defaults:
  bedroom / master / guest / kids, bath / toilet, dressing, living / lounge / family, drawing / majlis, dining,
  kitchen, store / laundry / pantry, hall / corridor / lobby / entrance, stair, garage.
- `rect` `[x0, y0, x1, y1]`: the clear floor (inside the walls). Leave `rect` out of every room to auto-lay them out;
  then give `w` and `d` (clear width and depth).
- `floor`: `marble` (default), `wood`, `tile`, `kitchen_tile`, `carpet`.
- `ceiling`: `plain`, `cove` (false ceiling round the edge with an LED line), `tray_diamond` (cove plus stepped
  diamonds and a fan mount).
- `curtains`: a drape material name (`drape_beige`, `drape_champagne`, `drape_maroon`, `drape_sage`, `drape_blue`).
- `accent`: `{"wall": "x0|x1|y0|y1", "color": "#rrggbb", "panels": "none|full"}`. `full` adds two rows of frame
  mouldings with a dado rail, painted the accent colour.
- `furnish`: `auto` (default) or `none`. `furniture`: an explicit list in the engine's format; replaces the auto set.
- `style`: per-room overrides of the house style (`bed_fabric`, `sofa_fabric`, `rug`, `wood_bed`, `chandelier`).

## openings

- `kind`: `door`, `window`, `arch`, `entrance` (the main door, built as carved double doors).
- `rect`: drawn over the wall it sits in; the across size is snapped to the wall automatically, so be generous.
- `swing` (doors): the direction the leaf opens into, `+x`, `-x`, `+y`, `-y`. `hinge_end`: hinge at the far end of
  the opening instead of the near one. `double`: two leaves.
- `sill` (windows): height of the sill in metres (feet if the spec is in feet). A typical window head is 2.2 m.

## voids and diag

Square walls come from "house box minus rooms". Where the real wall is angled or curved, clear the square wall with a
`void` rectangle and draw the real line in `diag`: `wall`, `door` (an angled doorway with lintel and leaf), `arch`
(an open curved arch, one segment per piece of the curve), `pier` (a thicker post where two arches meet).

## site (optional)

`plot` rectangle, `gate` [x0, x1] along the street wall, `boundary_h` (top of the boundary wall above the house
floor), `boundary_t`, `garden` rectangle, `lawn_centre` + `lawn_r` (a quarter-circle front lawn), `servant`
(outbuildings). Leave it out to build the house on a plain ground.
