"""Leaning, half-collapsed bookshelf: three boards, two uprights, no top, no books.

Run headless:
    blender -b -P bookshelf.py
Writes bookshelf.blend and bookshelf.stl next to this file.
For a smaller copy:  SHELF_SCALE=0.75 blender -b -P bookshelf.py  (writes bookshelf_75.*)
All dimensions are millimetres. x = along the shelf (right is +x), z = up,
y = depth (front face at y = 0, back at y = DEPTH).

Every piece is a flat outline in the front view pushed straight back to the rear
face, so the model prints lying on its back without supports and is one fused solid.
"""

import math
import os
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

# ----------------------------------------------------------------- parameters
WIDTH = 132.0            # bottom board; with the lean the whole shelf is about 160 wide
DEPTH = 40.0
T = 5.0                  # board thickness
TIER = 38.0              # clear height of one tier
LEAN_LEFT = 10.0         # lean of the left upright, degrees to the right
LEAN_RIGHT = (10.0, 24.0)  # right upright: below and above its half-broken kink
SCALE = float(os.environ.get("SHELF_SCALE", 1.0))   # 0.75 makes the whole shelf 75 % size
# Everything above is the full-size shelf; the finished model is shrunk by SCALE.
# The two splinter thicknesses are what comes out after shrinking, so they stay printable.
TIP = 1.2 / SCALE        # thinnest any splinter gets (3 lines of a 0.4 mm nozzle)
ROOT = 1.8 / SCALE       # thickness of a splinter where it leaves the board
SEED = 4
PETG_DENSITY = 1.27

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(int(os.environ.get("SHELF_SEED", SEED)))


# -------------------------------------------------------------------- helpers
def new_object(name, verts, faces, collection):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def slab(name, outline, y0, y1, collection):
    """Front-view outline [(x, z), ...] pushed back from y0 to y1."""
    n = len(outline)
    verts = [(x, y0, z) for x, z in outline] + [(x, y1, z) for x, z in outline]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return new_object(name, verts, faces, collection)


def boolean(base, operand, operation):
    mod = base.modifiers.new("bool", 'BOOLEAN')
    mod.solver = 'EXACT'
    mod.operation = operation
    mod.operand_type = 'COLLECTION'
    mod.collection = operand
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    result = bpy.data.meshes.new_from_object(base.evaluated_get(deps))
    base.modifiers.remove(mod)
    old = base.data
    base.data = result
    bpy.data.meshes.remove(old)


