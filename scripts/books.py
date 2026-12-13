"""Two books: one closed, one lying open. Both lie flat and print that way without supports.

Run headless:
    blender -b -P books.py
Writes books.blend (both books side by side), book_closed.stl and book_open.stl.
All dimensions are millimetres. Each book lies on z = 0 with its long side along y.
"""

import math
import os

import bmesh
import bpy

# ----------------------------------------------------------------- parameters
SHELF_TIER = 32.25       # one tier of the 75 % bookshelf: 28.5 clear + 3.75 board
LONG = 1.8 * SHELF_TIER  # long side of both books (58 mm)
WIDE = 0.70 * LONG       # short side of the closed book
THICK = 0.20 * LONG      # thickness of the closed book
COVER = 1.2              # cover board thickness
SQUARE = 1.2             # how far the covers stick out past the pages
OPEN_SPLIT = 0.6         # share of the pages lying on the left of the open book
PETG_DENSITY = 1.27

HERE = os.path.dirname(os.path.abspath(__file__))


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


def along_y(name, outline, y0, y1, collection):
    """Cross-section [(x, z), ...] pushed along the book's long side from y0 to y1."""
    n = len(outline)
    verts = [(x, y0, z) for x, z in outline] + [(x, y1, z) for x, z in outline]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return new_object(name, verts, faces, collection)


def box(name, x0, x1, y0, y1, z0, z1, collection):
    return along_y(name, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y0, y1, collection)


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


def finish(base, parts, cuts, is_page):
    """Fuse the parts, cut the grooves, colour cover and pages, report."""
    boolean(base, parts, 'UNION')
    drop_collection(parts)
    boolean(base, cuts, 'DIFFERENCE')
    drop_collection(cuts)
    for mat_name, colour in (("cover", (0.35, 0.07, 0.06, 1.0)), ("pages", (0.88, 0.84, 0.72, 1.0))):
        mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
        mat.diffuse_color = colour
        mat.roughness = 0.8
        base.data.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(base.data)
    for f in bm.faces:
        f.material_index = 1 if is_page(f.calc_center_median()) else 0
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    volume = bm.calc_volume()
    xs, ys, zs = zip(*[v.co for v in bm.verts])
    bm.to_mesh(base.data)
    bm.free()
    print(f"REPORT {base.name}: {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x {max(zs) - min(zs):.1f} mm, "
          f"{volume / 1000:.1f} cm3, PETG {volume / 1000 * PETG_DENSITY:.0f} g, non-manifold edges {bad}")


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'

# ---------------------------------------------------------------- closed book
# Lies on its back cover. Spine at x = 0 (rounded, with raised bands), fore-edge at x = WIDE.
parts, cuts = new_collection("parts"), new_collection("cuts")
BULGE = 2.0
arc = [(-BULGE * math.sin(math.pi * k / 12), THICK * k / 12) for k in range(13)]   # rounded spine
case = ([(WIDE, 0.0)] + arc + [(WIDE, THICK), (WIDE, THICK - COVER), (COVER + 0.3, THICK - COVER),
                               (COVER + 0.3, COVER), (WIDE, COVER)])
closed = along_y("book_closed", case, 0.0, LONG, scene.collection)                 # covers + spine
box("pages", COVER, WIDE - SQUARE, SQUARE, LONG - SQUARE, COVER - 0.2, THICK - COVER + 0.2, parts)
for k in range(4):                                                                  # bands on the spine
    y = LONG * (0.16 + 0.68 * k / 3) - 0.8
    band = [(0.5, 0.0)] + [(-BULGE * math.sin(math.pi * j / 12) - 0.6, THICK * j / 12) for j in range(13)] \
        + [(0.5, THICK)]
    along_y("band", band, y, y + 1.6, parts)
for z0, z1 in ((THICK - 0.4, THICK + 1.0), (-1.0, 0.4)):                            # hinge groove in each cover
    box("hinge", 2.6, 3.8, -1.0, LONG + 1.0, z0, z1, cuts)
for inset, width in ((5.0, 0.9),):                                                  # pressed frame on the front cover
    x0, x1, y0, y1 = 3.8 + inset, WIDE - inset, inset, LONG - inset
    for bx0, bx1, by0, by1 in ((x0, x1, y0, y0 + width), (x0, x1, y1 - width, y1),
                               (x0, x0 + width, y0, y1), (x1 - width, x1, y0, y1)):
        box("frame", bx0, bx1, by0, by1, THICK - 0.4, THICK + 1.0, cuts)
