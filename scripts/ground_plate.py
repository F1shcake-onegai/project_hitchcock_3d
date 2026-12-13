"""Ground plate, 11-inch iPad footprint, suspended-ceiling tile style, torn crater.

Run headless:
    blender -b -P ground_plate.py
Writes ground_plate.blend and ground_plate.stl next to this file.
All dimensions are millimetres (1 Blender unit = 1 mm).
"""

import math
import os
import random

import bmesh
import bpy
from mathutils import Vector

# ----------------------------------------------------------------- parameters
L, W = 248.5, 177.5      # footprint: 7 x 5 square tiles of 35.5 mm
H = 20.0                 # total thickness (top of grid bars to table)
NX, NY = 7, 5
PITCH = 35.5
BAR = 2.0                # width of grid bars; they continue down as ribs
SKIN = 2.4               # minimum tile thickness
HOLE_SKIN = 4.0          # thickness of a tile that has a piece missing
RECESS = 0.4             # intact tiles sit this far below the bar tops

N_DROPPED = 6            # whole tiles that slipped down on one side
N_BROKEN_DROPPED = 4     # cracked tiles, broken piece hangs lower
N_BROKEN_MISSING = 3     # cracked tiles, broken piece gone (frame visible)
DROP_RANGE = (1.0, 6.0)  # how far the low side of a fallen tile/piece drops

CRATER_D = 90.0
FLAP_T = 1.6             # thickness of the torn flaps
RING = (6.0, 8.0)        # hidden wall under the skin, this far outside the hole
RIB_T = 1.6              # buttress rib behind each flap

SEED = 6
PETG_DENSITY = 1.27      # g/cm3

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(int(os.environ.get("PLATE_SEED", SEED)))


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


def prism(name, poly, z0, z1, collection):
    """Vertical prism over a 2D polygon. z0/z1 are numbers or functions of (x, y)."""
    f0 = z0 if callable(z0) else (lambda x, y: z0)
    f1 = z1 if callable(z1) else (lambda x, y: z1)
    poly = [tuple(p) for p in poly]
    n = len(poly)
    verts = [(x, y, f0(x, y)) for x, y in poly] + [(x, y, f1(x, y)) for x, y in poly]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return new_object(name, verts, faces, collection)


def rect(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def area(poly):
    return 0.5 * sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1]))


def boolean(base, operand, operation):
    """Apply one exact boolean. operand is an object or a collection."""
    mod = base.modifiers.new("bool", 'BOOLEAN')
    mod.solver = 'EXACT'
    mod.operation = operation
    if isinstance(operand, bpy.types.Collection):
        mod.operand_type = 'COLLECTION'
        mod.collection = operand
    else:
        mod.operand_type = 'OBJECT'
        mod.object = operand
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


# ---------------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'
scratch = scene.collection

model_col = new_collection("model")
plate = prism("ground_plate", rect(-L / 2, L / 2, -W / 2, W / 2), -H, 0.0, model_col)


# ---------------------------------------------------------------------- tiles
def openings(n, size):
    """Clear spans between the bars along one axis."""
    spans = []
    for i in range(n):
        lo = -size / 2 + i * PITCH
        hi = lo + PITCH
        lo = lo + BAR if i == 0 else lo + BAR / 2
        hi = hi - BAR if i == n - 1 else hi - BAR / 2
        spans.append((lo, hi))
    return spans


def plane_through(points, high, slope_dir, slope):
    """Plane that falls along slope_dir, shifted so its highest point is `high`."""
    def raw(x, y):
        return -slope * (x * slope_dir[0] + y * slope_dir[1])
    shift = high - max(raw(x, y) for x, y in points)
    return lambda x, y: raw(x, y) + shift