def new_collection(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def drop_collection(col):
    for obj in list(col.objects):
        mesh = obj.data
        bpy.data.objects.remove(obj)
        bpy.data.meshes.remove(mesh)
    bpy.data.collections.remove(col)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'
parts = new_collection("parts")       # everything here is fused into one solid
cuts = new_collection("cuts")         # cracks, cut out of the surface afterwards


# --------------------------------------------------------------------- boards
def ragged(longest, split=0.0):
    """Broken end of a board: low points across the thickness, and a spike between each pair.

    Returns (valleys, spikes, longest). Heights are along the board, measured from its nominal end.
    `split` makes one valley run that far back into the board, as a crack along the grain.
    """
    n = 3 if T * SCALE >= 4.5 else 2               # fewer, wider spikes on thinner boards
    edges = [-T / 2 + T * i / n + (rng.uniform(-0.25, 0.25) if 0 < i < n else 0.0) for i in range(n + 1)]
    valleys = [(t, -rng.uniform(0.0, 2.5)) for t in edges]
    if split:
        k = rng.randrange(1, n)
        valleys[k] = (edges[k], -split)
    tall = rng.randrange(n)
    spikes = []
    for i in range(n):
        mid = (edges[i] + edges[i + 1]) / 2 + rng.uniform(-0.3, 0.3)
        height = max(2.0, longest * (rng.uniform(0.75, 1.0) if i == tall else rng.uniform(0.15, 0.6)))
        spikes.append((mid, height))
    return valleys, spikes, longest


def sliver(root, tip):
    """Outline of a splinter: a bar from inside the board out to a blunt tip."""
    along = (tip - root).normalized()
    across = Vector((-along.y, along.x))
    back = root - along * 1.5
    return [tuple(back - across * ROOT / 2), tuple(back + across * ROOT / 2),
            tuple(tip + across * TIP / 2), tuple(tip - across * TIP / 2)]


class Board:
    """A board seen from the front: centre line from `start`, at `angle`, `length` long."""

    def __init__(self, name, start, angle, length, front=0.0, end=None, begin=None):
        self.name, self.start, self.length, self.front = name, Vector(start), length, front
        a = math.radians(angle)
        self.axis = Vector((math.cos(a), math.sin(a)))
        self.normal = Vector((-self.axis.y, self.axis.x))
        outline = []
        if begin:                                  # ragged near end
            outline += self.teeth(begin, 0.0, -1.0)[::-1]
        else:
            outline += [self.at(0.0, T / 2), self.at(0.0, -T / 2)]
        if end:                                    # ragged far end
            outline += self.teeth(end, length, 1.0)
        else:
            outline += [self.at(length, -T / 2), self.at(length, T / 2)]
        slab(name, outline, front, DEPTH, parts)
        for base, sign, profile in ((0.0, -1.0, begin), (length, 1.0, end)):
            if profile:                            # a couple of loose splinters, set back from the front
                for _ in range(2):
                    t = rng.uniform(-T / 2 + 1.3, T / 2 - 1.3)
                    root = Vector(self.at(base - sign * 4.0, t))
                    tip = Vector(self.at(base + sign * rng.uniform(5.0, 0.8 * profile[2]),
                                         t + rng.uniform(-1.5, 1.5)))
                    slab(f"{name}_splinter", sliver(root, tip), front + rng.uniform(4.0, 22.0), DEPTH, parts)

    def at(self, s, t):
        p = self.start + self.axis * s + self.normal * t
        return (p.x, p.y)

    def teeth(self, profile, base, sign):
        """Outline of a broken end, across the thickness: valley, blunt spike, valley, ..."""
        valleys, spikes, _ = profile
        pts = []
        for i, (mid, height) in enumerate(spikes):
            (t0, v0), (t1, _) = valleys[i], valleys[i + 1]
            mid = min(max(mid, t0 + TIP / 2 + 0.05), t1 - TIP / 2 - 0.05)
            slant = rng.uniform(-1.5, 1.5)         # blunt, chisel-cut tip instead of a point
            pts += [self.at(base + sign * v0, t0),
                    self.at(base + sign * (height + min(slant, 0.0)), mid - TIP / 2),
                    self.at(base + sign * (height - max(slant, 0.0)), mid + TIP / 2)]
        pts.append(self.at(base + sign * valleys[-1][1], valleys[-1][0]))
        return pts

    def crack_front(self, s0, s1, side=None):
        """Crack along the grain on the front edge of the board."""
        t = rng.uniform(-T / 2 + 1.2, T / 2 - 1.2) if side is None else side
        upper, lower = [], []
        steps = max(4, int((s1 - s0) / 5))
        for j in range(steps + 1):
            f = j / steps
            t = min(max(t + rng.uniform(-0.45, 0.45), -T / 2 + 0.9), T / 2 - 0.9)
            half = 0.12 + 0.5 * math.sin(math.pi * f) ** 0.6
            upper.append(self.at(s0 + (s1 - s0) * f, t + half))
            lower.append(self.at(s0 + (s1 - s0) * f, t - half))
        slab("crack", upper + lower[::-1], self.front - 1.0, self.front + 1.4, cuts)

    def crack_face(self, s0, s1, side):
        """Crack along the grain on a broad face (side = +1 or -1), as a V groove."""
        y = rng.uniform(self.front + 6.0, DEPTH - 6.0)
        steps = max(4, int((s1 - s0) / 5))
        verts = []
        for j in range(steps + 1):
            f = j / steps
            y = min(max(y + rng.uniform(-1.0, 1.0), self.front + 3.0), DEPTH - 3.0)
            size = 0.15 + 0.85 * math.sin(math.pi * f) ** 0.6
            s = s0 + (s1 - s0) * f
            outside = self.at(s, side * (T / 2 + 0.4))
            inside = self.at(s, side * (T / 2 - 1.3 * size))
            verts += [(outside[0], y - 0.9 * size, outside[1]), (outside[0], y + 0.9 * size, outside[1]),
                      (inside[0], y, inside[1])]
        faces = [(0, 1, 2), (3 * steps, 3 * steps + 1, 3 * steps + 2)]
        for j in range(steps):
            a, b = 3 * j, 3 * j + 3
            faces += [(a, a + 1, b + 1, b), (a + 1, a + 2, b + 2, b + 1), (a + 2, a, b, b + 2)]
        new_object("groove", verts, faces, cuts)

    def peel(self, s0, side, direction=1.0):
        """Slivers lifting off a broad face: a few side by side, each its own length."""
        for _ in range(rng.randint(2, 3)):
            length, lift = rng.uniform(9.0, 20.0), rng.uniform(2.5, 6.0)
            root = Vector(self.at(s0 + rng.uniform(-2.0, 2.0), side * (T / 2 - max(1.0, ROOT / 2 + 0.1))))
            tip = Vector(self.at(s0 + length * direction, side * (T / 2 + lift)))
            slab(f"{self.name}_peel", sliver(root, tip), self.front + rng.uniform(0.0, 24.0), DEPTH, parts)


# ---------------------------------------------------------------------- frame
def lean_x(base_x, lean, z):
    return base_x + (z - 1.0) * math.tan(math.radians(lean))


LEFT_X, RIGHT_X = 7.0, WIDTH - 7.0
KINK = 64.0                                        # distance up the right upright
kink_pt = Vector((RIGHT_X, 1.0)) + Vector((math.sin(math.radians(LEAN_RIGHT[0])),
                                           math.cos(math.radians(LEAN_RIGHT[0])))) * KINK


def left_x(z):
    return lean_x(LEFT_X, LEAN_LEFT, z)


def right_x(z):
    if z <= kink_pt.y:
        return lean_x(RIGHT_X, LEAN_RIGHT[0], z)
    return kink_pt.x + (z - kink_pt.y) * math.tan(math.radians(LEAN_RIGHT[1]))


# bottom board: flat on the ground, split at its left end
base = Board("base", (WIDTH, T / 2), 180.0, WIDTH, end=ragged(3.0, split=26.0))
base.crack_front(20.0, 70.0)
base.crack_face(50.0, 115.0, -1)

# left upright: leans right, top snapped off into splinters
left = Board("left", (LEFT_X, 1.0), 90.0 - LEAN_LEFT, 3 * (TIER + T) - 8.0, end=ragged(20.0, split=24.0))
left.peel(62.0, 1)
left.peel(100.0, -1)
left.crack_front(12.0, 60.0)
left.crack_front(70.0, 105.0)
left.crack_face(30.0, 95.0, -1)

# right upright: half broken at the kink, the part above leans further over
lower = Board("right_lower", (RIGHT_X, 1.0), 90.0 - LEAN_RIGHT[0], KINK)
upper_axis = Vector((math.sin(math.radians(LEAN_RIGHT[1])), math.cos(math.radians(LEAN_RIGHT[1]))))
upper = Board("right_upper", kink_pt - upper_axis * 2.0, 90.0 - LEAN_RIGHT[1], 46.0, front=1.5,
              end=ragged(15.0, split=12.0))
lower.crack_front(8.0, 50.0)
lower.crack_face(15.0, 55.0, -1)
upper.crack_front(8.0, 38.0)
# the break opens on the left (stretched) side: a notch, with splinters standing out of it
notch = [lower.at(KINK - 4.5, T / 2 + 0.5), lower.at(KINK - 0.6, T / 2 - 2.4), upper.at(6.0, T / 2 + 0.5)]
slab("kink_notch", notch, -1.0, DEPTH + 1.0, cuts)
for _ in range(3):
    root = KINK - rng.uniform(5.0, 11.0)
    tilt = math.radians(90.0 - LEAN_RIGHT[0] + rng.uniform(10.0, 30.0))
    reach = rng.uniform(9.0, 17.0)
    start = Vector(lower.at(root, T / 2 - max(1.2, ROOT / 2 + 0.1)))
    tip = start + Vector((math.cos(tilt), math.sin(tilt))) * reach
    slab("kink_splinter", sliver(start, tip), rng.choice((0.0, rng.uniform(4.0, 20.0))), DEPTH, parts)

# lower shelf: still joined at both ends, but its left end has slipped down
a_left, a_right = T + TIER + T / 2 - 8.0, T + TIER + T / 2
p, q = Vector((left_x(a_left), a_left)), Vector((right_x(a_right), a_right))
shelf_a_angle = math.degrees(math.atan2(q.y - p.y, q.x - p.x))
shelf_a = Board("shelf_a", p, shelf_a_angle, (q - p).length, front=2.0)
shelf_a.crack_front(15.0, 70.0)
shelf_a.crack_face(50.0, 105.0, 1)
shelf_a.peel(92.0, 1, -1.0)
lower.peel(28.0, 1)
base.peel(48.0, -1, -1.0)


def shelf_a_top(x):
    return p.y + (x - p.x) * math.tan(math.radians(shelf_a_angle)) + T / 2 / math.cos(math.radians(shelf_a_angle))


# upper shelf: snapped in two. The left half hangs from the left upright and its
# broken end rests on the shelf below, so it props the frame like a strut.
b_z = a_right + TIER + T
b_left = Vector((left_x(b_z), b_z))
HALF = 66.0
lo, hi = 5.0, 60.0
for _ in range(40):                                # find the droop that lands it on the shelf
    droop = (lo + hi) / 2
    d = math.radians(-droop)
    corner = b_left + Vector((math.cos(d), math.sin(d))) * HALF - Vector((-math.sin(d), math.cos(d))) * T / 2
    if corner.y > shelf_a_top(corner.x) - 1.0:
        lo = droop
    else:
        hi = droop
half_l = Board("shelf_b_left", b_left, -droop, HALF, front=3.0, end=ragged(6.0))
half_l.crack_front(10.0, 50.0)
half_l.crack_face(8.0, 45.0, 1)

# the right half sags from the right upright, its broken end in the air
half_r = Board("shelf_b_right", (right_x(b_z), b_z), 194.0, 50.0, front=1.0, end=ragged(19.0, split=20.0))
half_r.peel(30.0, -1)
half_r.crack_front(6.0, 40.0)

# ----------------------------------------------------------------------- fuse
objs = list(parts.objects)
shelf = objs[0]
parts.objects.unlink(shelf)
scene.collection.objects.link(shelf)
shelf.name = "bookshelf"
boolean(shelf, parts, 'UNION')
drop_collection(parts)
boolean(shelf, cuts, 'DIFFERENCE')
drop_collection(cuts)

shelf.data.transform(Matrix.Scale(SCALE, 4))

bm = bmesh.new()
bm.from_mesh(shelf.data)
bad_edges = sum(1 for e in bm.edges if not e.is_manifold)
volume = bm.calc_volume()
lo_v = Vector((min(v.co.x for v in bm.verts), min(v.co.y for v in bm.verts), min(v.co.z for v in bm.verts)))
hi_v = Vector((max(v.co.x for v in bm.verts), max(v.co.y for v in bm.verts), max(v.co.z for v in bm.verts)))
bm.free()
size = hi_v - lo_v
print(f"REPORT size: {size.x:.1f} wide x {size.y:.1f} deep x {size.z:.1f} high, droop of broken shelf {droop:.1f} deg")
print(f"REPORT non-manifold edges: {bad_edges}"
      + ("  <-- mesh is not watertight with this SEED, pick another one" if bad_edges else ""))
print(f"REPORT volume: {volume / 1000:.1f} cm3, solid PETG mass {volume / 1000 * PETG_DENSITY:.0f} g")

mat = bpy.data.materials.new("wood")
mat.diffuse_color = (0.55, 0.38, 0.22, 1.0)
mat.roughness = 0.8
shelf.data.materials.append(mat)

default_name = "bookshelf" if SCALE == 1.0 else f"bookshelf_{round(SCALE * 100)}"
out_name = os.environ.get("SHELF_OUT", os.path.join(HERE, default_name))
bpy.context.view_layer.objects.active = shelf
shelf.select_set(True)
bpy.ops.wm.stl_export(filepath=out_name + ".stl", export_selected_objects=True)
bpy.ops.wm.save_as_mainfile(filepath=out_name + ".blend")
