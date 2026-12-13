"""The character 幸 as three flat pieces:
  yen  the lower part, which reads as a yen sign: the two slanted strokes, two bars and the stem
  top  the upper stem with the long bar under it
  bar  the short bar that crosses the upper stem; lift it out and what is left reads 辛

Run headless:
    blender -b -P kanji.py
Writes kanji.blend (the three pieces in place) and kanji_yen.stl, kanji_top.stl, kanji_bar.stl
(each lying the way it prints). All dimensions are millimetres. The character lies on its back
on z = 0, its lower left corner at the origin.

The short bar and the upper stem cross with a half-lap joint: the stem is cut away to half its
thickness from the front, the bar from the back, so the bar drops in from the front and sits flush.
"""

import math
import os

import bmesh
import bpy

# ----------------------------------------------------------------- parameters
SIZE = float(os.environ.get("KANJI_SIZE", 60.0))     # height of the character (it is as wide as it is high)
THICK = float(os.environ.get("KANJI_THICK", 5.0))    # thickness of the pieces
STROKE = 0.085       # stroke width, as a fraction of SIZE like everything below
PLAY = 0.15          # mm of play on each side of the joint between the short bar and the stem
PETG_DENSITY = 1.27

# Strokes, in a square from (0, 0) at the lower left to (1, 1). Bars: height of the centre line, left end, right end.
SHORT_BAR = (0.860, 0.220, 0.780)
LONG_BAR = (0.700, 0.080, 0.920)
YEN_BARS = [(0.460, 0.150, 0.850), (0.270, 0.040, 0.960)]
TOP_STEM = (1.000, 0.700)        # from, to (heights); both stems stand on the centre line x = 0.5
YEN_STEM = (0.460, 0.000)
SLANT = ((0.250, 0.635), (0.405, 0.450))   # left slanted stroke, centre line from its top to its foot; mirrored for the right

HERE = os.path.dirname(os.path.abspath(__file__))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'


def prism(outline, z0, z1):
    """Upright block over a flat outline given in mm."""
    n = len(outline)
    verts = [(x, y, z0) for x, y in outline] + [(x, y, z1) for x, y in outline]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    mesh = bpy.data.meshes.new("block")
    mesh.from_pydata(verts, [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("block", mesh)
    scene.collection.objects.link(obj)
    return obj


def rect(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def bar(stroke):
    y, x0, x1 = stroke
    return rect(x0 * SIZE, x1 * SIZE, (y - STROKE / 2) * SIZE, (y + STROKE / 2) * SIZE)


def stem(stroke):
    top, foot = stroke
    return rect((0.5 - STROKE / 2) * SIZE, (0.5 + STROKE / 2) * SIZE, foot * SIZE, top * SIZE)


def slant(mirror):
    """Slanted stroke with level ends, as wide as the other strokes."""
    (xt, yt), (xf, yf) = SLANT
    half = STROKE / math.sin(math.atan2(yt - yf, xf - xt)) / 2
    pts = [(xt - half, yt), (xf - half, yf), (xf + half, yf), (xt + half, yt)]
    if mirror:
        pts = [(1.0 - x, y) for x, y in pts]
    return [(x * SIZE, y * SIZE) for x, y in pts]


def combine(base, other, operation):
    mod = base.modifiers.new("combine", 'BOOLEAN')
    mod.solver = 'EXACT'
    mod.operation = operation
    mod.object = other
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    result = bpy.data.meshes.new_from_object(base.evaluated_get(deps))
    base.modifiers.remove(mod)
    old = base.data
    base.data = result
    bpy.data.meshes.remove(old)
    mesh = other.data
    bpy.data.objects.remove(other)
    bpy.data.meshes.remove(mesh)


def piece(name, outlines):
    obj = prism(outlines[0], 0.0, THICK)
    for outline in outlines[1:]:
        combine(obj, prism(outline, 0.0, THICK), 'UNION')
    obj.name = obj.data.name = name
    return obj


yen = piece("yen", [bar(YEN_BARS[0]), bar(YEN_BARS[1]), stem(YEN_STEM), slant(False), slant(True)])
top = piece("top", [bar(LONG_BAR), stem(TOP_STEM)])
short = piece("bar", [bar(SHORT_BAR)])

# the half-lap joint where the short bar crosses the upper stem
y, x0, x1 = SHORT_BAR
half = STROKE / 2 * SIZE + PLAY
combine(top, prism(rect(0.0, SIZE, y * SIZE - half, y * SIZE + half), THICK / 2 - 0.05, THICK + 1.0), 'DIFFERENCE')
combine(short, prism(rect(0.5 * SIZE - half, 0.5 * SIZE + half, 0.0, SIZE), -1.0, THICK / 2 + 0.05), 'DIFFERENCE')

colours = {"yen": (0.78, 0.62, 0.20, 1.0), "top": (0.80, 0.79, 0.76, 1.0), "bar": (0.70, 0.22, 0.20, 1.0)}
total = 0.0
for obj in (yen, top, short):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    volume = bm.calc_volume()
    xs, ys, zs = zip(*[v.co for v in bm.verts])
    bm.to_mesh(obj.data)
    bm.free()
    total += volume
    mat = bpy.data.materials.new(obj.name)
    mat.diffuse_color = colours[obj.name]
    mat.roughness = 0.7
    obj.data.materials.append(mat)
    print(f"REPORT {obj.name}: {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x {max(zs) - min(zs):.1f} mm, "
          f"{volume / 1000:.2f} cm3, PETG {volume / 1000 * PETG_DENSITY:.1f} g solid, non-manifold edges {bad}")

gap = (LONG_BAR[0] - STROKE / 2 - SLANT[0][1]) * SIZE
print(f"REPORT character {SIZE:.0f} mm high, strokes {STROKE * SIZE:.1f} mm wide, pieces {THICK:.1f} mm thick, "
      f"{total / 1000:.1f} cm3 in all; gap between the yen piece and the top piece {gap:.1f} mm; "
      f"joint: stem and short bar each cut to {THICK / 2 - 0.05:.2f} mm, {PLAY:.2f} mm play each side")

# each piece lying the way it prints: the short bar front face down, so that its cut faces up
for obj in (yen, top, short):
    bpy.ops.object.select_all(action='DESELECT')
    copy = obj.copy()
    copy.data = obj.data.copy()
    scene.collection.objects.link(copy)
    if obj is short:
        for v in copy.data.vertices:
            v.co.y, v.co.z = 2 * SHORT_BAR[0] * SIZE - v.co.y, THICK - v.co.z
    copy.select_set(True)
    bpy.context.view_layer.objects.active = copy
    bpy.ops.wm.stl_export(filepath=os.path.join(HERE, f"kanji_{obj.name}.stl"), export_selected_objects=True)
    mesh = copy.data
    bpy.data.objects.remove(copy)
    bpy.data.meshes.remove(mesh)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "kanji.blend"))