def crack(x0, x1, y0, y1):
    """Split a cell in two along a jagged line. Returns the two pieces (small first)."""
    def edge_point(t):
        t %= 4
        k, f = int(t), t - int(t)
        corners = rect(x0, x1, y0, y1)
        p, q = corners[k], corners[(k + 1) % 4]
        return (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)

    k = rng.randrange(4)
    if rng.random() < 0.6:                       # break a corner off
        t0 = k + 1 - rng.uniform(0.35, 0.85)
        t1 = k + 1 + rng.uniform(0.35, 0.85)
    else:                                        # break straight across
        t0 = k + rng.uniform(0.25, 0.75)
        t1 = k + 2 + rng.uniform(0.25, 0.75)
    t0, t1 = sorted((t0 % 4, t1 % 4))
    start, end = Vector(edge_point(t0)), Vector(edge_point(t1))
    d = end - start
    side = Vector((-d.y, d.x)).normalized()
    amp = min(2.2, 0.09 * d.length)
    inner = []
    for f in (0.18, 0.36, 0.52, 0.7, 0.86):
        p = start + d * (f + rng.uniform(-0.05, 0.05)) + side * rng.uniform(-amp, amp)
        inner.append((min(max(p.x, x0 + 1.5), x1 - 1.5), min(max(p.y, y0 + 1.5), y1 - 1.5)))
    corners = rect(x0, x1, y0, y1)
    line = [tuple(start)] + inner + [tuple(end)]
    piece_a = line + [corners[m % 4] for m in range(int(t1) + 1, int(t0) + 5)]
    piece_b = line[::-1] + [corners[m % 4] for m in range(int(t0) + 1, int(t1) + 1)]
    return sorted((piece_a, piece_b), key=lambda p: abs(area(p)))


xs, ys = openings(NX, L), openings(NY, W)
centre_block = {(i, j) for i in (2, 3, 4) for j in (1, 2, 3)}   # crater zone
outer = [(i, j) for i in range(NX) for j in range(NY) if (i, j) not in centre_block]
rng.shuffle(outer)
state = {}
for kind, count in (("dropped", N_DROPPED), ("broken_dropped", N_BROKEN_DROPPED),
                    ("broken_missing", N_BROKEN_MISSING)):
    for _ in range(count):
        state[outer.pop()] = kind

cutters = new_collection("cutters")
normal_top = -RECESS
for i, (x0, x1) in enumerate(xs):
    for j, (y0, y1) in enumerate(ys):
        cell = rect(x0, x1, y0, y1)
        kind = state.get((i, j), "intact")
        pieces = []                              # (outline, top surface or None if missing)
        thickness = SKIN
        if kind == "intact":
            pieces.append((cell, lambda x, y: normal_top))
        elif kind == "dropped":
            ang = rng.choice((0, 1, 2, 3)) * math.pi / 2 + rng.uniform(-0.25, 0.25)
            fall = rng.triangular(DROP_RANGE[0], DROP_RANGE[1], 2.5)
            pieces.append((cell, plane_through(cell, normal_top - rng.uniform(0.2, 0.8),
                                               (math.cos(ang), math.sin(ang)), fall / PITCH)))
        else:
            small, large = crack(x0, x1, y0, y1)
            fallen, kept = (small, large) if rng.random() < 0.7 else (large, small)
            pieces.append((kept, lambda x, y: normal_top))
            if kind == "broken_dropped":
                ang = rng.uniform(0, 2 * math.pi)
                fall = rng.triangular(DROP_RANGE[0], DROP_RANGE[1], 3.0)
                pieces.append((fallen, plane_through(fallen, normal_top - rng.uniform(0.8, 2.0),
                                                     (math.cos(ang), math.sin(ang)), fall / PITCH)))
            else:
                pieces.append((fallen, None))
                thickness = HOLE_SKIN
        lowest = min(top(x, y) for outline, top in pieces if top for x, y in outline)
        for n, (outline, top) in enumerate(pieces):
            prism(f"top_{i}_{j}_{n}", outline, top if top else -H - 1.0, 1.0, cutters)
        prism(f"bot_{i}_{j}", cell, -H - 1.0, lowest - thickness, cutters)


# --------------------------------------------------------------------- crater
def offset_rounded(poly, dist, arc_steps=5):
    """Grow a convex counter-clockwise polygon by dist, with rounded corners."""
    n, out = len(poly), []
    for k in range(n):
        prev_dir = (poly[k] - poly[k - 1]).normalized()
        next_dir = (poly[(k + 1) % n] - poly[k]).normalized()
        a0 = math.atan2(-prev_dir.x, prev_dir.y)          # outward normal of each edge
        a1 = math.atan2(-next_dir.x, next_dir.y)
        a1 = a0 + max(0.0, (a1 - a0 + math.pi) % (2 * math.pi) - math.pi)
        for m in range(arc_steps + 1):
            a = a0 + (a1 - a0) * m / arc_steps
            out.append(poly[k] + Vector((math.cos(a), math.sin(a))) * dist)
    return out


