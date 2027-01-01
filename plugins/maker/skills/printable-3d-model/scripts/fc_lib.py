"""B-rep helpers for a FreeCAD (>= 1.0) headless generator: bootstrap, primitives, booleans,
checks and exports via ASCII temp paths. Copy next to your generator and `from fc_lib import *`.

Run with FreeCAD's own python.exe (Windows: "C:\\Program Files\\FreeCAD 1.0\\bin\\python.exe" -B main.py)
or set FREECAD_BIN. Self-test: python.exe -B fc_lib.py
"""
import os, sys, glob, json, math, shutil, tempfile

sys.dont_write_bytecode = True


def boot():
    """Make FreeCAD importable; returns the FreeCAD module."""
    try:
        import FreeCAD  # noqa: F401
        return FreeCAD
    except ImportError:
        pass
    cands = []
    if os.environ.get("FREECAD_BIN"):
        cands.append(os.environ["FREECAD_BIN"])
    cands.append(os.path.dirname(sys.executable))
    cands += glob.glob(r"C:\Program Files\FreeCAD*\bin")
    cands += glob.glob("/usr/lib/freecad*/lib") + glob.glob("/Applications/FreeCAD.app/Contents/Resources/lib")
    for c in cands:
        if c and os.path.isdir(c) and c not in sys.path:
            sys.path.insert(0, c)
            try:
                import FreeCAD  # noqa: F401
                return FreeCAD
            except ImportError:
                sys.path.remove(c)
    raise SystemExit("FreeCAD not importable: set FREECAD_BIN to FreeCAD's bin folder")


FreeCAD = boot()
import Part  # noqa: E402

V = FreeCAD.Vector
X, Y, Z = V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)


# ----------------------------------------------------------------- primitives
def box(x0, y0, z0, x1, y1, z1):
    """Axis-aligned box between two corners (any order)."""
    return Part.makeBox(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), V(min(x0, x1), min(y0, y1), min(z0, z1)))


def cyl(r, h, p=(0, 0, 0), d=Z):
    return Part.makeCylinder(r, h, V(*p), d)


def cone(r1, r2, h, p=(0, 0, 0), d=Z):
    return Part.makeCone(r1, r2, h, V(*p), d)


def prism(pts, z0, z1):
    """Extrude a closed polygon given in the XY plane (list of (x, y)) from z0 to z1 along Z."""
    vs = [V(x, y, z0) for x, y in pts] + [V(pts[0][0], pts[0][1], z0)]
    return Part.Face(Part.makePolygon(vs)).extrude(V(0, 0, z1 - z0))


def prism_yz(pts, x0, x1):
    """Extrude a closed polygon given in the YZ plane (list of (y, z)) from x0 to x1 along X."""
    vs = [V(x0, y, z) for y, z in pts] + [V(x0, pts[0][0], pts[0][1])]
    return Part.Face(Part.makePolygon(vs)).extrude(V(x1 - x0, 0, 0))


def prism_xz(pts, y0, y1):
    """Extrude a closed polygon given in the XZ plane (list of (x, z)) from y0 to y1 along Y."""
    vs = [V(x, y0, z) for x, z in pts] + [V(pts[0][0], y0, pts[0][1])]
    return Part.Face(Part.makePolygon(vs)).extrude(V(0, y1 - y0, 0))


def loft_rect(bx0, by0, bx1, by1, tx0, ty0, tx1, ty1, z0, z1):
    """Ruled loft between a bottom and a top rectangle (a frustum). NOTE: the side faces come out as
    B-spline surfaces and OCC refuses fillets that run onto them - build a frustum from a box and
    planar wedge cuts (prism_xz / prism_yz) when edges on the slopes must be filleted."""
    def wire(x0, y0, x1, y1, z):
        return Part.makePolygon([V(x0, y0, z), V(x1, y0, z), V(x1, y1, z), V(x0, y1, z), V(x0, y0, z)])
    return Part.makeLoft([wire(bx0, by0, bx1, by1, z0), wire(tx0, ty0, tx1, ty1, z1)], True, True)


def round_end(r, x0, x1, y_axis, z_axis, toward):
    """Printable rounded end of a flat part that turns about an X-parallel axis (hinge knuckle, toe):
    semicircle on top, 45 deg chamfer below, everything inside radius r so it sweeps freely.
    `toward` = +1/-1: direction (in Y) in which the end protrudes from the axis."""
    c = cyl(r, x1 - x0, (x0, y_axis, z_axis), X)
    y_far = y_axis + toward * r
    c = c.cut(box(x0 - 1, min(y_axis, y_far) - 0.01, -1, x1 + 1, max(y_axis, y_far) + 0.01, z_axis))
    return c.fuse(prism_yz([(y_axis, z_axis - r), (y_far, z_axis), (y_axis, z_axis)], x0, x1))


