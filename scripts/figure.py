"""A standing figure with no arms and a blank face: head bowed, whole body leaning forward,
standing on flat soles (or an optional thin round base via FIGURE_BASE=1).

Run headless:
    blender -b -P figure.py
Writes figure.blend and figure.stl. All dimensions are millimetres. The figure faces -y
and stands on z = 0 (the underside of the soles, or of the base when FIGURE_BASE=1).

The second figure is the same one after the picture ripples: the whole figure dragged
slantwise and thrown into waves (the W_... settings), and with arms.
    FIGURE_BODY=1.2 FIGURE_RIPPLE=1 FIGURE_ARMS=1 FIGURE_OUT=figure_2 W_... blender -b -P figure.py

The same figure kneeling under the ladder (run ladder.py first), hanging back from its hands,
one hand high and one low on the rails, knees, shins and toes on the ground, no base:
    FIGURE_BODY=1.2 FIGURE_RIPPLE=1 FIGURE_POSE=ladder FIGURE_OUT=figure_2_ladder blender -b -P figure.py
It then faces -y with its knees over the origin and the ground at z = 0.

The body is built upright from rounded cross-sections with the proportions of a
three-heads-tall cartoon figure (written as fractions of the body height), then posed, fused into one skin and smoothed.
"""

import math
import os

import bmesh
import bpy
from mathutils import Vector

# ----------------------------------------------------------------- parameters
HEIGHT = float(os.environ.get("FIGURE_HEIGHT", 100.0))   # upright height with BODY = 1; the head is a third of it
BODY = float(os.environ.get("FIGURE_BODY", 1.0))         # everything below the head enlarged by this much, head unchanged
ARMS = int(os.environ.get("FIGURE_ARMS", 0))             # 1 = with arms hanging at its sides
RIPPLE = float(os.environ.get("FIGURE_RIPPLE", 0.0))     # 0 = the plain figure, 1 = after the picture ripples
POSE = os.environ.get("FIGURE_POSE", "stand")            # "ladder" = kneeling under the ladder, holding its rails
BASE = int(os.environ.get("FIGURE_BASE", 0))             # 1 = round base under the feet; 0 = flat soles, no base
# Ripple settings. Each can be set from outside (W_...), which is what the slider page hands back.
SLANT = float(os.environ.get("W_SLANT", 2.5))         # the whole figure is dragged this many degrees toward +x
STRETCH = float(os.environ.get("W_STRETCH", 1.0))     # and drawn out upward by this much
WAVE = float(os.environ.get("W_A", 3.5))               # the whole figure swings this far to each side of its own axis
WAVE_LENGTH = float(os.environ.get("W_L", 30.0))       # distance from one crest to the next
WAVE_PHASE = float(os.environ.get("W_PHASE", 0.15))     # where along the wave the feet start: 0 to 1 is one whole wave
WAVE_TILT = float(os.environ.get("W_TILT", -3.0))       # the wave runs up the figure this many degrees off vertical (toward +x)
WAVE_PEAK = float(os.environ.get("W_PEAK", 0.4))       # 0 = even swings; more = sharp crests and wide troughs
WAVE_FOOT = float(os.environ.get("W_FOOT", 0.7))       # size of the wave low down, as a share of its size at the top
WAVE_SHORTEN = float(os.environ.get("W_SHORT", 1.55))   # crests this much closer together at the top than at the bottom
SWELL = float(os.environ.get("W_SWELL", 0.1))          # the figure also widens and narrows by this share, band by band
SWELL_LENGTH = float(os.environ.get("W_SWELL_L", 30.0))   # height from one wide band to the next
HEAD_DOWN = 45.0     # the face looks this many degrees below level
LEAN = 10.0          # the whole body leans this many degrees forward, from the ankles
TOE_OUT = 4.0        # each foot turned out by this much
BASE_T = 3.0         # base thickness
TIP_SAFE = 18.0      # the figure can be tilted this far in any direction before it falls
BASE_MARGIN = 3.0    # base reaches at least this far past the feet
VOXEL = 0.4          # resolution of the fused skin
SMOOTH = 16          # smoothing passes over the fused skin
PETG_DENSITY = 1.27
# Kneeling under the ladder (FIGURE_POSE=ladder). The ladder's own measurements are read from ladder.blend.
BACK_LEAN = float(os.environ.get("K_LEAN", 20.0))    # the body hangs back from its hands by this much
KNEE = 0.19          # height of the knee, as a fraction of HEIGHT like the tables below
HEAD_GAP = 1.5       # the head stays this far under the ladder
HAND_HIGH = float(os.environ.get("K_HIGH", 10.0))    # the +x hand holds its rail this far above shoulder level, along the ladder
HAND_LOW = float(os.environ.get("K_LOW", -10.0))     # and the -x hand this far (below, when negative)
GRIP_GAP = 0.2       # play between a hand and the rail that lies in it
GRIP_OUT = 1.2       # each hand sits this far to the outside of its rail: it holds the rail from under and from
#                      outside, with one thick wall instead of two thin ones
SINK = 0.8           # knees, shins and toes are cut flat this far into the ground
SLOTS = int(os.environ.get("K_SLOTS", 1))   # 0 = hands without the slots, for printing figure and ladder as one piece

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("FIGURE_OUT", "figure")