R = CRATER_D / 2 - 1.0


def convex_hull(points):
    """Counter-clockwise convex hull."""
    pts = sorted(points, key=lambda p: (p.x, p.y))

    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and (out[-1] - out[-2]).cross(p - out[-1]) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(pts) + half(pts[::-1])


def edge_distance(p, a, b):
    d = (b - a).normalized()
    return abs((p - a).cross(d))


# The outline is the hull of scattered points, squashed along one axis, so it is a
# lopsided polygon with sides of very different length rather than a circle.
while True:
    long_axis = rng.uniform(0, math.pi)
    squash = rng.uniform(0.1, 0.35)
    count = rng.randint(7, 10)
    start = rng.uniform(0, 2 * math.pi)
    cloud = []
    for m in range(count):
        a = start + 2 * math.pi * (m + rng.uniform(-0.4, 0.4)) / count
        r = rng.uniform(0.55, 1.0) * R * (1 - squash * math.sin(a - long_axis) ** 2)
        cloud.append(Vector((r * math.cos(a), r * math.sin(a))))
    cloud.append(Vector((R * math.cos(long_axis), R * math.sin(long_axis))))   # 90 mm long way
    a = long_axis + math.pi + rng.uniform(-0.35, 0.35)
    cloud.append(Vector((math.cos(a), math.sin(a))) * R * rng.uniform(0.9, 1.0))
    corners = convex_hull(cloud)
    corners = [v for k, v in enumerate(corners) if (v - corners[k - 1]).length > 9.0]
    if len(corners) < 4:
        continue
    centroid = sum(corners, Vector((0.0, 0.0))) / len(corners)
    hit_angle = rng.uniform(0, 2 * math.pi)
    hit = centroid + Vector((math.cos(hit_angle), math.sin(hit_angle))) * rng.uniform(2.0, 8.0)
    sides = [(corners[k], corners[(k + 1) % len(corners)]) for k in range(len(corners))]
    if all((b - a).cross(hit - a) > 0 and edge_distance(hit, a, b) > 13.0 for a, b in sides):
        break

rim, is_corner = [], []          # long sides get an extra tear partway along
for a, b in sides:
    rim.append(a)
    is_corner.append(True)
    length = (b - a).length
    cuts = [] if length < 36 else [rng.uniform(0.35, 0.65)] if length < 60 else \
        [rng.uniform(0.25, 0.4), rng.uniform(0.6, 0.75)]
    for f in cuts:
        rim.append(a + (b - a) * f)
        is_corner.append(False)
n_flaps = len(rim)


tears = []                       # ragged line from each rim corner to the hit point
for v in rim:
    d = hit - v
    side = Vector((-d.y, d.x)).normalized()
    steps = max(4, int(d.length / 3.5))
    pts, wander = [v], 0.0
    for m in range(1, steps):
        wander = 0.55 * wander + rng.uniform(-1.3, 1.3)
        remaining = d.length * (1 - m / steps)
        pts.append(v + d * (m / steps + rng.uniform(-0.03, 0.03))
                   + side * wander * min(1.0, m / 2, remaining / 9.0))
    pts.append(hit)
    tears.append(pts)

skin_under = normal_top - SKIN

# rips: some tears run on past the hole as a thin slit in the surface
n_rips = 0
for k, v in enumerate(rim):
    if not is_corner[k] or rng.random() > 0.55:
        continue
    ang = math.atan2(v.y - hit.y, v.x - hit.x) + rng.uniform(-0.35, 0.35)
    length = rng.uniform(7.0, 22.0)
    while (v + Vector((math.cos(ang), math.sin(ang))) * length).length > 50.0:
        length -= 1.0
    if length < 5.0:
        continue
    along = Vector((math.cos(ang), math.sin(ang)))
    across = Vector((-along.y, along.x))
    left, right = [], []
    for m in range(6):
        t = m / 5
        mid = v + along * (length * t - 1.0) + across * (rng.uniform(-0.9, 0.9) if 0 < m < 5 else 0.0)
        half = (2.0 * (1 - t) + 0.4 * t) / 2
        left.append(mid + across * half)
        right.append(mid - across * half)
    prism(f"rip_{k}", left + right[::-1], skin_under - 0.3, 1.0, cutters)
    n_rips += 1