def text_solid(text, font, height, depth, max_width=None, slant=0.0):
    """Lettering as a solid for a deboss / emboss: text in the XY plane (x = writing direction,
    y = up), `depth` along +Z, lower-left corner of its bounding box at the origin.
    `font` = full path of a TTF/OTF file; `height` = FreeCAD's string height in mm, which is not the
    cap height (a capital H of Arial Bold is 5.61 mm at height 6.0, and letters with ascenders and
    descenders reach 7.2): measure BoundBox when the size on the part matters. With `max_width` the
    whole text is scaled down in X and Y to fit. Counters of letters stay open (Bullseye face
    maker). `slant` (degrees) leans an upright font to the right by shearing it: a heavy face
    without an italic (Arial Black) becomes an oblique; the height stays, the width grows by
    height * tan(slant). Returns None for text without outlines (empty string, spaces only)."""
    fdir, fname = os.path.split(font)
    chars = Part.makeWireString(text, fdir + "/", fname, height, 0.0)
    faces = []
    for wires in chars:
        if wires:
            faces += Part.makeFace(wires, "Part::FaceMakerBullseye").Faces
    if not faces:
        return None
    s = faces[0].extrude(V(0, 0, depth))
    for f in faces[1:]:
        s = s.fuse(f.extrude(V(0, 0, depth)))
    if slant:
        m = FreeCAD.Matrix()
        m.A12 = math.tan(math.radians(slant))
        s = s.transformGeometry(m)
    bb = s.BoundBox
    s.translate(V(-bb.XMin, -bb.YMin, -bb.ZMin))
    if max_width and bb.XLength > max_width:
        k = max_width / bb.XLength
        m = FreeCAD.Matrix()
        m.scale(k, k, 1.0)
        s = s.transformGeometry(m)
    return s


def fuse(*shapes):
    s = shapes[0]
    for o in shapes[1:]:
        s = s.fuse(o)
    return s.removeSplitter()


def cut(s, *tools):
    for t in tools:
        s = s.cut(t)
    return s.removeSplitter()


def rot(shape, center, axis, deg):
    """Rotated copy; right-handed: +deg about +X tips +Y towards +Z."""
    s = shape.copy()
    s.rotate(V(*center), V(*axis), deg)
    return s


def move(shape, dx=0, dy=0, dz=0):
    s = shape.copy()
    s.translate(V(dx, dy, dz))
    return s


def mirror_x(shape):
    return shape.mirror(V(0, 0, 0), V(1, 0, 0))


# ----------------------------------------------------------------- checks
def shape_report(name, s):
    bb = s.BoundBox
    return {"name": name, "valid": bool(s.isValid()), "solids": len(s.Solids), "volume_mm3": round(s.Volume, 1),
            "size_mm": [round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)],
            "bbox_min": [round(bb.XMin, 2), round(bb.YMin, 2), round(bb.ZMin, 2)],
            "bbox_max": [round(bb.XMax, 2), round(bb.YMax, 2), round(bb.ZMax, 2)]}


def mesh_of(shape, lin=0.04, ang=0.35):
    import MeshPart
    return MeshPart.meshFromShape(Shape=shape, LinearDeflection=lin, AngularDeflection=ang, Relative=False)


def mesh_report(mesh):
    return {"facets": mesh.CountFacets, "solid": bool(mesh.isSolid()), "non_manifold": bool(mesh.hasNonManifolds()),
            "self_intersections": bool(mesh.hasSelfIntersections()), "components": len(mesh.getSeparateComponents())}


def arc_chain(curve, n=48):
    """Edges (circular arcs, lines where the curve is straight) that follow `curve` (e.g. a Part.BSplineCurve
    interpolated through the points of a free-form outline) in n pieces, end to end. Put these into a
    revolved profile instead of the spline: the faces become tori and cones, and later booleans
    (lettering, line art, grooves) stay reliable - against a B-spline surface of revolution they
    returned valid solids with the wrong volume. 48 arcs follow a 120 mm handle outline within 0.01 mm."""
    a0, a1 = curve.FirstParameter, curve.LastParameter
    q = [curve.value(a0 + (a1 - a0) * i / (2.0 * n)) for i in range(2 * n + 1)]
    out = []
    for i in range(n):
        a, m, b = q[2 * i], q[2 * i + 1], q[2 * i + 2]
        out.append(Part.makeLine(a, b) if (m - (a + b) * 0.5).Length < 1e-5 else Part.Arc(a, m, b).toShape())
    return out


