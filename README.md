# Dream House

**Turn a house sketch, or just a list of rooms, into a fully furnished 3D home in Blender.**

A Claude skill. It asks a few questions (what you are building, where, which style, the sizes, the colours), reads
your sketch into exact numbers and checks its own reading, lays rooms out itself when there is no sketch, furnishes
every room so every door still opens, and renders every room headless in Blender.

<p align="center"><img src="docs/demo.webp" width="960" alt="Claude Code gets a sketch, the house builds itself on it part by part, then a house tour"></p>

<p align="center"><b><a href="https://youtu.be/HIVZBWWqB78">Watch the full demo on YouTube (39 s)</a></b></p>

## From a sketch

<p align="center"><img src="docs/sketch_to_house.jpg" width="900" alt="The sketch, the house built from it, its living room, and the view from inside"></p>

One sketch in (an 8.70 x 8.40 m, two-bedroom plan with a column grid), one request: *"Make this sketch a 3D house."* The
skill read 9 rooms and 18 doors and windows from the labels, drew its reading back over the sketch (every wall it
drew lands on a wall in the drawing), built and furnished it in Blender and filmed it building itself. This is a first
version: some framing and furniture choices still need a human eye, and contributions are very welcome.

## What you get

<p align="center"><img src="docs/gallery.jpg" width="900" alt="Renders of the house: overview, master bedroom, living, dining, drawing room, kids bedroom"></p>

Everything above came from this request and nothing else: *"3 bedrooms (a master with a dressing room), 2 baths, a
drawing room, a living room, dining, a kitchen and a store, South Asian style, a panelled sage wall in the drawing
room and a blue-grey one in the master."* No sketch. The skill laid the rooms out, put in the doors and windows,
furnished every room, checked the plan, built it and rendered it.

## How it works

1. **Interview.** A few grouped questions with sensible defaults: home type, country (it sets the styles, the usual
   rooms and the units people think in), a sketch or a room list, sizes, colours per room, floors, ceilings,
   furniture, gate and garden. It ends with one confirmation sheet, so the build lands in one go.
2. **Plan.** The sketch becomes numbers (dimension labels beat pixels). The skill draws its reading back over the
   sketch, scores the match and fixes it before you see it. No sketch? `layout.py` lays the rooms out: public rooms to
   the street, bedrooms with their baths and dressing rooms at the back, a corridor between.
3. **Check.** `validate_plan.py` refuses a plan with overlapping rooms, a room with no way in, furniture through a
   wall or a door swing that is blocked.

   <img src="docs/plan.jpg" width="640" alt="The plan drawing the user confirms: rooms with sizes in metres and feet, doors with swing arcs, windows in blue">

4. **Build.** Every wall, door, window, floor, ceiling and piece of furniture is its own object; free CC0 models and
   textures from Poly Haven; a still of every room plus a dollhouse view.

## Quick start

```bash
git clone https://github.com/ranahaani/dream-house ~/.claude/skills/dream-house
cd ~/.claude/skills/dream-house
pip install numpy pillow
python3 engine/fetch_assets.py          # free CC0 models and textures, about 1.5 GB, once
python3 engine/gen_textures.py          # marbles, rugs and borders drawn in code
```

Then ask Claude: *"Make my house in 3D"* and attach a sketch, or describe the rooms.

Or run the pipeline yourself on the sample:

```bash
python3 scripts/spec_to_plan.py samples/roomlist/spec.json
python3 scripts/validate_plan.py samples/roomlist/plan.json
python3 scripts/draw_plan.py samples/roomlist/plan.json samples/roomlist/walls.json --out plan.png
blender -b --factory-startup -P engine/build.py -- --plan samples/roomlist/plan.json --out out --shots auto --res 1280x720 --samples 24
```

Needs Blender 4.2 or newer and Python 3.10+. Tested on Blender 5.3, macOS.

## Features

- Rooms from a sketch (labels read, axes calibrated separately) or from a room list (automatic layout).
- Furnishing by room type: beds with side tables and wardrobes, sofa sets with a TV wall, dining with a showcase,
  baths, an L kitchen with an island, a dog-leg stair, a marble dressing room with a sit-down vanity.
- Finishes: panelled accent walls with a dado rail, cove ceilings with LED lines, stepped diamond ceilings, wood,
  marble, tile or carpet floors, curtains, any wall colour as `#rrggbb`.
- Outside: boundary wall with piers, a steel gate, a ramp with a drain and bollards, the street, a car porch, a lawn,
  planter beds.
- Angled and curved walls and arches, read straight from the sketch.
- Regional styles and typical room sizes for South Asia, the Gulf, Europe, North America and more.

## Roadmap (v0.1 is the first public version)

- [ ] Walkthrough film for any plan: the plan builds itself, the camera lands at the gate, the gate opens and the
      tour walks every room (working on one reference house; being generalised).
- [ ] Step-by-step breakdown demo: sketch, what was read, the overlay score, the plan, the build in layers, the result.
- [ ] Test suite (skill-creator evals): labelled sketch, sketch without sizes, room list, a complex mansion, edge
      cases (rooms that do not add up, feet vs metres, street at the top, one room only), interview quality, and
      automatic render checks (no black frames, no door leaf filling a frame, no dark rooms).
- [ ] Kitchen and dressing room that turn to face away from the room's door (today they assume a fixed side).
- [ ] Two storeys.
- [ ] Blender MCP mode to open the result live and move around it.
- [ ] Release check script (secrets, private files, licences) in CI.

## Credits and licence

MIT licence (see `LICENSE`). Built on [blueprint](LICENSE.blueprint) (MIT, Nyxera0x and whaleyxbt).
Models, textures and the sky: [Poly Haven](https://polyhaven.com), CC0, downloaded at setup and not stored here.
Sample plans: see `samples/CREDITS.md`.

Your sketch, photos and plans stay on your machine. The skill never uploads them.
