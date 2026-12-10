# Reviewing stills before the user sees them

Look at every still at full size (not only the contact sheet). For each, write one line: room, PASS or what is wrong.
Fix everything that is wrong, re-render only those shots, and look again.

## What to look for

- **Something blocking the view**: a door leaf, a wall edge or a curtain filling a third of the frame. Move the camera
  (shots aim from a doorway into the room's far corner) or drop that shot.
- **Missing or broken geometry**: black holes, walls ending in the air, a window with no glass, a floor tile missing,
  stripes of a texture stretched across a surface (wrong projection).
- **Floating or sunk furniture**: legs above or below the floor, a picture hanging off the wall, a rug through a bed.
- **Light**: a room too dark to read (raise exposure or add the room's lamps), a blown-out window, a white disc in a
  mirror (a light's highlight: set that light's specular to 0), a spinning fan blurred (keep fans still).
- **Fit**: furniture through a wall, a wardrobe door that could not open, a bed against a window, a TV in front of a
  door. `validate_plan.py` should have caught these; if it did not, fix the rule in `furnish.py` too.
- **Match** (when the user gave photos): wall colour, floor, panelling, furniture type and colour. List differences
  as "photo shows X, render shows Y" and fix them before showing.
- **Scale**: doors 2.1 m tall, counters 0.9 m, beds 0.6 m to the mattress top, a person would fit.

## What to send the user

The stills that pass, each with one line saying what it shows, and their photo next to it when there is one. Ask for
changes as one list, so the next round fixes all of them.
