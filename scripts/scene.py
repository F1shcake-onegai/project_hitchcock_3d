"""Bookshelf, the two books, the standing figure, the ladder in the hole, the figure kneeling
under it and the three-piece character, on the ground plate, rendered together.

Run headless:
    blender -b -P scene.py
Reads ground_plate.blend, bookshelf.blend, books.blend, ladder.blend, kanji.blend and the two figure files
(which stay as they are), writes
scene.blend and previews/scene_*.png.

To print the whole scene as one piece:
    FIGURE_BODY=1.2 FIGURE_RIPPLE=1 FIGURE_POSE=ladder K_SLOTS=0 FIGURE_OUT=figure_2_ladder_fused blender -b -P figure.py
    SCENE_SHELF=bookshelf_75 SCENE_PRINT=1 blender -b -P scene.py
Everything is then pushed a little into what it rests on, fused into one solid and written to
scene_print.stl (scene_75_print.stl), standing on z = 0.
With the smaller shelf:  SCENE_SHELF=bookshelf_75 blender -b -P scene.py  (writes scene_75.*) All dimensions are millimetres.
"""

import math
import os
import tempfile

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
SHELF_BACK = 86.0        # back of the shelf, measured from the plate centre (plate edge is 88.75)
SHELF_LEFT = -82.15      # left end of the shelf, measured from the plate centre
#                          (this is where the full-size shelf's left end sits when it is centred)
BOOK_LEAN = 20.0         # closed book: how far it leans back against the shelf, degrees from upright
BOOK_SPINE_TO_POST = 8.0  # closed book: distance from its spine to the shelf post it rests on
OPEN_BOOK_AT = (72.5, -52.0)   # open book: centre on the plate (so that no corner of it reaches past the plate's edge)
OPEN_BOOK_TURN = -12.0   # open book: turned this many degrees on the ground
SHELF = os.environ.get("SCENE_SHELF", "bookshelf")   # which shelf file to stand on the plate
FIGURE = os.environ.get("SCENE_FIGURE", "figure_120")   # which figure file stands on the open book ("" = none)
FIGURE_ON_BOOK = (-24.0, 32.0)   # where its feet centre sits on the open book: on the left page near the hole
FIGURE_FACES = (0.0, 0.0)      # the point on the plate it faces (the middle of the hole)
LADDER = os.environ.get("SCENE_LADDER", "ladder")              # the ladder file ("" = no ladder and no kneeling figure)
PRINT = bool(os.environ.get("SCENE_PRINT", ""))                # fuse everything into one printable solid
LADDER_FIGURE = os.environ.get("SCENE_LADDER_FIGURE",           # the figure kneeling under it ("" = none); for the
                               "figure_2_ladder_fused" if PRINT else "figure_2_ladder")   # one-piece print, hands without slots
# One-piece print only: how far things are pushed into what they rest on, so that they become one solid with it
SINK = 0.7 if PRINT else 0.0            # everything that rests on the plate, into the plate (tiles are 0.4 below the bars)
SINK_FIGURE = 1.5 if PRINT else 0.0     # the standing figure's base into the pages of the open book
SINK_KNEELER = 0.3 if PRINT else 0.0    # the kneeling figure, on top of SINK
SINK_LADDER = 1.5 if PRINT else -0.02   # the ladder into the edge of the hole (otherwise a hair short of touching)
SINK_BOOK = 1.0 if PRINT else -0.05     # the closed book into the shelf post it leans on
SINK_BOOK_DOWN = 2.0 if PRINT else 0.0  # and its bottom edge into the plate (it stands on one edge, so it goes deeper than SINK)
SINK_BAR = 0.3 if PRINT else 0.0        # the character's short bar into the stem it lies on
BAR_POST = 3.2                          # and a hidden square post of this size under the bar, from the floor of the stem's
#                                         joint up into the bar: the bar touches the stem at four tiny spots only
LADDER_OVER = (-24.9, -13.4)   # a point at the edge of the hole that the middle of the ladder passes over
LADDER_LEANS = 237.0           # the direction it leans toward, degrees on the plate (180 = at the left edge, 270 = at the
KANJI = os.environ.get("SCENE_KANJI", "kanji")   # the three-piece character file ("" = none)
KANJI_AT = (-93.0, -7.35)      # where the middle of the character lies on the plate (the empty space on the left)
KANJI_TURN = -5.0              # turned this many degrees on the ground; 0 = its top toward the back edge, - = clockwise
KANJI_BAR_ASKEW = 15.0         # the short bar is not in its joint: it lies on top of the upper stem, over the joint,
#                                turned by this much so that it cannot drop in (0 = seated in the joint)
ONLY_VIEWS = os.environ.get("SCENE_VIEWS", "")   # e.g. "top,kanji" renders just those views; empty = all of them
LADDER_TURN = 5.0              # front edge); the exact direction is searched for within this many degrees of it

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'


def bring_in(blend, name):
    with bpy.data.libraries.load(os.path.join(HERE, blend)) as (src, dst):
        dst.objects = [name]
    obj = dst.objects[0]
    scene.collection.objects.link(obj)
    return obj


plate = bring_in("ground_plate.blend", "ground_plate")
plate_thickness = -min(v.co.z for v in plate.data.vertices)
shelf = bring_in(SHELF + ".blend", "bookshelf")
tag = SHELF.replace("bookshelf", "scene")            # scene, or scene_75 for bookshelf_75

# the shelf stands on the grid bars (plate top is z = 0), behind the hole
xs = [v.co.x for v in shelf.data.vertices]
ys = [v.co.y for v in shelf.data.vertices]
shelf.location = (SHELF_LEFT - min(xs), SHELF_BACK - max(ys), -SINK)


# ---- open book: lies flat on the grid bars
open_book = bring_in("books.blend", "book_open")
open_book.location = (OPEN_BOOK_AT[0], OPEN_BOOK_AT[1], -SINK)
open_book.rotation_euler = (0.0, 0.0, math.radians(OPEN_BOOK_TURN))

# ---- closed book: stands on its tail edge in front of the shelf's right post and leans
# back until the top edge of its back cover rests against the front of that post
closed_book = bring_in("books.blend", "book_closed")
book_long = max(v.co.y for v in closed_book.data.vertices)
lean = math.radians(BOOK_LEAN)
touch_z = book_long * math.cos(lean)                # height where the book meets the post
front = min(ys)
hits = []
x = max(xs)
while x > (min(xs) + max(xs)) / 2:                  # find the post's front face at that height
    ok, where, _, _ = shelf.ray_cast((x, front - 50.0, touch_z), (0.0, 1.0, 0.0))
    if ok and where.y - front < 3.0:
        hits.append((x, where.y))
    x -= 0.25
post_x = sum(h[0] for h in hits if h[0] > hits[0][0] - 6.0) / sum(1 for h in hits if h[0] > hits[0][0] - 6.0)
post_y = min(h[1] for h in hits if h[0] > hits[0][0] - 6.0)
closed_book.rotation_euler = (math.radians(90.0) - lean, 0.0, 0.0)
closed_book.location = (shelf.location.x + post_x - BOOK_SPINE_TO_POST,
                        shelf.location.y + post_y - book_long * math.sin(lean) + SINK_BOOK, -SINK_BOOK_DOWN)
print(f"REPORT closed book rests on the post at x {shelf.location.x + post_x:.1f}, height {touch_z:.1f}; "
      f"its bottom edge is at y {closed_book.location.y:.1f}")
for dx in (0.0, 10.0, 20.0, 30.0, 40.0):            # is there floor under its bottom edge?
    ok, where, _, _ = plate.ray_cast((closed_book.location.x + dx, closed_book.location.y, 5.0), (0.0, 0.0, -1.0))
    print(f"REPORT floor under the book at +{dx:.0f} mm: {where.z:.2f}" if ok else f"REPORT no floor at +{dx:.0f} mm")


