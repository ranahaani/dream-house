"""Build a furnished house from plan.json in Blender (Eevee), adapted from the blueprint skill's apartment.

Walls come from walls.json; rooms, doors, windows, floors, ceilings, furniture and the site from plan.json (both
written by scripts/spec_to_plan.py). Materials and decor models are CC0 from Poly Haven (fetch_assets.py); sofas,
beds, kitchens, wardrobes, tables and bathroom fittings are modelled here. Daylight is a sky HDRI plus a low sun.

Run:
  blender -b --factory-startup -P engine/build.py -- --plan work/plan.json --out work/out --shots auto --res 1280x720 --samples 24
Stills land in <out>/render_<shot>.png (a dollhouse view and one per room); --blend also saves the scene there.
"""
import json
import math
import os
import sys
import time

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
_av = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PLAN_PATH = os.path.abspath(_av[_av.index("--plan") + 1]) if "--plan" in _av else os.path.join(HERE, "plan.json")
PLAN = json.load(open(PLAN_PATH))
WALLS = json.load(open(os.path.join(os.path.dirname(PLAN_PATH), "walls.json")))
ASSETS = json.load(open(os.path.join(os.environ.get("BLUEPRINT_ASSETS", os.path.join(os.path.expanduser("~"), ".blueprint", "polyhaven")), "assets.json")))
OUT = os.path.abspath(_av[_av.index("--out") + 1]) if "--out" in _av else os.path.join(os.environ.get("BLUEPRINT_OUT", "blueprint-out"), "house")
os.makedirs(OUT, exist_ok=True)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SHOTS, OPTS = [], {}
i = 0
while i < len(argv):
    if argv[i].startswith("--"):
        if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            OPTS[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            OPTS[argv[i][2:]] = True
            i += 1
    else:
        SHOTS.append(argv[i])
        i += 1
SHOTS = SHOTS or ["dollhouse"]
SAMPLES = int(OPTS.get("samples", 256))
RES = tuple(map(int, str(OPTS.get("res", "1920x1080")).split("x")))
FILM = bool(OPTS.get("film"))  # film.py: walls in blocks, floor in tiles, the plan sheet as ground, no stills

H = PLAN["height"]
DOOR = PLAN["door_head"]
ARCH = PLAN["arch_head"]
WIN = PLAN["window_head"]
CX, CY = (PLAN["house"][0] + PLAN["house"][2]) / 2, (PLAN["house"][1] + PLAN["house"][3]) / 2
t0 = time.time()


def P(x, y):
    return Vector((x - CX, CY - y))


# ---------------------------------------------------------------- scene, GPU
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
scene = bpy.context.scene
for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        scene.render.engine = engine
        break
    except TypeError:
        pass
ee = scene.eevee
ee.taa_render_samples = SAMPLES
for attr, val in (("use_raytracing", True), ("use_shadows", True), ("shadow_ray_count", 2), ("shadow_step_count", 8),
                  ("use_fast_gi", True), ("fast_gi_method", "GLOBAL_ILLUMINATION"), ("fast_gi_resolution", "2"),
                  ("ray_tracing_method", "SCREEN"), ("use_volumetric_shadows", False)):
    if hasattr(ee, attr):
        setattr(ee, attr, val)
if hasattr(ee, "ray_tracing_options"):
    ee.ray_tracing_options.resolution_scale = "2"
    ee.ray_tracing_options.use_denoise = True
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Khronos PBR Neutral"

ROOT = scene.collection
INTERIOR = bpy.data.collections.new("interior_only")  # ceiling, pendant: off in the dollhouse
ROOT.children.link(INTERIOR)


STAGE = ["misc"]  # which build wave an object lands in (film.py reads PARTS)
PARTS = []


def link(o, coll=None):
    (coll or ROOT).objects.link(o)
    PARTS.append((o, STAGE[0]))
    return o


def inp(node, names, value):
    for n in names if isinstance(names, (list, tuple)) else [names]:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return
    raise KeyError(names)


# ---------------------------------------------------------------- materials
def principled(name, color, rough=0.5, metal=0.0, emission=None, estr=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    inp(b, "Base Color", (*color, 1))
    inp(b, "Roughness", rough)
    inp(b, "Metallic", metal)
    if emission:
        inp(b, ["Emission Color", "Emission"], (*emission, 1))
        inp(b, "Emission Strength", estr)
    return m


def textured(name, tex, size, box=True, rot=0.0, value=1.0, sat=1.0, tint=None, rough=(1.0, 0.0), normal=1.0, coord="Object"):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / size, 1 / size, 1 / size)
    mp.inputs["Rotation"].default_value = (0, 0, rot)
    L.new(tc.outputs[coord], mp.inputs["Vector"])
    A = ASSETS[tex]

    def img(path, color):
        n = N.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(path, check_existing=True)
        if not color:
            n.image.colorspace_settings.name = "Non-Color"
        if box:
            n.projection = "BOX"
            n.projection_blend = 0.25
        L.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    col = img(A["diff"], True).outputs["Color"]
    if value != 1.0 or sat != 1.0:
        hs = N.new("ShaderNodeHueSaturation")
        hs.inputs["Saturation"].default_value = sat
        hs.inputs["Value"].default_value = value
        L.new(col, hs.inputs["Color"])
        col = hs.outputs["Color"]
    if tint:
        vm = N.new("ShaderNodeVectorMath")
        vm.operation = "MULTIPLY"
        vm.inputs[1].default_value = tint
        L.new(col, vm.inputs[0])
        col = vm.outputs["Vector"]
    L.new(col, b.inputs["Base Color"])
    if "rough" in A:
        ma = N.new("ShaderNodeMath")
        ma.operation = "MULTIPLY_ADD"
        ma.inputs[1].default_value = rough[0]
        ma.inputs[2].default_value = rough[1]
        L.new(img(A["rough"], False).outputs["Color"], ma.inputs[0])
        L.new(ma.outputs["Value"], b.inputs["Roughness"])
    if "nor" in A and normal > 0:
        nm = N.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal
        L.new(img(A["nor"], False).outputs["Color"], nm.inputs["Color"])
        L.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m


def glass(name, tint=(0.95, 0.97, 0.97)):
    """Thin architectural glass: see-through with a fresnel reflection, no refraction, so the sun and the camera pass."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"])
    tr = N.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (*tint, 1)
    gl = N.new("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = 0.0
    fr = N.new("ShaderNodeFresnel")
    fr.inputs["IOR"].default_value = 1.5
    # no reflection off the inner face: Fresnel there turns into total internal reflection past 42 deg, a hard mirror disc
    geo = N.new("ShaderNodeNewGeometry")
    front = N.new("ShaderNodeMath")
    front.operation = "SUBTRACT"
    front.inputs[0].default_value = 1.0
    L.new(geo.outputs["Backfacing"], front.inputs[1])
    k = N.new("ShaderNodeMath")
    k.operation = "MULTIPLY"
    L.new(fr.outputs[0], k.inputs[0])
    L.new(front.outputs[0], k.inputs[1])
    mix = N.new("ShaderNodeMixShader")
    L.new(k.outputs[0], mix.inputs[0])
    L.new(tr.outputs[0], mix.inputs[1])
    L.new(gl.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], N["Material Output"].inputs["Surface"])
    return m


def fabric(name, color, rough=0.92, bump=0.45, size=0.35):
    """Plain upholstery: a flat colour with the boucle's normal map for the pile, and a little sheen."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    inp(b, "Base Color", (*color, 1))
    inp(b, "Roughness", rough)
    try:
        inp(b, ["Sheen Weight", "Sheen"], 0.35)
    except KeyError:
        pass
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / size,) * 3
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    n = N.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(ASSETS["wool_boucle"]["nor"], check_existing=True)
    n.image.colorspace_settings.name = "Non-Color"
    n.projection = "BOX"
    n.projection_blend = 0.3
    L.new(mp.outputs["Vector"], n.inputs["Vector"])
    nm = N.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = bump
    L.new(n.outputs["Color"], nm.inputs["Color"])
    L.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m

M = {
    "wall": principled("wall", (0.87, 0.81, 0.7), 0.85),
    "ext": principled("exterior_sky_grey", (0.48, 0.51, 0.55), 0.8),
    "charcoal": principled("charcoal", (0.09, 0.1, 0.11), 0.6),
    "cap": principled("wall_cap", (0.075, 0.075, 0.08), 0.7),
    "slab": principled("slab", (0.42, 0.42, 0.41), 0.9),
    "parquet": textured("floor_marble", "marble_01", 2.4, box=False, value=1.12, sat=0.7, tint=(1.0, 0.96, 0.9), rough=(0.35, 0.02)),
    "parquet_uv": textured("floor_marble_uv", "marble_01", 2.4, box=False, value=1.12, sat=0.7, tint=(1.0, 0.96, 0.9), rough=(0.35, 0.02), coord="UV"),
    "marble": textured("marble", "marble_01", 1.5, rough=(0.6, 0.0)),
    "bath_tile": textured("bath_tile", "long_white_tiles", 1.27, box=False, rough=(0.5, 0.0)),
    "kitchen_tile": textured("kitchen_tile", "long_white_tiles", 1.27, box=False, value=0.92, tint=(0.95, 0.92, 0.86), rough=(0.5, 0.0)),
    "pavers": textured("pavers", "interlocking_concrete_pavers", 1.8, box=False, value=0.95, sat=0.7, rough=(1.0, 0.0)),
    "grass": textured("grass", "leafy_grass", 2.0, box=False, value=1.05, sat=1.35, tint=(0.62, 0.85, 0.48), rough=(1.0, 0.1)),
    "stucco": textured("stucco", "white_stucco", 2.0, value=1.0, sat=0.4, tint=(0.97, 0.94, 0.88), rough=(1.0, 0.0), normal=0.6),
    "walnut": textured("walnut", "oak_veneer_01", 1.83, value=0.42, sat=1.1, tint=(0.75, 0.55, 0.4), rough=(0.7, 0.1)),
    "gate": principled("gate_metal", (0.03, 0.03, 0.032), 0.4, 0.7),
    "granite": principled("granite_top", (0.05, 0.05, 0.055), 0.2),
    "downlight": principled("downlight", (1.0, 0.95, 0.88), 0.3, emission=(1.0, 0.86, 0.68), estr=6.0),
    "deck": textured("deck", "wood_floor_deck", 1.8, box=False, rot=math.pi / 2, value=0.95, sat=0.45, rough=(1.0, 0.05)),
    "oak": textured("oak", "oak_veneer_01", 1.83, value=1.05, sat=0.85, rough=(0.8, 0.1)),
    "boucle": fabric("boucle", (0.74, 0.7, 0.63)),
    "upholstery": fabric("upholstery", (0.42, 0.4, 0.37)),
    "linen": textured("linen", "rough_linen", 0.27, value=1.15, sat=0.5, rough=(1.0, 0.1), normal=0.5),
    "linen_greige": textured("linen_greige", "rough_linen", 0.27, value=0.85, rough=(1.0, 0.1), normal=0.5),
    "throw": textured("throw", "rough_linen", 0.27, tint=(0.85, 0.5, 0.36), value=0.9, rough=(1.0, 0.1), normal=0.6),
    "teddy": textured("teddy", "curly_teddy_natural", 0.33, value=1.0, rough=(1.0, 0.1), normal=0.8),
    "rug": fabric("rug", (0.6, 0.57, 0.52), bump=0.8, size=0.5),
    "white": principled("white_matte", (0.83, 0.83, 0.81), 0.55),
    "sage": principled("sage_matte", (0.38, 0.43, 0.38), 0.6),
    "black": principled("black_metal", (0.025, 0.025, 0.027), 0.35, 0.8),
    "steel": principled("steel", (0.78, 0.78, 0.78), 0.22, 1.0),
    "ceramic": principled("ceramic", (0.9, 0.9, 0.89), 0.06),
    "tv": principled("tv_glass", (0.006, 0.006, 0.007), 0.12),
    "hob": principled("hob_glass", (0.01, 0.01, 0.012), 0.08),
    "mirror": principled("mirror", (0.92, 0.92, 0.92), 0.02, 1.0),
    "frame": principled("window_frame", (0.04, 0.045, 0.05), 0.45, 0.4),
    "door": None,
    "entrance": None,
    "glass": glass("glass"),
    "shower_glass": glass("shower_glass", (0.9, 0.95, 0.95)),
    "art": principled("art_print", (0.62, 0.44, 0.33), 0.8),
    "art2": principled("art_print_2", (0.18, 0.22, 0.24), 0.8),
    "shade": principled("lamp_shade", (0.95, 0.92, 0.86), 0.8, emission=(1.0, 0.78, 0.52), estr=0.0),
}
M["door"] = textured("door_wood", "oak_veneer_01", 1.83, value=0.24, sat=1.15, tint=(0.7, 0.45, 0.3), rough=(0.5, 0.1))
M["entrance"] = M["door"]
M["skirt_dark"] = principled("skirting_black_marble", (0.03, 0.03, 0.033), 0.15)
TEX = os.path.join(HERE, "tex")
TYPES = PLAN.get("room_types", {})


def mat_of(c, rough=0.85):
    """a material by its name in M, or a matte paint from a '#rrggbb' colour (made once, then reused)"""
    if c in M:
        return M[c]
    if isinstance(c, str) and c.startswith("#") and len(c) == 7:
        lin = tuple(((int(c[i:i + 2], 16) / 255) ** 2.2) for i in (1, 3, 5))
        M[c] = principled("paint_" + c[1:], lin, rough)
        return M[c]
    raise KeyError(f"unknown colour or material {c!r}: use a '#rrggbb' colour or one of {sorted(M)[:12]}...")


def is_type(name, *words):
    t = TYPES.get(name, name).lower()
    return any(w in t for w in words)


def image_mat(name, path, rough=0.9, bump=0.0, emit=0.0):
    """An image laid on the object's UVs (rugs, calligraphy); bump borrows the boucle pile."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    t = N.new("ShaderNodeTexImage")
    if not os.path.exists(path):  # an optional texture that was not generated (e.g. calligraphy without an Arabic font)
        print(f"note: {os.path.basename(path)} missing, using a plain finish")
        return principled(name, (0.3, 0.28, 0.25), rough)
    t.image = bpy.data.images.load(path, check_existing=True)
    L.new(N.new("ShaderNodeTexCoord").outputs["UV"], t.inputs["Vector"])
    L.new(t.outputs["Color"], b.inputs["Base Color"])
    inp(b, "Roughness", rough)
    if emit:
        L.new(t.outputs["Color"], b.inputs["Emission Color"])
        inp(b, "Emission Strength", emit)
    if bump:
        mp = N.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / 0.3,) * 3
        L.new(N.new("ShaderNodeTexCoord").outputs["Object"], mp.inputs["Vector"])
        n = N.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(ASSETS["wool_boucle"]["nor"], check_existing=True)
        n.image.colorspace_settings.name = "Non-Color"
        n.projection = "BOX"
        L.new(mp.outputs["Vector"], n.inputs["Vector"])
        nm = N.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = bump
        L.new(n.outputs["Color"], nm.inputs["Color"])
        L.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m


def floor_img(name, path, period, coord="UV", rough=0.18):
    """A tiled floor image, period metres per repeat, polished."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    t = N.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(path, check_existing=True)
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / period,) * 3
    L.new(N.new("ShaderNodeTexCoord").outputs[coord], mp.inputs["Vector"])
    L.new(mp.outputs["Vector"], t.inputs["Vector"])
    L.new(t.outputs["Color"], b.inputs["Base Color"])
    inp(b, "Roughness", rough)
    return m


M["parquet"] = floor_img("floor_grey_marble", os.path.join(TEX, "floor_grey_marble.jpg"), 2.4, coord="Object")
M["parquet_uv"] = floor_img("floor_grey_marble_uv", os.path.join(TEX, "floor_grey_marble.jpg"), 2.4)
M["drive"] = floor_img("drive_grey_marble", os.path.join(TEX, "floor_grey_marble.jpg"), 2.4, coord="Object", rough=0.3)
M["stair_marble"] = floor_img("stair_grey_marble", os.path.join(TEX, "floor_grey_marble.jpg"), 1.2, coord="Object", rough=0.2)
M["marble_gloss"] = floor_img("marble_gloss", os.path.join(TEX, "white_marble_slab.jpg"), 2.4, coord="Object", rough=0.1)
_mt = next(n for n in M["marble_gloss"].node_tree.nodes if n.type == "TEX_IMAGE")
_mt.projection, _mt.projection_blend = "BOX", 0.15  # veins run across vertical fronts too
M["ramp_pavers"] = floor_img("ramp_pavers", ASSETS["interlocking_concrete_pavers"]["diff"], 1.2, coord="Object", rough=0.85)
M["greek_key"] = floor_img("greek_key_border", os.path.join(TEX, "greek_key.jpg"), 1.0, rough=0.2)


M.update({
    "velvet_blue": fabric("velvet_blue", (0.1, 0.15, 0.24), rough=0.72, bump=0.25),
    "velvet_sage": fabric("velvet_sage", (0.24, 0.3, 0.23), rough=0.72, bump=0.25),
    "velvet_taupe": fabric("velvet_taupe", (0.34, 0.29, 0.24), rough=0.8, bump=0.3),
    "leather": textured("leather_beige", "leather_white", 0.3, tint=(0.86, 0.74, 0.58), rough=(0.6, 0.1), normal=0.5),
    "wood_floor": textured("wood_floor", "herringbone_parquet", 3.4, box=False, value=0.9, sat=0.9, rough=(0.55, 0.05)),
    "gloss_cream": principled("gloss_cream", (0.85, 0.8, 0.7), 0.12),
    "brass": principled("brass", (0.8, 0.58, 0.3), 0.28, 1.0),
    "slats": textured("wood_slats", "wooden_panels", 2.1, value=0.85, rough=(0.8, 0.1)),
    "dark_walnut": textured("dark_walnut", "black_walnut_veneer_01", 1.0, value=0.8, rough=(0.5, 0.1)),
    "rug_red": image_mat("rug_red", os.path.join(TEX, "rug_red.jpg"), bump=0.7),
    "rug_blue": image_mat("rug_blue", os.path.join(TEX, "rug_blue.jpg"), bump=0.7),
    "callig_mashallah.jpg": image_mat("callig_mashallah", os.path.join(TEX, "callig_mashallah.jpg"), rough=0.5),
    "callig_bismillah.jpg": image_mat("callig_bismillah", os.path.join(TEX, "callig_bismillah.jpg"), rough=0.5),
    "drape_maroon": fabric("drape_maroon", (0.3, 0.035, 0.05), rough=0.75, bump=0.2),
    "drape_champagne": fabric("drape_champagne", (0.7, 0.58, 0.4), rough=0.8, bump=0.2),
    "drape_beige": fabric("drape_beige", (0.66, 0.58, 0.47), rough=0.85, bump=0.2),
    "drape_blue": fabric("drape_blue", (0.18, 0.24, 0.34), rough=0.8, bump=0.2),
    "drape_sage": fabric("drape_sage", (0.4, 0.46, 0.36), rough=0.85, bump=0.2),
    "accent_taupe": principled("accent_taupe", (0.4, 0.33, 0.27), 0.85),
    "accent_greige": principled("accent_greige", (0.5, 0.45, 0.38), 0.85),
    "accent_bluegrey": principled("accent_bluegrey", (0.56, 0.64, 0.65), 0.85),
    "accent_pistachio": principled("accent_pistachio", (0.4, 0.47, 0.33), 0.85),
    "carpet_grey": fabric("carpet_grey", (0.15, 0.16, 0.17), bump=0.8, size=0.5),
    "soil": principled("garden_soil", (0.12, 0.085, 0.06), 0.95),
    "faux_log": principled("faux_log_concrete", (0.11, 0.08, 0.06), 0.85),
    "swing_white": principled("swing_white_enamel", (0.82, 0.8, 0.74), 0.35, 0.2),
    "yucca": principled("yucca_leaf", (0.06, 0.16, 0.06), 0.55),
    "kerb": principled("kerb_concrete", (0.36, 0.36, 0.35), 0.9),
    "stripe_brown": principled("stripe_brown", (0.2, 0.12, 0.085), 0.8),
    "gate_slat": principled("gate_slat_grey", (0.16, 0.17, 0.19), 0.4, 0.6),
    "asphalt": principled("asphalt", (0.05, 0.05, 0.055), 0.92),
    "accent_sage": principled("accent_sage", (0.45, 0.5, 0.41), 0.85),
    "accent_beige": principled("accent_beige", (0.6, 0.52, 0.42), 0.85),
    "led": principled("led_strip", (1.0, 0.9, 0.75), 0.4, emission=(1.0, 0.8, 0.55), estr=12.0),
    "screen": principled("tv_screen", (0.01, 0.012, 0.02), 0.1, emission=(0.05, 0.09, 0.16), estr=0.6),
})