ring_in, ring_out = offset_rounded(rim, RING[0]), offset_rounded(rim, RING[1])
prism("punch", rim, -H - 1.0, 1.0, cutters)
prism("rib_clear", ring_in, -H - 1.0, skin_under, cutters)

boolean(plate, cutters, 'DIFFERENCE')
drop_collection(cutters)

# flat sheet carrying the grid lines, from which the flaps are cut
adds = new_collection("adds")
sheet = prism("sheet", rect(-R - 2, R + 2, -R - 2, R + 2), normal_top - FLAP_T, normal_top, scratch)
bars = new_collection("bars")
for c in (-PITCH / 2, PITCH / 2):
    prism("bar_x", rect(c - BAR / 2, c + BAR / 2, -R - 2, R + 2), normal_top - FLAP_T, 0.0, bars)
    prism("bar_y", rect(-R - 2, R + 2, c - BAR / 2, c + BAR / 2), normal_top - FLAP_T, 0.0, bars)
boolean(sheet, bars, 'UNION')
drop_collection(bars)
keep = prism("keep", rect(-L, L, -W, W), -H, 10.0, scratch)


class Flap:
    """One torn flap: folds down about the rim edge a-b, with twist and curl."""

    def __init__(self, k):
        self.a, self.b = rim[k], rim[(k + 1) % n_flaps]
        self.length = (self.b - self.a).length
        self.chord = (self.b - self.a) / self.length
        self.inward = Vector((-self.chord.y, self.chord.x))
        self.fold = math.radians(rng.uniform(42, 86))      # fold-down angle
        self.bend = rng.uniform(5.0, 11.0)                 # length of the curved part
        self.twist = rng.uniform(-0.007, 0.007)            # angle change along the edge
        self.curl = rng.uniform(-0.010, 0.012)             # angle change further down
        self.cache = {}

    def local(self, p):
        rel = Vector((p[0], p[1])) - self.a
        return rel.dot(self.chord), rel.dot(self.inward)

    def world(self, u, s):
        return self.a + self.chord * u + self.inward * s

    def angle(self, u, s):
        t = min(max(s / self.bend, 0.0), 1.0)
        th = (self.fold + self.twist * (u - self.length / 2)) * t * t * (3 - 2 * t)
        th += self.curl * max(0.0, s - self.bend)
        return min(max(th, 0.0), math.radians(87))

    def path(self, u, s):
        """Where the point at distance s from the fold line ends up: (inward, down, angle)."""
        key = (round(u, 4), round(s, 4))
        if key not in self.cache:
            x = z = 0.0
            steps = max(1, int(s / 0.1))
            ds = s / steps
            for m in range(steps):
                th = self.angle(u, (m + 0.5) * ds)
                x += math.cos(th) * ds
                z -= math.sin(th) * ds
            self.cache[key] = (x, z, self.angle(u, s))
        return self.cache[key]

    def bent(self, u, s, h):
        """h is the height above the top face of the flat sheet."""
        if s <= 0.0:
            p = self.world(u, s)
            return (p.x, p.y, normal_top + h)
        x, z, th = self.path(u, s)
        p = self.world(u, x + h * math.sin(th))
        return (p.x, p.y, normal_top + z + h * math.cos(th))

    def wedge_depth(self, u, hit_u, hit_s):
        """How far from the fold line the flap extends at position u along it."""
        if u <= hit_u:
            return hit_s * u / max(hit_u, 1e-6)
        return hit_s * (self.length - u) / max(self.length - hit_u, 1e-6)

    def table_reach(self, u):
        """Distance from the fold line at which the flap meets the table, or None."""
        s = 0.0
        while s < 60.0:
            if self.bent(u, s, -FLAP_T / 2)[2] < -H:
                return s
            s += 0.5
        return None