# ---- figure: stands directly on the open book, facing the hole. Sample the page surface
# under its actual sole footprint and tilt it to rest flush on the pages.
figure = None
if FIGURE:
    figure = bring_in(FIGURE + ".blend", "figure")
    bx, by = FIGURE_ON_BOOK
    book = Matrix.Translation((OPEN_BOOK_AT[0], OPEN_BOOK_AT[1], -SINK)) @ Matrix.Rotation(math.radians(OPEN_BOOK_TURN), 4, 'Z')
    spot_xy = book @ Vector((bx, by, 0.0))
    aim_x, aim_y = FIGURE_FACES[0] - spot_xy.x, FIGURE_FACES[1] - spot_xy.y
    yaw = math.atan2(aim_x, -aim_y) - math.radians(OPEN_BOOK_TURN)      # the figure's front is its -y side
    rot_z = Matrix.Rotation(yaw, 4, 'Z')
    foot_pts = [rot_z @ Vector((v.co.x, v.co.y, 0.0)) for v in figure.data.vertices if v.co.z < 0.5]
    fx_min, fx_max = min(p.x for p in foot_pts), max(p.x for p in foot_pts)
    fy_min, fy_max = min(p.y for p in foot_pts), max(p.y for p in foot_pts)
    profile = []                                    # highest page surface under the footprint, across the book's x
    x = fx_min
    while x <= fx_max + 1e-6:
        top, y = None, fy_min
        while y <= fy_max + 1e-6:
            ok, where, _, _ = open_book.ray_cast((bx + x, by + y, 50.0), (0.0, 0.0, -1.0))
            if ok and (top is None or where.z > top):
                top = where.z
            y += 0.5
        if top is not None:
            profile.append((x, top))
        x += 0.25

    def rest(slope):                                # plane z = h + slope * x lying on the pages
        return max((z - slope * x, x) for x, z in profile)

    lo, hi = -0.5, 0.5                              # find the slope where it touches on both sides of its centre
    for _ in range(40):
        mid = (lo + hi) / 2
        if rest(mid)[1] < 0.0:                      # resting on the -x side only: tip it down toward -x less
            hi = mid
        else:
            lo = mid
    slope = (lo + hi) / 2
    height = rest(slope)[0]
    height -= SINK_FIGURE
    spot = book @ Vector((bx, by, height))
    figure.matrix_world = (book @ Matrix.Translation((bx, by, height)) @ Matrix.Rotation(-math.atan(slope), 4, 'Y')
                           @ Matrix.Rotation(yaw, 4, 'Z'))
    print(f"REPORT figure feet centre at x {spot.x:.1f}, y {spot.y:.1f}, {height:.1f} mm above the plate; "
          f"footprint {fx_max - fx_min:.1f} x {fy_max - fy_min:.1f} mm tilts {math.degrees(math.atan(slope)):.1f} degrees on the pages; "
          f"touches at {rest(slope - 1e-6)[1]:+.1f} and {rest(slope + 1e-6)[1]:+.1f} mm from its centre")


# ---- ladder: its feet stand on the table at the bottom of the hole (the plate's underside)
# and it leans outward until its back touches the plate. It is turned until both rails touch
# at once. The kneeling figure is then set on the plate under it, with the rails in its hands.
ladder = kneeler = None
if LADDER:
    ladder = bring_in(LADDER + ".blend", "ladder")
    slope = math.radians(ladder["angle"])
    up = Vector((0.0, 0.0, 1.0))
    plate_tree = BVHTree.FromPolygons([v.co for v in plate.data.vertices], [p.vertices[:] for p in plate.data.polygons])
    faces = [p.vertices[:] for p in ladder.data.polygons]
    rails = {side: [f for f in faces if all(side * ladder.data.vertices[i].co.x > ladder["rail_x"] - ladder["rail_w"]
                                            for i in f)] for side in (1.0, -1.0)}

    def placed(leans, back):                        # leaning toward `leans`, feet this far back from LADDER_OVER
        lean = Vector((math.cos(math.radians(leans)), math.sin(math.radians(leans)), 0.0))
        across = Vector((lean.y, -lean.x, 0.0))
        climb = math.cos(slope) * lean + math.sin(slope) * up          # along the ladder, foot to top
        front = -math.sin(slope) * lean + math.cos(slope) * up         # out of its front face
        m = Matrix((across, climb, front)).transposed().to_4x4()
        m.translation = Vector((LADDER_OVER[0], LADDER_OVER[1], -plate_thickness)) - back * lean
        return m

    def touching(leans, back, some_faces):
        m = placed(leans, back)
        tree = BVHTree.FromPolygons([m @ v.co for v in ladder.data.vertices], some_faces)
        return [pair[0] for pair in plate_tree.overlap(tree)]

    def rest(leans, some_faces):                    # from cutting through the edge, move it back into the hole until it is free
        back = 0.0
        while touching(leans, back, some_faces):
            back += 0.5
            if back > 40.0:
                raise SystemExit("the ladder does not fit into the hole here")
        lo, hi = back - 0.5, back
        for _ in range(16):
            mid = (lo + hi) / 2
            if touching(leans, mid, some_faces):
                lo = mid
            else:
                hi = mid
        return hi

    def uneven(leans):                              # how much sooner the +x rail touches than the -x rail
        return rest(leans, rails[1.0]) - rest(leans, rails[-1.0])

    lo, hi = LADDER_LEANS - LADDER_TURN, LADDER_LEANS + LADDER_TURN
    if uneven(lo) * uneven(hi) > 0:
        raise SystemExit(f"no direction within {LADDER_TURN} degrees of {LADDER_LEANS} rests both rails on the edge")
    rising = uneven(hi) > 0
    for _ in range(14):
        leans = (lo + hi) / 2
        if (uneven(leans) > 0) == rising:
            hi = leans
        else:
            lo = leans
    back = rest(leans, faces)
    ladder.matrix_world = placed(leans, back - SINK_LADDER)
    lean = Vector((math.cos(math.radians(leans)), math.sin(math.radians(leans)), 0.0))
    across = Vector((lean.y, -lean.x, 0.0))
    foot = ladder.matrix_world.translation
    ground = foot + ladder["ground"] * (math.cos(slope) * lean + math.sin(slope) * up)   # where its back passes the plate's top
    top = ladder.matrix_world @ Vector((0.0, ladder["length"], 0.0))
    print(f"REPORT ladder: leans toward {leans:.1f} degrees; feet on the table around x {foot.x:.1f}, y {foot.y:.1f}; "
          f"its back passes the plate's top at x {ground.x:.1f}, y {ground.y:.1f}; top end at x {top.x:.1f}, "
          f"y {top.y:.1f}, {top.z:.0f} mm above the plate")
    for side in (1.0, -1.0):
        own = rest(leans, rails[side])
        spots = [plate.data.polygons[i].center for i in touching(leans, own - 0.05, rails[side])]
        print(f"REPORT ladder {'+x' if side > 0 else '-x'} rail: touches {back - own:.2f} mm after the ladder as a whole; "
              f"it touches the plate around x {sum(p.x for p in spots) / len(spots):.1f}, "
              f"y {sum(p.y for p in spots) / len(spots):.1f}, "
              f"{-max(p.z for p in spots):.1f} to {-min(p.z for p in spots):.1f} mm below the plate's top")

    if LADDER_FIGURE:
        kneeler = bring_in(LADDER_FIGURE + ".blend", "figure")
        stand = Matrix((across, lean, up)).transposed().to_4x4()
        stand.translation = ground - Vector((0.0, 0.0, SINK + SINK_KNEELER))
        kneeler.matrix_world = stand @ Matrix.Translation((-kneeler["ladder_x"], -kneeler["ladder_line"], 0.0))
        under = {"bar": 0, "tile": 0, "lower": 0, "nothing": 0}     # what its flat pads have under them
        lowest = 0.0
        for v in kneeler.data.vertices:
            if v.co.z < 0.02:
                spot = kneeler.matrix_world @ v.co
                ok, where, _, _ = plate.ray_cast((spot.x, spot.y, 5.0), (0.0, 0.0, -1.0))
                kind = "nothing" if not ok else "bar" if where.z > -0.05 else "tile" if where.z > -0.6 else "lower"
                under[kind] += 1
                lowest = min(lowest, where.z if ok else -plate_thickness)
        knees = kneeler.matrix_world.translation
        print(f"REPORT kneeling figure: knees at x {knees.x:.1f}, y {knees.y:.1f}; points of its flat pads over "
              f"a grid bar {under['bar']}, over a tile 0.4 mm lower {under['tile']}, over something lower "
              f"{under['lower']}, over nothing {under['nothing']} (lowest {lowest:.1f})")
        tree = BVHTree.FromPolygons([kneeler.matrix_world @ v.co for v in kneeler.data.vertices],
                                    [p.vertices[:] for p in kneeler.data.polygons])
        hits = tree.overlap(BVHTree.FromPolygons([ladder.matrix_world @ v.co for v in ladder.data.vertices], faces))
        print(f"REPORT kneeling figure and ladder cut into each other at {len(hits)} places")


