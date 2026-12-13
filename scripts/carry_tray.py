"""Carrying tray with two handles for the assembled scene printed at 85 % (tray_85).

Run headless:
    blender -b -P carry_tray.py
Writes carry_tray.blend and carry_tray.stl. All dimensions are millimetres.

The scene's ground plate drops into the tray's pocket. The two short ends are raised into
handles with a hand hole each; the long sides are low, and rise toward the ends to brace the
handles. It prints as it stands, flat on its floor, without supports: the hand holes have
sloped upper corners and a short level top that is bridged.
"""

import os

import bmesh
import bpy

# ----------------------------------------------------------------- parameters
SCENE_SCALE = float(os.environ.get("CARRY_SCALE", 0.85))   # the scale the scene is printed at
PLATE = (248.5, 177.5)   # the scene's ground plate at full size (length, width)
PLAY = 1.0               # room around the ground plate on each side
FLOOR = 1.6              # floor thickness
SIDE_T = 2.4             # thickness of the long side walls
SIDE_H = float(os.environ.get("CARRY_SIDE", 14.0))   # their height above the floor (the 85 % ground plate is 17 mm thick)
END_T = 5.0              # thickness of the two end walls, which are the handles
END_H = 66.0             # their height above the floor
HOLE_W = 92.0            # hand hole: width,
HOLE_Z = 28.0            # height of its lower edge above the floor,
HOLE_H = 28.0            # its height,
HOLE_SLOPE = 18.0        # and the size of its sloped upper corners (the level top left between them is bridged)
PETG_DENSITY = 1.27

HERE = os.path.dirname(os.path.abspath(__file__))
inner_x = PLATE[0] * SCENE_SCALE + 2 * PLAY
inner_y = PLATE[1] * SCENE_SCALE + 2 * PLAY
X, Y = inner_x + 2 * END_T, inner_y + 2 * SIDE_T
top = FLOOR + END_H

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'


def prism(outline, axis, lo, hi):
    """Block over a flat outline, pushed along one axis from lo to hi.
    axis 'z': outline is (x, y); 'y': outline is (x, z); 'x': outline is (y, z)."""
    place = {'z': lambda a, b, c: (a, b, c), 'y': lambda a, b, c: (a, c, b), 'x': lambda a, b, c: (c, a, b)}[axis]
    n = len(outline)
    verts = [place(a, b, lo) for a, b in outline] + [place(a, b, hi) for a, b in outline]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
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


def rect(a0, a1, b0, b1):
    return [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]


tray = prism(rect(-X / 2, X / 2, -Y / 2, Y / 2), 'z', 0.0, FLOOR)
# long sides: as high as the ends, or low in the middle and rising at 45 degrees to the ends
low, run = FLOOR + SIDE_H, END_H - SIDE_H
if run > 0.01:
    side = [(-X / 2, 0.0), (X / 2, 0.0), (X / 2, top), (X / 2 - END_T, top), (X / 2 - END_T - run, low),
            (-X / 2 + END_T + run, low), (-X / 2 + END_T, top), (-X / 2, top)]
else:
    side = rect(-X / 2, X / 2, 0.0, top)
for y0 in (-Y / 2, Y / 2 - SIDE_T):
    combine(tray, prism(side, 'y', y0, y0 + SIDE_T), 'UNION')
# ends: full-height walls with a hand hole
z0 = FLOOR + HOLE_Z
hole = [(-HOLE_W / 2, z0), (HOLE_W / 2, z0), (HOLE_W / 2, z0 + HOLE_H - HOLE_SLOPE), (HOLE_W / 2 - HOLE_SLOPE, z0 + HOLE_H),
        (-HOLE_W / 2 + HOLE_SLOPE, z0 + HOLE_H), (-HOLE_W / 2, z0 + HOLE_H - HOLE_SLOPE)]
for x0 in (-X / 2, X / 2 - END_T):
    combine(tray, prism(rect(-Y / 2, Y / 2, 0.0, top), 'x', x0, x0 + END_T), 'UNION')
    combine(tray, prism(hole, 'x', x0 - 1.0, x0 + END_T + 1.0), 'DIFFERENCE')
tray.name = tray.data.name = "carry_tray"

bm = bmesh.new()
bm.from_mesh(tray.data)
bmesh.ops.triangulate(bm, faces=bm.faces)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bad = sum(1 for e in bm.edges if not e.is_manifold)
volume = bm.calc_volume()
bm.to_mesh(tray.data)
bm.free()
tray["floor"] = FLOOR
tray["scale"] = SCENE_SCALE

mat = bpy.data.materials.new("carry_tray")
mat.diffuse_color = (0.30, 0.33, 0.38, 1.0)
mat.roughness = 0.7
tray.data.materials.append(mat)

print(f"REPORT carrying tray for the scene at {SCENE_SCALE:g}: outside {X:.1f} x {Y:.1f} x {top:.1f} mm, "
      f"pocket {inner_x:.1f} x {inner_y:.1f} mm for a ground plate of {PLATE[0] * SCENE_SCALE:.1f} x {PLATE[1] * SCENE_SCALE:.1f} mm")
print(f"REPORT hand holes {HOLE_W:.0f} x {HOLE_H:.0f} mm, lower edge {HOLE_Z:.0f} mm above the floor, bar above them "
      f"{END_H - HOLE_Z - HOLE_H:.0f} mm high and {END_T:.0f} mm thick, level top to bridge {HOLE_W - 2 * HOLE_SLOPE:.0f} mm; "
      f"hands {X - END_T:.0f} mm apart")
print(f"REPORT {volume / 1000:.1f} cm3, PETG {volume / 1000 * PETG_DENSITY:.0f} g solid, non-manifold edges {bad}")

bpy.ops.object.select_all(action='DESELECT')
tray.select_set(True)
bpy.context.view_layer.objects.active = tray
bpy.ops.wm.stl_export(filepath=os.path.join(HERE, "carry_tray.stl"), export_selected_objects=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "carry_tray.blend"))
