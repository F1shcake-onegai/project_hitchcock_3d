"""A plain ladder, as wide as the figure, long enough to stand on the table at the bottom of
the hole in the ground plate, lean on the hole's edge and reach well above the figure.

Run headless:
    blender -b -P ladder.py
Writes ladder.blend and ladder.stl. All dimensions are millimetres.

The ladder lies on its back, the way it prints: x across, y from the foot (0) to the top,
z from the back face (0, on the print bed) to the front face. The back face is the one that
leans on the edge of the hole. The rungs are flush with the back face, so nothing has to be
bridged or supported in the print.
"""

import math
import os

import bmesh
import bpy

# ----------------------------------------------------------------- parameters
ANGLE = 70.0          # how steeply it leans, degrees from the ground; the feet are cut to stand flat at this angle
RAIL_X = 15.0         # each rail's centre line, from the middle (the figure's hands are 30 mm apart)
RAIL_W = 2.8          # rail width
RAIL_D = 3.6          # rail depth, back to front
RUNG_W = 2.4          # rung size along the ladder
RUNG_T = 2.4          # rung thickness, from the back face
RUNG_STEP = 16.0      # from one rung to the next
RUNG_FIRST = float(os.environ.get("LADDER_RUNG_FIRST", 33.9))   # first rung, from the foot: clear of the hole edge, and the hands fall between rungs
HOLE_DEPTH = 20.0     # the ground plate's thickness: the foot stands this far below the plate's top
ABOVE_GROUND = 135.0  # length that sticks out above the plate's top
PETG_DENSITY = 1.27

HERE = os.path.dirname(os.path.abspath(__file__))
slope = math.radians(ANGLE)
GROUND = HOLE_DEPTH / math.sin(slope)      # where the back face passes the plate's top, from the foot
LENGTH = GROUND + ABOVE_GROUND

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'


def box(name, x0, x1, y0, y1, z0, z1, y0_front=None):
    """Box; y0_front moves the foot end of its front face, for the slanted cut of a rail's foot."""
    yf = y0 if y0_front is None else y0_front
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, yf, z1), (x1, yf, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj


def join(base, other):
    mod = base.modifiers.new("join", 'BOOLEAN')
    mod.solver = 'EXACT'
    mod.operation = 'UNION'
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


# The foot of each rail is cut level with the table: its front face reaches further down.
foot_front = -RAIL_D / math.tan(slope)
ladder = box("ladder", RAIL_X - RAIL_W / 2, RAIL_X + RAIL_W / 2, 0.0, LENGTH, 0.0, RAIL_D, foot_front)
join(ladder, box("rail", -RAIL_X - RAIL_W / 2, -RAIL_X + RAIL_W / 2, 0.0, LENGTH, 0.0, RAIL_D, foot_front))
rungs = []
y = RUNG_FIRST
while y <= LENGTH - 6.0:
    rungs.append(y)
    join(ladder, box("rung", -RAIL_X, RAIL_X, y - RUNG_W / 2, y + RUNG_W / 2, 0.0, RUNG_T))
    y += RUNG_STEP

bm = bmesh.new()
bm.from_mesh(ladder.data)
bmesh.ops.triangulate(bm, faces=bm.faces)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bad = sum(1 for e in bm.edges if not e.is_manifold)
volume = bm.calc_volume()
bm.to_mesh(ladder.data)
bm.free()

# what the figure and the scene need to know about it
ladder["angle"] = ANGLE
ladder["rail_x"] = RAIL_X
ladder["rail_w"] = RAIL_W
ladder["rail_d"] = RAIL_D
ladder["ground"] = GROUND
ladder["length"] = LENGTH
ladder["rungs"] = rungs
ladder["rung_w"] = RUNG_W

mat = bpy.data.materials.new("ladder")
mat.diffuse_color = (0.55, 0.38, 0.22, 1.0)
mat.roughness = 0.75
ladder.data.materials.append(mat)

print(f"REPORT ladder: {2 * RAIL_X + RAIL_W:.1f} mm wide, {LENGTH:.1f} mm long, {RAIL_D:.1f} mm deep, "
      f"{len(rungs)} rungs every {RUNG_STEP:.0f} mm, first at {RUNG_FIRST:.1f} mm from the foot")
print(f"REPORT leaning at {ANGLE:.0f} degrees: {GROUND:.1f} mm of it is below the plate's top, "
      f"top end {ABOVE_GROUND * math.sin(slope):.0f} mm above the plate")
print(f"REPORT {volume / 1000:.1f} cm3, PETG {volume / 1000 * PETG_DENSITY:.1f} g solid, non-manifold edges {bad}")

bpy.ops.object.select_all(action='DESELECT')
ladder.select_set(True)
bpy.context.view_layer.objects.active = ladder
bpy.ops.wm.stl_export(filepath=os.path.join(HERE, "ladder.stl"), export_selected_objects=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "ladder.blend"))