def revolve_profile(edges, deg=360.0):
    """Closed loop of edges in the XZ plane (x = radius >= 0, part of it on the Z axis) -> solid about Z."""
    s = Part.Face(Part.Wire(edges)).revolve(V(0, 0, 0), Z, deg)
    return s if s.ShapeType == "Solid" else Part.Solid(Part.Shell(s.Faces))


def deboss(s, tool, inner, area, depth, what="mark"):
    """Sink `tool` into the curved surface of s to a constant `depth`: `inner` is the same body built with
    its surface moved in by `depth` (a revolved outline with every radius reduced), `tool` a prism of the
    drawing that starts inside `inner` and ends outside s. No thin skin solid and no coincident faces.
    The removed volume must be area x depth (up to +40 % for the slant of the surface under a straight
    prism) or the build stops: such cuts fail without an error. Returns (solid, removed volume)."""
    r = s.cut(tool.cut(inner))
    rem = s.Volume - r.Volume
    if not r.isValid() or len(r.Solids) != 1 or not 0.95 * area * depth <= rem <= 1.4 * area * depth:
        raise ValueError("%s: removed %.2f mm3, expected about %.2f (area %.1f x depth %g)"
                         % (what, rem, area * depth, area, depth))
    return r, rem


def interference(a, b):
    """Common volume of two shapes (0 = no overlap). Touching / coplanar solids may give a valid compound
    with a bogus BoundBox: judge by the Solids' volumes, and shift one part by 0.05 mm to tell contact
    from overlap."""
    try:
        return round(a.common(b).Volume, 3)
    except Exception:
        return float("nan")


def min_distance(a, b):
    try:
        return round(a.distToShape(b)[0], 3)
    except Exception:
        return float("nan")


# ----------------------------------------------------------------- export (OCC writers choke on non-ASCII paths)
def _via_ascii_tmp(write, dst):
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(dst)[1], prefix="fc_", dir=tempfile.gettempdir())
    os.close(fd)
    write(tmp)
    shutil.move(tmp, dst)


def export_step(shape, dst):
    _via_ascii_tmp(lambda p: shape.exportStep(p), dst)


def export_stl(shape_or_mesh, dst, lin=0.04, ang=0.35):
    import Mesh
    m = shape_or_mesh if isinstance(shape_or_mesh, Mesh.Mesh) else mesh_of(shape_or_mesh, lin, ang)
    _via_ascii_tmp(lambda p: m.write(p, "STL"), dst)
    return m


def export_stl_multi(meshes, dst):
    """One STL with several shells (print-in-place: all bodies in one file, one object in the slicer)."""
    import Mesh
    m = Mesh.Mesh()
    for x in meshes:
        m.addMesh(x)
    _via_ascii_tmp(lambda p: m.write(p, "STL"), dst)
    return m


def export_fcstd(named_shapes, dst):
    doc = FreeCAD.newDocument("gen")
    for name, s in named_shapes:
        o = doc.addObject("Part::Feature", name)
        o.Shape = s
    doc.recompute()
    _via_ascii_tmp(lambda p: doc.saveAs(p), dst)
    FreeCAD.closeDocument(doc.Name)