# Cross-sections, all as fractions of HEIGHT. y is front (-) to back (+).
# Three heads tall: head, torso and legs each take about a third. Head wider than the
# shoulders, shoulders and hips the same width, no waist, no knees.
# torso and neck:  height, centre y, half width, half depth
TORSO = [
    (0.318, 0.004, 0.050, 0.040),    # hidden between the legs
    (0.352, 0.004, 0.086, 0.058),
    (0.385, 0.004, 0.090, 0.061),
    (0.420, 0.004, 0.091, 0.062),    # hips
    (0.500, 0.003, 0.089, 0.061),
    (0.570, 0.003, 0.090, 0.059),
    (0.605, 0.004, 0.091, 0.056),    # shoulders, rounded off where the arms would start
    (0.622, 0.004, 0.086, 0.051),
    (0.635, 0.005, 0.070, 0.047),
    (0.645, 0.005, 0.053, 0.044),
    (0.654, 0.005, 0.045, 0.043),    # neck
    (0.672, 0.004, 0.042, 0.042),
    (0.730, 0.000, 0.042, 0.042),    # hidden inside the head
]
# one leg:  height, centre x, centre y, half width, half depth
LEG = [
    (0.012, 0.048, 0.004, 0.032, 0.036),   # hidden inside the foot
    (0.050, 0.048, 0.004, 0.032, 0.036),   # ankle
    (0.150, 0.048, 0.004, 0.036, 0.041),
    (0.250, 0.047, 0.004, 0.040, 0.048),
    (0.330, 0.046, 0.004, 0.045, 0.055),
    (0.365, 0.046, 0.004, 0.044, 0.055),
    (0.410, 0.046, 0.004, 0.034, 0.042),   # hidden inside the hips
]
# one arm, hanging at the side with a slim gap to the body; the hand rests on the thigh:
# height, centre x, centre y, half width, half depth
ARM = [
    (0.322, 0.078, 0.002, 0.013, 0.015),   # hidden inside the thigh
    (0.345, 0.095, 0.000, 0.022, 0.024),   # hand
    (0.372, 0.110, -0.001, 0.025, 0.027),
    (0.402, 0.120, 0.000, 0.021, 0.023),   # wrist
    (0.470, 0.127, 0.002, 0.020, 0.022),
    (0.540, 0.124, 0.004, 0.021, 0.023),
    (0.585, 0.110, 0.004, 0.023, 0.025),   # shoulder
    (0.612, 0.092, 0.004, 0.021, 0.023),   # hidden inside the torso
    (0.626, 0.080, 0.004, 0.013, 0.015),
]
# a reaching arm, for the ladder: distance along it from the shoulder, half width, half depth
REACH = [
    (-0.060, 0.014, 0.015),    # hidden inside the torso
    (0.000, 0.023, 0.025),     # shoulder
    (0.045, 0.021, 0.023),
    (0.115, 0.020, 0.022),
    (0.183, 0.021, 0.023),     # wrist
    (0.213, 0.025, 0.027),     # hand
    (0.240, 0.023, 0.025),     # the rail lies here
    (0.256, 0.016, 0.017),
    (0.264, 0.007, 0.007),
]
GRIP = 0.240                   # where along the arm the hand holds the rail
SHOULDER = (0.110, 0.004, 0.585)     # the joint, and where the arm starts inside the torso
SHOULDER_ROOT = (0.060, 0.004, 0.600)
# one foot, from heel to toe:  y, centre x, half width, height
FOOT = [
    (0.044, 0.048, 0.012, 0.022),
    (0.035, 0.048, 0.026, 0.042),
    (0.014, 0.048, 0.033, 0.052),
    (-0.018, 0.048, 0.035, 0.048),
    (-0.052, 0.049, 0.036, 0.036),
    (-0.074, 0.049, 0.031, 0.027),
    (-0.085, 0.049, 0.016, 0.015),
]
# head: a round skull and a smaller chin, wrapped in one smooth skin (centre, radii)
SKULL = ((0.0, -0.004, 0.845), (0.150, 0.146, 0.150))
JAW = ((0.0, -0.030, 0.765), (0.100, 0.095, 0.098))
# The head turns about a point inside itself, so it tucks down over the chest instead of
# hanging out in front on a long neck.
NECK_PIVOT, NECK_BEND = (0.000, 0.745), (0.655, 0.730)      # (y, z) and the heights the bend spreads over
ANKLE_PIVOT, ANKLE_BEND = (0.004, 0.050), (0.032, 0.085)


