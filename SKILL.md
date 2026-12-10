---
name: dream-house
description: Turn a house sketch, a floor plan photo, or just a list of rooms and sizes into a fully furnished, photoreal 3D home in Blender, with stills and a walkthrough film that starts at the gate. Runs a short interview first (home type, country and style, measurements, colours per room, furniture, gate and garden) so the build lands in one go, reads the sketch into exact numbers and checks its own reading, lays rooms out itself when there is no sketch, furnishes every room with door swings kept clear, and renders headless (Blender MCP optional for live viewing). Use it whenever someone wants their house, flat, villa or a plan they drew turned into 3D, renders, an interior design preview, a house tour video, or wants to see how a room, wardrobe, kitchen, gate or garden would look, even if they only say "make my house in 3D" or share a hand-drawn plan.
---

# Dream House

A sketch (or a room list) goes in; a finished, furnished home comes out: renders of every room and a film that opens
on the plan, builds the house on it, lands at the street gate and walks through every room. The quality bar is a
house the owner recognises as theirs, furnished the way people in their country furnish, with nothing that could not
be built (no wardrobe door hitting a counter, no bed blocking a door).

The work has four stages. Each one ends in something the user can check, so mistakes surface while they are cheap.

1. **Interview** (one sitting): what is being built, where, in what style, at what size.
2. **Plan**: the sketch read into numbers, checked against the sketch, confirmed once by the user.
3. **Build**: the engine builds and furnishes it; stills are rendered and reviewed by you before the user sees them.
4. **Film**: the tour is planned automatically, checked, and rendered only when the user says go (it takes hours).

## Setup (once per machine)

- Blender 4.2 or newer (`blender -v`). macOS: `/Applications/Blender.app/Contents/MacOS/Blender`.
- Python 3.10+ with numpy and Pillow (`pip install numpy pillow`).
- Free CC0 assets from Poly Haven: `python3 engine/fetch_assets.py` (about 1.5 GB, cached in `~/.blueprint/polyhaven`).
- Optional: the Blender MCP add-on, to open the result in a live Blender window. Everything works without it.

Every heavy step runs headless: `blender -b --factory-startup -P <script> -- <args>`.

## Stage 1: the interview

Read `references/intake.md` and follow it. The point is to ask everything that changes the build up front, in a
few grouped questions, instead of building, showing, and rebuilding. Use the AskUserQuestion tool when it exists
(it shows options and lets people pick fast); otherwise ask in plain text with numbered options.

The branches that matter:

- **Sketch with measurements**: read the labels; they beat pixels every time (sketches are never drawn to scale).
- **Sketch without measurements**: ask for the outer size and each room's size (offer feet or metres). If the user
  does not know, ask for the plot size and derive room sizes from the sketch's proportions, then confirm them.
- **No sketch**: ask for the room list with a size for each (offer typical sizes for their region so they can just
  accept them), and the plot size. `scripts/layout.py` lays the rooms out.
- **Photos** (optional, encouraged): a house they like or their current home. They pin materials, colours and
  furniture better than any description. Never require them.

End the interview with one confirmation sheet (rooms, sizes, colours, floors, ceilings, furniture notes, site) and
get a yes before building.

## Stage 2: the plan

Write `spec.json` (format in `references/spec.md`), then:

```
python3 scripts/spec_to_plan.py work/spec.json          # -> plan.json, walls.json (auto layout, kitchen, stair, furniture)
python3 scripts/validate_plan.py work/plan.json         # errors must be zero
python3 scripts/draw_plan.py work/plan.json work/walls.json --out work/plan.png [--sketch sketch.jpg]
```

Reading a sketch into the spec, in this order:

1. Orient it so the street (the gate, the main entrance) is at the bottom: the engine puts the front at the largest y.
2. Find the outer wall box in pixels and its labelled size; that gives px per metre on each axis separately
   (hand sketches stretch one axis more than the other).