def dump_json(obj, dst):
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    b = cut(box(0, 0, 0, 20, 20, 8), cyl(3, 20, (10, 10, -1)))
    k = round_end(4, 0, 20, 0, 4, -1)
    s = fuse(b, k)
    print(shape_report("demo", s), mesh_report(mesh_of(s)))
    assert s.isValid() and len(s.Solids) == 1
    tmp = os.path.join(tempfile.gettempdir(), "fc_lib_demo.stl")
    export_stl(s, tmp); print("wrote", tmp)

    # lettering: needs any TrueType font of the machine; skipped when none is found
    fonts = [r"C:\Windows\Fonts\arialbd.ttf", "/Library/Fonts/Arial Bold.ttf"]
    fonts += glob.glob("/usr/share/fonts/**/DejaVuSans-Bold.ttf", recursive=True)
    font = next((f for f in fonts if os.path.isfile(f)), None)
    if not font:
        print("text_solid: no font found, skipped")
    else:
        t = text_solid("Bo\u0444!", font, 6.0, 0.5)                      # Latin + Cyrillic, letters with counters
        bb = t.BoundBox
        print("text_solid: %.2f x %.2f x %.2f, volume %.2f" % (bb.XLength, bb.YLength, bb.ZLength, t.Volume))
        assert t.isValid() and abs(bb.ZLength - 0.5) < 1e-6 and abs(bb.XMin) < 1e-6 and abs(bb.YMin) < 1e-6
        cap = text_solid("H", font, 6.0, 0.5).BoundBox.YLength
        print("text_solid: capital H is %.2f mm tall at height 6.0 (%s)" % (cap, os.path.basename(font)))
        assert cap <= bb.YLength < 2 * cap, (cap, bb.YLength)
        holes = sum(len(f.Wires) - 1 for f in t.Faces if abs(f.BoundBox.ZMin - 0.5) < 1e-6)
        assert holes == 5, holes                                        # B has two counters, o one, the Cyrillic letter two
        w = text_solid("Bo\u0444!", font, 6.0, 0.5, max_width=10.0)
        assert w.isValid() and abs(w.BoundBox.XLength - 10.0) < 0.01, w.BoundBox.XLength
        assert abs(w.BoundBox.YLength / w.BoundBox.XLength - bb.YLength / bb.XLength) < 1e-3
        plate = box(-1, -1, -2, bb.XLength + 1, bb.YLength + 1, 0.4)
        before = plate.Volume
        plate = plate.cut(t)                                            # deboss 0.4 deep; the tool ends 0.1 above the face
        assert plate.isValid() and len(plate.Solids) == 1
        assert abs((before - plate.Volume) - t.Volume * 0.8) < 1e-3, (before - plate.Volume, t.Volume * 0.8)
        sl = text_solid("HIL", font, 6.0, 0.5, slant=12.0)               # oblique from an upright font
        up = text_solid("HIL", font, 6.0, 0.5)
        assert sl.isValid() and abs(sl.BoundBox.XMin) < 1e-6 and abs(sl.BoundBox.YMin) < 1e-6
        assert abs(sl.BoundBox.YLength - up.BoundBox.YLength) < 1e-6 and abs(sl.Volume - up.Volume) < 1e-3
        grow = sl.BoundBox.XLength - up.BoundBox.XLength
        assert abs(grow - up.BoundBox.YLength * math.tan(math.radians(12.0))) < 0.02, grow
        assert text_solid("  ", font, 6.0, 0.5) is None
        print("text_solid: ok")

        # free-form body of revolution: spline outline -> arc chain; name sunk 0.4 into the curved surface
        pts = [(11, 3), (15.5, 34), (10.5, 80), (13.5, 99), (6, 117)]

        def handle(dr, as_spline=False):
            sp = Part.BSplineCurve(); sp.interpolate([V(r + dr, 0, z) for r, z in pts])
            mid = [sp.toShape()] if as_spline else arc_chain(sp)
            e = [Part.makeLine(V(0, 0, 0), V(pts[0][0] + dr, 0, 0)), Part.makeLine(V(pts[0][0] + dr, 0, 0), V(pts[0][0] + dr, 0, 3))]
            e += mid + [Part.makeLine(V(pts[-1][0] + dr, 0, 117), V(0, 0, 117)), Part.makeLine(V(0, 0, 117), V(0, 0, 0))]
            return revolve_profile(e), sp

        hb, sp = handle(0.0)
        dev = max(e.distToShape(Part.Vertex(sp.value(sp.FirstParameter + (sp.LastParameter - sp.FirstParameter) * i / 500.0)))[0]
                  for i in range(0, 501, 7) for e in [Part.Wire(arc_chain(sp))])
        assert hb.isValid() and len(hb.Solids) == 1 and dev < 0.01, dev
        name = text_solid("Bo\u0444a", font, 8.8, 18.0)
        area = name.Volume / 18.0
        m = FreeCAD.Matrix(0, -1, 0, 4.0,   0, 0, -1, -2.0,   1, 0, 0, 14.0,   0, 0, 0, 1)   # text x -> Z, y -> -X, depth -> -Y
        tool = name.transformed(m, True)
        out, rem = deboss(hb, tool, handle(-0.4)[0], area, 0.4, "name")
        print("deboss on an arc-chain body: removed %.2f mm3, area x depth %.2f, outline within %.4f mm of the spline" % (rem, area * 0.4, dev))
        hs = handle(0.0, True)[0]
        try:                                                            # informational: the same cut on the spline surface
            rs = hs.Volume - hs.cut(tool.cut(handle(-0.4, True)[0])).Volume
            print("the same on a B-spline surface of revolution: removed %.2f mm3 (%s)"
                  % (rs, "ok here" if 0.95 * area * 0.4 <= rs <= 1.4 * area * 0.4 else "WRONG, and no error was raised"))
        except Exception as ex:
            print("the same on a B-spline surface of revolution: exception", ex)
        try:
            deboss(hb, tool, handle(-0.4)[0], area * 3, 0.4, "wrong area")
            raise SystemExit("deboss did not notice a wrong volume")
        except ValueError:
            pass
        print("arc_chain / revolve_profile / deboss: ok")