# -------------------------------------------------------------------- helpers
def curve(points):
    """Smooth curve through (t, value) points that never overshoots them."""
    points = sorted(points)
    ts, vs = [p[0] for p in points], [p[1] for p in points]
    n = len(ts)
    d = [(vs[i + 1] - vs[i]) / (ts[i + 1] - ts[i]) for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else 2 * d[i - 1] * d[i] / (d[i - 1] + d[i])
                  for i in range(1, n - 1)] + [d[-1]]

    def at(t):
        t = min(max(t, ts[0]), ts[-1])
        i = max(j for j in range(n - 1) if ts[j] <= t)
        h = ts[i + 1] - ts[i]
        s = (t - ts[i]) / h
        return ((2 * s ** 3 - 3 * s ** 2 + 1) * vs[i] + (s ** 3 - 2 * s ** 2 + s) * h * m[i]
                + (-2 * s ** 3 + 3 * s ** 2) * vs[i + 1] + (s ** 3 - s ** 2) * h * m[i + 1])
    return at


def columns(table):
    """One curve per column of a cross-section table, over its first column."""
    return [curve([(row[0], row[k]) for row in table]) for k in range(1, len(table[0]))]


def rounded(c, power):
    return math.copysign(abs(c) ** (2.0 / power), c)


def skin(rings):
    """Closed tube through a list of rings (each the same number of points), flat ends."""
    count = len(rings[0])
    verts = [p for ring in rings for p in ring]
    faces = [(i * count + k, i * count + (k + 1) % count, (i + 1) * count + (k + 1) % count, (i + 1) * count + k)
             for i in range(len(rings) - 1) for k in range(count)]
    faces.append(tuple(range(count - 1, -1, -1)))
    faces.append(tuple((len(rings) - 1) * count + k for k in range(count)))
    return verts, faces


def upright_tube(z0, z1, xc, yc, a, b, power, step=0.003, count=48):
    """Stack of rounded cross-sections from height z0 to z1."""
    n = max(2, round((z1 - z0) / step))
    rings = []
    for i in range(n + 1):
        z = z0 + (z1 - z0) * i / n
        rings.append([(xc(z) + a(z) * rounded(math.cos(2 * math.pi * k / count), power),
                       yc(z) + b(z) * rounded(math.sin(2 * math.pi * k / count), power), z)
                      for k in range(count)])
    return skin(rings)


def egg(centre, radii, rows=24, count=48):
    return [(centre[0] + radii[0] * math.sin(math.pi * i / rows) * math.cos(2 * math.pi * k / count),
             centre[1] + radii[1] * math.sin(math.pi * i / rows) * math.sin(2 * math.pi * k / count),
             centre[2] + radii[2] * math.cos(math.pi * i / rows))
            for i in range(rows + 1) for k in range(count)]


def wrap(points):
    """Tight smooth skin around a cloud of points."""
    bm = bmesh.new()
    for p in points:
        bm.verts.new(p)
    out = bmesh.ops.convex_hull(bm, input=bm.verts)
    inside = {e for e in out["geom_interior"] + out["geom_unused"] if isinstance(e, bmesh.types.BMVert)}
    bmesh.ops.delete(bm, geom=list(inside), context='VERTS')
    bm.verts.index_update()
    verts = [tuple(v.co) for v in bm.verts]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return verts, faces


def bend(p, pivot, angle, spread=None):
    """Turn a point forward about a left-right axis through pivot (y, z). With spread (z0, z1)
    the turn grows smoothly from nothing at height z0 to the full angle at z1."""
    x, y, z = p
    if spread:
        s = min(max((z - spread[0]) / (spread[1] - spread[0]), 0.0), 1.0)
        angle *= s * s * (3 - 2 * s)
    dy, dz = y - pivot[0], z - pivot[1]
    return (x, pivot[0] + dy * math.cos(angle) - dz * math.sin(angle),
            pivot[1] + dy * math.sin(angle) + dz * math.cos(angle))