OVERLAP = 0.6
TEAR_GAP = 0.15           # half the width of a tear
flap_kinds = []
for k in range(n_flaps):
    flap = Flap(k)
    apex = hit + ((flap.a + flap.b) / 2 - hit).normalized() * 0.5
    tear_a = [p + flap.chord * TEAR_GAP for p in tears[k][:-1]] + [apex]
    tear_b = [p - flap.chord * TEAR_GAP for p in tears[(k + 1) % n_flaps][:-1]] + [apex]
    edge_a, edge_b = tear_a[0], tear_b[0]
    hit_u, hit_s = flap.local(hit)
    out = -flap.inward * OVERLAP
    outline = None

    kind = rng.random()
    if kind < 0.2:                               # torn away: only a ragged lip is left
        lip = []
        for m in range(1, int(flap.length / 3.5)):
            u = flap.length * (1 - m / int(flap.length / 3.5)) + rng.uniform(-0.8, 0.8)
            lip.append(flap.world(u, rng.uniform(0.3, 2.5)))
        stamp = prism("stamp", [edge_a + out, edge_b + out, edge_b] + lip + [edge_a], -5.0, 5.0, scratch)
        obj = bpy.data.objects.new(f"lip_{k}", sheet.data.copy())
        adds.objects.link(obj)
        boolean(obj, stamp, 'INTERSECT')
        bpy.data.meshes.remove(stamp.data)
        flap_kinds.append("torn")
        continue

    if kind < 0.6:                               # torn short: ends in a ragged point
        ia = max(1, round(rng.uniform(0.1, 0.35) * (len(tear_a) - 1)))
        ib = max(1, round(rng.uniform(0.1, 0.35) * (len(tear_b) - 1)))
        ua, sa = flap.local(tear_a[ia])
        ub, sb = flap.local(tear_b[ib])
        tip_u = ua + (ub - ua) * rng.uniform(0.3, 0.7)
        tip_s = max(sa + 1.1 * abs(tip_u - ua), sb + 1.1 * abs(ub - tip_u)) + rng.uniform(0.0, 5.0)
        lo, hi = hit_u * tip_s / hit_s, flap.length + (hit_u - flap.length) * tip_s / hit_s
        if tip_s < 0.78 * hit_s and lo + 1.5 < hi - 1.5:
            tip_u = min(max(tip_u, lo + 1.5), hi - 1.5)
            mid_a = flap.world((ua + tip_u) / 2 + rng.uniform(-0.7, 0.7), (sa + tip_s) / 2)
            mid_b = flap.world((ub + tip_u) / 2 + rng.uniform(-0.7, 0.7), (sb + tip_s) / 2)
            outline = ([edge_a + out, edge_b + out, edge_b] + tear_b[1:ib + 1]
                       + [mid_b, flap.world(tip_u, tip_s), mid_a] + tear_a[ia:0:-1] + [edge_a])
            rib_u, rib_end = tip_u, tip_s - 1.2
            flap.curl = max(flap.curl, -0.004)
            flap.fold = max(flap.fold, math.radians(50))
            flap_kinds.append("short")

    if outline is None:                          # full flap: runs down to the table
        outline = [edge_a + out, edge_b + out, edge_b] + tear_b[1:] + tear_a[-2:0:-1] + [edge_a]
        reach = None
        for _ in range(14):                      # steepen until it lands well before its tip
            flap.cache.clear()
            reach = flap.table_reach(flap.length / 2)
            if reach is not None and reach < 0.7 * hit_s:
                break
            reach = None
            flap.fold = min(flap.fold + math.radians(3), math.radians(86))
            flap.curl = max(flap.curl, 0.0)
        if reach is not None:                    # rib under the middle of where it lands
            rib_u = (hit_u * reach / hit_s + flap.length + (hit_u - flap.length) * reach / hit_s) / 2
            flap_kinds.append("full")
        else:                                    # too short to land: hangs as a point
            rib_u = min(max(hit_u, 0.3 * flap.length), 0.7 * flap.length)
            flap_kinds.append("pointed")
        rib_end = max(1.0, flap.wedge_depth(rib_u, hit_u, hit_s) - 2.5)

    stamp = prism("stamp", outline, -5.0, 5.0, scratch)
    obj = bpy.data.objects.new(f"flap_{k}", sheet.data.copy())
    adds.objects.link(obj)
    boolean(obj, stamp, 'INTERSECT')
    bpy.data.meshes.remove(stamp.data)
    if not obj.data.vertices:                    # outline came out unusable: leave this side bare
        bpy.data.meshes.remove(obj.data)
        flap_kinds[-1] = "torn"
        continue

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    us = [flap.local(v.co)[0] for v in bm.verts]
    ss = [flap.local(v.co)[1] for v in bm.verts]
    s_cuts = [0.5 * m for m in range(int(flap.bend / 0.5) + 1)] + [flap.bend]
    s_cuts += [flap.bend + 1.5 * m for m in range(1, int((max(ss) - flap.bend) / 1.5) + 1)]
    for s in s_cuts:                             # edge loops along the fold line
        co = flap.world(0.0, s)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                               plane_co=(co.x, co.y, 0.0), plane_no=(*flap.inward, 0.0))
    u = math.floor(min(us) / 2.5) * 2.5 + 2.5
    while u < max(us):                           # edge loops across it, for the twist
        co = flap.world(u, 0.0)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                               plane_co=(co.x, co.y, 0.0), plane_no=(*flap.chord, 0.0))
        u += 2.5
    for v in bm.verts:
        u, s = flap.local(v.co)
        v.co = flap.bent(u, s, v.co.z - normal_top)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    boolean(obj, keep, 'INTERSECT')              # cut off what hangs below the table plane

    # buttress: a rib from the ring wall, under the skin and down the back of the flap
    mid = flap.world(rib_u, 0.0)
    reach = (RING[0] + RING[1]) / 2
    profile, s = [(-reach, normal_top - FLAP_T)], 0.0
    while True:
        x, y, z = flap.bent(rib_u, s, -FLAP_T / 2)
        profile.append(((Vector((x, y)) - mid).dot(flap.inward), z))
        if z < -H - 0.5 or s >= rib_end:
            break
        s += 0.5
    end_a, end_z = profile[-1]
    if end_z > -H - 0.5:                         # stops above the table: slope back at 45 degrees,
        back = end_a - (end_z + H + 0.5)         # so the rib stays hidden behind the flap
        if back > -reach:
            profile += [(back, -H - 0.5), (-reach, -H - 0.5)]
        else:
            profile.append((-reach, end_z - (end_a + reach)))
    else:
        profile.append((-reach, end_z))
    verts, n = [], len(profile)
    for side in (-RIB_T / 2, RIB_T / 2):
        for pa, pz in profile:
            p = mid + flap.inward * pa + flap.chord * side
            verts.append((p.x, p.y, pz))
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    faces += [(m, (m + 1) % n, n + (m + 1) % n, n + m) for m in range(n)]
    boolean(new_object(f"buttress_{k}", verts, faces, adds), keep, 'INTERSECT')