# ---- the character: its three pieces lie flat on the grid bars, put together
kanji = []
if KANJI:
    with bpy.data.libraries.load(os.path.join(HERE, KANJI + ".blend")) as (src, dst):
        dst.objects = ["yen", "top", "bar"]
    kanji = list(dst.objects)
    size = max(v.co.y for obj in kanji for v in obj.data.vertices)        # it is as wide as it is high
    lay = (Matrix.Translation((KANJI_AT[0], KANJI_AT[1], -SINK)) @ Matrix.Rotation(math.radians(KANJI_TURN), 4, 'Z')
           @ Matrix.Translation((-size / 2, -size / 2, 0.0)))
    for obj in kanji:
        scene.collection.objects.link(obj)
        obj.matrix_world = lay
    if KANJI_BAR_ASKEW:
        bar = kanji[2]
        xs, ys, zs = zip(*[v.co for v in bar.data.vertices])
        middle = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 0.0))
        bar.matrix_world = (lay @ Matrix.Translation(middle + Vector((0.0, 0.0, max(zs) - SINK_BAR)))
                            @ Matrix.Rotation(math.radians(KANJI_BAR_ASKEW), 4, 'Z') @ Matrix.Translation(-middle))
        if PRINT:
            h, thick = BAR_POST / 2, max(zs)
            z0, z1 = thick / 2 - 0.5, thick - SINK_BAR + thick / 2 + 0.5      # from inside the stem to inside the bar
            corners = [(middle.x + x, middle.y + y, z) for z in (z0, z1) for x, y in ((-h, -h), (h, -h), (h, h), (-h, h))]
            post_mesh = bpy.data.meshes.new("bar_post")
            post_mesh.from_pydata(corners, [], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
            post_mesh.materials.append(kanji[1].data.materials[0])
            post = bpy.data.objects.new("bar_post", post_mesh)
            scene.collection.objects.link(post)
            post.matrix_world = lay
            kanji.append(post)
    corners = [lay @ Vector((x, y, 0.0)) for x in (0.0, size) for y in (0.0, size)]
    print(f"REPORT character: {size:.0f} mm, covers x {min(c.x for c in corners):.1f} to {max(c.x for c in corners):.1f}, "
          f"y {min(c.y for c in corners):.1f} to {max(c.y for c in corners):.1f} on the plate")


MODEL_COLOUR = (0.80, 0.79, 0.76, 1.0)
for obj in [plate, shelf, open_book, closed_book, figure, ladder, kneeler] + kanji:
    if not obj:
        continue
    roughness = 0.85 if obj is plate else 0.8
    for mat in obj.data.materials:
        mat.diffuse_color = MODEL_COLOUR
        mat.use_nodes = True
        shader = mat.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = MODEL_COLOUR
        shader.inputs["Roughness"].default_value = roughness


def make_braided_material(strip_mm=6.1, strips_per_tile=8, res=2048):
    """Monochrome braided 35mm Ilford HP5 Plus film strips (from film_strips/) and white
    paper-leader strips, inspired by Gail Tremblay's 'When Ice Stretched On for Miles'
    (plain over-under weave with sprocket holes)."""
    rng = np.random.default_rng(224454)
    cell_px = res // strips_per_tile

    # Load and crop the real Ilford HP5 Plus film strips to their exposed frames (zero blank gaps).
    # Each entry is a list of (filename, x0_frac, x1_frac) concatenated into one vertical warp strip.
    strip_dir = os.path.join(HERE, "film_strips")
    strip_specs = [
        [("page_2_strip3.png", 0.01, 0.99)],                                          # bookshelf full of books
        [("page_1_strip4.png", 0.015, 0.99)],                                         # cracked ground / tiles
        [("page_1_strip1.png", 0.18, 0.99)],                                          # windows looking at trees
        [("page_1_strip3.png", 0.02, 0.66), ("page_2_strip1.png", 0.01, 0.66)],       # yen notes, figure, Japanese text
        [("page_1_strip6.png", 0.04, 0.99)],                                          # corridor & stairs down
        [("page_1_strip5.png", 0.01, 0.99)],                                          # people walking
        [("page_1_strip2.png", 0.02, 0.99)],                                          # ATM & architecture
        [("page_2_strip6.png", 0.50, 0.99), ("page_2_strip5.png", 0.17, 0.49),        # pointing hands & dusk trees
         ("page_2_strip4.png", 0.015, 0.50)],
    ]

    def load_strip_gray(fname, f0, f1):
        img = bpy.data.images.load(os.path.join(strip_dir, fname), check_existing=False)
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        # Blender decodes 16-bit sRGB PNGs to linear; convert back to visual sRGB grayscale.
        # Flip vertically because Blender image pixels start at the bottom row.
        arr = px.reshape(h, w, 4)[::-1, :, 0]
        arr = np.power(np.clip(arr, 0.0, 1.0), 1.0 / 2.2)
        x0, x1 = int(w * f0), int(w * f1)
        return arr[:, x0:x1]

    # Assemble the full (res, res) vertical film layer (each column ix is one vertical film strip)
    film_val = np.zeros((res, res), dtype=np.float32)
    for col_idx, parts_spec in enumerate(strip_specs[:strips_per_tile]):
        joined = np.concatenate([load_strip_gray(f, f0, f1) for f, f0, f1 in parts_spec], axis=1)
        # Rotate 90 deg so the horizontal strip runs vertically along v (rows) and its 35mm width spans fx (cols).
        # Left edge (fx ~ 0): "ILFORD HP5 PLUS"; right edge (fx ~ 1): DX barcodes & frame numbers.
        vert = joined.T                                     # shape (length_px, width_px=444)
        # Preserve natural 1:1 physical aspect ratio: 1 strip-width along v == vert.shape[1] pixels.
        src_w = vert.shape[1]
        src_len = vert.shape[0]
        # Repeat along length if shorter than strips_per_tile strip-widths
        target_src_len = src_w * strips_per_tile
        ys = (np.linspace(0.0, target_src_len, res, endpoint=False) % src_len)
        xs = np.linspace(0.0, src_w - 1.0, cell_px)
        yi = np.floor(ys).astype(np.int32)
        xi = np.floor(xs).astype(np.int32)
        yi1 = (yi + 1) % src_len
        xi1 = np.minimum(xi + 1, src_w - 1)
        ty = (ys - yi)[:, None]
        tx = (xs - xi)[None, :]
        sampled = (
            vert[yi[:, None], xi[None, :]] * (1.0 - tx) * (1.0 - ty)
            + vert[yi[:, None], xi1[None, :]] * tx * (1.0 - ty)
            + vert[yi1[:, None], xi[None, :]] * (1.0 - tx) * ty
            + vert[yi1[:, None], xi1[None, :]] * tx * ty
        )
        # Lift crushed blacks slightly to rich charcoal-silver film base so shadows read cleanly
        film_val[:, col_idx * cell_px:(col_idx + 1) * cell_px] = np.clip(0.11 + 0.80 * sampled, 0.08, 0.90)

    # Coordinate grid in strip units [0, strips_per_tile); note image row 0 is bottom (v = 0) in Blender
    lin = np.linspace(0.0, strips_per_tile, res, endpoint=False, dtype=np.float32)
    u, v = np.meshgrid(lin, lin)
    ix = np.floor(u).astype(np.int32)
    iy = np.floor(v).astype(np.int32)
    fx = u - ix                                         # [0, 1) across a vertical film strip
    fy = v - iy                                         # [0, 1) across a horizontal paper strip
    paper_top = ((ix + iy) & 1) == 0                    # alternating plain over-under weave

    def rounded_rect_mask(x, y, cx, cy, hw, hh, r=0.012, aa=0.006):
        dx = np.maximum(np.abs(x - cx) - (hw - r), 0.0)
        dy = np.maximum(np.abs(y - cy) - (hh - r), 0.0)
        dist = np.sqrt(dx * dx + dy * dy) - r
        return np.clip(0.5 - dist / aa, 0.0, 1.0)

    def smooth_noise(grid_n, seed_rng):
        g = seed_rng.random((grid_n, grid_n), dtype=np.float32)
        gx = (u / strips_per_tile * grid_n) % grid_n
        gy = (v / strips_per_tile * grid_n) % grid_n
        x0 = np.floor(gx).astype(np.int32) % grid_n
        y0 = np.floor(gy).astype(np.int32) % grid_n
        x1 = (x0 + 1) % grid_n
        y1 = (y0 + 1) % grid_n
        tx = gx - np.floor(gx)
        ty = gy - np.floor(gy)
        tx = tx * tx * (3.0 - 2.0 * tx)
        ty = ty * ty * (3.0 - 2.0 * ty)
        return ((g[y0, x0] * (1.0 - tx) + g[y0, x1] * tx) * (1.0 - ty)
                + (g[y1, x0] * (1.0 - tx) + g[y1, x1] * tx) * ty)

    grain_fine = rng.normal(0.0, 0.010, (res, res)).astype(np.float32)
    paper_fiber = 0.014 * (smooth_noise(128, rng) - 0.5) + 0.008 * (smooth_noise(256, rng) - 0.5)

    # --- Vertical 35mm Ilford film strip sprocket tracks (in the exact black margins: fx ~ 0.135 and 0.875) ---
    # 4 crisp 35mm sprocket holes per cell along both film margins
    perf_y = (fy * 4.0) % 1.0
    film_perf = np.maximum(
        rounded_rect_mask(fx, perf_y, 0.135, 0.50, 0.034, 0.24, r=0.010, aa=0.006),
        rounded_rect_mask(fx, perf_y, 0.875, 0.50, 0.034, 0.24, r=0.010, aa=0.006),
    )

    # --- Horizontal white paper / film-leader strips ---
    paper_val = 0.915 + paper_fiber + grain_fine * 0.45
    # Crisp rectangular leader sprocket holes along the top edge (2 per cell, like Tremblay's leader strips)
    paper_perf = np.maximum(
        rounded_rect_mask(fx, fy, 0.25, 0.885, 0.064, 0.048, r=0.012, aa=0.006),
        rounded_rect_mask(fx, fy, 0.75, 0.885, 0.064, 0.048, r=0.012, aa=0.006),
    )

    # --- Strip edge bevels & narrow seams between adjacent strips ---
    edge_x = np.minimum(fx, 1.0 - fx)
    edge_y = np.minimum(fy, 1.0 - fy)
    bevel_x = np.clip((edge_x - 0.010) / 0.024, 0.0, 1.0)
    bevel_y = np.clip((edge_y - 0.010) / 0.024, 0.0, 1.0)

    # --- Over-under woven height field (arches up smoothly over each crossing) ---
    arch_paper = 0.42 + 0.54 * np.sin(np.pi * fx)
    h_paper = (0.14 + 0.86 * bevel_y) * arch_paper
    arch_film = 0.40 + 0.54 * np.sin(np.pi * fy)
    h_film = (0.14 + 0.86 * bevel_x) * arch_film

    # Ambient occlusion tucked under each crossing strip + subtle edge seam darkening
    ao_paper = 1.0 - 0.34 * np.exp(-edge_x / 0.080)
    ao_film = 1.0 - 0.40 * np.exp(-edge_y / 0.090)
    seam_paper = 0.70 + 0.30 * bevel_y
    seam_film = 0.70 + 0.30 * bevel_x

    # Compose top strip + lower strip peeking through the sprocket perforations!
    # Through paper's sprocket holes -> dark Ilford film peeks through
    paper_shown_val = (paper_val * ao_paper * seam_paper) * (1.0 - paper_perf) + (film_val * 0.45) * paper_perf
    paper_shown_h = h_paper * (1.0 - 0.72 * paper_perf)
    paper_shown_rough = 0.86 * (1.0 - paper_perf) + 0.28 * paper_perf

    # Through film's 35mm sprocket holes -> bright white paper strip peeks through
    film_shown_val = (film_val * ao_film * seam_film) * (1.0 - film_perf) + (paper_val * 0.78) * film_perf
    film_shown_h = h_film * (1.0 - 0.72 * film_perf)
    film_shown_rough = 0.16 * (1.0 - film_perf) + 0.84 * film_perf

    val = np.where(paper_top, paper_shown_val, film_shown_val)
    height = np.where(paper_top, paper_shown_h, film_shown_h)
    rough = np.where(paper_top, paper_shown_rough, film_shown_rough)
    height = np.clip(height + np.where(paper_top, paper_fiber * 0.4, 0.0), 0.0, 1.0)
    val = np.clip(val, 0.05, 0.97)

    # Match the sculpture's warm-neutral monochrome tint (no chromatic colour)
    tint = np.array([1.0, 0.9875, 0.95], dtype=np.float32)

    def pack_image(name, data, is_color=True):
        img = bpy.data.images.new(name, width=res, height=res, alpha=False, float_buffer=False)
        rgba = np.ones((res, res, 4), dtype=np.float32)
        if is_color:
            rgba[..., :3] = data[..., None] * tint
        else:
            rgba[..., :3] = data[..., None]
        img.pixels.foreach_set(rgba.ravel())
        img.update()
        with tempfile.TemporaryDirectory() as td:
            img.filepath_raw = os.path.join(td, name + ".png")
            img.file_format = 'PNG'
            img.save()
            img.pack()
        img.colorspace_settings.name = 'sRGB' if is_color else 'Non-Color'
        return img

    img_albedo = pack_image("braid_albedo", val, is_color=True)
    img_height = pack_image("braid_height", height, is_color=False)
    img_rough = pack_image("braid_rough", rough, is_color=False)

    mat = bpy.data.materials.new("tremblay_braid")
    mat.diffuse_color = MODEL_COLOUR
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    def add_tex(img, loc):
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        node.extension = 'REPEAT'
        node.location = loc
        nt.links.new(tex_coord.outputs["UV"], node.inputs["Vector"])
        return node

    t_col = add_tex(img_albedo, (-600, 300))
    t_rgh = add_tex(img_rough, (-600, 0))
    t_hgt = add_tex(img_height, (-600, -300))

    # Glossy acetate clearcoat on the smooth vertical film strips, completely matte on paper strips
    coat_map = nt.nodes.new("ShaderNodeMapRange")
    coat_map.inputs["From Min"].default_value = 0.25
    coat_map.inputs["From Max"].default_value = 0.70
    coat_map.inputs["To Min"].default_value = 0.75
    coat_map.inputs["To Max"].default_value = 0.0
    coat_map.clamp = True
    nt.links.new(t_rgh.outputs["Color"], coat_map.inputs["Value"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.85
    bump.inputs["Distance"].default_value = 0.55
    nt.links.new(t_hgt.outputs["Color"], bump.inputs["Height"])

    nt.links.new(t_col.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(t_rgh.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(coat_map.outputs["Result"], bsdf.inputs["Coat Weight"])
    bsdf.inputs["Coat Roughness"].default_value = 0.10
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat, strip_mm * strips_per_tile


def apply_braided_surface(obj, poly_indices, uv_fn, mat):
    """Assign `mat` and custom UVs to a subset of polygons on `obj`."""
    mesh = obj.data
    slot = len(mesh.materials)
    mesh.materials.append(mat)
    uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
    for idx in poly_indices:
        poly = mesh.polygons[idx]
        poly.material_index = slot
        for loop_idx in poly.loop_indices:
            co = mesh.vertices[mesh.loops[loop_idx].vertex_index].co
            uv_layer.data[loop_idx].uv = uv_fn(co)


braid_mat, braid_tile_mm = make_braided_material(strip_mm=6.1, strips_per_tile=8, res=2048)

# 1) Closed book: front cover only (past the hinge x > 3.8, facing +z in local coords)
cb_zmax = max(v.co.z for v in closed_book.data.vertices)
closed_front = [p.index for p in closed_book.data.polygons
                if p.normal.z > 0.5 and p.center.z > cb_zmax - 0.5 and p.center.x > 3.8]
apply_braided_surface(
    closed_book,
    closed_front,
    lambda co: ((co.x - 3.8) / braid_tile_mm, co.y / braid_tile_mm),
    braid_mat,
)

# 2) Open book: entire open spread (continuous weft bending across both pages and the gutter)
open_spread = []
for p in open_book.data.polygons:
    if p.normal.z > 0.45 and p.center.z > 1.25:
        ok, where, _, _ = open_book.ray_cast((p.center.x, p.center.y, 50.0), (0.0, 0.0, -1.0))
        if ok and abs(where.z - p.center.z) < 0.05:
            open_spread.append(p.index)

# Compute physical arc-length s(x) from the gutter (x = 0) along the curved open pages
sample_xs = np.linspace(-38.0, 38.0, 761)
sample_zs = []
for sx in sample_xs:
    ok, where, _, _ = open_book.ray_cast((float(sx), 29.0, 50.0), (0.0, 0.0, -1.0))
    sample_zs.append(where.z if ok else 1.2)
sample_zs = np.array(sample_zs)
ds = np.sqrt(np.diff(sample_xs) ** 2 + np.diff(sample_zs) ** 2)
arc_s = np.concatenate([[0.0], np.cumsum(ds)])
arc_s -= np.interp(0.0, sample_xs, arc_s)               # s = 0 at the gutter

apply_braided_surface(
    open_book,
    open_spread,
    lambda co: (float(np.interp(co.x, sample_xs, arc_s)) / braid_tile_mm, (co.y - 1.2) / braid_tile_mm),
    braid_mat,
)


# ---- cut 35mm film memory pieces placed on specific floor tiles (col, row from top-left 1,1 to bottom-right 7,5)
def add_tile_film_pieces():
    """Place hand-cut 35mm Ilford HP5 Plus film pieces (with padding & real transparent 35mm
    sprocket cutouts) onto tiles (1,1), (1,3), and (3,3), using random exposed frames from film_strips/."""
    import bmesh

    strip_dir = os.path.join(HERE, "film_strips")
    rng = np.random.default_rng(315)
    PAD = 2.0                                           # uniform padding from tile walls, cracks, and hole edges
    FILM_LIFT = 0.08                                    # thin film sitting just above the tile surface
    FILM_WIDTH_MM = 28.25                               # fits full 35mm strip height cleanly inside padded tile (no half-cut sprockets)
    tint = np.array([1.0, 0.9875, 0.95], dtype=np.float32)

    # Pool of exposed single frames (filename, x0_frac, x1_frac) from film_strips/ (excluding blank ends)
    frame_pool = [
        ("page_1_strip1.png", 0.18, 0.35), ("page_1_strip1.png", 0.35, 0.52), ("page_1_strip1.png", 0.51, 0.68),
        ("page_1_strip2.png", 0.02, 0.19), ("page_1_strip2.png", 0.18, 0.35), ("page_1_strip2.png", 0.51, 0.68),
        ("page_1_strip3.png", 0.02, 0.19), ("page_1_strip3.png", 0.18, 0.35), ("page_1_strip3.png", 0.50, 0.66),
        ("page_1_strip4.png", 0.02, 0.19), ("page_1_strip4.png", 0.18, 0.35), ("page_1_strip4.png", 0.35, 0.52),
        ("page_1_strip5.png", 0.02, 0.19), ("page_1_strip5.png", 0.18, 0.35), ("page_1_strip5.png", 0.51, 0.68),
        ("page_1_strip6.png", 0.04, 0.21), ("page_1_strip6.png", 0.50, 0.67), ("page_1_strip6.png", 0.82, 0.99),
        ("page_2_strip1.png", 0.01, 0.18), ("page_2_strip1.png", 0.18, 0.34),
        ("page_2_strip3.png", 0.01, 0.18), ("page_2_strip3.png", 0.34, 0.51), ("page_2_strip3.png", 0.67, 0.84),
        ("page_2_strip6.png", 0.50, 0.67), ("page_2_strip6.png", 0.67, 0.83), ("page_2_strip6.png", 0.83, 0.99),
    ]
    picks = rng.choice(len(frame_pool), size=7, replace=False)

    def make_film_material(name, fname, f0, f1):
        """Load one exposed 35mm Ilford strip segment and punch real transparent 35mm sprocket holes."""
        src = bpy.data.images.load(os.path.join(strip_dir, fname), check_existing=False)
        sw, sh = src.size
        px = np.empty(sw * sh * 4, dtype=np.float32)
        src.pixels.foreach_get(px)
        bpy.data.images.remove(src)
        # Blender pixels are already bottom-up: row 0 = bottom (DX barcodes), row sh-1 = top ("ILFORD HP5 PLUS")
        arr = px.reshape(sh, sw, 4)[..., 0]
        arr = np.power(np.clip(arr, 0.0, 1.0), 1.0 / 2.2)
        x0, x1 = int(sw * f0), int(sw * f1)
        crop_w = min(x1 - x0, sw - x0)
        sub = arr[:, x0:x0 + crop_w]
        # Lift crushed blacks slightly so B&W film detail reads cleanly against bright white tiles
        val = np.clip(0.08 + 0.86 * sub, 0.06, 0.95)
        h, w = val.shape

        # Build transparent 35mm sprocket hole cutouts in the exact top & bottom black film margins
        # (top margin track below "ILFORD HP5 PLUS": v ~ 0.862; bottom margin track above DX barcodes: v ~ 0.125)
        xs_norm = np.linspace(0.0, w / h, w, endpoint=False, dtype=np.float32)      # in strip-width units
        ys_norm = np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32)        # 0=bottom, 1=top
        gx, gy = np.meshgrid(xs_norm, ys_norm)
        # Real 35mm perforation pitch: 4.75 mm / 35 mm = 0.1357 strip-widths (~7.4 holes per strip-width)
        pitch = 4.75 / 35.0
        px_local = (gx % pitch) / pitch
        hw_p = (1.98 / 4.75) * 0.5                      # real 35mm hole width 1.98 mm
        hh_p = (2.80 / 35.0) * 0.5                      # real 35mm hole height 2.80 mm

        def hole_mask(u_loc, v_loc, cu, cv, hw, hh, r=0.04, aa=0.015):
            # Evaluate in isotropic strip-width coordinates
            du = np.maximum(np.abs(u_loc - cu) * pitch - (hw * pitch - r * pitch), 0.0)
            dv = np.maximum(np.abs(v_loc - cv) - (hh - r * pitch), 0.0)
            dist = np.sqrt(du * du + dv * dv) - r * pitch
            return np.clip(0.5 - dist / (aa * pitch), 0.0, 1.0)

        sprockets = np.maximum(
            hole_mask(px_local, gy, 0.5, 0.862, hw_p, hh_p),
            hole_mask(px_local, gy, 0.5, 0.125, hw_p, hh_p),
        )
        alpha = 1.0 - sprockets

        img = bpy.data.images.new(name + "_tex", width=w, height=h, alpha=True, float_buffer=False)
        rgba = np.ones((h, w, 4), dtype=np.float32)
        rgba[..., :3] = val[..., None] * tint
        rgba[..., 3] = alpha
        img.pixels.foreach_set(rgba.ravel())
        img.update()
        with tempfile.TemporaryDirectory() as td:
            img.filepath_raw = os.path.join(td, name + ".png")
            img.file_format = 'PNG'
            img.save()
            img.pack()
        img.colorspace_settings.name = 'sRGB'

        mat = bpy.data.materials.new(name + "_mat")
        mat.diffuse_color = (0.25, 0.25, 0.25, 1.0)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.extension = 'CLIP'
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        bsdf.inputs["Roughness"].default_value = 0.14
        bsdf.inputs["Coat Weight"].default_value = 0.85
        bsdf.inputs["Coat Roughness"].default_value = 0.08
        bsdf.inputs["Specular IOR Level"].default_value = 0.60
        return mat, w / h

    def fit_plane(samples):
        """Fit z = a*x + b*y + c to (x, y, z) surface points."""
        A = np.array([[x, y, 1.0] for x, y, _ in samples])
        b = np.array([z for _, _, z in samples])
        a, by_, c = np.linalg.lstsq(A, b, rcond=None)[0]
        return lambda x, y: float(a * x + by_ * y + c)

    def build_film_mesh(name, poly_xy, z_fn, uv_fn, mat):
        """Create a flat/tilted cut film piece polygon with clean UV mapping."""
        bm = bmesh.new()
        verts = [bm.verts.new((x, y, z_fn(x, y) + FILM_LIFT)) for x, y in poly_xy]
        face = bm.faces.new(verts)
        bmesh.ops.triangulate(bm, faces=[face], ngon_method='EAR_CLIP')
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        # Ensure normal points upward (+z)
        for f in bm.faces:
            if f.normal.z < 0:
                f.normal_flip()
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                uv_layer.data[li].uv = uv_fn(co.x, co.y)
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
        return obj

    def trace_padded_crack(x_min, x_max, y_min, y_max, pred, pad):
        """Erode the valid region `pred(x, y)` inside [x_min, x_max] x [y_min, y_max] by true 2D
        Euclidean distance `pad`, then trace the clean padded polygon in the bottom-left corner."""
        step = 0.25
        nx = int(round((x_max - x_min) / step)) + 1
        ny = int(round((y_max - y_min) / step)) + 1
        xs = np.linspace(x_min, x_max, nx)
        ys = np.linspace(y_min, y_max, ny)
        mask = np.zeros((ny, nx), dtype=bool)
        for iy, y in enumerate(ys):
            for ix, x in enumerate(xs):
                mask[iy, ix] = pred(float(x), float(y))

        # True 2D circular erosion by radius `pad` (padding from walls, diagonal cracks, and hole edges alike)
        r = int(math.ceil(pad / step))
        eroded = mask.copy()
        eroded[:r, :] = False
        eroded[-r:, :] = False
        eroded[:, :r] = False
        eroded[:, -r:] = False
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    y0s, y1s = max(0, -dy), ny - max(0, dy)
                    x0s, x1s = max(0, -dx), nx - max(0, dx)
                    y0d, y1d = max(0, dy), ny - max(0, -dy)
                    x0d, x1d = max(0, dx), nx - max(0, -dx)
                    eroded[y0d:y1d, x0d:x1d] &= mask[y0s:y1s, x0s:x1s]

        # Sample both right-hand (bottom->top) and left-hand (top->bottom) eroded contours
        valid_rows = [iy for iy in range(ny) if eroded[iy].any()]
        row_picks = np.unique(np.linspace(valid_rows[0], valid_rows[-1], 24).astype(int))
        right_pts, left_pts = [], []
        for iy in row_picks:
            cols = np.where(eroded[iy])[0]
            right_pts.append((float(xs[cols[-1]]), float(ys[iy])))
            left_pts.append((float(xs[cols[0]]), float(ys[iy])))
        return right_pts + left_pts[::-1]

    # --- 1) Tile (1, 1): fits bottom-left corner of the dropped broken piece, cut irregularly along top-right crack
    def is_1_1_dropped(x, y):
        ok, where, _, _ = plate.ray_cast((x, y, 5.0), (0.0, 0.0, -1.0))
        return ok and where.z < -1.0

    pts_1_1 = []
    for x in np.linspace(-119.0, -95.0, 8):
        for y in np.linspace(57.0, 78.0, 8):
            ok, where, _, _ = plate.ray_cast((float(x), float(y), 5.0), (0.0, 0.0, -1.0))
            if ok and where.z < -1.0:
                pts_1_1.append((float(x), float(y), float(where.z)))
    z_1_1 = fit_plane(pts_1_1)
    poly_1_1 = trace_padded_crack(-122.25, -90.00, 54.25, 86.50, is_1_1_dropped, PAD)
    f_1_1 = frame_pool[picks[0]]
    mat_1_1, asp_1_1 = make_film_material("film_1_1", *f_1_1)
    # Horizontal 35mm film aligned to bottom-left corner (-120.25, 56.25); top-right cut off along the crack
    bx1, by1 = -122.25 + PAD, 54.25 + PAD
    build_film_mesh(
        "film_1_1", poly_1_1, z_1_1,
        lambda x, y: ((x - bx1) / (FILM_WIDTH_MM * asp_1_1), (y - by1) / FILM_WIDTH_MM),
        mat_1_1,
    )

    # --- 2) Tile (1, 3): dropped full tile; narrow single-side 35mm sprocket strip (no img, no other sprocket side)
    # placed VERTICALLY against the left side of the grid with padding
    pts_1_3 = []
    for x in np.linspace(-119.0, -93.0, 7):
        for y in np.linspace(-14.0, 14.0, 7):
            ok, where, _, _ = plate.ray_cast((float(x), float(y), 5.0), (0.0, 0.0, -1.0))
            if ok and where.z < -0.6:
                pts_1_3.append((float(x), float(y), float(where.z)))
    z_1_3 = fit_plane(pts_1_3)
    SPROCKET_FRAC = 0.18                                # one side of sprocket margin only (v in [0.82, 1.00], no img)
    sprocket_w = FILM_WIDTH_MM * SPROCKET_FRAC          # ~5.1 mm wide single-sprocket strip
    x0_13, x1_13 = -122.25 + PAD, -122.25 + PAD + sprocket_w
    y0_13, y1_13 = -16.75 + PAD, 16.50 - PAD
    poly_1_3 = [(x0_13, y0_13), (x1_13, y0_13), (x1_13, y1_13), (x0_13, y1_13)]
    f_1_3 = frame_pool[picks[1]]
    mat_1_3, asp_1_3 = make_film_material("film_1_3", *f_1_3)
    # Rotated 90 deg: v=1.00 (outer film edge) at x0_13 down to v=0.82 (just past sprocket holes, before image)
    build_film_mesh(
        "film_1_3", poly_1_3, z_1_3,
        lambda x, y: ((y - y0_13) / (FILM_WIDTH_MM * asp_1_3), 1.0 - (x - x0_13) / FILM_WIDTH_MM),
        mat_1_3,
    )

    # --- 3) Tile (3, 3): small piece of film cut to fit the hole against bottom-left corner (with padding)
    def is_3_3_flat(x, y):
        ok, where, _, _ = plate.ray_cast((x, y, 5.0), (0.0, 0.0, -1.0))
        return ok and -0.45 < where.z < -0.35

    # Small corner piece: fits bottom-left corner (-52.25, -16.75) with padding, traces the hole edge up to y = +2.5
    poly_3_3 = trace_padded_crack(-52.25, -18.75, -16.75, 4.5, is_3_3_flat, PAD)
    f_3_3 = frame_pool[picks[2]]
    mat_3_3, asp_3_3 = make_film_material("film_3_3", *f_3_3)
    bx3, by3 = -52.25 + PAD, -16.75 + PAD
    build_film_mesh(
        "film_3_3", poly_3_3, lambda x, y: -0.40,
        lambda x, y: ((x - bx3) / (FILM_WIDTH_MM * asp_3_3), (y - by3) / FILM_WIDTH_MM),
        mat_3_3,
    )

    # --- 4) Tile (5, 3): film cut to fit the flat area between the hole (left) and the open book (right)
    ob_inv = open_book.matrix_world.inverted()

    def under_open_book(x, y):
        p0 = ob_inv @ Vector((x, y, 50.0))
        p1 = ob_inv @ Vector((x, y, -5.0))
        ok, _, _, _ = open_book.ray_cast(p0, (p1 - p0).normalized())
        return ok

    def is_5_3_area(x, y):
        if under_open_book(x, y):
            return False
        ok, where, _, _ = plate.ray_cast((x, y, 5.0), (0.0, 0.0, -1.0))
        return ok and -0.45 < where.z < -0.35

    poly_5_3 = trace_padded_crack(18.75, 52.25, -16.75, 16.75, is_5_3_area, PAD)
    f_5_3 = frame_pool[picks[3]]
    mat_5_3, asp_5_3 = make_film_material("film_5_3", *f_5_3)
    bx53 = min(p[0] for p in poly_5_3)
    by53 = min(p[1] for p in poly_5_3)
    build_film_mesh(
        "film_5_3", poly_5_3, lambda x, y: -0.40,
        lambda x, y: ((x - bx53) / (FILM_WIDTH_MM * asp_5_3), (y - by53) / FILM_WIDTH_MM),
        mat_5_3,
    )

    # --- 5) Tile (5, 4): single-side sprocket strip placed horizontally against the bottom side (with padding)
    x0_54, x1_54 = 18.75 + PAD, 52.25 - PAD
    y0_54, y1_54 = -52.25 + PAD, -52.25 + PAD + sprocket_w
    poly_5_4 = [(x0_54, y0_54), (x1_54, y0_54), (x1_54, y1_54), (x0_54, y1_54)]
    f_5_4 = frame_pool[picks[4]]
    mat_5_4, asp_5_4 = make_film_material("film_5_4", *f_5_4)
    # Bottom sprocket strip only: v in [0.00, 0.18] (DX barcodes + single row of 35mm sprocket holes, no img)
    build_film_mesh(
        "film_5_4", poly_5_4, lambda x, y: -0.40,
        lambda x, y: ((x - x0_54) / (FILM_WIDTH_MM * asp_5_4), (y - y0_54) / FILM_WIDTH_MM),
        mat_5_4,
    )

    # --- 6) Tile (4, 5): film fitting bottom-left hole with padding, top-right corner cut randomly/irregularly
    # Irregular scissor-cut line across the top-right corner of (4, 5) (relative to top-right corner (16.5, -54.5))
    cut_xs = np.array([-2.0, 2.0, 5.5, 8.0, 12.0, 16.5])
    cut_ys = np.array([-54.5, -56.5, -60.5, -61.8, -66.5, -69.5])

    def is_4_5_area(x, y):
        if x > -2.0 and y > float(np.interp(x, cut_xs, cut_ys)):
            return False
        ok, where, _, _ = plate.ray_cast((x, y, 5.0), (0.0, 0.0, -1.0))
        return ok and -0.45 < where.z < -0.35

    poly_4_5 = trace_padded_crack(-16.75, 16.50, -86.75, -54.50, is_4_5_area, PAD)
    f_4_5 = frame_pool[picks[5]]
    mat_4_5, asp_4_5 = make_film_material("film_4_5", *f_4_5)
    bx45 = min(p[0] for p in poly_4_5)
    by45 = min(p[1] for p in poly_4_5)
    build_film_mesh(
        "film_4_5", poly_4_5, lambda x, y: -0.40,
        lambda x, y: ((x - bx45) / (FILM_WIDTH_MM * asp_4_5), (y - by45) / FILM_WIDTH_MM),
        mat_4_5,
    )

    # --- 7) Tile (7, 1): fits the whole dropped tilted grid with padding, top-right corner cut off cleanly
    pts_7_1 = []
    for x in np.linspace(93.0, 119.0, 7):
        for y in np.linspace(57.0, 83.0, 7):
            ok, where, _, _ = plate.ray_cast((float(x), float(y), 5.0), (0.0, 0.0, -1.0))
            if ok and where.z < -0.6:
                pts_7_1.append((float(x), float(y), float(where.z)))
    z_7_1 = fit_plane(pts_7_1)
    x0_71, x1_71 = 89.75 + PAD, 122.00 - PAD
    y0_71, y1_71 = 54.25 + PAD, 86.50 - PAD
    cut_c = 9.5                                         # crisp diagonal corner cut at top-right
    poly_7_1 = [
        (x0_71, y0_71), (x1_71, y0_71), (x1_71, y1_71 - cut_c),
        (x1_71 - cut_c, y1_71), (x0_71, y1_71),
    ]
    f_7_1 = frame_pool[picks[6]]
    mat_7_1, asp_7_1 = make_film_material("film_7_1", *f_7_1)
    build_film_mesh(
        "film_7_1", poly_7_1, z_7_1,
        lambda x, y: ((x - x0_71) / (FILM_WIDTH_MM * asp_7_1), (y - y0_71) / FILM_WIDTH_MM),
        mat_7_1,
    )

    # --- 8) Bookshelf left wall top: single-side sprocket on the top left-facing protruding plank (poly 138)
    shelf_rng = np.random.default_rng(316)
    shelf_picks = shelf_rng.choice(len(frame_pool), size=2, replace=False)

    def build_wall_sprocket(name, origin, u_dir, v_dir, n_dir, length, height, fname, f0, f1, top_track=True):
        """Place a flat single-side 35mm sprocket strip on an arbitrary 3D planar wall face."""
        mat, asp = make_film_material(name, fname, f0, f1)
        off = n_dir * FILM_LIFT
        corners = [
            origin + off,
            origin + u_dir * length + off,
            origin + u_dir * length + v_dir * height + off,
            origin + v_dir * height + off,
        ]
        bm = bmesh.new()
        verts = [bm.verts.new(tuple(c)) for c in corners]
        bm.faces.new(verts)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        for f in bm.faces:
            if f.normal.dot(n_dir) < 0:
                f.normal_flip()
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        # Scale the strip's width so the single sprocket track (SPROCKET_FRAC = 0.18) spans exactly `height`
        eff_film_w = height / SPROCKET_FRAC
        uv_layer = mesh.uv_layers.new(name="UVMap")
        uv_corners = [
            (0.0, 1.0 - SPROCKET_FRAC if top_track else 0.0),
            (length / (eff_film_w * asp), 1.0 - SPROCKET_FRAC if top_track else 0.0),
            (length / (eff_film_w * asp), 1.0 if top_track else SPROCKET_FRAC),
            (0.0, 1.0 if top_track else SPROCKET_FRAC),
        ]
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                vi = mesh.loops[li].vertex_index
                uv_layer.data[li].uv = uv_corners[vi]
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
        return obj

    # Left wall protruding top plank (facing -x): poly 138 visible z in [56.56, 61.54], y in [62.43, 86.00]
    p138_n = Vector((-0.999, 0.0, -0.032)).normalized()
    p138_up = Vector((-0.032, 0.0, 0.999)).normalized()
    p138_along = Vector((0.0, -1.0, 0.0))               # back -> front so text reads left-to-right from -x
    pad_l_y, pad_l_z = 1.5, 0.55
    # Point on poly 138 plane at y = 86.00 - pad_l_y, z = 56.56 + pad_l_z
    z_start_l = 56.56 + pad_l_z
    x_start_l = -67.64 + (-67.86 - (-67.64)) * ((z_start_l - 54.55) / (61.54 - 54.55))
    orig_l = Vector((x_start_l, 86.00 - pad_l_y, z_start_l))
    len_l = (86.00 - 62.43) - 2.0 * pad_l_y
    h_l = (61.54 - 56.56) - 2.0 * pad_l_z
    f_sl = frame_pool[shelf_picks[0]]
    build_wall_sprocket("film_shelf_left", orig_l, p138_along, p138_up, p138_n, len_l, h_l, *f_sl, top_track=True)

    # --- 9) Bookshelf right wall bottom: single-side sprocket horizontally against the base (poly 202/203)
    p202_n = Vector((0.985, 0.0, -0.174)).normalized()
    p202_up = Vector((0.174, 0.0, 0.985)).normalized()
    p202_along = Vector((0.0, 1.0, 0.0))                # front (56.0) -> back (86.0)
    pad_r_y, pad_r_z = 1.8, 1.0
    orig_r = Vector((17.53, 56.00 + pad_r_y, 3.75)) + p202_up * pad_r_z
    len_r = (86.00 - 56.00) - 2.0 * pad_r_y
    f_sr = frame_pool[shelf_picks[1]]
    build_wall_sprocket("film_shelf_right", orig_r, p202_along, p202_up, p202_n, len_r, sprocket_w, *f_sr, top_track=False)

    # --- 10) Bookshelf highest broken layer board (poly 391): cut film fitting between left branched faces (x=8.21)
    # and right wall (x=30.26), front (y=56.75) to back (y=86.00), with uniform padding
    shelf_top_pick = frame_pool[int(np.random.default_rng(317).integers(len(frame_pool)))]
    p391_n = Vector((-0.2419, 0.0, 0.9703)).normalized()
    p391_along_x = Vector((0.9703, 0.0, 0.2419)).normalized()
    p391_along_y = Vector((0.0, 1.0, 0.0))
    pad_t = 1.8
    x0_t, x1_t = 8.21 + pad_t, 30.26 - pad_t
    y0_t, y1_t = 56.75 + pad_t, 86.00 - pad_t
    z_t = lambda x: 62.47 + (x - 8.21) * (0.2419 / 0.9703)
    off_t = p391_n * FILM_LIFT
    corners_t = [
        Vector((x0_t, y0_t, z_t(x0_t))) + off_t,
        Vector((x1_t, y0_t, z_t(x1_t))) + off_t,
        Vector((x1_t, y1_t, z_t(x1_t))) + off_t,
        Vector((x0_t, y1_t, z_t(x0_t))) + off_t,
    ]
    mat_st, asp_st = make_film_material("film_shelf_top", *shelf_top_pick)
    bm = bmesh.new()
    verts_t = [bm.verts.new(tuple(c)) for c in corners_t]
    bm.faces.new(verts_t)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    for f in bm.faces:
        if f.normal.dot(p391_n) < 0:
            f.normal_flip()
    mesh_st = bpy.data.meshes.new("film_shelf_top")
    bm.to_mesh(mesh_st)
    bm.free()
    # Fit full 35mm strip height (v in [0, 1]) cleanly front-to-back along y; cut width along the tilted board x
    board_w = (corners_t[1] - corners_t[0]).length
    board_h = y1_t - y0_t
    u_span = min(board_w / (board_h * asp_st), 1.0)
    u_margin = (1.0 - u_span) * 0.5                     # centre the photograph horizontally in the cut piece
    uv_t = [(u_margin, 0.0), (u_margin + u_span, 0.0), (u_margin + u_span, 1.0), (u_margin, 1.0)]
    uv_layer_st = mesh_st.uv_layers.new(name="UVMap")
    for poly in mesh_st.polygons:
        for li in poly.loop_indices:
            uv_layer_st.data[li].uv = uv_t[mesh_st.loops[li].vertex_index]
    mesh_st.materials.append(mat_st)
    obj_st = bpy.data.objects.new("film_shelf_top", mesh_st)
    scene.collection.objects.link(obj_st)

    print(f"REPORT floor film pieces: (1,1) {f_1_1[0]}, (1,3) {f_1_3[0]}, (3,3) {f_3_3[0]}, "
          f"(5,3) {f_5_3[0]}, (5,4) {f_5_4[0]}, (4,5) {f_4_5[0]}, (7,1) {f_7_1[0]}; "
          f"shelf pieces: left {f_sl[0]}, right {f_sr[0]}, top_board {shelf_top_pick[0]}")


add_tile_film_pieces()

table_mesh = bpy.data.meshes.new("table")
table_mesh.from_pydata([(-900, -900, -20), (900, -900, -20), (900, 900, -20), (-900, 900, -20)], [], [(0, 1, 2, 3)])
table = bpy.data.objects.new("table", table_mesh)
scene.collection.objects.link(table)
table_mat = bpy.data.materials.new("table")
table_mat.use_nodes = True
table_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.10, 0.10, 0.11, 1.0)
table_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
table_mesh.materials.append(table_mat)

world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.78, 0.85, 1.0)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.4

sun_data = bpy.data.lights.new("sun", 'SUN')
sun_data.energy = 3.0
sun_data.angle = math.radians(3)
sun = bpy.data.objects.new("sun", sun_data)
scene.collection.objects.link(sun)
sun.rotation_euler = (-Vector((-300, -260, 300))).to_track_quat('-Z', 'Y').to_euler()

cam_data = bpy.data.cameras.new("camera")
cam_data.clip_start, cam_data.clip_end = 1, 5000
cam = bpy.data.objects.new("camera", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 64
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1600, 1100
scene.view_settings.view_transform = 'Standard'

VIEWS = {                 # camera position, look-at point, lens
    "front": ((-40, -520, 260), (0, 20, 30), 62),
    "left": ((-380, -360, 280), (0, 15, 30), 62),
    "right": ((400, -330, 250), (0, 15, 30), 62),
    "top": ((0, -120, 640), (0, 5, 0), 62),
    "low": ((-150, -400, 70), (0, 30, 45), 55),
    "books": ((170, -230, 130), (25, 5, 20), 62),
    "figure": ((-90, -400, 210), (74, -22, 60), 62),
    "ladder": ((-270, -330, 170), (-32, -28, 62), 52),          # from behind the kneeling figure
    "ladder_side": ((290, -260, 95), (-30, -26, 60), 56),       # the ladder seen edge-on
    "kanji": ((-150, -300, 230), (-80, -18, 10), 62),           # the character on the left
}


def aim(name):
    position, target, lens = VIEWS[name]
    cam.location = position
    cam_data.lens = lens
    cam.rotation_euler = (Vector(target) - Vector(position)).to_track_quat('-Z', 'Y').to_euler()


os.makedirs(os.path.join(HERE, "previews"), exist_ok=True)
for name in VIEWS:
    if ONLY_VIEWS and name not in ONLY_VIEWS.split(","):
        continue
    aim(name)
    scene.render.filepath = os.path.join(HERE, "previews", f"{tag}_{name}.png")
    bpy.ops.render.render(write_still=True)

aim("left")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, tag + ".blend"))

# ---- one-piece print: everything fused into a single solid, standing on z = 0
if PRINT:
    import bmesh

    parts = [obj for obj in [shelf, open_book, closed_book, figure, ladder, kneeler] + kanji if obj]
    solid = bpy.data.objects.new("scene_print", plate.data.copy())
    scene.collection.objects.link(solid)
    others = bpy.data.collections.new("others")
    for obj in parts:                               # each part where it stands, as plain geometry
        deps = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(deps))
        mesh.transform(obj.matrix_world)
        others.objects.link(bpy.data.objects.new(obj.name + "_placed", mesh))
    mod = solid.modifiers.new("fuse", 'BOOLEAN')
    mod.solver = 'EXACT'
    mod.operation = 'UNION'
    mod.operand_type = 'COLLECTION'
    mod.collection = others
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    fused = bpy.data.meshes.new_from_object(solid.evaluated_get(deps))
    solid.modifiers.remove(mod)
    solid.data = fused
    fused.transform(Matrix.Translation((0.0, 0.0, plate_thickness)))

    bm = bmesh.new()
    bm.from_mesh(fused)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    volume = bm.calc_volume()
    left, lumps = set(bm.verts), []                 # separate lumps: there should be exactly one
    while left:
        stack, lump = [next(iter(left))], []
        left.discard(stack[0])
        while stack:
            v = stack.pop()
            lump.append(v)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w in left:
                    left.discard(w)
                    stack.append(w)
        lumps.append(lump)
    xs, ys, zs = zip(*[v.co for v in bm.verts])
    print(f"REPORT one piece: {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x {max(zs) - min(zs):.1f} mm, "
          f"{volume / 1000:.1f} cm3 solid, {len(bm.faces)} triangles, non-manifold edges {bad}, separate lumps {len(lumps)}")
    for lump in sorted(lumps, key=len, reverse=True)[1:]:
        lx, ly, lz = zip(*[v.co for v in lump])
        print(f"REPORT   loose lump of {len(lump)} points around x {sum(lx) / len(lx):.1f}, y {sum(ly) / len(ly):.1f}, "
              f"z {min(lz):.1f} to {max(lz):.1f}")
    bm.to_mesh(fused)
    bm.free()
    bpy.ops.object.select_all(action='DESELECT')
    solid.select_set(True)
    bpy.context.view_layer.objects.active = solid
    bpy.ops.wm.stl_export(filepath=os.path.join(HERE, tag + "_print.stl"), export_selected_objects=True)