def fold(p, pivot, angle, spread):
    """Like bend, for what hangs below the pivot: the turn grows from nothing at height
    spread[1] to the full angle at spread[0] and below."""
    s = min(max((spread[1] - p[2]) / (spread[1] - spread[0]), 0.0), 1.0)
    return bend(p, pivot, angle * s * s * (3 - 2 * s))


def spline(points, steps=24):
    """Smooth path through the points (Catmull-Rom), as a list of closely spaced points."""
    pts = [Vector(p) for p in points]
    pts = [2 * pts[0] - pts[1]] + pts + [2 * pts[-1] - pts[-2]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1:i + 3]
        for k in range(steps):
            t = k / steps
            out.append(0.5 * ((2 * p1) + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    return out + [pts[-2]]


def path_tube(path, start, half_width, half_depth, count=32):
    """Tube along a path. start is the distance along the path given to its first point; the
    two curves give the cross-section at each distance."""
    rings, along = [], start
    side = None
    for i, p in enumerate(path):
        ahead = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        if i:
            along += (p - path[i - 1]).length
        if side is None:
            side = Vector((0.0, 0.0, 1.0))
        side = (side - side.dot(ahead) * ahead).normalized()      # carried along the path without twisting
        other = ahead.cross(side)
        rings.append([tuple(p + half_width(along) * math.cos(2 * math.pi * k / count) * other
                            + half_depth(along) * math.sin(2 * math.pi * k / count) * side) for k in range(count)])
    return skin(rings)


def new_object(name, verts, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def apply_modifier(obj, mod):
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    result = bpy.data.meshes.new_from_object(obj.evaluated_get(deps))
    obj.modifiers.remove(mod)
    old = obj.data
    obj.data = result
    bpy.data.meshes.remove(old)


def solid_centre(mesh):
    """Volume and centre of mass of a closed mesh filled evenly."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    volume, centre = 0.0, Vector((0.0, 0.0, 0.0))
    for f in bm.faces:
        a, b, c = (v.co for v in f.verts)
        v = a.dot(b.cross(c)) / 6.0
        volume += v
        centre += v * (a + b + c) / 4.0
    bm.free()
    return volume, centre / volume


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'

# ------------------------------------------------------------------ the body
neck_turn = math.radians(HEAD_DOWN - LEAN)     # the lean already tips the head by LEAN
lean = math.radians(LEAN)
sink = -1.0 / HEIGHT                           # the soles reach 1 mm into the base


HEAD_BASE = 0.667                              # where the head sits on the neck
lift = (BODY - 1.0) * HEAD_BASE                # the head rides up on the enlarged body
neck_pivot = (NECK_PIVOT[0], NECK_PIVOT[1] + lift)
neck_bend = (NECK_BEND[0] * BODY, NECK_BEND[1] * BODY)
ankle_pivot = (ANKLE_PIVOT[0] * BODY, ANKLE_PIVOT[1] * BODY)
ankle_bend = (ANKLE_BEND[0] * BODY, ANKLE_BEND[1] * BODY)

# Kneeling: the lower legs fold back at the knees until the shins lie level, the feet point
# back with their toes on the ground, and the whole body hangs back from the knees.
KNEELING = POSE == "ladder"
back_lean = math.radians(BACK_LEAN)
knee_pivot = (LEG[0][2] * BODY, KNEE * BODY)
knee_bend = ((KNEE - 0.03) * BODY, (KNEE + 0.03) * BODY)
shin_front = curve([(row[0], row[4]) for row in LEG])       # the shin is thicker at the knee than at the ankle
knee_turn = math.radians(90.0) + back_lean + math.atan2(shin_front(KNEE) - shin_front(ANKLE_PIVOT[1]),
                                                        KNEE - ANKLE_PIVOT[1])
foot_drop = 0.0                                             # toes pointed back by this much; worked out below


def posed(points, head=False, foot=False):
    out = []
    for x, y, z in points:
        p = (x, y, z + lift) if head else (x * BODY, y * BODY, z * BODY)
        if KNEELING:
            if foot:
                p = bend(p, ankle_pivot, foot_drop)
            p = bend(p, neck_pivot, neck_turn, None if head else neck_bend)
            p = fold(p, knee_pivot, knee_turn, knee_bend)
            out.append(bend(p, knee_pivot, -back_lean))
            continue
        p = bend(p, neck_pivot, neck_turn, None if head else neck_bend)
        out.append(bend(p, ankle_pivot, lean, ankle_bend))
    return out


parts = []

yc, a, b = columns(TORSO)
verts, faces = upright_tube(TORSO[0][0], TORSO[-1][0], lambda z: 0.0, yc, a, b, 2.2)
parts.append((posed(verts), faces))

verts, faces = wrap(egg(*SKULL) + egg(*JAW))
parts.append((posed(verts, head=True), faces))

xc, yc, a, b = columns(LEG)
leg_verts, leg_faces = upright_tube(LEG[0][0], LEG[-1][0], xc, yc, a, b, 2.3)
leg_verts = posed(leg_verts)

xc, a, h = columns(FOOT)
rings = []
steps = 60
for i in range(steps + 1):
    y = FOOT[0][0] + (FOOT[-1][0] - FOOT[0][0]) * i / steps
    ring = [(xc(y) + a(y) * rounded(math.cos(math.pi * k / 24), 2.4), y,
             h(y) * rounded(math.sin(math.pi * k / 24), 2.4)) for k in range(25)]
    ring += [(xc(y) - a(y), y, sink), (xc(y) + a(y), y, sink)]
    rings.append(ring)
foot_verts, foot_faces = skin(rings)
turn = math.radians(TOE_OUT)
ax, ay = LEG[1][1], LEG[1][2]                  # turn each foot about its ankle
foot_verts = [(ax + (x - ax) * math.cos(turn) - (y - ay) * math.sin(turn),
               ay + (x - ax) * math.sin(turn) + (y - ay) * math.cos(turn), z) for x, y, z in foot_verts]

if KNEELING:
    lo, hi = 0.0, math.radians(90.0)            # point the toes back until they are level with the shins
    for _ in range(40):
        foot_drop = (lo + hi) / 2
        if min(p[2] for p in posed(foot_verts, foot=True)) < min(p[2] for p in leg_verts):
            lo = foot_drop
        else:
            hi = foot_drop
    foot_posed = posed(foot_verts, foot=True)
else:
    foot_posed = [(x * BODY, y * BODY, z * BODY) for x, y, z in foot_verts]

for side in (1.0, -1.0):
    parts.append(([(side * x, y, z) for x, y, z in leg_verts], leg_faces))
    parts.append(([(side * x, y, z) for x, y, z in foot_posed], foot_faces))

if ARMS and not KNEELING:
    xc, yc, a, b = columns(ARM)
    arm_verts, arm_faces = upright_tube(ARM[0][0], ARM[-1][0], xc, yc, a, b, 2.0)
    arm_verts = posed(arm_verts)
    for side in (1.0, -1.0):
        parts.append(([(side * x, y, z) for x, y, z in arm_verts], arm_faces))

TOP = (HEAD_BASE * BODY + 1.0 - HEAD_BASE) * HEIGHT     # about the height of the figure


def rippled(x, y, z):
    """The same change for every point of the figure: slant, stretch, and one travelling wave."""
    up = max(z, 0.0)
    grow = min(up / 26.0, 1.0)
    grow = grow * grow * (3 - 2 * grow)                       # the feet stay where they are
    tilt = math.radians(WAVE_TILT)
    run = up * math.cos(tilt) + x * math.sin(tilt)            # how far along the wave this point is
    share = min(run / TOP, 1.2)
    turns = run / WAVE_LENGTH * (1.0 + (WAVE_SHORTEN - 1.0) * share / 2) + WAVE_PHASE
    swing = (math.sin(2 * math.pi * turns) - WAVE_PEAK * math.cos(4 * math.pi * turns)) / (1.0 + WAVE_PEAK)
    size = RIPPLE * WAVE * grow * (WAVE_FOOT + (1.0 - WAVE_FOOT) * min(share, 1.0)) * swing
    x *= 1.0 + RIPPLE * SWELL * grow * math.sin(2 * math.pi * up / SWELL_LENGTH + 2.0)
    x += RIPPLE * math.tan(math.radians(SLANT)) * up + size * math.cos(tilt)
    return (x, y, (z - size * math.sin(tilt)) * (1.0 + RIPPLE * (STRETCH - 1.0)))


parts = [([(x * HEIGHT, y * HEIGHT, z * HEIGHT) for x, y, z in verts], faces) for verts, faces in parts]

if KNEELING:
    with bpy.data.libraries.load(os.path.join(HERE, "ladder.blend")) as (src, dst):
        dst.objects = ["ladder"]
    ladder = dst.objects[0]
    slope = math.radians(ladder["angle"])
    RAIL_X, RAIL_W, RAIL_D = ladder["rail_x"], ladder["rail_w"], ladder["rail_d"]
    rungs = [y - ladder["ground"] for y in ladder["rungs"]]       # measured from the ground, along the ladder
    ladder_above = ladder["length"] - ladder["ground"]
    ladder_mesh = ladder.data
    bpy.data.objects.remove(ladder)
    bpy.data.meshes.remove(ladder_mesh)

    # on the ground, knees over the origin
    rise = -min(z for verts, _ in parts for _, _, z in verts) - SINK
    back = knee_pivot[0] * HEIGHT

    def grounded(p):
        return (p[0], p[1] - back, p[2] + rise)

    parts = [([grounded(p) for p in verts], faces) for verts, faces in parts]
    knee_z = knee_pivot[1] * HEIGHT + rise

    # The ladder leans back over the figure from in front. Its back face is the plane that just
    # clears the head; "along" is measured up that face from the ground, "depth" out of it.
    climb = (math.cos(slope), math.sin(slope))                    # (y, z)
    toward = (-math.sin(slope), math.cos(slope))                  # from the figure to the ladder
    gap = max(y * toward[0] + (z - knee_z) * toward[1] for verts, _ in parts for _, y, z in verts) + HEAD_GAP
    line = -(gap + knee_z * toward[1]) / math.sin(slope)          # where the back face meets the ground

    def on_ladder(x, along, depth):
        return (x, line + along * climb[0] + depth * toward[0], along * climb[1] + depth * toward[1])

    def unrippled(target):
        """The point that the ripple moves onto target."""
        p = target
        for _ in range(60):
            q = rippled(*p)
            p = tuple(a + b - c for a, b, c in zip(p, target, q))
        return p

    def joint(point, side):
        return Vector(grounded(tuple(c * HEIGHT for c in posed([(side * point[0], point[1], point[2])])[0])))

    middle = joint(SHOULDER, 0.0)
    ladder_x = rippled(*middle)[0] if RIPPLE else 0.0             # the ladder is centred on the shoulders
    level = (middle.y - line) * climb[0] + middle.z * climb[1]    # shoulder level, along the ladder
    reach = GRIP * BODY * HEIGHT
    half_width = curve([(d * BODY * HEIGHT, a * BODY * HEIGHT) for d, a, b in REACH])
    half_depth = curve([(d * BODY * HEIGHT, b * BODY * HEIGHT) for d, a, b in REACH])
    holds = []
    for side, offset in ((1.0, HAND_HIGH), (-1.0, HAND_LOW)):
        hold = on_ladder(ladder_x + side * (RAIL_X + GRIP_OUT), level + offset, RAIL_D / 2)
        hand = Vector(unrippled(hold) if RIPPLE else hold)
        shoulder, root = joint(SHOULDER, side), joint(SHOULDER_ROOT, side)
        span = hand - shoulder
        pole = Vector((0.6 * side, 0.0, -1.0))                    # the elbow sags down and a little outward
        pole = (pole - pole.dot(span.normalized()) * span.normalized()).normalized()

        def arm_path(sag):
            elbow = (shoulder + hand) / 2 + sag * pole
            tip = hand + (hand - elbow).normalized() * (REACH[-1][0] - GRIP) * BODY * HEIGHT
            return spline([root, shoulder, elbow, hand, tip])

        def length(path, first, last):                            # each stretch of the spline is 24 steps
            return sum((path[i + 1] - path[i]).length for i in range(24 * first, 24 * last))

        lo, hi = 0.0, reach                                       # sag the elbow until the arm has its own length
        for _ in range(40):
            sag = (lo + hi) / 2
            if length(arm_path(sag), 1, 3) < reach:
                lo = sag
            else:
                hi = sag
        path = arm_path(sag)
        verts, faces = path_tube(path, -length(path, 0, 1), half_width, half_depth)
        parts.append((verts, faces))
        holds.append((side, hold, offset, span.length, sag))

all_verts, all_faces = [], []
for verts, faces in parts:
    start = len(all_verts)
    all_verts += [rippled(*v) for v in verts] if RIPPLE else verts
    all_faces += [tuple(start + i for i in f) for f in faces]
figure = new_object("figure", all_verts, all_faces)

# fuse the overlapping parts into one skin, then smooth the joins
mod = figure.modifiers.new("fuse", 'REMESH')
mod.mode = 'VOXEL'
mod.voxel_size = VOXEL
mod.adaptivity = 0.0
apply_modifier(figure, mod)
bm = bmesh.new()
bm.from_mesh(figure.data)
for _ in range(SMOOTH):
    bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(figure.data)
bm.free()

def box(corners):
    """Six-sided block from 8 corners, numbered 4 * (far end) + 2 * (far side) + (top)."""
    return corners, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def carve(obj, block, operation):
    tool = new_object("tool", *block)
    mod = obj.modifiers.new("carve", 'BOOLEAN')
    mod.solver = 'EXACT'
    mod.operation = operation
    mod.operand_type = 'OBJECT'
    mod.object = tool
    apply_modifier(obj, mod)
    tool_mesh = tool.data
    bpy.data.objects.remove(tool)
    bpy.data.meshes.remove(tool_mesh)


if KNEELING:
    # ------------------------------------------------- kneeling: ground and hands
    # No base. Whatever is below the ground is cut off, which leaves flat pads under the knees,
    # shins and toes. Each hand gets a slot that its rail drops into from above.
    carve(figure, box([(x, y, z) for x in (-300.0, 300.0) for y in (-300.0, 300.0) for z in (0.0, 400.0)]), 'INTERSECT')
    for side in (1.0, -1.0) if SLOTS else ():
        mid = ladder_x + side * RAIL_X
        carve(figure, box([on_ladder(x, along, depth)
                           for along in (-60.0, ladder_above + 20.0)
                           for x in (mid - RAIL_W / 2 - GRIP_GAP, mid + RAIL_W / 2 + GRIP_GAP)
                           for depth in (-GRIP_GAP, 60.0)]), 'DIFFERENCE')
    cx = cy = 0.0
elif BASE:
    # ------------------------------------------------------------------ the base
    # A disc centred under the body's centre of mass, wide enough to cover the feet and to keep
    # the centre of mass inside its edge when the whole thing is tilted by TIP_SAFE.
    body_volume, body_centre = solid_centre(figure.data)
    feet = [v.co for v in figure.data.vertices if 0.0 < v.co.z < 2.0]
    cx, cy = (body_centre.x if RIPPLE else 0.0), body_centre.y
    radius = max((body_centre.z + BASE_T) * math.tan(math.radians(TIP_SAFE)),
                 max(math.hypot(p.x - cx, p.y - cy) for p in feet) + BASE_MARGIN)
    SEG, CHAMFER = 128, 0.6
    profile = [(radius, -BASE_T), (radius, -CHAMFER), (radius - CHAMFER, 0.0)]
    rings = [[(cx + r * math.cos(2 * math.pi * k / SEG), cy + r * math.sin(2 * math.pi * k / SEG), z)
              for k in range(SEG)] for r, z in profile]
    base = new_object("base", *skin(rings))

    mod = figure.modifiers.new("join", 'BOOLEAN')
    mod.solver = 'EXACT'
    mod.operation = 'UNION'
    mod.operand_type = 'OBJECT'
    mod.object = base
    apply_modifier(figure, mod)
    base_mesh = base.data
    bpy.data.objects.remove(base)
    bpy.data.meshes.remove(base_mesh)
else:
    # ---------------------------------------------------------- no base: flat soles
    # Cut off the 1 mm foot sink below z = 0, leaving flat soles at z = 0 centred on the origin.
    carve(figure, box([(x, y, z) for x in (-300.0, 300.0) for y in (-300.0, 300.0) for z in (0.0, 400.0)]), 'INTERSECT')
    soles = [v.co for v in figure.data.vertices if v.co.z < 0.05]
    cx = (min(p.x for p in soles) + max(p.x for p in soles)) / 2 if RIPPLE else 0.0
    cy = (min(p.y for p in soles) + max(p.y for p in soles)) / 2

# Split every face into triangles here, so that the STL holds exactly the mesh that is checked
# below (left to the exporter, the base's top face came out with a few doubled-up triangles).
bm = bmesh.new()
bm.from_mesh(figure.data)
bmesh.ops.triangulate(bm, faces=bm.faces, quad_method='BEAUTY', ngon_method='BEAUTY')
bm.to_mesh(figure.data)
bm.free()

# stand it on z = 0, base (or soles) centred on the origin
if not KNEELING:
    z_shift = BASE_T if BASE else 0.0
    for v in figure.data.vertices:
        v.co.x -= cx
        v.co.y -= cy
        v.co.z += z_shift
for poly in figure.data.polygons:
    poly.use_smooth = poly.center.z > (BASE_T if (not KNEELING and BASE) else 0.0) + 0.01
figure.data.update()

mat = bpy.data.materials.new("figure")
mat.diffuse_color = (0.80, 0.79, 0.76, 1.0)
mat.roughness = 0.8
figure.data.materials.append(mat)

# -------------------------------------------------------------------- report
volume, centre = solid_centre(figure.data)
bm = bmesh.new()
bm.from_mesh(figure.data)
bad = sum(1 for e in bm.edges if not e.is_manifold)
overhang = sum(f.calc_area() for f in bm.faces
               if f.normal.z < -math.cos(math.radians(45.0)) and f.calc_center_median().z > 0.01)
xs, ys, zs = zip(*[v.co for v in bm.verts])
top = max(bm.verts, key=lambda v: v.co.z).co
bm.free()
print(f"REPORT upright height {(HEAD_BASE * BODY + 1.0 - HEAD_BASE) * HEIGHT:.1f} mm, body x{BODY:g}, ripple {RIPPLE:g}, "
      f"arms {ARMS}, pose {POSE}")
print(f"REPORT figure: {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x {max(zs) - min(zs):.1f} mm, "
      f"{volume / 1000:.1f} cm3, PETG {volume / 1000 * PETG_DENSITY:.0f} g solid, non-manifold edges {bad}")
if KNEELING:
    from mathutils.geometry import convex_hull_2d
    pads = [Vector((v.co.x, v.co.y)) for v in figure.data.vertices if v.co.z < 0.02]
    hull = [pads[i] for i in convex_hull_2d(pads)]
    here = Vector((centre.x, centre.y))
    edges = []                                        # how far the centre of mass is inside each edge of its footing
    for a, b in zip(hull, hull[1:] + hull[:1]):
        along = (b - a).normalized()
        edges.append(((here - a).cross(along) * -1.0, (a + b) / 2))
    spare, where = min(edges, key=lambda e: e[0])
    print(f"REPORT footing (knees, shins, toes): x {min(p.x for p in pads):.1f} to {max(p.x for p in pads):.1f}, "
          f"y {min(p.y for p in pads):.1f} to {max(p.y for p in pads):.1f}")
    print(f"REPORT centre of mass: x {centre.x:+.1f}, y {centre.y:+.1f} (+ is behind the knees), {centre.z:.1f} mm up; on its own it is "
          f"{spare:.1f} mm inside the nearest edge of its footing (toward x {where.x:+.0f}, y {where.y:+.0f}) "
          f"and falls over when tilted more than {math.degrees(math.atan2(spare, centre.z)):.1f} degrees")
    print(f"REPORT ladder: {math.degrees(slope):.0f} degrees, body leaning back {BACK_LEAN:.0f}; its back face is {gap:.1f} mm in front "
          f"of the line from knees to shoulders and meets the ground {-line:.1f} mm in front of the knees; "
          f"its middle is at x {ladder_x:+.1f}")
    for side, hold, offset, span, sag in holds:
        along = level + offset
        clear = min(abs(along - r) for r in rungs)
        print(f"REPORT hand on the {'+x' if side > 0 else '-x'} rail: {along:.1f} mm up the ladder from the ground "
              f"({offset:+.0f} from shoulder level), {hold[2]:.1f} mm above the ground; shoulder to rail {span:.1f} mm "
              f"(arm {reach:.1f}), elbow sags {sag:.1f}; nearest rung {clear:.1f} mm away")
    figure["ladder_line"] = line
    figure["ladder_x"] = ladder_x
    figure["ladder_angle"] = math.degrees(slope)
elif BASE:
    reach = radius - math.hypot(centre.x, centre.y)       # from under the centre of mass to the nearest base edge
    print(f"REPORT base: diameter {2 * radius:.1f}, thickness {BASE_T:.1f}; feet stand {-cy:.1f} mm behind "
          f"and {cx:.1f} mm to the -x side of its centre")
    print(f"REPORT centre of mass: {centre.y:+.1f} mm from the base centre (- is forward), {centre.z:.1f} mm up; "
          f"falls over when tilted more than {math.degrees(math.atan2(reach, centre.z)):.1f} degrees")
else:
    soles = [v.co for v in figure.data.vertices if v.co.z < 0.05]
    print(f"REPORT no base; soles: x {min(p.x for p in soles):.1f} to {max(p.x for p in soles):.1f}, "
          f"y {min(p.y for p in soles):.1f} to {max(p.y for p in soles):.1f}")
    print(f"REPORT centre of mass: x {centre.x:+.1f}, y {centre.y:+.1f} (- is forward), {centre.z:.1f} mm up")
print(f"REPORT head: front-most point at y {min(ys):.1f}, highest point at y {top.y:.1f}, z {top.z:.1f}")
print(f"REPORT surface steeper than 45 degrees overhang (needs print support): {overhang:.0f} mm2")
if bad:
    print("REPORT WARNING: mesh is not watertight")

bpy.ops.object.select_all(action='DESELECT')
figure.select_set(True)
bpy.context.view_layer.objects.active = figure
bpy.ops.wm.stl_export(filepath=os.path.join(HERE, OUT + ".stl"), export_selected_objects=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, OUT + ".blend"))