3. Write every room as the rectangle of its clear floor, every door and window by where it sits along its wall,
   angled or curved walls as `diag` segments, and the voids where square walls must not be.
4. Put the calibration in `spec.sketch` (`origin_px`, `px_per_m`), run `draw_plan.py --sketch`, and read the match
   score and the overlay image. Precision below about 0.8 means walls drawn where the sketch has none; recall below
   about 0.7 means sketch walls you missed. Fix and re-run until it passes; usually two or three rounds.
5. Show the user `plan.png` (the clean drawing with sizes in metres and feet) and the overlay. One yes, then build.

`validate_plan.py` catches what makes a render look wrong or a house unlivable: overlapping rooms, a room with no
way in, furniture through a wall, a door swing blocked, a bed with no walking space. Fix every error; read every
warning and decide.

## Stage 3: build and stills

```
blender -b --factory-startup -P engine/build.py -- --plan work/plan.json --out work/out --shots auto --res 960x540 --samples 32
```

It builds every wall, door, window, floor, ceiling and piece of furniture as its own object and renders a still of
each room (`--shots auto`), plus a top-down "dollhouse". Before showing the user anything, look at every still
yourself (`references/review.md` has the checklist): a door leaf filling the frame, a black hole where a wall is
missing, furniture floating or sunk, a room too dark, a mirror showing a white disc (a light's highlight, not a
reflection). Fix and re-render. Then show the user the stills next to their photos if they gave any, and take their
changes in one round where possible.

Room features the engine knows (the spec turns them on): panelled accent walls with a dado rail, stepped diamond
ceilings, coves with LED lines, carved wooden headboards, a marble dressing room with a sit-down vanity whose doors
are all planned to open, kitchens with an island, a dog-leg stair, gate, ramp, street, porch, lawn, planter beds,
a garden washroom. `references/spec.md` lists their spec switches.

## Stage 4: the film

```
blender -b --factory-startup -P engine/film.py -- --plan work/plan.json --out work/film --res 1280x720 --samples 16 --tour_rooms 3 --blend --no-render
```

The film opens on the user's sketch, builds the house on it part by part, orbits, dives to the street, opens the gate
and walks the tour planned from the plan (entrance first, then room to room through shared doorways). Render a few
frames first to check them (`--from 12 --to 12.1`). A full film takes hours: measure seconds per frame on a few
frames, tell the user the estimate, and render only when they say go. `--step 2` halves the time for parts that will
be shown sped up; `--no-blur` cuts the cost of scenes full of moving parts. Frames on disk are skipped, so a stopped
render resumes.

## Things that cost a day each to learn

- Spinning ceiling fans strobe on every frame: keep them still.
- A point light near a mirror shows as a white disc in the glass: set its specular to 0.
- The paper plan sheet used in the opening must sit below the street, or the street disappears under it.
- A door beside a room corner cannot open past 90 degrees; plan furniture for that, do not fight it.
- Wardrobe doors sweep a quarter circle as wide as the door: keep counters, mirrors and cupboards out of it, or use
  narrower doors near them.
- Walking outside, the camera eye stays 1.62 m above whatever floor it is on (street, ramp, yard, steps, house).
- Sketch labels beat pixels; ask when a label is missing rather than guessing a size.
- Images the user brings stay with the user: never put their sketch, photos or address in a shared place.

## Files

- `scripts/`: `layout.py` (rooms from a list), `spec_to_plan.py`, `furnish.py`, `validate_plan.py`, `draw_plan.py`.
- `engine/`: `build.py` (the scene and the stills), `score.py` (sound on a film's clock),
  `gen_textures.py` (marbles, rugs, calligraphy drawn in code), `fetch_assets.py`.
- `references/`: `intake.md`, `spec.md`, `styles.md` (regional styles and typical room sizes), `review.md`.
- `samples/`: worked examples with their spec, plan and drawings.
