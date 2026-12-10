# The intake interview

Goal: one sitting, a handful of grouped questions, and a confirmation sheet, so the first build is already close.
People range from architects to someone's grandmother, so offer choices with sensible defaults; never make anyone
type a number they do not know when a typical value would do.

Ask in rounds of up to four questions. Skip any question the user's first message already answered.

## Round 1: what and where

1. **What are we building?** House / villa / flat or apartment / farmhouse / just one room (a kitchen, a bedroom,
   a dressing room, a gate and garden).
2. **Where is it?** Country and city. This sets the styles to suggest, the units people think in (feet in South Asia,
   the US and the UK for rooms; metres almost everywhere else), the usual rooms (a drawing room and a servant
   quarter in Pakistan, a majlis in the Gulf, a mudroom in the US) and the light (sun height and colour).
3. **Storeys?** Single or double (the engine builds one storey well today; for two, build the ground floor and say so).
4. **New design or an existing home?** An existing home means photos are worth asking for, and "make it look like
   it does now" before "improve it".

## Round 2: the plan

- **Sketch?** Ask for it (a photo of a paper sketch is fine). Look at it before asking anything else.
  - If it has dimension labels: read them; ask only about labels you cannot read.
  - If it has none: ask for the outer size (width x depth) and the size of each room, listing the rooms you can see
    so they only fill in numbers. Offer "I don't know" and use typical sizes from `styles.md`, confirmed later.
- **No sketch**: ask for the rooms. Offer the usual list for their region and home type with typical sizes
  pre-filled (for example, a Lahore 10 marla house: drawing 14x18 ft, lounge 16x20, 3 bedrooms 14x16 each with an
  attached bath 6x8, kitchen 10x12, dining 12x14, store 6x8, car porch 16x26). They tick, untick and adjust.
- **Plot**: plot size, which side faces the street, setbacks (front lawn, car porch, back garden).

## Round 3: the look

- **Style**: suggest 2-3 that fit the region (from `styles.md`), each with a one-line picture in words, plus
  "something else (describe it)". Example for Pakistan: South Asian modern (grey marble, walnut, cream walls, a
  panelled accent wall); Mughal-inspired (arches, jaali screens, warm sandstone); minimalist (white, oak, black steel).
- **Photos (optional)**: "Do you have photos of your current home or a house you love? They help me match colours
  and furniture." Accept any number; use them room by room.
- **Colours per room**: walls, an accent wall (which wall: the bed wall, the TV wall), floor (marble, wood, tiles,
  carpet), ceiling (plain, cove with lights, stepped diamond), curtains. Offer the style's palette as the default so
  "default" is a fine answer.

## Round 4: furniture and outside

- **Furniture**: per room, defaults by type (bed with side tables and a wardrobe, a sofa set, a dining table for 6,
  an L kitchen with an island). Ask only for what they care about: bed size, wardrobe or walk-in, TV wall,
  dressing table, a prayer corner, a study desk.
- **Outside**: gate style (sliding or swing, solid or open), car porch, lawn, plants, boundary wall height, a ramp.
- **Output**: stills only, or stills and the walkthrough film (warn that the film renders for hours).

## The confirmation sheet

Write it as a short table, one line per room: name, size (both units), floor, walls / accent, ceiling, key
furniture. Then the site and the outputs. Ask: "Shall I build this?" Build on yes; change and re-confirm on no.

## Edge cases

- **Two different numbers for one room** (sketch label vs what they say): ask which is right.
- **Rooms that do not add up** (room widths plus walls exceed the outer size): show the gap, ask which room gives.
- **Odd shapes** (angled walls, curved arches, L-shaped rooms): angled and curved lines go in `diag`; an L room is
  two rectangles with the same name plus `_a`, `_b` and an arch between them.
- **Very large houses** (more than about 15 rooms): build, but plan stills for the main rooms first.
- **One room only**: build that room with its four walls, a door and a window, and skip the site and film.
- **The user refuses a question**: use the typical value, mark it in the sheet as assumed.