bpy.data.meshes.remove(sheet.data)
bpy.data.meshes.remove(keep.data)

ring = prism("ring", ring_out, -H, normal_top - FLAP_T, adds)
bore = prism("bore", ring_in, -H - 1.0, 1.0, scratch)
boolean(ring, bore, 'DIFFERENCE')
bpy.data.meshes.remove(bore.data)

boolean(plate, adds, 'UNION')
drop_collection(adds)

# ---------------------------------------------------------------------- check
bm = bmesh.new()
bm.from_mesh(plate.data)
bad_edges = sum(1 for e in bm.edges if not e.is_manifold)
volume = bm.calc_volume()
zs = [v.co.z for v in bm.verts]
bm.free()

print(f"REPORT tiles: { {k: list(state.values()).count(k) for k in set(state.values())} }")
print(f"REPORT flaps: {flap_kinds}, rips: {n_rips}")
print(f"REPORT z range: {min(zs):.3f} .. {max(zs):.3f}")
print(f"REPORT non-manifold edges: {bad_edges}"
      + ("  <-- mesh is not watertight with this SEED, pick another one" if bad_edges else ""))
print(f"REPORT volume: {volume / 1000:.1f} cm3, solid PETG mass {volume / 1000 * PETG_DENSITY:.0f} g")

# ------------------------------------------------------------ look and export
mat = bpy.data.materials.new("ceiling_tile_white")
mat.diffuse_color = (0.86, 0.85, 0.82, 1.0)
mat.roughness = 0.9
plate.data.materials.append(mat)

out_name = os.environ.get("PLATE_OUT", os.path.join(HERE, "ground_plate"))
bpy.context.view_layer.objects.active = plate
plate.select_set(True)
bpy.ops.wm.stl_export(filepath=out_name + ".stl", export_selected_objects=True)
bpy.ops.wm.save_as_mainfile(filepath=out_name + ".blend")