# ---------------------------------------------------------------- geometry helpers (plan coordinates in, metres)
def _obj(name, bm, mats, coll=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    return link(bpy.data.objects.new(name, me), coll)


def _finish(o, bevel, seg, smooth=True):
    if bevel > 0:
        mod = o.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = seg
        mod.limit_method = "ANGLE"
        mod.harden_normals = True
        mod.use_clamp_overlap = True
    if smooth and bevel > 0:  # smooth shading needs the bevel's hardened normals, or flat faces bulge
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def box(name, x0, x1, y0, y1, z0, z1, mat, bevel=0.004, seg=2, cap=None, coll=None):
    a, b = P(min(x0, x1), min(y0, y1)), P(max(x0, x1), max(y0, y1))
    sx, sy, sz = abs(b.x - a.x), abs(b.y - a.y), abs(z1 - z0)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if cap is not None:
        for f in bm.faces:
            f.normal_update()
            if f.normal.z > 0.5:
                f.material_index = 1
    o = _obj(name, bm, [mat] + ([cap] if cap is not None else []), coll)
    o.location = ((a.x + b.x) / 2, (a.y + b.y) / 2, (z0 + z1) / 2)
    return _finish(o, min(bevel, 0.45 * min(sx, sy, sz)), seg)


def cyl(name, x, y, r, z0, z1, mat, verts=64, bevel=0.004, seg=2, coll=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=z1 - z0)
    o = _obj(name, bm, [mat], coll)
    p = P(x, y)
    o.location = (p.x, p.y, (z0 + z1) / 2)
    return _finish(o, min(bevel, 0.45 * min(r, z1 - z0)), seg)


def extrude_rects(name, rects, z0, z1, top, side, coll=None):
    """Rectangles welded into one region and extruded: one clean solid, top faces on material 0."""
    bm = bmesh.new()
    for r in rects:
        a, b = P(r["x0"], r["y0"]), P(r["x1"], r["y1"])
        vs = [bm.verts.new((a.x, a.y, z0)), bm.verts.new((b.x, a.y, z0)), bm.verts.new((b.x, b.y, z0)), bm.verts.new((a.x, b.y, z0))]
        bm.faces.new(vs)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.003)
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    base = list(bm.faces)
    ret = bmesh.ops.extrude_face_region(bm, geom=base)
    nv = [e for e in ret["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=(0, 0, z1 - z0), verts=nv)
    bm.normal_update()
    for f in bm.faces:
        if f in base:
            continue
        f.material_index = 0 if f.normal.z > 0.5 else 1
    for f in base:
        if f.is_valid:
            f.normal_flip()
            f.material_index = 1
    return _obj(name, bm, [top, side], coll)


def poly_slab(name, pts, z0, z1, top, side):
    bm = bmesh.new()
    vs = [bm.verts.new((P(x, y).x, P(x, y).y, z0)) for x, y in pts]
    f = bm.faces.new(vs)
    bm.normal_update()
    if f.normal.z < 0:
        f.normal_flip()
    ret = bmesh.ops.extrude_face_region(bm, geom=[f])
    nv = [e for e in ret["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=(0, 0, z1 - z0), verts=nv)
    bm.normal_update()
    for g in bm.faces:
        g.material_index = 0 if (g.normal.z > 0.5 and abs(g.calc_center_median().z - z1) < 1e-4) else 1
    return _finish(_obj(name, bm, [top, side]), 0.01, 2)


# ---------------------------------------------------------------- Poly Haven models, imported once and instanced
_models = {}


def model_src(mid):
    if mid in _models:
        return _models[mid]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=ASSETS[mid])
    new = [o for o in bpy.data.objects if o not in before]
    coll = bpy.data.collections.new("src_" + mid)
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    pts = [o.matrix_world @ Vector(c) for o in new if o.type == "MESH" for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    _models[mid] = (coll, mn, mx)
    return _models[mid]


def place(mid, x, y, z=0.0, yaw=0.0, scale=1.0, height=None, coll=None):
    src, mn, mx = model_src(mid)
    s = height / (mx.z - mn.z) if height else scale
    e = bpy.data.objects.new(mid, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = src
    R = Matrix.Rotation(math.radians(yaw), 3, "Z")
    off = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z)) * s
    p = P(x, y)
    e.location = Vector((p.x, p.y, z)) - R @ off
    e.rotation_euler = (0, 0, math.radians(yaw))
    e.scale = (s, s, s)
    return link(e, coll)


# ---------------------------------------------------------------- shell: slab, walls, openings
def floor_tiles(step=1.0, z0=-0.06, z1=0.0):
    """The floor as 1 m tiles that fly in; UVs carry the resting position, so the parquet lines up once they land."""
    for r in WALLS["floor"]:
        for gx in range(math.floor(r["x0"] / step), math.ceil(r["x1"] / step)):
            for gy in range(math.floor(r["y0"] / step), math.ceil(r["y1"] / step)):
                x0, x1 = max(r["x0"], gx * step), min(r["x1"], (gx + 1) * step)
                y0, y1 = max(r["y0"], gy * step), min(r["y1"], (gy + 1) * step)
                if x1 - x0 < 0.005 or y1 - y0 < 0.005:
                    continue
                o = box("floor_tile", x0, x1, y0, y1, z0, z1, M["parquet_uv"], bevel=0.0)
                me = o.data
                uv = me.uv_layers.new(name="UVMap")
                for lp_ in me.loops:
                    v = me.vertices[lp_.vertex_index].co
                    uv.data[lp_.index].uv = (v.x + o.location.x, v.y + o.location.y)


HW, HD = PLAN["house"][2], PLAN["house"][3]


def outward(r, tol=0.05):
    """world directions in which a wall rect faces the outside of the house"""
    out = []
    if r["x0"] < tol:
        out.append(Vector((-1, 0, 0)))
    if r["x1"] > HW - tol:
        out.append(Vector((1, 0, 0)))
    if r["y0"] < tol:
        out.append(Vector((0, 1, 0)))
    if r["y1"] > HD - tol:
        out.append(Vector((0, -1, 0)))
    return out


def paint_outside(o, dirs, mat):
    """outer faces of a box take the exterior material"""
    if not dirs:
        return
    o.data.materials.append(mat)
    k = len(o.data.materials) - 1
    for p in o.data.polygons:
        if any(p.normal.dot(d) > 0.5 for d in dirs):
            p.material_index = k


def wall_blocks(seg=0.6, courses=6):
    """The walls as blocks about 0.6 m long, in 6 courses; the top course carries the dark cut."""
    hs = [H * k / courses for k in range(courses + 1)]
    for r in WALLS["walls"]:
        dx, dy = r["x1"] - r["x0"], r["y1"] - r["y0"]
        along_x = dx >= dy
        n = max(1, round((dx if along_x else dy) / seg))
        for k in range(n):
            if along_x:
                x0, x1, y0, y1 = r["x0"] + dx * k / n, r["x0"] + dx * (k + 1) / n, r["y0"], r["y1"]
            else:
                x0, x1, y0, y1 = r["x0"], r["x1"], r["y0"] + dy * k / n, r["y0"] + dy * (k + 1) / n
            for c in range(courses):
                o = box("wall_block", x0, x1, y0, y1, hs[c], hs[c + 1], M["wall"], bevel=0.0, cap=M["cap"] if c == courses - 1 else None)
                o["course"] = c
                paint_outside(o, outward(r), M["charcoal"] if c == courses - 1 else M["ext"])


STAGE[0] = "floor"
if FILM:
    floor_tiles()
else:
    extrude_rects("floor", WALLS["floor"], -0.3, 0.0, M["parquet"], M["slab"])
STAGE[0] = "ceiling"
_hx0, _hy0, _hx1, _hy1 = PLAN["house"]
if "stair" in PLAN:  # the ceiling stops over the stair's down flight: an open well up to the roof
    _well = PLAN["stair"]["lower"]
    CEIL_RECTS = [{"x0": _hx0, "y0": _hy0, "x1": _hx1, "y1": _well["y0"]},
                  {"x0": _hx0, "y0": _well["y0"], "x1": _well["x0"], "y1": _hy1},
                  {"x0": _well["x1"], "y0": _well["y0"], "x1": _hx1, "y1": _hy1}]
else:
    CEIL_RECTS = [{"x0": _hx0, "y0": _hy0, "x1": _hx1, "y1": _hy1}]
ceiling = extrude_rects("ceiling", CEIL_RECTS, H, H + 0.2, M["wall"], M["wall"], INTERIOR)
STAGE[0] = "walls"
if FILM:
    wall_blocks()
else:
    extrude_rects("walls", WALLS["walls"], 0.0, H, M["cap"], M["wall"])


def seg_box(name, a, b, t, z0, z1, mat, cap=None, off=0.0, trim=0.0):
    """A box along the plan segment a-b (any angle), t thick, shifted off across it, trimmed at both ends."""
    ax_, ay_, bx_, by_ = a[0], a[1], b[0], b[1]
    L = math.hypot(bx_ - ax_, by_ - ay_)
    ux, uy = (bx_ - ax_) / L, (by_ - ay_) / L
    cx_, cy_ = (ax_ + bx_) / 2 - uy * off, (ay_ + by_) / 2 + ux * off
    o = box(name, cx_ - (L / 2 - trim), cx_ + (L / 2 - trim), cy_ - t / 2, cy_ + t / 2, z0, z1, mat, bevel=0.003, cap=cap)
    o.rotation_euler.z = -math.atan2(uy, ux)  # plan y is flipped in world space
    return o


DT = 0.2
for d_ in PLAN.get("diag", []):
    a_, b_, k_ = d_["a"], d_["b"], d_["kind"]
    if k_ in ("wall", "pier"):
        seg_box("wall_angled" if k_ == "wall" else "arch_pier", a_, b_, DT + (0.06 if k_ == "pier" else 0.0), 0.0, H, M["wall"],
                cap=M["cap"], trim=-0.03)
    elif k_ == "arch":
        seg_box("arch_curved", a_, b_, DT, ARCH, H, M["wall"], cap=M["cap"], trim=-0.02)
    elif k_ == "door":
        seg_box("lintel_angled", a_, b_, DT, DOOR, H, M["wall"], cap=M["cap"])
        for sgn in (-1, 1):  # dark wood casing on both faces, lining on the head
            seg_box("door_casing", a_, b_, 0.022, DOOR, DOOR + 0.075, M["door"], off=sgn * (DT / 2 + 0.011), trim=-0.075)
        seg_box("door_lining", a_, b_, DT, DOOR - 0.025, DOOR, M["door"])
        L_ = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
        ux_, uy_ = (b_[0] - a_[0]) / L_, (b_[1] - a_[1]) / L_
        nx_, ny_ = -uy_, ux_  # the leaf swings into the kitchen: towards smaller x and y
        if nx_ + ny_ > 0:
            nx_, ny_ = -nx_, -ny_
        hinge = a_  # hung on the cut-corner jamb, so the open leaf lies along the kitchen wall
        seg_box("door_leaf", hinge, (hinge[0] + nx_ * (L_ - 0.04), hinge[1] + ny_ * (L_ - 0.04)), 0.04, 0.01, DOOR - 0.01, M["door"])
        for e_ in (a_, b_):  # jamb casings, standing either side of the opening on both faces
            for sgn in (-1, 1):
                q_ = (e_[0] - ux_ * 0.04 * (1 if e_ is a_ else -1), e_[1] - uy_ * 0.04 * (1 if e_ is a_ else -1))
                seg_box("door_casing", (q_[0] - ux_ * 0.04, q_[1] - uy_ * 0.04), (q_[0] + ux_ * 0.04, q_[1] + uy_ * 0.04), 0.022, 0.0, DOOR,
                        M["door"], off=sgn * (DT / 2 + 0.011))

STAGE[0] = "floor"
for f in PLAN["floors"]:
    box("floor_" + f["name"], f["x0"], f["x1"], f["y0"], f["y1"], 0.0, 0.006, M[f["material"]], bevel=0.001)


def snap(o):
    """Fit an opening to the wall gap it sits in: its ends to the wall ends, its band to the wall's thickness."""
    ax = o.get("axis") or ("x" if o["x1"] - o["x0"] >= o["y1"] - o["y0"] else "y")
    lo, hi = ("x0", "x1") if ax == "x" else ("y0", "y1")
    b0, b1 = ("y0", "y1") if ax == "x" else ("x0", "x1")
    left, right, bands = [], [], []
    for w in WALLS["walls"]:
        ov = min(w[b1], o[b1]) - max(w[b0], o[b0])
        if ov < 0.5 * (o[b1] - o[b0]) or w[b1] - w[b0] > 0.75:
            continue
        if abs(w[hi] - o[lo]) < 0.2:
            left.append(w)
        if abs(w[lo] - o[hi]) < 0.2:
            right.append(w)
    r = dict(o, axis=ax)
    if left:
        r[lo] = max(w[hi] for w in left)
    if right:
        r[hi] = min(w[lo] for w in right)
    for w in left + right:
        bands.append((w[b0], w[b1]))
    if bands:
        bands.sort(key=lambda t: t[1] - t[0])
        r[b0], r[b1] = bands[len(bands) // 2]
    return r


def frame_member(ax, a0, a1, c, z0, z1, d=0.06, depth=0.07):
    """A window frame bar: along the wall from a0 to a1 at band centre c, from z0 to z1."""
    if ax == "x":
        return box("frame", a0, a1, c - depth / 2, c + depth / 2, z0, z1, M["frame"], bevel=0.003)
    return box("frame", c - depth / 2, c + depth / 2, a0, a1, z0, z1, M["frame"], bevel=0.003)


def door_casing(x0, x1, y0, y1, ax, head, odirs, w=0.075, p=0.022, lin=0.025):
    """Dark wood architrave round a doorway on every inside face, and a lining on its jambs and head."""
    faces = [(-1, y0), (1, y1)] if ax == "x" else [(-1, x0), (1, x1)]
    for sgn, c in faces:
        if any((-dv.y if ax == "x" else dv.x) * sgn > 0.5 for dv in odirs):  # world y runs against plan y
            continue
        b0, b1 = sorted((c, c + sgn * p))
        if ax == "x":
            box("door_casing", x0 - w, x0, b0, b1, 0.0, head + w, M["door"], bevel=0.004)
            box("door_casing", x1, x1 + w, b0, b1, 0.0, head + w, M["door"], bevel=0.004)
            box("door_casing", x0 - w, x1 + w, b0, b1, head, head + w, M["door"], bevel=0.004)
        else:
            box("door_casing", b0, b1, y0 - w, y0, 0.0, head + w, M["door"], bevel=0.004)
            box("door_casing", b0, b1, y1, y1 + w, 0.0, head + w, M["door"], bevel=0.004)
            box("door_casing", b0, b1, y0 - w, y1 + w, head, head + w, M["door"], bevel=0.004)
    if ax == "x":
        box("door_lining", x0, x0 + lin, y0, y1, 0.0, head, M["door"], bevel=0.002)
        box("door_lining", x1 - lin, x1, y0, y1, 0.0, head, M["door"], bevel=0.002)
        box("door_lining", x0, x1, y0, y1, head - lin, head, M["door"], bevel=0.002)
    else:
        box("door_lining", x0, x1, y0, y0 + lin, 0.0, head, M["door"], bevel=0.002)
        box("door_lining", x0, x1, y1 - lin, y1, 0.0, head, M["door"], bevel=0.002)
        box("door_lining", x0, x1, y0, y1, head - lin, head, M["door"], bevel=0.002)


STAGE[0] = "openings"
for o in map(snap, PLAN["openings"]):
    x0, x1, y0, y1, ax = o["x0"], o["x1"], o["y0"], o["y1"], o["axis"]
    kind = o["kind"]
    head = {"door": DOOR, "entrance": DOOR + 0.25, "arch": ARCH}.get(kind, WIN)
    lt = box("lintel", x0, x1, y0, y1, head, H, M["wall"], bevel=0.002, cap=M["cap"])
    odirs = outward(o)
    paint_outside(lt, odirs, M["ext"])
    for dv in odirs:  # a charcoal surround round every opening on the outside face
        wt, sw = 0.05, 0.16
        zb_ = o.get("sill", 0.0) if kind == "window" else 0.0
        if abs(dv.x) > 0.5:
            xf = (x0 - wt, x0) if dv.x < 0 else (x1, x1 + wt)
            for yy in ((y0 - sw, y0), (y1, y1 + sw)):
                box("surround", *xf, *yy, max(0.0, zb_ - sw) if kind == "window" else -0.1, head + sw, M["charcoal"], bevel=0.004)
            box("surround", *xf, y0, y1, head, head + sw, M["charcoal"], bevel=0.004)
            if kind == "window":
                box("surround", *xf, y0 - sw, y1 + sw, zb_ - sw, zb_, M["charcoal"], bevel=0.004)
        else:
            yf = (y0 - wt, y0) if dv.y > 0 else (y1, y1 + wt)
            for xx in ((x0 - sw, x0), (x1, x1 + sw)):
                box("surround", *xx, *yf, max(0.0, zb_ - sw) if kind == "window" else -0.1, head + sw, M["charcoal"], bevel=0.004)
            box("surround", x0, x1, *yf, head, head + sw, M["charcoal"], bevel=0.004)
            if kind == "window":
                box("surround", x0 - sw, x1 + sw, *yf, zb_ - sw, zb_, M["charcoal"], bevel=0.004)
    if kind == "arch":
        continue
    door_casing(x0, x1, y0, y1, ax, head, odirs)
    if kind == "entrance":  # carved walnut double doors standing open into the lobby
        half = (x1 - x0) / 2
        for hx in (x0 + 0.02, x1 - 0.02):
            box("entrance_door", hx - 0.03, hx + 0.03, y0 - half + 0.04, y0, 0.0, head - 0.01, M["entrance"], bevel=0.004)
        continue
    if kind == "door":
        for lf in o.get("leaves", [o["leaf"]] if o.get("leaf") else []):
            (hx, hy), (tx, ty) = lf["hinge"], lf["to"]
            if abs(tx - hx) > abs(ty - hy):
                box("door_leaf", min(hx, tx), max(hx, tx), hy - 0.02, hy + 0.02, 0.01, head - 0.01, M["door"], bevel=0.004)
            else:
                box("door_leaf", hx - 0.02, hx + 0.02, min(hy, ty), max(hy, ty), 0.01, head - 0.01, M["door"], bevel=0.004)
        continue
    sill = o.get("sill", 0.0)
    if sill > 0:
        paint_outside(box("sill", x0, x1, y0, y1, 0.0, sill, M["wall"], bevel=0.002, cap=M["marble"]), odirs, M["ext"])
    a0, a1 = (x0, x1) if ax == "x" else (y0, y1)
    c = (y0 + y1) / 2 if ax == "x" else (x0 + x1) / 2
    zb = max(sill, 0.0)
    spans = [(a0, a1)]
    if o.get("door"):  # the balcony slider stands open, parked inside the fixed pane beside it
        d0, d1 = o["door"]
        spans = [(a0, d0), (d1, a1), (d0 - (d1 - d0) + 0.06, d0 + 0.06, -0.055)]
    for sp_ in spans:
        g0, g1 = sp_[0], sp_[1]
        cc = c + (sp_[2] if len(sp_) > 2 else 0.0)
        if ax == "x":
            box("glass", g0, g1, cc - 0.006, cc + 0.006, zb, head, M["glass"], bevel=0.0)
        else:
            box("glass", cc - 0.006, cc + 0.006, g0, g1, zb, head, M["glass"], bevel=0.0)
        if len(sp_) > 2:
            for e_ in (g0, g1):
                frame_member(ax, e_ - 0.025, e_ + 0.025, cc, zb, head, depth=0.04)
    frame_member(ax, a0, a1, c, zb, zb + 0.06)
    frame_member(ax, a0, a1, c, head - 0.06, head)
    cuts = [a0, a1] + list(o.get("door", []))
    n = max(1, round((a1 - a0) / 1.3))
    cuts += [a0 + (a1 - a0) * k / n for k in range(1, n) if all(abs(a0 + (a1 - a0) * k / n - dd) > 0.3 for dd in o.get("door", []))]
    for cc in sorted(set(round(v, 3) for v in cuts)):
        frame_member(ax, cc - 0.03 if cc > a0 else cc, cc + 0.03 if cc < a1 else cc, c, zb, head)

# ---------------------------------------------------------------- site: pavers, lawn, boundary wall and gate, back garden
STAGE[0] = "site"
S = PLAN["site"]
PL = S["plot"]
HX0, HY0, HX1, HY1 = PLAN["house"]
SITE_Z = S.get("site_z", -0.45)  # the house floor stands three steps above the yard
TILE = 1.5
for gx in range(math.floor(PL["x0"] / TILE), math.ceil(PL["x1"] / TILE)):  # the yard as paver slabs that fly in
    for gy in range(math.floor(PL["y0"] / TILE), math.ceil(PL["y1"] / TILE)):
        x0_, x1_ = max(PL["x0"], gx * TILE), min(PL["x1"], (gx + 1) * TILE)
        y0_, y1_ = max(PL["y0"], gy * TILE), min(PL["y1"], (gy + 1) * TILE)
        if x1_ - x0_ < 0.01 or y1_ - y0_ < 0.01 or (HX0 < (x0_ + x1_) / 2 < HX1 and HY0 < (y0_ + y1_) / 2 < HY1):
            continue
        box("pavers", x0_, x1_, y0_, y1_, SITE_Z - 0.08, SITE_Z, M["pavers"], bevel=0.0)
if "lawn_centre" in S:
    lc, lr = S["lawn_centre"], S["lawn_r"]
    arc = [(lc[0] - lr * math.cos(a), lc[1] - lr * math.sin(a)) for a in [math.radians(v) for v in range(0, 91, 6)]]
    poly_slab("lawn", [tuple(lc)] + arc, SITE_Z, SITE_Z + 0.04, M["grass"], M["slab"])
g = S.get("garden")
SOIL_X = (g["x0"] + S.get("garden_soil", 0.0)) if g else 0.0  # a bare, freshly seeded end of the lawn
if g:
    box("garden_lawn", SOIL_X, g["x1"], g["y0"], g["y1"], SITE_Z, SITE_Z + 0.04, M["grass"], bevel=0.0)
    box("garden_soil", g["x0"], SOIL_X, g["y0"], g["y1"], SITE_Z, SITE_Z + 0.03, M["soil"], bevel=0.0)
    for e in ((g["x0"], g["x1"], g["y0"] - 0.1, g["y0"]), (g["x0"], g["x1"], g["y1"], g["y1"] + 0.1),
              (g["x0"] - 0.1, g["x0"], g["y0"] - 0.1, g["y1"] + 0.1), (g["x1"], g["x1"] + 0.1, g["y0"] - 0.1, g["y1"] + 0.1)):
        box("garden_kerb", *e, SITE_Z, SITE_Z + 0.09, M["kerb"], bevel=0.01)
box("plinth", HX0 - 0.08, HX1 + 0.08, HY0 - 0.08, HY1 + 0.08, SITE_Z, -0.01, M["charcoal"], bevel=0.005)
_ent = max((o for o in PLAN["openings"] if o["kind"] in ("entrance", "arch") and o["axis"] == "x"), key=lambda o: o["y1"], default=None)
_ec = (_ent["x0"] + _ent["x1"]) / 2 if _ent else (HX0 + HX1) / 2
SX0, SX1 = S.get("steps") or (_ec - 1.3, _ec + 1.3)  # the entrance landing and three steps down to the yard
box("entrance_landing", SX0, SX1, HY1, HY1 + 0.6, SITE_Z, 0.0, M["parquet"], bevel=0.003)
for k in range(3):
    ya_, za_ = HY1 + 0.6 + k * 0.3, -0.15 * (k + 1)
    box("entrance_step", SX0 - 0.15 * (k + 1), SX1 + 0.15 * (k + 1), ya_, ya_ + 0.3, SITE_Z, za_, M["stair_marble"], bevel=0.003)
    box("step_nosing", SX0 - 0.15 * (k + 1), SX1 + 0.15 * (k + 1), ya_ + 0.24, ya_ + 0.3, za_ - 0.02, za_ + 0.004, M["granite"], bevel=0.003)

STAGE[0] = "boundary"
BT, BH = S["boundary_t"], S["boundary_h"]


def bwall(x0, x1, y0, y1):
    n = max(1, round(max(x1 - x0, y1 - y0) / 1.2))
    for k in range(n):
        if x1 - x0 >= y1 - y0:
            a0, a1 = x0 + (x1 - x0) * k / n, x0 + (x1 - x0) * (k + 1) / n
            box("boundary", a0, a1, y0, y1, SITE_Z, BH, M["ext"], bevel=0.004, cap=M["charcoal"])
        else:
            a0, a1 = y0 + (y1 - y0) * k / n, y0 + (y1 - y0) * (k + 1) / n
            box("boundary", x0, x1, a0, a1, SITE_Z, BH, M["ext"], bevel=0.004, cap=M["charcoal"])


bwall(PL["x0"], PL["x0"] + BT, PL["y0"], PL["y1"])
bwall(PL["x1"] - BT, PL["x1"], PL["y0"], PL["y1"])
bwall(PL["x0"], PL["x1"], PL["y0"], PL["y0"] + BT)
gx0, gx1 = S["gate"]
bwall(PL["x0"], gx0, PL["y1"] - BT, PL["y1"])
bwall(gx1, PL["x1"], PL["y1"] - BT, PL["y1"])
for px_ in (gx0, gx1):
    box("gate_pillar", px_ - 0.2, px_ + 0.2, PL["y1"] - 0.32, PL["y1"] + 0.08, SITE_Z, BH + 0.35, M["charcoal"], bevel=0.01, cap=M["charcoal"])
GY0, GY1, GZ = PL["y1"] - 0.15, PL["y1"] - 0.09, SITE_Z  # the closed steel gate (reference photo): a pedestrian leaf, a black
PED1, MAIN0 = gx0 + 0.2 + 1.2, gx0 + 0.2 + 1.2 + 0.34   # pillar, the main leaf; black ribbed bands with chrome studs,
box("gate_mid_pillar", PED1 + 0.02, MAIN0 - 0.02, PL["y1"] - 0.3, PL["y1"] + 0.02, GZ, GZ + 2.22, M["gate"], bevel=0.008, cap=M["gate"])


def gate_leaf(x0, x1, tag, pull_at):
    """grey slats between them, a gold pull bar; every part tagged so the film can swing the leaf open."""
    parts = [box("gate_leaf", x0, x1, GY0, GY1, GZ + 0.05, GZ + 2.05, M["gate"], bevel=0.004)]
    for j in range(10):
        z = GZ + 0.8 + j * 0.072
        parts.append(box("gate_slat", x0 + 0.05, x1 - 0.05, GY1, GY1 + 0.018, z, z + 0.058, M["gate_slat"], bevel=0.004))
    n = max(2, int((x1 - x0 - 0.1) / 0.11))
    for k in range(n + 1):
        xr = x0 + 0.05 + (x1 - x0 - 0.1) * k / n
        for z0, z1 in ((GZ + 0.1, GZ + 0.74), (GZ + 1.56, GZ + 2.0)):
            parts.append(box("gate_rib", xr - 0.022, xr + 0.022, GY1, GY1 + 0.024, z0, z1, M["gate"], bevel=0.006))
        if k % 2 == 0:
            for zs in (GZ + 0.62, GZ + 1.66):
                parts.append(box("gate_stud", xr - 0.016, xr + 0.016, GY1 + 0.024, GY1 + 0.05, zs - 0.016, zs + 0.016, M["steel"], bevel=0.012, seg=3))
    parts.append(box("gate_pull", pull_at - 0.013, pull_at + 0.013, GY1 + 0.03, GY1 + 0.06, GZ + 0.85, GZ + 1.78, M["brass"], bevel=0.008))
    for o in parts:
        o["gate_leaf"] = tag


gate_leaf(gx0 + 0.2, PED1, "pedestrian", PED1 - 0.12)
gate_leaf(MAIN0, gx1 - 0.2, "main", MAIN0 + 0.12)

FY = PL["y1"]  # the street face of the front wall right of the gate: a framed pier, three charcoal fins, a framed panel


def face_frame(x0, x1, z0, z1, w=0.12, d=0.035):
    for e in ((x0, x0 + w, z0, z1), (x1 - w, x1, z0, z1), (x0, x1, z0, z0 + w), (x0, x1, z1 - w, z1)):
        box("wall_frame", e[0], e[1], FY, FY + d, e[2], e[3], M["charcoal"], bevel=0.004)


if S.get("street_decor", True):
    face_frame(gx1 + 0.3, gx1 + 1.0, SITE_Z + 0.3, BH - 0.12)
    for k in range(3):
        xf = gx1 + 1.6 + k * 0.42
        box("wall_fin", xf, xf + 0.16, FY, FY + 0.05, SITE_Z + 0.35, BH - 0.3, M["charcoal"], bevel=0.004)
    face_frame(gx1 + 3.3, gx1 + 6.0, SITE_Z + 0.3, BH - 0.12)
    face_frame(gx1 + 3.55, gx1 + 5.75, SITE_Z + 0.55, BH - 0.37, w=0.05, d=0.02)

STREET_Z, RAMP_L = SITE_Z - 0.3, 1.8  # outside: a ramp down to the street and a paved verge along the frontage
box("plot_base", PL["x0"], PL["x1"], PL["y0"], PL["y1"], STREET_Z - 0.01, SITE_Z - 0.08, M["ext"], bevel=0.003)
RX0, RX1 = gx0 - 0.35, gx1 + 0.35


def wedge(name, x0, x1, y0, y1, zt0, zt1, zb, mat):
    """a slab whose top falls from zt0 at y0 to zt1 at y1"""
    bm_ = bmesh.new()
    c = [(x0, y0, zt0), (x1, y0, zt0), (x1, y1, zt1), (x0, y1, zt1)]
    top = [bm_.verts.new((P(x, y).x, P(x, y).y, z)) for x, y, z in c]
    bot = [bm_.verts.new((P(x, y).x, P(x, y).y, zb)) for x, y, z in c]
    bm_.faces.new(top)
    bm_.faces.new(list(reversed(bot)))
    for i in range(4):
        j = (i + 1) % 4
        bm_.faces.new([top[i], bot[i], bot[j], top[j]])
    bmesh.ops.recalc_face_normals(bm_, faces=bm_.faces)
    return _finish(_obj(name, bm_, [mat]), 0.004, 2)


wedge("gate_ramp", RX0 + 0.15, RX1 - 0.15, FY + 0.25, FY + RAMP_L - 0.2, SITE_Z, STREET_Z + 0.01, STREET_Z - 0.01, M["ramp_pavers"])
box("ramp_threshold", RX0, RX1, FY, FY + 0.25, STREET_Z - 0.01, SITE_Z, M["granite"], bevel=0.004)
for xe in (RX0, RX1 - 0.15):
    wedge("ramp_kerb", xe, xe + 0.15, FY + 0.25, FY + RAMP_L - 0.2, SITE_Z + 0.02, STREET_Z + 0.03, STREET_Z - 0.01, M["granite"])
box("ramp_drain", RX0, RX1, FY + RAMP_L - 0.2, FY + RAMP_L, STREET_Z - 0.01, STREET_Z + 0.008, M["gate"], bevel=0.0)
for k in range(int((RX1 - RX0) / 0.05)):
    xg = RX0 + 0.02 + k * 0.05
    box("drain_slot", xg, xg + 0.02, FY + RAMP_L - 0.18, FY + RAMP_L - 0.02, STREET_Z + 0.008, STREET_Z + 0.01, M["charcoal"], bevel=0.0)
for xb in (RX0 - 0.25, RX1 + 0.25):  # two low LED bollards guard the foot of the ramp
    cyl("bollard", xb, FY + RAMP_L - 0.25, 0.07, STREET_Z, STREET_Z + 0.65, M["gate"], verts=24, bevel=0.01)
    cyl("bollard_led", xb, FY + RAMP_L - 0.25, 0.072, STREET_Z + 0.52, STREET_Z + 0.58, M["led"], verts=24, bevel=0.0)
for x0_, x1_ in ((PL["x0"] - 8.0, RX0), (RX1, PL["x1"] + 8.0)):
    box("verge", x0_, x1_, FY, FY + RAMP_L, STREET_Z - 0.01, SITE_Z - 0.12, M["pavers"], bevel=0.0)
    box("verge_kerb", x0_, x1_, FY + RAMP_L - 0.12, FY + RAMP_L, STREET_Z - 0.01, SITE_Z - 0.1, M["granite"], bevel=0.004)
box("street", PL["x0"] - 30.0, PL["x1"] + 30.0, FY + RAMP_L, FY + RAMP_L + 7.0, STREET_Z - 0.05, STREET_Z, M["asphalt"], bevel=0.0)

STAGE[0] = "servant"
for rm in S.get("servant", []):  # servant kitchen and the store-and-laundry at the back, four walls and a door each
    t_ = 0.19
    x0_, x1_, y0_, y1_ = rm["x0"] - t_, rm["x1"] + t_, rm["y0"] - t_, rm["y1"] + t_
    box("servant_floor", x0_, x1_, y0_, y1_, SITE_Z, 0.0, M["kitchen_tile"], bevel=0.0)
    for e in ((x0_, x1_, y0_, rm["y0"]), (x0_, x1_, rm["y1"], y1_), (x0_, rm["x0"], rm["y0"], rm["y1"])):
        box("servant_wall", *e, 0.0, 2.9, M["ext"], bevel=0.003, cap=M["charcoal"])
    dy0, dy1 = (rm["y0"] + rm["y1"]) / 2 - 0.45, (rm["y0"] + rm["y1"]) / 2 + 0.45
    box("servant_wall", rm["x1"], x1_, rm["y0"], dy0, 0.0, 2.9, M["ext"], bevel=0.003, cap=M["charcoal"])
    box("servant_wall", rm["x1"], x1_, dy1, rm["y1"], 0.0, 2.9, M["ext"], bevel=0.003, cap=M["charcoal"])
    box("servant_lintel", rm["x1"], x1_, dy0, dy1, DOOR, 2.9, M["ext"], bevel=0.003, cap=M["charcoal"])
    box("servant_door", rm["x1"], rm["x1"] + 0.04, dy0, dy1, 0.0, DOOR - 0.01, M["walnut"], bevel=0.004)

STAGE[0] = "garden"
DX0, DX1, DY0, DY1 = S.get("drive", [PL["x0"] + BT, gx1 + 0.08])[0], S.get("drive", [0, gx1 + 0.08])[1], HY1, PL["y1"] - BT  # the marble drive from the gate to the porch
box("drive", DX0, DX1, DY0, DY1, SITE_Z, SITE_Z + 0.012, M["drive"], bevel=0.0)
for e in ((DX0 + 0.05, DX1 - 0.05, DY1 - 0.15, DY1 - 0.07), (DX1 - 0.13, DX1 - 0.05, DY0 + 0.05, DY1 - 0.07),
          (DX0 + 0.05, DX0 + 0.13, DY0 + 0.05, DY1 - 0.07)):
    box("drive_border", *e, SITE_Z + 0.012, SITE_Z + 0.014, M["granite"], bevel=0.0)
POR = S.get("porch")  # the car porch: roof, charcoal beams, white false ceiling with a wood centre, the car under it
if POR:
    QX0, QX1, QY0, QY1 = POR["x0"], POR["x1"], HY1, POR["y1"]
if POR:
    box("porch_roof", QX0, QX1, QY0, QY1, H - 0.05, H + 0.15, M["ext"], bevel=0.004, cap=M["slab"])
    box("porch_beam", QX0, QX1, QY1 - 0.25, QY1, H - 0.5, H + 0.2, M["charcoal"], bevel=0.006)
    box("porch_beam", QX1 - 0.25, QX1, QY0, QY1, H - 0.5, H + 0.2, M["charcoal"], bevel=0.006)
    for cx_ in (QX0, QX1 - 0.3):
        box("porch_column", cx_, cx_ + 0.3, QY1 - 0.3, QY1, SITE_Z, H - 0.5, M["charcoal"], bevel=0.006)
    box("porch_ceiling", QX0, QX1 - 0.25, QY0, QY1 - 0.25, H - 0.42, H - 0.05, M["white"], bevel=0.004)
    wx0, wx1, wy0, wy1 = QX0 + 0.7, QX1 - 0.95, QY0 + 0.7, QY1 - 0.95
    box("porch_wood_panel", wx0, wx1, wy0, wy1, H - 0.44, H - 0.42, M["dark_walnut"], bevel=0.002)
    for e in ((wx0 - 0.08, wx1 + 0.08, wy0 - 0.08, wy0 - 0.04), (wx0 - 0.08, wx1 + 0.08, wy1 + 0.04, wy1 + 0.08),
              (wx0 - 0.08, wx0 - 0.04, wy0 - 0.04, wy1 + 0.04), (wx1 + 0.04, wx1 + 0.08, wy0 - 0.04, wy1 + 0.04)):
        box("porch_led", *e, H - 0.435, H - 0.42, M["led"], bevel=0.0)
    for lx_ in (QX0 + 0.35, QX1 - 0.6):
        for ly_ in (QY0 + 0.35, (QY0 + QY1) / 2, QY1 - 0.6):
            cyl("downlight", lx_, ly_, 0.05, H - 0.43, H - 0.42, M["downlight"], verts=24)
    place("covered_car", (QX0 + QX1) / 2, (QY0 + QY1) / 2 + 0.6, z=SITE_Z, yaw=90, height=1.55)
    box("porch_parapet", QX0 - 0.05, QX1 + 0.05, QY1 - 0.2, QY1 + 0.02, H + 0.15, H + 1.05, M["ext"], bevel=0.004, cap=M["charcoal"])
    for k in range(3):  # three charcoal fins rising past the parapet's right end (gate reference)
        xf = QX1 - 0.78 + k * 0.27
        box("parapet_fin", xf, xf + 0.16, QY1 + 0.02, QY1 + 0.17, H - 0.25, H + 1.45, M["charcoal"], bevel=0.004)
if POR.get("sign"):
        _sm = bpy.data.materials.new("sign_mashallah")
        _sm.use_nodes = True
        _sn, _sl = _sm.node_tree.nodes, _sm.node_tree.links
        _sb = next(n for n in _sn if n.type == "BSDF_PRINCIPLED")
        _si = _sn.new("ShaderNodeTexImage")
        _si.image = bpy.data.images.load(os.path.join(TEX, POR.get("sign", "sign_mashallah.png")), check_existing=True)
        _sl.new(_si.outputs["Color"], _sb.inputs["Base Color"])
        _sl.new(_si.outputs["Alpha"], _sb.inputs["Alpha"])
        inp(_sb, "Metallic", 0.9)
        inp(_sb, "Roughness", 0.3)
        _bm = bmesh.new()
        _sx0, _sx1, _sz0, _sz1, _sy = QX0 + 0.35, QX0 + 2.15, H + 0.3, H + 0.92, QY1 + 0.03
        _vs = [_bm.verts.new((P(x, _sy).x, P(x, _sy).y, z)) for x, z in ((_sx0, _sz0), (_sx1, _sz0), (_sx1, _sz1), (_sx0, _sz1))]
        _f = _bm.faces.new(_vs)
        _uv = _bm.loops.layers.uv.new("UVMap")
        for _lp, _c in zip(_f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            _lp[_uv].uv = _c
        _obj("porch_sign", _bm, [_sm])
NI = S.get("niche")  # a framed calligraphy niche on the porch wall, lit by two spots
if NI:
    NX0, NX1, NZ0, NZ1 = NI["x0"], NI["x1"], NI.get("z0", 1.3), NI.get("z1", 1.79)
if NI:
    NY = PLAN.get("stair_front", HY1)  # the stair's front wall, set back from the drawing room
    for e in ((NX0 - 0.05, NX1 + 0.05, NZ0 - 0.05, NZ0), (NX0 - 0.05, NX1 + 0.05, NZ1, NZ1 + 0.05),
              (NX0 - 0.05, NX0, NZ0, NZ1), (NX1, NX1 + 0.05, NZ0, NZ1)):
        box("niche_frame", e[0], e[1], NY, NY + 0.08, e[2], e[3], M["oak"], bevel=0.008)
    box("niche_head", NX0 - 0.05, NX1 + 0.05, NY, NY + 0.14, NZ1 + 0.05, NZ1 + 0.1, M["oak"], bevel=0.008)
    o = box("niche_verse", NX0, NX1, NY, NY + 0.02, NZ0, NZ1, image_mat("niche_art", os.path.join(TEX, NI.get("image", "niche_iyyaka.jpg")), rough=0.35), bevel=0.0)
    me = o.data
    uv = me.uv_layers.new(name="UVMap")
    for lp_ in me.loops:
        v = me.vertices[lp_.vertex_index].co
        uv.data[lp_.index].uv = ((v.x + o.location.x + CX - NX0) / (NX1 - NX0), (v.z + o.location.z - NZ0) / (NZ1 - NZ0))
    for sx_ in (NX0 + 0.25, NX1 - 0.25):
        cyl("niche_spot", sx_, NY + 0.1, 0.02, NZ1 + 0.045, NZ1 + 0.05, M["downlight"], verts=16, bevel=0.0)
        sl = bpy.data.lights.new("niche_spot", "SPOT")
        sl.energy = 25
        sl.color = (1.0, 0.8, 0.55)
        sl.spot_size = math.radians(70)
        sl.spot_blend = 0.6
        sl.shadow_soft_size = 0.02
        so_ = bpy.data.objects.new("niche_spot", sl)
        bpy.context.scene.collection.objects.link(so_)
        pp = P(sx_, NY + 0.1)
        so_.location = (pp.x, pp.y, NZ1 + 0.04)
        so_.rotation_euler = (math.radians(12), 0, 0)
for x_, y_, h_ in S.get("trees", []):  # trees anywhere on or beyond the plot: [x, y, height]
    place("tree_small_02", x_, y_, z=SITE_Z + 0.04, yaw=(x_ * 47) % 360, height=h_)

# ---------------------------------------------------------------- garden: pillars, back bed, front-yard swing
def strut(name, a, b, r0, r1, mat, verts=12):
    """a round member from a to b, both (x, y, z) in plan metres; r1 < r0 tapers it (leaves, legs)."""
    pa, pb = P(a[0], a[1]), P(b[0], b[1])
    A, B = Vector((pa.x, pa.y, a[2])), Vector((pb.x, pb.y, b[2]))
    bm_ = bmesh.new()
    bmesh.ops.create_cone(bm_, cap_ends=True, segments=verts, radius1=r0, radius2=r1, depth=(B - A).length)
    o_ = _obj(name, bm_, [mat])
    o_.location = (A + B) / 2
    o_.rotation_euler = (B - A).to_track_quat("Z", "Y").to_euler()
    return o_


STAGE[0] = "boundary"
IX0, IX1, IY0, IY1 = PL["x0"] + BT, PL["x1"] - BT, PL["y0"] + BT, PL["y1"] - BT
for a0, a1, fixed, along_x, sgn in ((IY0, IY1, IX0, False, 1), (IY0, IY1, IX1, False, -1), (IX0, IX1, IY0, True, 1),
                                    (IX0, gx0, IY1, True, -1), (gx1, IX1, IY1, True, -1)):
    n = max(1, round((a1 - a0) / 3.0))
    for k in range(n + 1):  # charcoal piers every ~3 m on the inner face, as on every photographed boundary wall
        u = a0 + (a1 - a0) * k / n
        f0, f1 = sorted((fixed, fixed + sgn * 0.1))
        if along_x:
            box("boundary_pier", u - 0.18, u + 0.18, f0, f1, SITE_Z, BH + 0.03, M["charcoal"], bevel=0.006)
        else:
            box("boundary_pier", f0, f1, u - 0.18, u + 0.18, SITE_Z, BH + 0.03, M["charcoal"], bevel=0.006)

STAGE[0] = "garden"
BED_X0 = (S["servant"][0]["x1"] + 0.25) if S.get("servant") else IX0 + 0.3  # the planting bed under the back wall
if g and S.get("back_bed", True):
    box("back_bed", BED_X0, IX1, IY0, g["y0"] - 0.1, SITE_Z, SITE_Z + 0.03, M["soil"], bevel=0.0)
    for x_, h_ in ((7.6, 6.5),):
        place("jacaranda_tree", x_, IY0 + 0.45, z=SITE_Z, yaw=x_ * 37, height=h_)
    for x_, h_ in ((2.3, 3.6), (5.4, 4.2), (9.6, 3.8), (11.6, 3.4)):
        place("tree_small_02", x_, IY0 + 0.5, z=SITE_Z, yaw=x_ * 53, height=h_)
    for k in range(9):
        place(("shrub_03", "shrub_04", "shrub_01")[k % 3], BED_X0 + 0.5 + k * (IX1 - BED_X0 - 1.0) / 8, IY0 + 0.6, z=SITE_Z,
              yaw=k * 83, height=0.8 + 0.3 * (k % 2))

if "lawn_centre" in S:
    ER = lr + 0.09  # faux-log concrete edging round the front lawn's arc
    for k in range(15):
        a, b = math.radians(k * 6), math.radians(k * 6 + 6)
        strut("lawn_log", (lc[0] - ER * math.cos(a), lc[1] - ER * math.sin(a), SITE_Z + 0.08),
              (lc[0] - ER * math.cos(b), lc[1] - ER * math.sin(b), SITE_Z + 0.08), 0.085, 0.085, M["faux_log"], verts=16)

SWG = S.get("swing")  # a white garden swing on a stone pad, a yucca in a square planter each side
if SWG:
    SWX, SWY, ZT = SWG["at"][0], SWG["at"][1], SITE_Z + 2.05
if SWG:
    box("swing_pad", SWX - 0.65, SWX + 0.65, SWY - 0.8, SWY + 0.8, SITE_Z + 0.04, SITE_Z + 0.055, M["slab"], bevel=0.004)
    for ey in (SWY - 0.98, SWY + 0.98):
        for lx in (SWX - 0.62, SWX + 0.62):
            strut("swing_leg", (lx, ey, SITE_Z + 0.04), (SWX, ey, ZT), 0.03, 0.03, M["swing_white"])
    strut("swing_beam", (SWX, SWY - 1.02, ZT), (SWX, SWY + 1.02, ZT), 0.035, 0.035, M["swing_white"])
    for ey in (SWY - 0.68, SWY + 0.68):
        strut("swing_chain", (SWX, ey, ZT), (SWX, ey, SITE_Z + 0.58), 0.007, 0.007, M["steel"], verts=6)
    for k in range(5):
        box("swing_slat", SWX - 0.25 + k * 0.1, SWX - 0.18 + k * 0.1, SWY - 0.72, SWY + 0.72, SITE_Z + 0.55, SITE_Z + 0.58, M["swing_white"], bevel=0.006)
        box("swing_back", SWX + 0.24, SWX + 0.27, SWY - 0.72, SWY + 0.72, SITE_Z + 0.62 + k * 0.08, SITE_Z + 0.67 + k * 0.08, M["swing_white"], bevel=0.006)


def yucca(x, y):
    """a yucca in a square planter: a short trunk with a rosette of spiky leaves at its foot and its top."""
    rnd = __import__("random").Random(int(x * 100 + y))
    place("planter_box_01", x, y, z=SITE_Z + 0.04, height=0.32)
    zb = SITE_Z + 0.36
    strut("yucca_trunk", (x, y, zb), (x, y, zb + 0.95), 0.05, 0.04, M["faux_log"])
    for zc, n, ln in ((zb + 0.05, 26, 0.5), (zb + 0.95, 34, 0.55)):
        for j in range(n):
            th, up = rnd.uniform(0, 2 * math.pi), rnd.uniform(0.15, 1.3)
            d_ = Vector((math.cos(th) * math.cos(up), math.sin(th) * math.cos(up), math.sin(up))) * ln * rnd.uniform(0.75, 1.1)
            strut("yucca_leaf", (x, y, zc), (x + d_.x, y + d_.y, zc + d_.z), 0.018, 0.001, M["yucca"], verts=4)


if SWG:
    for y_ in (SWY - 1.55, SWY + 1.55):
        yucca(IX1 - 0.4, y_)

TRP = S.get("trunk_planter")  # a tiered tree-trunk planter, three bowls on a concrete trunk
if TRP:
    TPX, TPY = TRP
if TRP:
    strut("trunk_planter", (TPX, TPY, SITE_Z), (TPX, TPY, SITE_Z + 0.95), 0.2, 0.14, M["faux_log"], verts=20)
    for dx, dy, zz, rr in ((0.25, -0.1, 0.5, 0.34), (-0.25, 0.15, 0.75, 0.38), (0.1, 0.05, 1.0, 0.3)):
        cyl("trunk_bowl", TPX + dx, TPY + dy, rr, SITE_Z + zz - 0.12, SITE_Z + zz, M["faux_log"], verts=24, bevel=0.03)
        cyl("trunk_bowl_soil", TPX + dx, TPY + dy, rr - 0.04, SITE_Z + zz - 0.02, SITE_Z + zz + 0.005, M["soil"], verts=24, bevel=0.0)
        place("shrub_04", TPX + dx, TPY + dy, z=SITE_Z + zz, yaw=zz * 200, height=0.32)

WR = S.get("washroom")  # a small garden washroom in the front-right corner, its door to the lawn
WT = 0.115
WX0 = IX1
if WR:
    WIX, WIY = WR["w"], WR["d"]
if WR:
    WX0, WY0 = IX1 - WIX - WT, IY1 - WIY - WT
    WZ1 = SITE_Z + 2.65
    box("washroom_floor", WX0 - WT, IX1, WY0 - WT, IY1, SITE_Z, SITE_Z + 0.1, M["slab"], bevel=0.004)
    box("washroom_wall", WX0 - WT, IX1, WY0 - WT, WY0, SITE_Z, WZ1, M["ext"], bevel=0.003)
    DY0, DY1 = WY0 + 0.2, WY0 + 0.95
    for a0, a1 in ((WY0, DY0), (DY1, IY1)):
        box("washroom_wall", WX0 - WT, WX0, a0, a1, SITE_Z, WZ1, M["ext"], bevel=0.003)
    box("washroom_lintel", WX0 - WT, WX0, DY0, DY1, SITE_Z + 2.1, WZ1, M["ext"], bevel=0.003)
    box("washroom_door", WX0 - 0.06, WX0 - 0.02, DY0, DY1, SITE_Z + 0.1, SITE_Z + 2.08, M["door"], bevel=0.004)
    box("washroom_roof", WX0 - WT - 0.08, IX1, WY0 - WT - 0.08, IY1, WZ1, WZ1 + 0.12, M["ext"], bevel=0.004, cap=M["charcoal"])
    box("washroom_fascia", WX0 - WT - 0.1, IX1, WY0 - WT - 0.1, WY0 - WT - 0.06, WZ1 - 0.02, WZ1 + 0.14, M["charcoal"], bevel=0.003)
    box("washroom_fascia", WX0 - WT - 0.1, WX0 - WT - 0.06, WY0 - WT - 0.06, IY1, WZ1 - 0.02, WZ1 + 0.14, M["charcoal"], bevel=0.003)

SB = S.get("street_bed")  # a planter bed along the street wall from the gate: log edging, trees, wall urns with aloe
if SB:
    PB0, PB1, PBD = gx1 + 0.3, (WX0 - WT - 0.3) if WR else IX1 - 0.4, 0.7
    box("street_bed", PB0, PB1, IY1 - PBD, IY1, SITE_Z, SITE_Z + 0.05, M["soil"], bevel=0.0)
    strut("bed_log", (PB0, IY1 - PBD, SITE_Z + 0.08), (PB1, IY1 - PBD, SITE_Z + 0.08), 0.08, 0.08, M["faux_log"], verts=16)
    for xe in (PB0, PB1):
        strut("bed_log", (xe, IY1 - PBD, SITE_Z + 0.08), (xe, IY1, SITE_Z + 0.08), 0.08, 0.08, M["faux_log"], verts=16)
    place("pine_sapling_medium", PB1 - 0.6, IY1 - 0.35, z=SITE_Z, yaw=30, height=3.4)
    place("tree_small_02", (PB0 + PB1) / 2, IY1 - 0.35, z=SITE_Z, yaw=140, height=4.3)
    place("pachira_aquatica_01", PB0 + 0.5, IY1 - 0.35, z=SITE_Z, yaw=70, height=1.4)
    for k in range(6):
        place(("shrub_03", "shrub_04")[k % 2], PB0 + 1.0 + k * (PB1 - PB0 - 2.0) / 5, IY1 - 0.45, z=SITE_Z, yaw=k * 71, height=0.55 + 0.15 * (k % 3))
    for k, (ux, uz) in enumerate(((0.38, 1.25), (0.52, 1.35), (0.46, 0.95))):  # black urn planters on the wall, aloe in them
        ex = PB0 + (PB1 - PB0) * ux
        cyl("wall_urn", ex, IY1 - 0.16, 0.15, SITE_Z + uz, SITE_Z + uz + 0.2, M["black"], verts=24, bevel=0.03)
        cyl("wall_urn_foot", ex, IY1 - 0.12, 0.07, SITE_Z + uz - 0.1, SITE_Z + uz, M["black"], verts=16, bevel=0.01)
        for j in range(9):
            th = j * 0.7
            strut("aloe_leaf", (ex, IY1 - 0.16, SITE_Z + uz + 0.18), (ex + 0.18 * math.cos(th), IY1 - 0.16 + 0.12 * math.sin(th), SITE_Z + uz + 0.55),
                  0.02, 0.002, M["yucca"], verts=4)

# ---------------------------------------------------------------- kitchen
STAGE[0] = "builtin"
if "kitchen" in PLAN:
    K = PLAN["kitchen"]


    def base_run(x0, x1, y0, y1, front):
        """Walnut base units with a black granite top; front = the side the doors face ('+y' or '+x')."""
        box("plinth", x0, x1, y0, y1, 0.0, 0.1, M["black"], bevel=0.002)
        box("base_units", x0, x1, y0, y1, 0.1, 0.86, M["dark_walnut"], bevel=0.004)
        box("worktop", x0, x1 + (0.02 if front == "+x" else 0), y0, y1 + (0.02 if front == "+y" else 0), 0.86, 0.9, M["granite"], bevel=0.004)
        a0, a1 = (x0, x1) if front == "+y" else (y0, y1)
        n = max(1, round((a1 - a0) / 0.6))
        for k in range(1, n):
            a = a0 + (a1 - a0) * k / n
            if front == "+y":
                box("unit_seam", a - 0.002, a + 0.002, y1, y1 + 0.003, 0.12, 0.84, M["black"], bevel=0.0)
            else:
                box("unit_seam", x1, x1 + 0.003, a - 0.002, a + 0.002, 0.12, 0.84, M["black"], bevel=0.0)
        if front == "+y":
            box("handle_rail", x0, x1, y1, y1 + 0.012, 0.78, 0.8, M["brass"], bevel=0.002)
        else:
            box("handle_rail", x1, x1 + 0.012, y0, y1, 0.78, 0.8, M["brass"], bevel=0.002)


    if "galley" in K:  # one run of units along a side wall: sink, hob under a hood, a tall fridge at the end
        gx0, ga, gb = K["galley"]["x0"], K["galley"]["y0"], K["galley"]["y1"]
        gx1 = gx0 + 0.6
        base_run(gx0, gx1, ga, gb - 0.72, "+x")
        box("splashback", gx0, gx0 + 0.015, ga, gb - 0.72, 0.9, 1.5, M["kitchen_tile"], bevel=0.0)
        box("fridge", gx0, gx1 + 0.05, gb - 0.7, gb, 0.0, 2.0, M["steel"], bevel=0.012, seg=3)
        box("tall_unit", gx0, gx1 + 0.05, gb - 0.7, gb, 2.0, H - 0.05, M["gloss_cream"], bevel=0.004)
        hy = ga + 0.55
        box("hob", gx0 + 0.06, gx0 + 0.56, hy - 0.38, hy + 0.38, 0.9, 0.906, M["hob"], bevel=0.002)
        for dx_ in (0.18, 0.42):
            for dy_ in (-0.2, 0.2):
                cyl("burner", gx0 + dx_, hy + dy_, 0.07, 0.906, 0.93, M["black"], bevel=0.004)
        box("hood", gx0, gx0 + 0.5, hy - 0.45, hy + 0.45, 1.62, 1.72, M["steel"], bevel=0.006)
        box("chimney", gx0, gx0 + 0.3, hy - 0.16, hy + 0.16, 1.72, H, M["steel"], bevel=0.004)
        sy = (hy + 0.5 + gb - 0.72) / 2
        box("sink", gx0 + 0.1, gx1 - 0.08, sy - 0.35, sy + 0.35, 0.86, 0.905, M["steel"], bevel=0.01)
        box("sink_bowl", gx0 + 0.13, gx1 - 0.11, sy - 0.32, sy + 0.32, 0.72, 0.906, M["black"], bevel=0.0)
        cyl("tap", gx0 + 0.07, sy, 0.018, 0.9, 1.25, M["steel"])
        for ua, ub in ((ga + 1.05, gb - 0.75),):
            if ub - ua > 0.4:
                box("wall_units", gx0, gx0 + 0.35, ua, ub, 1.5, 2.3, M["gloss_cream"], bevel=0.004)
                box("upper_led", gx0 + 0.25, gx0 + 0.3, ua, ub, 1.49, 1.5, M["led"], bevel=0.0)
    else:
        tx0, tx1, ty0, ty1 = K["top"]
        fx0, fx1 = K["fridge"]
        base_run(tx0, fx0, ty0, ty1, "+y")
        lx0, lx1, ly0, ly1 = K["left"]
        base_run(lx0, lx1, ly0, ly1, "+x")
        if K.get("splash", True):
            box("splashback", tx0, fx0, ty0, ty0 + 0.015, 0.9, 1.5, M["kitchen_tile"], bevel=0.0)
        box("fridge", fx0 + 0.02, fx1, ty0, ty1 + 0.1, 0.0, 2.0, M["steel"], bevel=0.012, seg=3)
        box("fridge_split", fx0 + 0.02, fx1, ty1 + 0.1, ty1 + 0.103, 1.2, 1.205, M["black"], bevel=0.0)
        for zz in ((0.35, 1.1), (1.3, 1.9)):
            box("fridge_handle", fx0 + 0.08, fx0 + 0.1, ty1 + 0.1, ty1 + 0.13, *zz, M["black"], bevel=0.004)
        box("tall_unit", fx0 + 0.02, fx1, ty0, ty1 + 0.1, 2.0, H - 0.05, M["gloss_cream"], bevel=0.004)
        hx = K["hob"]
        box("hob", hx - 0.38, hx + 0.38, ty0 + 0.06, ty0 + 0.56, 0.9, 0.906, M["hob"], bevel=0.002)
        for dx_ in (-0.2, 0.2):
            for dy_ in (0.18, 0.42):
                cyl("burner", hx + dx_, ty0 + dy_, 0.07, 0.906, 0.93, M["black"], bevel=0.004)
        box("oven", hx - 0.3, hx + 0.3, ty1, ty1 + 0.006, 0.2, 0.76, M["tv"], bevel=0.002)
        box("oven_handle", hx - 0.25, hx + 0.25, ty1 + 0.006, ty1 + 0.03, 0.7, 0.72, M["steel"], bevel=0.004)
        box("hood", hx - 0.45, hx + 0.45, ty0, ty0 + 0.5, 1.62, 1.72, M["steel"], bevel=0.006)
        box("hood_glass", hx - 0.45, hx + 0.45, ty0 + 0.25, ty0 + 0.52, 1.72, 1.74, M["tv"], bevel=0.003)
        box("chimney", hx - 0.16, hx + 0.16, ty0, ty0 + 0.3, 1.72, H, M["steel"], bevel=0.004)
        for ux0, ux1 in K["uppers"]:
            box("wall_units", ux0, ux1, ty0, ty0 + 0.35, 1.5, 2.3, M["gloss_cream"], bevel=0.004)
            box("upper_led", ux0, ux1, ty0 + 0.25, ty0 + 0.3, 1.49, 1.5, M["led"], bevel=0.0)
            n = max(1, round((ux1 - ux0) / 0.45))
            for k in range(1, n):
                a = ux0 + (ux1 - ux0) * k / n
                box("upper_seam", a - 0.002, a + 0.002, ty0 + 0.35, ty0 + 0.353, 1.52, 2.28, M["black"], bevel=0.0)
        mx_ = K["micro"]
        box("microwave", mx_ - 0.26, mx_ + 0.26, ty0 + 0.05, ty0 + 0.44, 0.9, 1.21, M["black"], bevel=0.01)
        box("microwave_door", mx_ - 0.24, mx_ + 0.1, ty0 + 0.44, ty0 + 0.445, 0.94, 1.17, M["tv"], bevel=0.0)
        sy = K["sink_y"]
        box("sink", lx0 + 0.1, lx1 - 0.08, sy - 0.4, sy + 0.4, 0.86, 0.905, M["steel"], bevel=0.01)
        box("sink_bowl", lx0 + 0.13, lx1 - 0.11, sy - 0.37, sy + 0.37, 0.72, 0.906, M["black"], bevel=0.0)
        cyl("tap", lx0 + 0.07, sy, 0.018, 0.9, 1.25, M["steel"])
        box("tap_spout", lx0 + 0.07, lx0 + 0.3, sy - 0.012, sy + 0.012, 1.22, 1.245, M["steel"], bevel=0.005)
        ix0, ix1, iy0, iy1 = K["island"]
        box("island", ix0, ix1, iy0, iy1, 0.0, 0.88, M["dark_walnut"], bevel=0.006)
        box("island_top", ix0 - 0.04, ix1 + 0.04, iy0 - 0.04, iy1 + 0.22, 0.88, 0.92, M["granite"], bevel=0.005)
        place("ceramic_vase_01", (ix0 + ix1) / 2, (iy0 + iy1) / 2, z=0.92, height=0.26)

# the stair to the roof: up the inner flight to the left, a landing, back along the outer flight under the open well
if "stair" in PLAN:
    ST = PLAN["stair"]
    up, ld_, lo = ST["upper"], ST["landing"], ST["lower"]
    Z_LAND = H / 2
    n_up = 8
    for k in range(n_up):
        xa = up["x1"] - (up["x1"] - up["x0"]) * (k + 1) / n_up
        xb = up["x1"] - (up["x1"] - up["x0"]) * k / n_up
        box("stair_step", xa, xb, up["y0"], up["y1"], 0.0, Z_LAND * (k + 1) / (n_up + 1), M["stair_marble"], bevel=0.004)
    box("stair_landing", ld_["x0"], ld_["x1"], ld_["y0"], ld_["y1"], 0.0, Z_LAND, M["stair_marble"], bevel=0.004)
    for k in range(n_up):
        xa = lo["x0"] + (lo["x1"] - lo["x0"]) * k / n_up
        xb = lo["x0"] + (lo["x1"] - lo["x0"]) * (k + 1) / n_up
        box("stair_step", xa, xb, lo["y0"], lo["y1"], 0.0, Z_LAND + (H - Z_LAND) * (k + 1) / (n_up + 1), M["stair_marble"], bevel=0.004)
    box("stair_wall", up["x0"], up["x1"], up["y1"], lo["y0"], 0.0, Z_LAND + 1.0, M["wall"], bevel=0.003, cap=M["marble"])
    ry = up["y1"] - 0.06  # a black steel railing up the inner flight: sloped handrail on balusters
    for k in range(n_up + 1):
        xb_ = up["x1"] - (up["x1"] - up["x0"]) * (k + 0.5) / n_up if k < n_up else up["x0"] + 0.03
        zb_ = Z_LAND * (min(k, n_up - 1) + 1) / (n_up + 1) if k < n_up else Z_LAND
        box("stair_baluster", xb_ - 0.012, xb_ + 0.012, ry - 0.012, ry + 0.012, zb_, zb_ + 0.92, M["black"], bevel=0.003)
    _x_a, _x_b = up["x1"] - (up["x1"] - up["x0"]) * 0.5 / n_up, up["x0"] + 0.03
    _z_a, _z_b = Z_LAND / (n_up + 1) + 0.92, Z_LAND + 0.92
    _bm = bmesh.new()
    bmesh.ops.create_cube(_bm, size=1.0)
    _len = math.hypot(_x_a - _x_b, _z_a - _z_b)
    for v in _bm.verts:
        v.co.x *= _len
        v.co.y *= 0.045
        v.co.z *= 0.03
    _rail = _obj("stair_rail", _bm, [M["black"]])
    _mid = P((_x_a + _x_b) / 2, ry)
    _rail.location = (_mid.x, _mid.y, (_z_a + _z_b) / 2)
    _rail.rotation_euler = (0, -math.atan2(_z_b - _z_a, _x_b - _x_a) + math.pi, 0)
    _finish(_rail, 0.005, 2)


# ---------------------------------------------------------------- furniture
DIRS = {"+x": Vector((1, 0)), "-x": Vector((-1, 0)), "+y": Vector((0, 1)), "-y": Vector((0, -1))}


def local_box(name, at, d, lx0, lx1, ly0, ly1, z0, z1, mat, **kw):
    """A box in a frame that faces d (plan vector): lx forward, ly sideways."""
    p = Vector((-d.y, d.x))
    cs = [Vector(at) + d * lx + p * ly for lx in (lx0, lx1) for ly in (ly0, ly1)]
    return box(name, min(c.x for c in cs), max(c.x for c in cs), min(c.y for c in cs), max(c.y for c in cs), z0, z1, mat, **kw)


def rect_frame(f):
    """Centre, facing vector, depth (along facing) and length (across) of a rect that faces f['face']."""
    d = DIRS[f["face"]]
    c = Vector(((f["x0"] + f["x1"]) / 2, (f["y0"] + f["y1"]) / 2))
    w, h = f["x1"] - f["x0"], f["y1"] - f["y0"]
    return c, d, (w if d.x else h), (h if d.x else w)


def chair(f):
    at, d = f["at"], DIRS[f["face"]]
    for sx_ in (-1, 1):
        for sy_ in (-1, 1):
            local_box("chair_leg", at, d, sx_ * 0.18 - 0.017, sx_ * 0.18 + 0.017, sy_ * 0.19 - 0.017, sy_ * 0.19 + 0.017, 0.0, 0.43, M["oak"], bevel=0.006)
    local_box("chair_seat", at, d, -0.22, 0.22, -0.225, 0.225, 0.42, 0.49, M["boucle"], bevel=0.025, seg=4)
    for sy_ in (-1, 1):
        local_box("chair_post", at, d, -0.235, -0.2, sy_ * 0.19 - 0.017, sy_ * 0.19 + 0.017, 0.43, 0.84, M["oak"], bevel=0.006)
    local_box("chair_back", at, d, -0.245, -0.205, -0.21, 0.21, 0.62, 0.84, M["oak"], bevel=0.012, seg=3)


def sofa(f):
    c, d, D, Lg = rect_frame(f)
    at = (c.x, c.y)
    BOU = M[f.get("fabric", "boucle")]
    fr, bk = D / 2, -D / 2
    for sx_ in (bk + 0.06, fr - 0.06):
        for sy_ in (-Lg / 2 + 0.08, Lg / 2 - 0.08):
            local_box("sofa_foot", at, d, sx_ - 0.025, sx_ + 0.025, sy_ - 0.025, sy_ + 0.025, 0.0, 0.08, M["black"], bevel=0.004)
    local_box("sofa_base", at, d, bk, fr, -Lg / 2, Lg / 2, 0.08, 0.36, BOU, bevel=0.035, seg=4)
    local_box("sofa_back", at, d, bk, bk + 0.2, -Lg / 2, Lg / 2, 0.36, 0.76, BOU, bevel=0.06, seg=5)
    for s_ in (-1, 1):
        local_box("sofa_arm", at, d, bk, fr, s_ * Lg / 2 - (0.2 if s_ > 0 else 0), s_ * Lg / 2 + (0.2 if s_ < 0 else 0), 0.36, 0.6, BOU, bevel=0.06, seg=5)
    inner0, inner1 = -Lg / 2 + 0.2, Lg / 2 - 0.2
    n = 2
    for k in range(n):
        a0 = inner0 + (inner1 - inner0) * k / n + 0.008
        a1 = inner0 + (inner1 - inner0) * (k + 1) / n - 0.008
        local_box("sofa_seat", at, d, bk + 0.2, fr - 0.01, a0, a1, 0.36, 0.52, BOU, bevel=0.07, seg=6)
        local_box("sofa_cushion", at, d, bk + 0.18, bk + 0.42, a0, a1, 0.5, 0.88, BOU, bevel=0.09, seg=6)
    for a0, mat in ((inner0 + 0.06, M["throw"]), (inner1 - 0.5, M["linen_greige"])):
        local_box("sofa_pillow", at, d, bk + 0.38, bk + 0.52, a0, a0 + 0.44, 0.52, 0.94, mat, bevel=0.06, seg=5)


def bed(f):
    head = f["head"]
    d = DIRS[head]  # points at the headboard
    c = Vector(((f["x0"] + f["x1"]) / 2, (f["y0"] + f["y1"]) / 2))
    Lb = (f["x1"] - f["x0"]) if d.x else (f["y1"] - f["y0"])
    Wb = (f["y1"] - f["y0"]) if d.x else (f["x1"] - f["x0"])
    at = (c.x, c.y)
    hd, ft = Lb / 2, -Lb / 2
    fab = M["door"] if f.get("headboard") == "wood" else M[f.get("fabric", "upholstery")]
    local_box("bed_frame", at, d, ft, hd - 0.08, -Wb / 2, Wb / 2, 0.08, 0.34, fab, bevel=0.03, seg=4)
    local_box("bed_plinth", at, d, ft + 0.08, hd - 0.16, -Wb / 2 + 0.08, Wb / 2 - 0.08, 0.0, 0.09, M["black"], bevel=0.004)
    if f.get("headboard") == "wood":  # carved walnut: two raised panels between fluted posts under a cornice
        wd = M["door"]
        local_box("headboard", at, d, hd - 0.08, hd, -Wb / 2 - 0.08, Wb / 2 + 0.08, 0.08, 1.38, wd, bevel=0.006)
        local_box("headboard_cornice", at, d, hd - 0.13, hd, -Wb / 2 - 0.12, Wb / 2 + 0.12, 1.38, 1.48, wd, bevel=0.012, seg=3)
        local_box("headboard_frieze", at, d, hd - 0.11, hd - 0.08, -Wb / 2 + 0.04, Wb / 2 - 0.04, 1.22, 1.33, wd, bevel=0.01, seg=3)
        for s_ in (-1, 1):
            local_box("headboard_post", at, d, hd - 0.13, hd, s_ * (Wb / 2 + 0.02) - 0.08, s_ * (Wb / 2 + 0.02) + 0.08, 0.0, 1.4, wd, bevel=0.01)
            c_ = s_ * Wb / 4
            local_box("headboard_panel", at, d, hd - 0.11, hd - 0.08, c_ - Wb / 4 + 0.08, c_ + Wb / 4 - 0.08, 0.62, 1.14, wd, bevel=0.02, seg=3)
        local_box("footboard", at, d, ft - 0.06, ft + 0.02, -Wb / 2 - 0.06, Wb / 2 + 0.06, 0.0, 0.62, wd, bevel=0.01)
    else:
        local_box("headboard", at, d, hd - 0.1, hd, -Wb / 2 - 0.04, Wb / 2 + 0.04, 0.08, 1.15, fab, bevel=0.05, seg=5)
    local_box("mattress", at, d, ft + 0.03, hd - 0.12, -Wb / 2 + 0.03, Wb / 2 - 0.03, 0.34, 0.58, M["linen"], bevel=0.05, seg=5)
    local_box("duvet", at, d, ft - 0.02, hd - 0.68, -Wb / 2 - 0.02, Wb / 2 + 0.02, 0.3, 0.64, M["linen"], bevel=0.06, seg=6)
    local_box("duvet_fold", at, d, hd - 0.82, hd - 0.62, -Wb / 2 - 0.02, Wb / 2 + 0.02, 0.6, 0.67, M["linen"], bevel=0.035, seg=5)
    local_box("throw", at, d, ft + 0.12, ft + 0.62, -Wb / 2 - 0.035, Wb / 2 + 0.035, 0.62, 0.66, M["throw"], bevel=0.02, seg=4)
    gap = 0.04
    pw = (Wb - 0.16 - gap) / 2
    for s_ in (-1, 1):
        a0 = (gap / 2) if s_ > 0 else -(gap / 2) - pw
        local_box("pillow", at, d, hd - 0.58, hd - 0.14, a0, a0 + pw, 0.58, 0.76, M["linen"], bevel=0.07, seg=6)
    local_box("pillow_front", at, d, hd - 0.66, hd - 0.46, -0.32, 0.32, 0.58, 0.9, M["linen_greige"], bevel=0.07, seg=6)


def nightstand(f, interior=False):
    x, y = f["at"]
    box("nightstand", x - 0.22, x + 0.22, y - 0.2, y + 0.2, 0.16, 0.52, M["oak"], bevel=0.006)
    box("nightstand_seam", x - 0.2, x + 0.2, y - 0.205, y + 0.205, 0.34, 0.343, M["black"], bevel=0.0)
    cyl("lamp_base", x, y, 0.07, 0.52, 0.7, M["ceramic"], bevel=0.02, seg=4)
    cyl("lamp_shade", x, y, 0.15, 0.68, 0.9, M["shade"], bevel=0.004)


def wardrobe(f):
    box("wardrobe", f["x0"], f["x1"], f["y0"], f["y1"], 0.0, 2.4, M["white"], bevel=0.004)
    long_x = f["x1"] - f["x0"] >= f["y1"] - f["y0"]
    a0, a1 = (f["x0"], f["x1"]) if long_x else (f["y0"], f["y1"])
    n = max(1, round((a1 - a0) / 0.5))
    for k in range(1, n):
        a = a0 + (a1 - a0) * k / n
        if long_x:
            box("wardrobe_seam", a - 0.002, a + 0.002, f["y0"] - 0.002, f["y1"] + 0.002, 0.02, 2.38, M["black"], bevel=0.0)
        else:
            box("wardrobe_seam", f["x0"] - 0.002, f["x1"] + 0.002, a - 0.002, a + 0.002, 0.02, 2.38, M["black"], bevel=0.0)


def dressing_master(f):
    """The master's dressing room (reference photos), planned so every door opens fully.
    Left of the opening: a floor-to-ceiling wardrobe in white marble-look gloss with steel trims and bar handles, in
    narrow doors (0.42 m column by the vanity, 0.34 m pairs after it) whose swing stays inside a 0.45 m strip in front.
    On the wall facing the bed: a makeup vanity whose counter (0.40 deep, top 0.74-0.78) passes between the first
    column's low door (top 0.62) and tall door (bottom 0.95); its drawers, mirror, bulbs and wall cupboard stop
    before that strip; knee space where the low door swings. Drawers pull and cupboard doors swing into the room."""
    r = R[f["room"]]
    X0, X1, Y0, Y1 = r["x0"], r["x1"], r["y0"], r["y1"]
    D, TOP, mg, st = 0.6, H, M["marble_gloss"], M["steel"]
    wy = Y1 - D  # wardrobe front plane, facing -y
    box("wardrobe_carcass", X0, X1, wy, Y1, 0.0, TOP, M["gloss_cream"], bevel=0.003)
    C0 = X0 + 0.42
    cols = [(X0, C0, 1), (C0, (C0 + X1) / 2, 2), ((C0 + X1) / 2, X1, 2)]
    for k, (c0, c1, nd) in enumerate(cols):
        bands = [(0.1, 0.62), (0.64, 0.93), (0.95, 2.36), (2.39, TOP - 0.02)] if k == 0 else \
                ([(0.1, 0.36), (0.38, 0.64), (0.66, 0.93), (0.95, 2.36), (2.39, TOP - 0.02)] if k == 1 else
                 [(0.1, 0.93), (0.95, 2.36), (2.39, TOP - 0.02)])
        for z0, z1 in bands:
            fixed = k == 0 and z0 == 0.64  # a fixed panel where the counter passes in front of the first column
            drawer = z1 - z0 < 0.32 and not fixed
            doors = [(c0, c1)] if drawer else [(c0 + (c1 - c0) * j / nd, c0 + (c1 - c0) * (j + 1) / nd) for j in range(nd)]
            for j, (a0, a1) in enumerate(doors):
                a0, a1 = a0 + 0.004, a1 - 0.004
                box("wardrobe_front", a0, a1, wy - 0.02, wy, z0, z1, mg, bevel=0.002)
                box("wardrobe_trim", a0, a1, wy - 0.026, wy - 0.02, z0, z0 + 0.008, st, bevel=0.0)
                for a in (a0, a1 - 0.008):
                    box("wardrobe_trim", a, a + 0.008, wy - 0.026, wy - 0.02, z0, z1, st, bevel=0.0)
                if drawer:
                    box("drawer_handle", (a0 + a1) / 2 - 0.1, (a0 + a1) / 2 + 0.1, wy - 0.04, wy - 0.026, z1 - 0.07, z1 - 0.06, st, bevel=0.003)
                elif not fixed:  # bar handles on the meeting edges; the first column hinges on the wall side
                    hx = a1 - 0.04 if (nd == 1 or j == 0) else a0 + 0.04
                    hz = (1.15, 1.6) if z1 - z0 > 1.0 else ((z1 - 0.22, z1 - 0.06) if z0 < 1.0 else (z0 + 0.06, z0 + 0.22))
                    box("bar_handle", hx - 0.007, hx + 0.007, wy - 0.042, wy - 0.026, *hz, st, bevel=0.004)
    SW = wy - 0.42 - 0.03  # nothing on the vanity wall reaches past this line, at the heights the doors use
    VY0, VY1 = Y0 + 0.02, wy - 0.03
    n = int((VY1 - VY0) / 0.17)
    for k in range(n + 1):
        u = VY0 + k * 0.17
        on_wall(f["room"], "x0", u, min(u + 0.085, VY1), 0.0, 0.004, 0.0, 2.15, M["stripe_brown"], bevel=0.0, name="wall_stripe")
    CD = 0.4
    box("vanity_top", X0, X0 + CD, VY0, VY1, 0.74, 0.78, mg, bevel=0.006)
    p0, p1 = VY0, VY0 + 0.38
    box("vanity_pedestal", X0, X0 + CD - 0.02, p0, p1, 0.08, 0.74, M["gloss_cream"], bevel=0.003)
    for z0, z1 in ((0.1, 0.4), (0.42, 0.72)):
        box("vanity_drawer", X0 + CD - 0.02, X0 + CD, p0 + 0.006, p1 - 0.006, z0, z1, mg, bevel=0.002)
        box("drawer_handle", X0 + CD, X0 + CD + 0.014, (p0 + p1) / 2 - 0.09, (p0 + p1) / 2 + 0.09, z1 - 0.06, z1 - 0.05, M["brass"], bevel=0.003)
    yc, zc = (VY0 + SW) / 2, 1.47  # a round mirror: brass rim, LED halo behind, a ring of globe bulbs on brass stems
    rr = min(0.32, (SW - VY0) / 2 - 0.08)
    strut("mirror_halo", (X0 + 0.004, yc, zc), (X0 + 0.012, yc, zc), rr + 0.05, rr + 0.05, M["led"], verts=96)
    strut("mirror_rim", (X0 + 0.012, yc, zc), (X0 + 0.036, yc, zc), rr + 0.022, rr + 0.022, M["brass"], verts=96)
    strut("vanity_mirror", (X0 + 0.016, yc, zc), (X0 + 0.042, yc, zc), rr, rr, M["mirror"], verts=96)
    for j in range(12):
        th = 2 * math.pi * j / 12
        yb, zb = yc + (rr + 0.06) * math.cos(th), zc + (rr + 0.06) * math.sin(th)
        strut("bulb_stem", (X0 + 0.004, yb, zb), (X0 + 0.03, yb, zb), 0.008, 0.008, M["brass"], verts=10)
        cyl("vanity_bulb", X0 + 0.045, yb, 0.021, zb - 0.021, zb + 0.021, M["downlight"], verts=16, bevel=0.018, seg=3)
    probe_types = [i.identifier for i in bpy.types.LightProbe.bl_rna.properties["type"].enum_items]
    ptype = "PLANE" if "PLANE" in probe_types else ("PLANAR" if "PLANAR" in probe_types else None)
    if ptype:  # true reflections in the mirror (no stray highlight disc)
        pr = bpy.data.objects.new("mirror_probe", bpy.data.lightprobes.new("mirror_probe", ptype))
        bpy.context.scene.collection.objects.link(pr)
        pp_ = P(X0 + 0.043, yc)
        pr.location = (pp_.x, pp_.y, zc)
        pr.rotation_euler = (0, math.pi / 2, 0)
        pr.scale = (rr, rr, 1)
    ml = bpy.data.lights.new("vanity_light", "POINT")
    ml.energy, ml.color, ml.shadow_soft_size = 18, (1.0, 0.86, 0.68), 0.3
    ml.specular_factor = 0.0  # its highlight showed in the mirror as a white disc
    lo_ = bpy.data.objects.new("vanity_light", ml)
    bpy.context.scene.collection.objects.link(lo_)
    lp = P(X0 + 0.45, yc)
    lo_.location = (lp.x, lp.y, 1.55)
    box("counter_brass_edge", X0 + CD, X0 + CD + 0.006, VY0, VY1, 0.745, 0.775, M["brass"], bevel=0.002)
    place("brass_vase_02", X0 + 0.14, SW - 0.08, z=0.78, height=0.24)
    place("ceramic_vase_01", X0 + 0.12, VY0 + 0.12, z=0.78, height=0.15)
    box("vanity_tray", X0 + 0.08, X0 + 0.3, VY0 + 0.22, VY0 + 0.42, 0.78, 0.792, M["brass"], bevel=0.004)
    box("vanity_cupboard", X0, X0 + 0.34, VY0, SW, 2.15, TOP, M["gloss_cream"], bevel=0.003)
    for b0, b1 in ((VY0 + 0.006, yc - 0.003), (yc + 0.003, SW - 0.006)):
        box("cupboard_door", X0 + 0.34, X0 + 0.36, b0, b1, 2.17, TOP - 0.02, mg, bevel=0.002)
        hy = b1 - 0.04 if b0 < yc else b0 + 0.04
        box("bar_handle", X0 + 0.36, X0 + 0.375, hy - 0.007, hy + 0.007, 2.2, 2.42, M["brass"], bevel=0.004)
    box("cupboard_led", X0 + 0.28, X0 + 0.34, VY0, SW, 2.14, 2.15, M["led"], bevel=0.0)
    cyl("vanity_stool", X0 + 0.75, yc + 0.15, 0.19, 0.08, 0.46, M["velvet_blue"], bevel=0.05, seg=4)
    cyl("stool_base", X0 + 0.75, yc + 0.15, 0.17, 0.0, 0.08, M["brass"], bevel=0.01)
    return {"X0": X0, "X1": X1, "Y0": Y0, "Y1": Y1, "wy": wy, "cols": cols, "SW": SW, "CD": CD, "VY0": VY0, "VY1": VY1}


def tv_console(f):
    c, d, D, Lg = rect_frame(f)
    at = (c.x, c.y)
    local_box("tv_console", at, d, -D / 2, D / 2, -Lg / 2, Lg / 2, 0.18, 0.5, M["oak"], bevel=0.006)
    for k in (-1, 0, 1):
        local_box("console_seam", at, d, D / 2 - 0.004, D / 2 + 0.002, k * Lg / 3 - 0.002, k * Lg / 3 + 0.002, 0.2, 0.48, M["black"], bevel=0.0)
    if f.get("tv"):
        w = min(1.45, Lg - 0.2)
        local_box("tv", at, d, -D / 2 - 0.0, -D / 2 + 0.035, -w / 2, w / 2, 1.0, 1.0 + w * 0.5625, M["tv"], bevel=0.004)


def coffee_table(f, top="marble"):
    x, y = f["at"]
    cyl("table_top", x, y, f["r"], f["h"] - 0.035, f["h"], M[top], bevel=0.008, seg=3)
    cyl("table_base", x, y, f["r"] * 0.62, 0.0, f["h"] - 0.035, M["oak"], bevel=0.006)


def side_table(f):
    x, y = f["at"]
    cyl("side_top", x, y, f["r"], f["h"] - 0.025, f["h"], M["oak"], bevel=0.006)
    cyl("side_stem", x, y, 0.02, 0.012, f["h"] - 0.025, M["black"], bevel=0.0)
    cyl("side_foot", x, y, f["r"] * 0.6, 0.0, 0.014, M["black"], bevel=0.003)
    if f.get("lamp"):
        cyl("lamp_base", x, y, 0.08, f["h"], f["h"] + 0.3, M["brass"], bevel=0.02, seg=4)
        cyl("lamp_shade", x, y, 0.19, f["h"] + 0.28, f["h"] + 0.55, M["shade"], bevel=0.004)


def dining_table(f):
    box("dining_top", f["x0"], f["x1"], f["y0"], f["y1"], 0.72, 0.76, M["dark_walnut"], bevel=0.008, seg=3)
    if f.get("top") == "glass":
        box("dining_glass", f["x0"] + 0.03, f["x1"] - 0.03, f["y0"] + 0.03, f["y1"] - 0.03, 0.76, 0.772, M["glass"], bevel=0.003)
    for x in (f["x0"] + 0.1, f["x1"] - 0.1):
        for y in (f["y0"] + 0.1, f["y1"] - 0.1):
            box("dining_leg", x - 0.02, x + 0.02, y - 0.02, y + 0.02, 0.0, 0.72, M["black"], bevel=0.004)


def console(f):
    box("console", f["x0"], f["x1"], f["y0"], f["y1"], 0.0, f.get("h", 0.75), M["oak"], bevel=0.006)


def shower(f):
    box("shower_tray", f["x0"], f["x1"], f["y0"], f["y1"], 0.0, 0.035, M["ceramic"], bevel=0.006)
    g = f["glass"]
    if g in ("y0", "y1"):
        y = f[g]
        box("shower_glass", f["x0"], f["x1"], y - 0.005, y + 0.005, 0.035, 2.0, M["shower_glass"], bevel=0.0)
    else:
        x = f[g]
        box("shower_glass", x - 0.005, x + 0.005, f["y0"], f["y1"], 0.035, 2.0, M["shower_glass"], bevel=0.0)
    cyl("shower_head", (f["x0"] + f["x1"]) / 2, (f["y0"] + f["y1"]) / 2, 0.11, 2.05, 2.07, M["steel"], bevel=0.003)


def toilet(f):
    at, d = f["at"], DIRS[f["face"]]
    local_box("toilet", at, d, -0.22, 0.32, -0.185, 0.185, 0.3, 0.42, M["ceramic"], bevel=0.07, seg=5)
    local_box("toilet_seat", at, d, -0.2, 0.3, -0.18, 0.18, 0.42, 0.44, M["ceramic"], bevel=0.015, seg=3)
    local_box("flush_plate", at, d, -0.26, -0.245, -0.12, 0.12, 0.98, 1.14, M["steel"], bevel=0.003)


def vanity(f):
    c, d, D, Lg = rect_frame(f)
    at = (c.x, c.y)
    local_box("vanity", at, d, -D / 2, D / 2, -Lg / 2, Lg / 2, 0.32, 0.82, M["oak"], bevel=0.005)
    local_box("vanity_top", at, d, -D / 2, D / 2 + 0.01, -Lg / 2, Lg / 2, 0.82, 0.85, M["marble"], bevel=0.003)
    local_box("basin", at, d, -D / 2 + 0.17, D / 2 - 0.08, -0.2, 0.2, 0.85, 0.98, M["ceramic"], bevel=0.04, seg=4)
    local_box("mirror", at, d, -D / 2 - 0.01, -D / 2 + 0.005, -Lg / 2 + 0.03, Lg / 2 - 0.03, 1.05, 1.9, M["mirror"], bevel=0.002)


def bathtub(f):
    x0, x1, y0, y1 = f["x0"], f["x1"], f["y0"], f["y1"]
    t = 0.08
    box("tub_bottom", x0, x1, y0, y1, 0.0, 0.14, M["ceramic"], bevel=0.02)
    for a in ((x0, x0 + t, y0, y1), (x1 - t, x1, y0, y1), (x0, x1, y0, y0 + t), (x0, x1, y1 - t, y1)):
        box("tub_rim", *a, 0.0, 0.56, M["ceramic"], bevel=0.025, seg=3)


def washer(f):
    x, y = f["at"]
    box("washer", x - 0.3, x + 0.3, y - 0.3, y + 0.3, 0.0, 0.85, M["ceramic"], bevel=0.02, seg=3)
    door = cyl("washer_door", x, y + 0.3, 0.2, -0.015, 0.015, M["tv"], bevel=0.006)
    door.rotation_euler = (math.pi / 2, 0, 0)
    door.location.z = 0.45


def pendant(f):
    x, y = f["at"]
    src, mn, mx = model_src("modern_ceiling_lamp_01")
    hgt = mx.z - mn.z
    place("modern_ceiling_lamp_01", x, y, z=1.62, coll=INTERIOR)
    cyl("pendant_cord", x, y, 0.004, 1.62 + hgt, H, M["black"], bevel=0.0, coll=INTERIOR)
    ld = bpy.data.lights.new("pendant_light", "POINT")
    ld.energy = 35
    ld.color = (1.0, 0.8, 0.58)
    ld.shadow_soft_size = 0.08
    lo = link(bpy.data.objects.new("pendant_light", ld), INTERIOR)
    p = P(x, y)
    lo.location = (p.x, p.y, 1.62 + 0.08)


R = PLAN["rooms"]
COVE_W, COVE_D = 0.55, 0.3


def uv_wall(o, along, u0, u1, z0, z1, flip=False):
    """UVs for a box on a wall: u along the wall (plan x or y), v up; flip runs u the other way."""
    me = o.data
    uv = me.uv_layers.new(name="UVMap")
    for lp_ in me.loops:
        v = o.matrix_world @ me.vertices[lp_.vertex_index].co
        a = v.x + CX if along == "x" else CY - v.y
        u = (a - u0) / (u1 - u0)
        uv.data[lp_.index].uv = (1 - u if flip else u, (v.z - z0) / (z1 - z0))


def uv_floor(o, x0, x1, y0, y1):
    me = o.data
    uv = me.uv_layers.new(name="UVMap")
    for lp_ in me.loops:
        v = o.matrix_world @ me.vertices[lp_.vertex_index].co
        uv.data[lp_.index].uv = ((v.x + CX - x0) / (x1 - x0), 1 - (CY - v.y - y0) / (y1 - y0))


def on_wall(room, wall, a0, a1, off0, off1, z0, z1, mat, bevel=0.004, name="wall_item"):
    """A box against a room's wall, from off0 to off1 out of the wall, a0..a1 along it."""
    c = R[room][wall]
    s_ = 1 if wall in ("x0", "y0") else -1
    p0, p1 = sorted((c + s_ * off0, c + s_ * off1))
    if wall in ("x0", "x1"):
        return box(name, p0, p1, a0, a1, z0, z1, mat, bevel=bevel)
    return box(name, a0, a1, p0, p1, z0, z1, mat, bevel=bevel)


def rug(f):
    o = box("rug", f["x0"], f["x1"], f["y0"], f["y1"], 0.006, 0.02, M[f.get("material", "rug")], bevel=0.006, seg=2)
    if f.get("material", "").startswith("rug_"):
        bpy.context.view_layer.update()
        uv_floor(o, f["x0"], f["x1"], f["y0"], f["y1"])


def picture(f):
    room, wall = f["room"], f["wall"]
    on_wall(room, wall, f["a0"], f["a1"], 0.0, 0.035, f["z0"], f["z1"], M["brass"], name="picture_frame")
    o = on_wall(room, wall, f["a0"] + 0.045, f["a1"] - 0.045, 0.035, 0.04, f["z0"] + 0.045, f["z1"] - 0.045, M[f["image"]],
                bevel=0.0, name="picture")
    bpy.context.view_layer.update()
    along = "y" if wall in ("x0", "x1") else "x"
    uv_wall(o, along, f["a0"] + 0.045, f["a1"] - 0.045, f["z0"] + 0.045, f["z1"] - 0.045, flip=wall in ("x0", "y1"))


def wall_runs(r, wall):
    """the stretches of a room's wall where a wall really stands (openings and open boundaries left out)"""
    c = r[wall]
    along = ("y0", "y1") if wall in ("x0", "x1") else ("x0", "x1")
    side = {"x0": "x1", "x1": "x0", "y0": "y1", "y1": "y0"}[wall]
    spans = []
    for w in WALLS["walls"]:
        if abs(w[side] - c) < 0.03 and w[along[1]] > r[along[0]] and w[along[0]] < r[along[1]]:
            spans.append((max(w[along[0]], r[along[0]]), min(w[along[1]], r[along[1]])))
    spans.sort()
    runs = []
    for u0, u1 in spans:
        if runs and u0 <= runs[-1][1] + 0.02:
            runs[-1] = (runs[-1][0], max(runs[-1][1], u1))
        else:
            runs.append((u0, u1))
    return [u for u in runs if u[1] - u[0] > 0.05]


def paint(f):
    """an accent wall: a coat of colour over the whole wall, under the false ceiling where there is one"""
    r = R[f["room"]]
    w = f["wall"]
    top = H - (COVE_D if f["room"] in PLAN["coves"] else 0.0)
    for u0, u1 in wall_runs(r, w):
        on_wall(f["room"], w, u0, u1, 0.0, 0.006, 0.0, top, mat_of(f["color"]), bevel=0.0, name="accent_wall")
    along = ("y0", "y1") if w in ("x0", "x1") else ("x0", "x1")
    band = ("x0", "x1") if w in ("x0", "x1") else ("y0", "y1")
    for o in PLAN["openings"]:
        if not (o[band[0]] - 0.05 <= r[w] <= o[band[1]] + 0.05) or o[along[1]] <= r[along[0]] or o[along[0]] >= r[along[1]]:
            continue
        g0, g1 = max(o[along[0]], r[along[0]]), min(o[along[1]], r[along[1]])
        head = {"door": DOOR, "entrance": DOOR + 0.25, "arch": ARCH}.get(o["kind"], WIN)
        if head < top:
            on_wall(f["room"], w, g0, g1, 0.0, 0.006, head, top, mat_of(f["color"]), bevel=0.0, name="accent_wall")
        if o.get("sill"):
            on_wall(f["room"], w, g0, g1, 0.0, 0.006, 0.0, o["sill"], mat_of(f["color"]), bevel=0.0, name="accent_wall")


def moulding(f):
    for a0, a1 in f["spans"]:
        z0, z1, w = f["z0"], f["z1"], 0.045
        for e in ((a0, a0 + w, z0, z1), (a1 - w, a1, z0, z1), (a0, a1, z0, z0 + w), (a0, a1, z1 - w, z1)):
            on_wall(f["room"], f["wall"], e[0], e[1], 0.0, 0.026, e[2], e[3], M["white"], bevel=0.006, name="moulding")


def panel_wall(f):
    """Full-wall panel moulding (reference photos): rows of outer frames with a second frame inset inside each,
    painted the wall colour, and an optional dado rail."""
    room, wall, mat, w = f["room"], f["wall"], mat_of(f["color"]), 0.04
    def frame(a0, a1, z0, z1, d):
        for e in ((a0, a0 + w, z0, z1), (a1 - w, a1, z0, z1), (a0, a1, z0, z0 + w), (a0, a1, z1 - w, z1)):
            on_wall(room, wall, e[0], e[1], 0.006, d, e[2], e[3], mat, bevel=0.008, name="panel_moulding")
    for row in f["rows"]:
        z0, z1 = row["z"]
        for a0, a1 in row["cols"]:
            frame(a0, a1, z0, z1, 0.03)
            i = row["inset"]
            frame(a0 + i, a1 - i, z0 + i, z1 - i, 0.024)
    if f.get("dado"):
        r = R[room]
        for u0, u1 in wall_runs(r, wall):
            on_wall(room, wall, u0, u1, 0.006, 0.035, *f["dado"], mat, bevel=0.01, name="dado_rail")


def ac(f):
    """A split AC's indoor unit high on the wall, with its louvre slot."""
    room, wall, a0, a1 = f["room"], f["wall"], f["a0"], f["a1"]
    on_wall(room, wall, a0, a1, 0.0, 0.22, 2.32, 2.62, M["ceramic"], bevel=0.035, name="ac_unit")
    on_wall(room, wall, a0 + 0.06, a1 - 0.06, 0.12, 0.225, 2.335, 2.36, M["black"], bevel=0.004, name="ac_louvre")
    on_wall(room, wall, a0 + 0.08, a0 + 0.14, 0.2, 0.224, 2.5, 2.51, M["led"], bevel=0.0, name="ac_led")


def fan(f):
    """A ceiling fan, switched off: spinning blades strobed on every frame (keep fans still)."""
    x, y = f["at"]
    src, mn, mx = model_src("ceiling_fan")
    place("ceiling_fan", x, y, z=H - (mx.z - mn.z) - f.get("drop", 0.0), yaw=20.0, coll=INTERIOR)


def chandelier(f):
    x, y = f["at"]
    src, mn, mx = model_src(f["model"])
    hgt = (mx.z - mn.z) * f.get("size", 1.0)
    place(f["model"], x, y, z=H - hgt - 0.01, scale=f.get("size", 1.0), coll=INTERIOR)
    for k in range(3):
        ld = bpy.data.lights.new("chandelier_light", "POINT")
        ld.energy = 28
        ld.color = (1.0, 0.78, 0.5)
        ld.shadow_soft_size = 0.12
        lo = link(bpy.data.objects.new("chandelier_light", ld), INTERIOR)
        a = 2 * math.pi * k / 3
        p = P(x + 0.25 * math.cos(a), y + 0.25 * math.sin(a))
        lo.location = (p.x, p.y, H - hgt * 0.62)


def dresser(f):
    """The dressing table: a walnut chest, a tall framed mirror on the wall, a velvet stool."""
    c, d, D, Lg = rect_frame(f)
    at = (c.x, c.y)
    local_box("dresser", at, d, -D / 2, D / 2, -Lg / 2, Lg / 2, 0.1, 0.78, M["dark_walnut"], bevel=0.006)
    local_box("dresser_top", at, d, -D / 2, D / 2 + 0.01, -Lg / 2 - 0.01, Lg / 2 + 0.01, 0.78, 0.81, M["marble"], bevel=0.004)
    for k in (-1, 1):
        local_box("dresser_leg", at, d, -D / 2 + 0.04, -D / 2 + 0.08, k * (Lg / 2 - 0.06) - 0.02, k * (Lg / 2 - 0.06) + 0.02, 0.0, 0.1, M["brass"], bevel=0.004)
        local_box("dresser_leg", at, d, D / 2 - 0.08, D / 2 - 0.04, k * (Lg / 2 - 0.06) - 0.02, k * (Lg / 2 - 0.06) + 0.02, 0.0, 0.1, M["brass"], bevel=0.004)
    local_box("dresser_seam", at, d, D / 2, D / 2 + 0.003, -Lg / 2 + 0.02, Lg / 2 - 0.02, 0.44, 0.443, M["black"], bevel=0.0)
    w = min(0.95, Lg - 0.2)
    local_box("dresser_mirror_frame", at, d, -D / 2, -D / 2 + 0.035, -w / 2, w / 2, 0.92, 2.1, M["brass"], bevel=0.006)
    local_box("dresser_mirror", at, d, -D / 2 + 0.035, -D / 2 + 0.042, -w / 2 + 0.05, w / 2 - 0.05, 0.97, 2.05, M["mirror"], bevel=0.0)
    st = Vector(at) + d * (D / 2 + 0.38)
    cyl("stool", st.x, st.y, 0.21, 0.36, 0.47, M["velvet_taupe"], bevel=0.04, seg=4)
    cyl("stool_base", st.x, st.y, 0.17, 0.0, 0.36, M["brass"], bevel=0.004)
    tp = Vector(at) + d * 0.02
    place("brass_vase_02", tp.x + 0.25 * (-d.y), tp.y + 0.25 * d.x, z=0.81, scale=0.55)


def showcase(f):
    """The crockery showcase: a walnut sideboard with a lit glass cabinet of plates above."""
    c, d, D, Lg = rect_frame(f)
    at = (c.x, c.y)
    local_box("showcase_base", at, d, -D / 2, D / 2, -Lg / 2, Lg / 2, 0.08, 0.86, M["dark_walnut"], bevel=0.006)
    for k in range(1, 4):
        a = -Lg / 2 + Lg * k / 4
        local_box("showcase_seam", at, d, D / 2, D / 2 + 0.003, a - 0.002, a + 0.002, 0.12, 0.82, M["black"], bevel=0.0)
    local_box("showcase_top", at, d, -D / 2, D / 2 + 0.01, -Lg / 2 - 0.01, Lg / 2 + 0.01, 0.86, 0.89, M["marble"], bevel=0.004)
    cd_ = 0.36
    b0, b1 = -D / 2, -D / 2 + cd_
    local_box("showcase_back", at, d, b0, b0 + 0.02, -Lg / 2, Lg / 2, 0.95, 2.3, M["gloss_cream"], bevel=0.0)
    for k in (-1, 1):
        local_box("showcase_side", at, d, b0, b1, k * Lg / 2 - 0.025, k * Lg / 2 + 0.025, 0.89, 2.32, M["dark_walnut"], bevel=0.004)
    local_box("showcase_crown", at, d, b0, b1 + 0.02, -Lg / 2 - 0.03, Lg / 2 + 0.03, 2.3, 2.38, M["dark_walnut"], bevel=0.006)
    for k in (-1, 0, 1):
        local_box("showcase_mullion", at, d, b1 - 0.02, b1, k * Lg / 4 - 0.015 if k else -0.015, k * Lg / 4 + 0.015 if k else 0.015, 0.89, 2.3, M["dark_walnut"], bevel=0.003)
    local_box("showcase_glass", at, d, b1 - 0.008, b1 - 0.002, -Lg / 2, Lg / 2, 0.89, 2.3, M["glass"], bevel=0.0)
    local_box("showcase_led", at, d, b0 + 0.05, b0 + 0.08, -Lg / 2 + 0.03, Lg / 2 - 0.03, 2.27, 2.29, M["led"], bevel=0.0)
    for z_ in (1.32, 1.76):
        local_box("showcase_shelf", at, d, b0 + 0.02, b1 - 0.02, -Lg / 2 + 0.025, Lg / 2 - 0.025, z_, z_ + 0.012, M["glass"], bevel=0.0)
    for z_, r_ in ((0.89, 0.15), (1.332, 0.13), (1.772, 0.12)):
        n = int((Lg - 0.2) / (2 * r_ + 0.06))
        for k in range(n):
            a = -Lg / 2 + 0.1 + r_ + k * (Lg - 0.2 - 2 * r_) / max(1, n - 1)
            pp = Vector(at) + d * (b0 + 0.07) + Vector((-d.y, d.x)) * a
            o = cyl("plate", pp.x, pp.y, r_, z_ + r_ - 0.006, z_ + r_ + 0.006, M["ceramic"], verts=40, bevel=0.003)
            o.location.z = z_ + r_ + 0.004
            if d.y:
                o.rotation_euler = (math.pi / 2 + (0.12 if d.y > 0 else -0.12), 0, 0)
            else:
                o.rotation_euler = (0, math.pi / 2 + (0.12 if d.x < 0 else -0.12), 0)
    for k in (-1, 1):
        pp = Vector(at) + d * (b0 + 0.22) + Vector((-d.y, d.x)) * (k * Lg * 0.37)
        place("antique_ceramic_vase_01", pp.x, pp.y, z=0.89, height=0.36)


def tv_wall(f):
    """The TV wall: wooden slats floor to ceiling, a floating console with an LED line under it, a 65-inch TV."""
    c, d, D, Lg = rect_frame(f)
    at = (c.x, c.y)
    local_box("tv_panel", at, d, -D / 2, D / 2, -Lg / 2, Lg / 2, 0.0, 2.75, M["slats"], bevel=0.003)
    local_box("tv_console", at, d, D / 2, D / 2 + 0.42, -Lg * 0.38, Lg * 0.38, 0.3, 0.56, M["dark_walnut"], bevel=0.006)
    local_box("tv_console_top", at, d, D / 2, D / 2 + 0.425, -Lg * 0.38, Lg * 0.38, 0.56, 0.58, M["marble"], bevel=0.003)
    local_box("tv_console_led", at, d, D / 2 + 0.05, D / 2 + 0.38, -Lg * 0.37, Lg * 0.37, 0.288, 0.3, M["led"], bevel=0.0)
    for k in (-1, 0, 1):
        local_box("console_seam", at, d, D / 2 + 0.42, D / 2 + 0.423, k * Lg * 0.25 - 0.002, k * Lg * 0.25 + 0.002, 0.32, 0.54, M["black"], bevel=0.0)
    local_box("tv", at, d, D / 2, D / 2 + 0.035, -0.73, 0.73, 1.02, 1.84, M["tv"], bevel=0.004)
    local_box("tv_screen", at, d, D / 2 + 0.035, D / 2 + 0.037, -0.71, 0.71, 1.04, 1.82, M["screen"], bevel=0.0)
    tp = Vector(at) + d * (D / 2 + 0.2)
    side = Vector((-d.y, d.x))
    place("brass_vase_02", (tp + side * (Lg * 0.3)).x, (tp + side * (Lg * 0.3)).y, z=0.58, height=0.42)
    place("potted_plant_04", (tp - side * (Lg * 0.3)).x, (tp - side * (Lg * 0.3)).y, z=0.58, height=0.3)


def panel(f):
    """A channel-tufted upholstered wall panel behind a bed, framed in walnut."""
    c, d, D, Lg = rect_frame(f)
    at = (c.x, c.y)
    z1 = f.get("z1", 2.4)
    fab = M[f.get("fabric", "upholstery")]
    n = max(4, round(Lg / 0.3))
    for k in range(n):
        a0, a1 = -Lg / 2 + Lg * k / n + 0.004, -Lg / 2 + Lg * (k + 1) / n - 0.004
        local_box("panel_channel", at, d, -D / 2, D / 2, a0, a1, 0.15, z1 - 0.06, fab, bevel=0.025, seg=4)
    local_box("panel_cap", at, d, -D / 2, D / 2 + 0.02, -Lg / 2 - 0.03, Lg / 2 + 0.03, z1 - 0.06, z1, M["dark_walnut"], bevel=0.004)
    local_box("panel_skirt", at, d, -D / 2, D / 2 + 0.01, -Lg / 2 - 0.03, Lg / 2 + 0.03, 0.0, 0.15, M["dark_walnut"], bevel=0.004)
    local_box("panel_led", at, d, -D / 2, D / 2 + 0.022, -Lg / 2, Lg / 2, z1 - 0.075, z1 - 0.06, M["led"], bevel=0.0)


def center_table(f):
    x0, x1, y0, y1 = f["x0"], f["x1"], f["y0"], f["y1"]
    box("table_glass", x0, x1, y0, y1, 0.43, 0.445, M["glass"], bevel=0.003)
    box("table_rim", x0 + 0.03, x1 - 0.03, y0 + 0.03, y1 - 0.03, 0.4, 0.43, M["brass"], bevel=0.004)
    box("table_shelf", x0 + 0.05, x1 - 0.05, y0 + 0.05, y1 - 0.05, 0.09, 0.12, M["dark_walnut"], bevel=0.005)
    for xx in (x0 + 0.05, x1 - 0.05):
        for yy in (y0 + 0.05, y1 - 0.05):
            box("table_leg", xx - 0.015, xx + 0.015, yy - 0.015, yy + 0.015, 0.0, 0.43, M["brass"], bevel=0.003)


BUILD = {"chair": chair, "sofa": sofa, "bed": bed, "nightstand": nightstand, "wardrobe": wardrobe, "tv_console": tv_console,
         "rug": rug, "coffee_table": coffee_table, "side_table": side_table, "dining_table": dining_table, "console": console,
         "shower": shower, "toilet": toilet, "vanity": vanity, "bathtub": bathtub, "washer": washer, "pendant": pendant,
         "picture": picture, "moulding": moulding, "panel_wall": panel_wall, "dressing_master": dressing_master, "ac": ac, "fan": fan, "chandelier": chandelier, "dresser": dresser,
         "showcase": showcase, "tv_wall": tv_wall, "panel": panel, "center_table": center_table, "paint": paint}
STAGE_OF = {"wardrobe": "builtin", "shower": "builtin", "toilet": "builtin", "vanity": "builtin", "bathtub": "builtin",
            "washer": "builtin", "tv_console": "builtin", "console": "builtin", "rug": "rug", "pendant": "ceiling",
            "plant": "decor", "model": "decor", "armchair": "decor",
            "picture": "decor", "moulding": "builtin", "panel_wall": "builtin", "dressing_master": "builtin", "ac": "builtin", "fan": "ceiling", "chandelier": "ceiling",
            "dresser": "furniture", "showcase": "builtin", "tv_wall": "builtin", "panel": "builtin", "paint": "builtin"}
for f in PLAN["furniture"]:
    t = f["type"]
    STAGE[0] = STAGE_OF.get(t, "furniture")
    if t in BUILD:
        BUILD[t](f)
    elif t in ("plant", "model", "armchair"):
        x, y = f["at"]
        inside = HX0 < x < HX1 and HY0 < y < HY1
        z = 0.0 if inside else SITE_Z
        if t == "plant":
            place(f["model"], x, y, z=z, yaw=f.get("yaw", (x * 37 + y * 53) % 360), height=f["size"])
        else:
            place(f["model"], x, y, z=f.get("z", z), yaw=f.get("yaw", 0), scale=f.get("size", 1.0), height=f.get("h"))
# ---------------------------------------------------------------- soft furnishings: sheer curtains, art, a vase
STAGE[0] = "decor"
def sheer_mat():
    m = bpy.data.materials.new("sheer")
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    inp(b, "Base Color", (0.9, 0.88, 0.84, 1))
    inp(b, "Roughness", 0.95)
    tl = N.new("ShaderNodeBsdfTranslucent")
    tl.inputs["Color"].default_value = (0.95, 0.9, 0.82, 1)
    mix = N.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.6
    L.new(b.outputs[0], mix.inputs[1])
    L.new(tl.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], N["Material Output"].inputs["Surface"])
    return m


SHEER = sheer_mat()


def curtain(ax, a0, a1, c, amp=0.045, period=0.16, z0=0.02, z1=2.72, mat=None):
    """A gathered sheer panel along the wall (ax = 'x' or 'y') from a0 to a1, hanging at c off the glass."""
    bm = bmesh.new()
    n = max(8, int((a1 - a0) / period * 8))
    rows = []
    for zz in (z0, z1):
        row = []
        for k in range(n + 1):
            a = a0 + (a1 - a0) * k / n
            w = c + amp * math.sin(2 * math.pi * (a - a0) / period)
            p = P(a, w) if ax == "x" else P(w, a)
            row.append(bm.verts.new((p.x, p.y, zz)))
        rows.append(row)
    for k in range(n):
        bm.faces.new((rows[0][k], rows[0][k + 1], rows[1][k + 1], rows[1][k]))
    o = _obj("curtain", bm, [mat or SHEER])
    sol = o.modifiers.new("thick", "SOLIDIFY")
    sol.thickness = 0.004 if mat is None else 0.01
    for p in o.data.polygons:
        p.use_smooth = True
    return o


for o in PLAN["openings"]:  # a gathered sheer at each end of every living-room-height window, on the inner face
    if o["kind"] != "window" or o.get("sill", 0) > 1.2 or o["name"] in ("kitchen", "stair") or is_type(o["name"], "kitchen", "stair", "bath", "toilet"):
        continue
    if o["axis"] == "y":
        c_ = o["x1"] + 0.09 if o["x0"] < 0.5 else o["x0"] - 0.09
        a0_, a1_ = o["y0"], o["y1"]
    else:
        c_ = o["y1"] + 0.09 if o["y0"] < 0.5 else o["y0"] - 0.09
        a0_, a1_ = o["x0"], o["x1"]
    inward = 1 if (o["x0"] < 0.5 if o["axis"] == "y" else o["y0"] < 0.5) else -1
    curtain(o["axis"], a0_ - 0.25, a0_ + 0.2, c_, z1=WIN + 0.25)
    curtain(o["axis"], a1_ - 0.2, a1_ + 0.25, c_, z1=WIN + 0.25)
    dm = PLAN["drapes"].get(o["name"])
    if dm:
        cd_ = c_ + inward * 0.08
        curtain(o["axis"], a0_ - 0.55, a0_ + 0.02, cd_, amp=0.06, period=0.2, z1=WIN + 0.3, mat=mat_of(dm))
        curtain(o["axis"], a1_ - 0.02, a1_ + 0.55, cd_, amp=0.06, period=0.2, z1=WIN + 0.3, mat=mat_of(dm))
    rc = c_ + inward * 0.04
    box("curtain_rod", *((a0_ - 0.6, a1_ + 0.6, rc - 0.014, rc + 0.014) if o["axis"] == "x" else (rc - 0.014, rc + 0.014, a0_ - 0.6, a1_ + 0.6)),
        WIN + 0.31, WIN + 0.338, M["brass"], bevel=0.006)

def art(room, wall, a0, a1, z0=1.25, z1=2.05, mat="art"):
    """A framed print on a room's wall ('x0' = its left wall, 'y0' = its top wall, ...)."""
    r = R[room]
    c = r[wall]
    s = 1 if wall in ("x0", "y0") else -1
    if wall in ("x0", "x1"):
        box("art_frame", min(c, c + s * 0.035), max(c, c + s * 0.035), a0, a1, z0, z1, M["walnut"], bevel=0.004)
        box("art_print", min(c + s * 0.035, c + s * 0.04), max(c + s * 0.035, c + s * 0.04), a0 + 0.05, a1 - 0.05, z0 + 0.05, z1 - 0.05, M[mat], bevel=0.0)
    else:
        box("art_frame", a0, a1, min(c, c + s * 0.035), max(c, c + s * 0.035), z0, z1, M["walnut"], bevel=0.004)
        box("art_print", a0 + 0.05, a1 - 0.05, min(c + s * 0.035, c + s * 0.04), max(c + s * 0.035, c + s * 0.04), z0 + 0.05, z1 - 0.05, M[mat], bevel=0.0)


for dt in [f for f in PLAN["furniture"] if f["type"] == "dining_table"]:
    place("ceramic_vase_01", (dt["x0"] + dt["x1"]) / 2, (dt["y0"] + dt["y1"]) / 2, z=0.772, height=0.3)

# skirting along every wall (broken at the doorways) and a cornice at the ceiling in rooms without a false ceiling
STAGE[0] = "builtin"
SKIRT_SKIP = tuple(n for n in R if is_type(n, "bath", "toilet", "stair", "kitchen"))


KEY_ROOMS = PLAN.get("key_rooms", [])  # rooms with a Greek-key border inset in the marble floor
KEY_INSET, KEY_W = 0.3, 0.14


def key_strip(x0, x1, y0, y1, along_x):
    o = box("greek_key", x0, x1, y0, y1, 0.0, 0.003, M["greek_key"], bevel=0.0)
    me = o.data
    uv = me.uv_layers.new(name="UVMap")
    for lp_ in me.loops:
        v = me.vertices[lp_.vertex_index].co
        px_, py_ = v.x + o.location.x + CX, CY - (v.y + o.location.y)
        uv.data[lp_.index].uv = ((px_ / KEY_W, (py_ - y0) / KEY_W) if along_x else (py_ / KEY_W, (px_ - x0) / KEY_W))


for name in KEY_ROOMS:  # a black Greek-key band inset round the marble floor
    r = dict(R[name], **PLAN.get("key_clip", {}).get(name, {}))  # a band may stop short, e.g. where a curved arch starts
    a0, a1, b0, b1 = r["x0"] + KEY_INSET, r["x1"] - KEY_INSET, r["y0"] + KEY_INSET, r["y1"] - KEY_INSET
    key_strip(a0, a1, b0, b0 + KEY_W, True)
    key_strip(a0, a1, b1 - KEY_W, b1, True)
    key_strip(a0, a0 + KEY_W, b0 + KEY_W, b1 - KEY_W, False)
    key_strip(a1 - KEY_W, a1, b0 + KEY_W, b1 - KEY_W, False)

WOOD_ROOMS = {f_["name"] for f_ in PLAN["floors"] if f_["material"] == "wood_floor"}
for name, r in R.items():
    if name in SKIRT_SKIP:
        continue
    mat = M["dark_walnut"] if name in WOOD_ROOMS else M["skirt_dark"]
    for wall in ("x0", "x1", "y0", "y1"):
        for u0, u1 in wall_runs(r, wall):
            on_wall(name, wall, u0, u1, 0.0, 0.014, 0.0, 0.11, mat, bevel=0.003, name="skirting")
STAGE[0] = "ceiling"
for name, r in R.items():
    if name in PLAN["coves"] or name == "stair":
        continue
    for wall, (a0, a1) in [(w_, u) for w_ in ("x0", "x1", "y0", "y1") for u in wall_runs(r, w_)]:
        o_ = on_wall(name, wall, a0, a1, 0.0, 0.05, H - 0.04, H, M["white"], bevel=0.008, name="cornice")
        o2 = on_wall(name, wall, a0, a1, 0.0, 0.025, H - 0.09, H - 0.04, M["white"], bevel=0.006, name="cornice")
        for oo in (o_, o2):
            for c_ in list(oo.users_collection):
                c_.objects.unlink(oo)
            INTERIOR.objects.link(oo)


def to_interior(o):
    for c_ in list(o.users_collection):
        c_.objects.unlink(o)
    INTERIOR.objects.link(o)
    return o


def ceiling_diamond(cx, cy, side, w=0.07, t=0.05):
    """A square wooden frame turned 45 degrees under the ceiling, a downlight in its middle ."""
    off = side / 2 - w / 2
    for dx_, dy_, along_x in ((0, off, True), (0, -off, True), (off, 0, False), (-off, 0, False)):
        o = box("ceiling_diamond", -side / 2, side / 2, -w / 2, w / 2, H - t, H, M["dark_walnut"], bevel=0.006) if along_x else \
            box("ceiling_diamond", -w / 2, w / 2, -side / 2, side / 2, H - t, H, M["dark_walnut"], bevel=0.006)
        rx, ry = (dx_ - dy_) * math.sqrt(0.5), (dx_ + dy_) * math.sqrt(0.5)
        pp = P(cx + rx, cy + ry)
        o.location = (pp.x, pp.y, H - t / 2)
        o.rotation_euler.z = -math.pi / 4  # plan y is flipped in world space
        to_interior(o)
    to_interior(cyl("downlight", cx, cy, 0.05, H - 0.012, H - 0.002, M["downlight"], verts=24, bevel=0.0))


def ceiling_strips(x0, x1, y, n=3, gap=0.13, w=0.06, t=0.04):
    for k in range(n):
        to_interior(box("ceiling_strip", x0 + k * 0.08, x1 + k * 0.08, y + k * gap, y + k * gap + w, H - t, H, M["dark_walnut"], bevel=0.005))


def wood_niche(room, wall, a0, a1, z0, z1):
    """A tall narrow wall niche: dark wood frame round a recessed dark panel."""
    w = 0.045
    on_wall(room, wall, a0, a1, 0.0, 0.012, z0, z1, M["door"], bevel=0.0, name="niche_back")
    for e in ((a0, a0 + w, z0, z1), (a1 - w, a1, z0, z1), (a0, a1, z0, z0 + w), (a0, a1, z1 - w, z1)):
        on_wall(room, wall, *e, 0.0, 0.05, M["dark_walnut"], bevel=0.006, name="niche_frame")


def tray_diamonds(name):
    """The master's ceiling (reference photo): inside the cove, a large diamond drops one step and a smaller diamond a
    second step, with two crossed walnut blocks where the fan hangs."""
    r = R[name]
    x0, x1, y0, y1 = r["x0"] + COVE_W, r["x1"] - COVE_W, r["y0"] + COVE_W, r["y1"] - COVE_W
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    side = min(x1 - x0, y1 - y0) / math.sqrt(2)
    for k, (sd, z0, z1, mat) in enumerate(((side, H - 0.1, H, M["wall"]), (side * 0.62, H - 0.19, H - 0.1, M["wall"]),
                                          (0.5, H - 0.27, H - 0.19, M["dark_walnut"]), (0.5, H - 0.27, H - 0.19, M["dark_walnut"]))):
        w_ = sd if k < 2 else 0.1
        o = box("tray_diamond", -sd / 2, sd / 2, -w_ / 2, w_ / 2, z0, z1, mat, bevel=0.006)
        pp = P(cx, cy)
        o.location = (pp.x, pp.y, (z0 + z1) / 2)
        o.rotation_euler.z = math.pi / 4 if k != 3 else -math.pi / 4
        to_interior(o)


for _tn in PLAN.get("trays", []):
    tray_diamonds(_tn)


# recessed downlights on a grid in every room (interior shots only)
STAGE[0] = "ceiling"
DOWN = []
for name, r in R.items():
    if name == "stair":
        continue
    w, d = r["x1"] - r["x0"], r["y1"] - r["y0"]
    if name in PLAN["coves"]:  # a false ceiling round the edge, a glowing line round the recess, lights in the band
        x0, x1, y0, y1, cw = r["x0"], r["x1"], r["y0"], r["y1"], COVE_W
        for e in ((x0, x1, y0, y0 + cw), (x0, x1, y1 - cw, y1), (x0, x0 + cw, y0 + cw, y1 - cw), (x1 - cw, x1, y0 + cw, y1 - cw)):
            box("cove", *e, H - COVE_D, H, M["wall"], bevel=0.004, coll=INTERIOR)
        for e in ((x0 + cw, x1 - cw, y0 + cw, y0 + cw + 0.006), (x0 + cw, x1 - cw, y1 - cw - 0.006, y1 - cw),
                  (x0 + cw, x0 + cw + 0.006, y0 + cw, y1 - cw), (x1 - cw - 0.006, x1 - cw, y0 + cw, y1 - cw)):
            box("cove_led", *e, H - 0.09, H - 0.05, M["led"], bevel=0.0, coll=INTERIOR)
        nx, ny = max(2, round((w - cw) / 1.3)), max(2, round((d - cw) / 1.3))
        for i in range(nx + 1):
            xx = x0 + cw / 2 + (w - cw) * i / nx
            DOWN += [(xx, y0 + cw / 2, H - COVE_D), (xx, y1 - cw / 2, H - COVE_D)]
        for j in range(1, ny):
            yy = y0 + cw / 2 + (d - cw) * j / ny
            DOWN += [(x0 + cw / 2, yy, H - COVE_D), (x1 - cw / 2, yy, H - COVE_D)]
        continue
    nx, ny = max(1, round(w / 1.8)), max(1, round(d / 1.8))
    DOWN += [(r["x0"] + w * (i + 0.5) / nx, r["y0"] + d * (j + 0.5) / ny, H) for i in range(nx) for j in range(ny)]
for dx, dy, dz in DOWN:
    cyl("downlight_trim", dx, dy, 0.055, dz - 0.012, dz - 0.002, M["white"], bevel=0.002, coll=INTERIOR)
    cyl("downlight", dx, dy, 0.038, dz - 0.014, dz - 0.011, M["downlight"], bevel=0.0, coll=INTERIOR)
    sl = bpy.data.lights.new("downlight_spot", "SPOT")
    sl.energy = 22
    sl.color = (1.0, 0.84, 0.64)
    sl.spot_size = math.radians(110)
    sl.spot_blend = 0.7
    sl.shadow_soft_size = 0.04
    sl.use_shadow = False
    sl.energy = 30
    so_ = link(bpy.data.objects.new("downlight_spot", sl), INTERIOR)
    pp = P(dx, dy)
    so_.location = (pp.x, pp.y, dz - 0.03)
STAGE[0] = "decor"

for f in PLAN["furniture"]:  # a vase on every console
    if f["type"] == "console" and f["y1"] - f["y0"] < 1.0 or f["type"] == "console" and f["x1"] - f["x0"] < 1.0:
        place("ceramic_vase_01", (f["x0"] + f["x1"]) / 2, (f["y0"] + f["y1"]) / 2, z=f.get("h", 0.75), height=0.32)

STAGE[0] = "ground"
if FILM:
    # the listing sheet itself is the ground: the building grows out of its own drawing
    IMG = PLAN["image"]
    IMW, IMH = IMG["w"], IMG["h"]
    (IOX, IOY), (PXX, PXY) = IMG["origin_px"], IMG["px_per_m"]
    bm = bmesh.new()
    corners = [(-40, -40), (52, -40), (52, 64), (-40, 64)]
    vs = [bm.verts.new((P(x, y).x, P(x, y).y, SITE_Z - 0.392)) for x, y in corners]  # under the street
    face = bm.faces.new(vs)
    bm.normal_update()
    if face.normal.z < 0:
        face.normal_flip()
    uvl = bm.loops.layers.uv.new("UVMap")
    for lp_ in face.loops:
        x, y = lp_.vert.co.x + CX, CY - lp_.vert.co.y
        lp_[uvl].uv = ((IOX + x * PXX) / IMW, 1 - (IOY + y * PXY) / IMH)
    pm = bpy.data.materials.new("plan_sheet")
    pm.use_nodes = True
    PN, PL = pm.node_tree.nodes, pm.node_tree.links
    pb = PN["Principled BSDF"]
    inp(pb, "Roughness", 0.8)
    ptc = PN.new("ShaderNodeTexCoord")
    pim = PN.new("ShaderNodeTexImage")
    PLAN_IMG = os.environ.get("BLUEPRINT_PLAN", os.path.join(os.path.dirname(PLAN_PATH), IMG["file"]))
    pim.image = bpy.data.images.load(PLAN_IMG) if os.path.exists(PLAN_IMG) else bpy.data.images.new("plan_blank", 8, 8)
    pim.extension = "CLIP"
    pim.interpolation = "Cubic"
    PL.new(ptc.outputs["UV"], pim.inputs["Vector"])
    sub = PN.new("ShaderNodeVectorMath")
    sub.operation = "SUBTRACT"
    PL.new(pim.outputs["Color"], sub.inputs[0])
    sub.inputs[1].default_value = (1, 1, 1)
    scl = PN.new("ShaderNodeVectorMath")
    scl.operation = "SCALE"
    PL.new(sub.outputs[0], scl.inputs[0])
    PL.new(pim.outputs["Alpha"], scl.inputs["Scale"])
    add = PN.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    PL.new(scl.outputs[0], add.inputs[0])
    add.inputs[1].default_value = (1, 1, 1)
    dim = PN.new("ShaderNodeVectorMath")
    dim.operation = "SCALE"
    PL.new(add.outputs[0], dim.inputs[0])
    dim.inputs["Scale"].default_value = 0.9
    PL.new(dim.outputs[0], pb.inputs["Base Color"])
    ground = _obj("plan_sheet", bm, [pm])
    lp_ = P(6.0, 12.0)  # plain land under the sheet, left when the sheet goes as the camera comes down to the street
    bpy.ops.mesh.primitive_plane_add(size=160, location=(lp_.x, lp_.y, SITE_Z - 0.41))
    bpy.context.active_object.name = "land"
    bpy.context.active_object.data.materials.append(principled("land", (0.5, 0.47, 0.42), 0.95))
else:
    # the plot stands on a plain warm ground (Eevee has no shadow catcher)
    gp = P(6.0, 12.0)
    bpy.ops.mesh.primitive_plane_add(size=160, location=(gp.x, gp.y, SITE_Z - 0.4))
    ground = bpy.context.active_object
    ground.name = "ground"
    ground.data.materials.append(principled("ground", (0.62, 0.6, 0.56), 0.95))
STAGE[0] = "light"
print(f"built in {time.time() - t0:.1f} s, {len(bpy.data.objects)} objects")

# ---------------------------------------------------------------- light: sky HDRI, low south-west sun
world = bpy.data.worlds.new("sky")
scene.world = world
world.use_nodes = True
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = WN["Background"]
env = WN.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(ASSETS["kloofendal_48d_partly_cloudy_puresky"])
wtc = WN.new("ShaderNodeTexCoord")
wmp = WN.new("ShaderNodeMapping")
wmp.inputs["Rotation"].default_value = (0, 0, math.radians(110))
# no vector input: the sky is looked up by ray direction alone, so it cannot shift with the camera
WL.new(env.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.7
studio = WN.new("ShaderNodeBackground")
studio.inputs["Color"].default_value = (0.84, 0.83, 0.81, 1)
lp = WN.new("ShaderNodeLightPath")
cam_mix = WN.new("ShaderNodeMixShader")
WL.new(bg.outputs[0], cam_mix.inputs[1])
WL.new(studio.outputs[0], cam_mix.inputs[2])
WL.new(cam_mix.outputs[0], WN["World Output"].inputs["Surface"])


def backdrop(studio_bg):
    """The dollhouse floats on a plain warm grey; from inside, the windows look out at the sky."""
    for lk in list(cam_mix.inputs[0].links):
        WL.remove(lk)
    if studio_bg:  # the camera and the glass reflections both see the backdrop
        mx_ = WN.new("ShaderNodeMath")
        mx_.operation = "MAXIMUM"
        WL.new(lp.outputs["Is Camera Ray"], mx_.inputs[0])
        WL.new(lp.outputs["Is Glossy Ray"], mx_.inputs[1])
        WL.new(mx_.outputs[0], cam_mix.inputs[0])
    else:  # from inside: the camera sees the sky, the rooms are lit by a warm fill instead of the blue dome
        inv = WN.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        WL.new(lp.outputs["Is Camera Ray"], inv.inputs[1])
        WL.new(inv.outputs[0], cam_mix.inputs[0])
        studio.inputs["Color"].default_value = (1.0, 0.86, 0.7, 1)
        studio.inputs["Strength"].default_value = 0.35

sun = bpy.data.lights.new("sun", "SUN")
sun.energy = 3.6
sun.angle = math.radians(1.2)
sun.color = (1.0, 0.9, 0.78)
so = link(bpy.data.objects.new("sun", sun))


def aim_sun(az_deg, el_deg):
    az, el = math.radians(az_deg), math.radians(el_deg)
    to_sun = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    so.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()


# ---------------------------------------------------------------- cameras and shots
def camera(name, loc, target, lens, shift_y=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.shift_y = shift_y
    cd.clip_start = 0.05
    cd.clip_end = 200
    o = link(bpy.data.objects.new(name, cd))
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def dollhouse():
    tgt = Vector((0.0, -0.5, 0.0))
    az_, el_, dist = math.radians(205), math.radians(52), 2.1 * max(PLAN["house"][2] - PLAN["house"][0], PLAN["house"][3] - PLAN["house"][1]) + 4
    loc = tgt + dist * Vector((math.cos(el_) * math.cos(az_), math.cos(el_) * math.sin(az_), math.sin(el_)))
    INTERIOR.hide_render = True
    backdrop(True)
    scene.render.film_transparent = True
    ground.hide_render = False
    scene.view_settings.exposure = 0.0
    sun.energy = 4.6
    aim_sun(228, 47)
    bg.inputs["Strength"].default_value = 0.55
    return camera("cam_dollhouse", loc, tgt, 46)


def interior(p0, p1, lens, shift_y=0.0, eye=1.32):
    a, b = P(*p0), P(*p1)
    INTERIOR.hide_render = False
    backdrop(False)
    scene.render.film_transparent = False
    ground.hide_render = True
    scene.view_settings.exposure = 0.55
    sun.energy = 5.0
    aim_sun(238, 19)
    bg.inputs["Strength"].default_value = 0.4
    return camera("cam_interior", (a.x, a.y, eye), (b.x, b.y, eye), lens, shift_y=shift_y)


def room_shot(name):
    """from just inside the room's main doorway, towards the far corner, at eye height (a person walking in)"""
    r = R[name]
    cx, cy = (r["x0"] + r["x1"]) / 2, (r["y0"] + r["y1"]) / 2
    band = {"x0": r["x0"] - 0.45, "y0": r["y0"] - 0.45, "x1": r["x1"] + 0.45, "y1": r["y1"] + 0.45}
    doors = [o for o in PLAN["openings"] if o["kind"] in ("door", "arch", "entrance")
             and min(o["x1"], band["x1"]) > max(o["x0"], band["x0"]) and min(o["y1"], band["y1"]) > max(o["y0"], band["y0"])]
    if doors:
        o = max(doors, key=lambda o: (o["x1"] - o["x0"]) + (o["y1"] - o["y0"]))
        dx, dy = (o["x0"] + o["x1"]) / 2, (o["y0"] + o["y1"]) / 2
        ex = min(max(dx, r["x0"] + 0.35), r["x1"] - 0.35)
        ey = min(max(dy, r["y0"] + 0.35), r["y1"] - 0.35)
        ex += (0.9 if ex < cx else -0.9) * (o["axis"] == "y")  # step in past the open leaf, towards the room's middle
        ey += (0.9 if ey < cy else -0.9) * (o["axis"] == "x")
        ex = min(max(ex, r["x0"] + 0.3), r["x1"] - 0.3)
        ey = min(max(ey, r["y0"] + 0.3), r["y1"] - 0.3)
    else:
        ex, ey = r["x0"] + 0.4, r["y0"] + 0.4
    corners = [(r["x0"] + 0.5, r["y0"] + 0.5), (r["x1"] - 0.5, r["y0"] + 0.5), (r["x0"] + 0.5, r["y1"] - 0.5), (r["x1"] - 0.5, r["y1"] - 0.5)]
    tx, ty = max(corners, key=lambda c: (c[0] - ex) ** 2 + (c[1] - ey) ** 2)
    tx, ty = (tx + cx) / 2, (ty + cy) / 2
    short = min(r["x1"] - r["x0"], r["y1"] - r["y0"])
    return interior((ex, ey), (tx, ty), 14 if short < 2.6 else (16 if short < 3.6 else 18), -0.04, eye=1.55)


SHOT = {"dollhouse": dollhouse}
for _n in R:
    if not is_type(_n, "corridor", "stair") and (R[_n]["x1"] - R[_n]["x0"]) * (R[_n]["y1"] - R[_n]["y0"]) > 1.5:
        SHOT["r_" + _n] = (lambda n=_n: room_shot(n))
if SHOTS == ["auto"]:
    SHOTS = list(SHOT)
if OPTS.get("blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "house.blend"))
if OPTS.get("shots") == "auto":
    SHOTS = list(SHOT)
for s in ([] if FILM else SHOTS):
    cam = SHOT[s]()
    scene.camera = cam
    scene.render.filepath = os.path.join(OUT, f"render_{s}.png")
    t1 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"rendered {s} in {time.time() - t1:.1f} s -> {scene.render.filepath}")