page_z = [COVER + (THICK - 2 * COVER) * k / 5 for k in range(1, 5)]
for z in page_z:                                                                    # page lines on three edges
    box("line", WIDE - SQUARE - 0.4, WIDE + 1.0, -1.0, LONG + 1.0, z - 0.18, z + 0.18, cuts)
    box("line", COVER + 1.0, WIDE + 1.0, -1.0, SQUARE + 0.4, z - 0.18, z + 0.18, cuts)
    box("line", COVER + 1.0, WIDE + 1.0, LONG - SQUARE - 0.4, LONG + 1.0, z - 0.18, z + 0.18, cuts)
finish(closed, parts, cuts,
       lambda c: (COVER + 0.05 < c.z < THICK - COVER - 0.05 and c.x > COVER + 0.35
                  and SQUARE - 0.5 < c.y < LONG - SQUARE + 0.5))

# ------------------------------------------------------------------ open book
# Lies open on both covers. Gutter along y at x = 0; the left pile of pages is the thicker one.
parts, cuts = new_collection("parts"), new_collection("cuts")
PAGE_W = WIDE - SQUARE - 1.5                       # width of a page
PAGES = THICK - 2 * COVER                          # all the pages together
piles = {-1: PAGES * OPEN_SPLIT, 1: PAGES * (1 - OPEN_SPLIT)}
GUTTER = 0.35 * min(piles.values())                # height of the pages in the gutter


def page_top(u, pile, share=1.0):
    """Height of the page surface at u (0 = gutter, 1 = fore-edge). share < 1 gives a page inside the pile."""
    rise = GUTTER + (1.12 * pile - GUTTER) * (1 - math.exp(-u / 0.07))
    return COVER + share * rise * (1 - 0.18 * u)


def fore_edge(z, pile):
    """The fore-edge leans in toward the gutter as it goes up."""
    return PAGE_W - 0.35 * (z - COVER)


half = PAGE_W + SQUARE
opened = box("book_open", -half, half, 0.0, LONG, 0.0, COVER, scene.collection)     # both covers and spine, flat
STEPS = 40
for side, pile in piles.items():
    top_z = page_top(1.0, pile)
    end_u = fore_edge(top_z, pile) / PAGE_W
    outline = [(0.0, COVER - 0.2), (side * PAGE_W, COVER - 0.2), (side * PAGE_W, COVER)]
    outline += [(side * end_u * PAGE_W * (1 - k / STEPS), page_top(end_u * (1 - k / STEPS), pile))
                for k in range(STEPS + 1)]
    along_y("pile", outline, SQUARE, LONG - SQUARE, parts)
    for k in range(1, 5):                          # page lines
        share = k / 5
        z = COVER + share * (top_z - COVER)
        x_in = fore_edge(z, pile) - 0.4            # on the fore-edge
        along_y("line", [(side * x_in, z - 0.18), (side * (PAGE_W + 1.0), z - 0.18),
                         (side * (PAGE_W + 1.0), z + 0.18), (side * x_in, z + 0.18)], -1.0, LONG + 1.0, cuts)
        upper = [(side * u / STEPS * end_u * PAGE_W, page_top(u / STEPS * end_u, pile, share) + 0.18)
                 for u in range(2, STEPS - 1)]     # on the head and tail, following the curve of the pages
        lower = [(x, z_ - 0.36) for x, z_ in upper]
        along_y("line", upper + lower[::-1], -1.0, SQUARE + 0.4, cuts)
        along_y("line", upper + lower[::-1], LONG - SQUARE - 0.4, LONG + 1.0, cuts)
finish(opened, parts, cuts, lambda c: c.z > COVER + 0.02 and abs(c.x) < PAGE_W + 0.01)

# ------------------------------------------------------------------- export
closed.location.x = -(half + WIDE + 12.0)           # side by side in books.blend only
for obj, name in ((closed, "book_closed"), (opened, "book_open")):
    spot = obj.location.copy()
    obj.location = (0.0, 0.0, 0.0)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.stl_export(filepath=os.path.join(HERE, name + ".stl"), export_selected_objects=True)
    obj.location = spot
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "books.blend"))
