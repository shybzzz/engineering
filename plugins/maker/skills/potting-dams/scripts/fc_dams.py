# -*- coding: utf-8 -*-
"""Resin-dam helpers for a FreeCAD (>= 1.0) headless generator: the printed parts that keep potting
compound away from a connector, a switch, a buzzer or a hole of a circuit board that is potted in a cup.

Frame: Z is the axis of the cup, the board is horizontal, the compound is poured from +Z. Flat contours
(faces at z = 0) are given in the frame of the housing; move editor coordinates there before calling.

    well(inner, wall, z0, z1, gates, clip)   wall around a group of components, standing on the board
    rib(inner, wall, z_floor, h)             closed rib on the floor of the housing, under the board
    funnel(r_in, wall, z_floor, z_flare0, half_angle_deg, z_top, flats, top_r_max)
                                             tube from the floor through a hole of the board + cone above it
    to_print(s, flip)                        print position (rim down), z = 0 on the bed
    seated / max_radius / room_under / gate_lengths / pour_volume       checks
    Plan                                     dam contours drawn over a calibrated editor screenshot

Needs fc_lib.py of the skill maker:printable-3d-model: copied next to this file, or found in
../../printable-3d-model/scripts. Run with FreeCAD's own python.exe; self-test:  python.exe -B fc_dams.py
"""
import os, sys, math

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "..", "..", "printable-3d-model", "scripts")):
    if os.path.isfile(os.path.join(_p, "fc_lib.py")) and _p not in sys.path:
        sys.path.insert(0, _p)
from fc_lib import FreeCAD, Part, V, box, cyl, interference  # noqa: E402


# ----------------------------------------------------------------- flat geometry
def face_poly(pts):
    vs = [V(x, y, 0) for x, y in pts]
    return Part.Face(Part.makePolygon(vs + [vs[0]]))


def face_rect(b):
    x0, y0, x1, y1 = b
    return face_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def face_disc(r, c=(0.0, 0.0)):
    return Part.Face(Part.Wire(Part.makeCircle(r, V(c[0], c[1], 0))))


def one_face(s, what):
    if len(s.Faces) != 1:
        raise RuntimeError(f"{what}: one face expected, got {len(s.Faces)}")
    return s.Faces[0]


def grow(face, d, what="contour"):
    """The contour moved outwards by d (convex corners become arcs of radius d)."""
    return one_face(face.makeOffset2D(d, join=0, fill=False, openResult=False, intersection=False), what)


def area_outside(a, b):
    """Area of the part of face a that lies outside face b (0 = a is inside b)."""
    return a.cut(b).Area


def loops(face, defl=0.01):
    """[outer loop, hole loops...] of a face as lists of (x, y)."""
    out = [[(p.x, p.y) for p in face.OuterWire.discretize(Deflection=defl)]]
    for w in face.Wires:
        if not w.isSame(face.OuterWire):
            out.append([(p.x, p.y) for p in w.discretize(Deflection=defl)])
    return out


def max_r(face, c=(0.0, 0.0)):
    return max(math.hypot(p.x - c[0], p.y - c[1]) for w in face.Wires for p in w.discretize(Deflection=0.02))


def lift(face, z0, z1):
    s = face.extrude(V(0, 0, z1 - z0))
    s.translate(V(0, 0, z0))
    return s


def extent(s, defl=0.01):
    """(xmin, ymin, zmin, xmax, ymax, zmax) from a tessellation. BoundBox is not usable for these parts:
    for a cone cut by planes it returns the box of the whole cone."""
    pts = s.tessellate(defl)[0]
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)


def must(s, what):
    """One valid closed solid, or an error that names the step."""
    if not (s.isValid() and len(s.Solids) == 1 and s.Volume > 0 and all(sh.isClosed() for sh in s.Shells)):
        raise RuntimeError(f"{what}: valid={s.isValid()} solids={len(s.Solids)} volume={s.Volume:.3f}")
    return s.Solids[0]


def tidy(s):
    """Merge coplanar faces; the result is kept only if it is still the same solid."""
    t = s.copy().removeSplitter()
    ok = t.isValid() and len(t.Solids) == 1 and abs(t.Volume - s.Volume) < 1e-3 * max(1.0, s.Volume)
    return t.Solids[0] if ok else s


# ----------------------------------------------------------------- parts
def wall_ring(inner, wall, what="wall"):
    outer = grow(inner, wall, what)
    ring = one_face(outer.cut(inner), what + ", ring")
    if len(ring.Wires) != 2:
        raise RuntimeError(f"{what}: the wall ring has {len(ring.Wires)} loops instead of two")
    return ring, outer


def well(inner, wall, z0, z1, gates=(), clip=None, what="well"):
    """Wall of thickness `wall` around the face `inner`, from the board top z0 to z1.
    clip  - face the inner contour is cut to (board outline moved in by margin + wall), so that the wall
            stays on the board where the dry zone reaches the board edge;
    gates - [{"box": (x0, y0, x1, y1) or "face": Face, "h": lift, "over": name}]: where the wall crosses a
            low neighbour its lower edge is lifted by h; the gate is closed by the sealant, not by the print.
    Returns {"solid", "inner", "ring", "outer", "gates": [(gate, face)]}."""
    if clip is not None:
        inner = one_face(inner.common(clip), what + ", clipped contour")
    ring, outer = wall_ring(inner, wall, what)
    s = lift(ring, z0, z1)
    done = []
    for g in gates:
        gf = g["face"] if "face" in g else face_rect(g["box"])
        if ring.common(gf).Area < 1e-6:
            raise ValueError(f"{what}: gate over {g.get('over', '?')} does not touch the wall")
        if not 0 < g["h"] < z1 - z0 - 1.0:
            raise ValueError(f"{what}: gate over {g.get('over', '?')}: lift {g['h']} leaves less than 1 mm of wall above it")
        s = must(s.cut(lift(gf, z0 - 1.0, z0 + g["h"])), f"{what}, gate over {g.get('over', '?')}")
        done.append((g, gf))
    return {"solid": tidy(must(s, what)), "inner": inner, "ring": ring, "outer": outer, "gates": done}


def rib(inner, wall, z_floor, h, sink=0.5, what="rib"):
    """Closed rib on the floor of the housing (under a slot or a hole of the board). The solid starts `sink`
    below the floor: fuse it to the housing and compare the added volume with ring area x h."""
    ring, outer = wall_ring(inner, wall, what)
    return {"solid": must(lift(ring, z_floor - sink, z_floor + h), what), "inner": inner, "ring": ring,
            "outer": outer, "h": h, "added_volume": ring.Area * h}


def _revolve(pts):
    vs = [V(r, 0, z) for r, z in pts]
    s = Part.Face(Part.makePolygon(vs + [vs[0]])).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    if s.Volume < 0:
        s.reverse()
    return s


def _beyond(angle_deg, dist, z0, z1, big=500.0):
    """Everything further than dist from the axis in the direction angle_deg (0 = +X, 90 = +Y)."""
    b = box(dist, -big, z0, dist + big, big, z1)
    b.rotate(V(0, 0, 0), V(0, 0, 1), angle_deg)
    return b


def funnel(r_in, wall, z_floor, z_flare0, half_angle_deg, z_top, flats=(), top_r_max=None, what="funnel"):
    """Barrier around a hole of the housing floor that goes in AFTER the board: a tube (inner radius r_in)
    from the floor up through the hole of the board, a cone from z_flare0 (above the board) to z_top.
    Axis = Z axis. The wall is `wall` thick measured horizontally everywhere, so every layer has the same
    number of perimeters when the part is printed rim down.
    half_angle_deg - cone half-angle from the axis; 45 at most: printed rim down, the inside of the cone
                     faces the bed at 90 - half_angle from horizontal;
    flats          - [(angle_deg, dist)]: a flat vertical wall instead of the cone on that side, its outer
                     face `dist` from the axis (a battery, a neighbouring well). dist >= outer tube radius;
    top_r_max      - the cone stops growing at this outer radius and goes on as a cylinder.
    Returns {"solid", "env" (same without the cavity: for gaps and volumes), "ring" (tube footprint),
    "top" (outline of the top end), "r_tube", "r_top", "z_flare1"}."""
    if not 15 <= half_angle_deg <= 45:
        raise ValueError("funnel: half_angle_deg must be 15...45 (flatter does not print without supports)")
    if not z_floor < z_flare0 < z_top:
        raise ValueError("funnel: need z_floor < z_flare0 < z_top")
    k = math.tan(math.radians(half_angle_deg))
    rt = r_in + wall
    rtop = rt + (z_top - z_flare0) * k
    if top_r_max is not None:
        rtop = min(rtop, top_r_max)
    if rtop < rt + 1.0:
        raise ValueError("funnel: no flare left - raise top_r_max or lower z_flare0")
    z1 = z_flare0 + (rtop - rt) / k
    for a, d in flats:
        if d < rt - 1e-9:
            raise ValueError(f"funnel: flat at {a} deg, {d} from the axis, would cut the tube (outer radius {rt:.3f})")
    straight = z_top - z1 > 1e-6
    po = [(0, z_floor), (rt, z_floor), (rt, z_flare0), (rtop, z1)] + ([(rtop, z_top)] if straight else []) + [(0, z_top)]
    pi = [(0, z_floor - 1), (rt - wall, z_floor - 1), (rt - wall, z_flare0)] + \
         ([(rtop - wall, z1), (rtop - wall, z_top + 1)] if straight else [(rtop - wall + k, z_top + 1)]) + [(0, z_top + 1)]

    def clipped(s, inset):
        for a, d in flats:
            s = s.cut(_beyond(a, d - inset, z_floor - 3, z_top + 3))
        return s

    env = must(clipped(_revolve(po), 0.0), what + ", outer body")
    hole = must(clipped(_revolve(pi), wall), what + ", cavity")
    top = face_disc(rtop)
    for a, d in flats:
        top = top.cut(one_face(_beyond(a, d, -1, 1).common(face_disc(rtop + 50)), what + ", flat"))
    return {"solid": tidy(must(env.cut(hole), what)), "env": env, "ring": one_face(face_disc(rt).cut(face_disc(rt - wall)), what),
            "top": one_face(top, what + ", top outline"), "r_tube": rt, "r_top": rtop, "z_flare1": z1}


def to_print(s, flip=True):
    """Print position: z = 0 on the bed, bounding box centred on the origin. flip turns the part upside
    down - wells and funnels print rim down: gates become open notches on top, a cone narrows upwards."""
    m = FreeCAD.Matrix()
    if flip:
        m.rotateX(math.pi)
    s = s.transformed(m, True)
    pts = s.tessellate(0.02)[0]
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    m2 = FreeCAD.Matrix()
    m2.move(V(-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, -min(zs)))
    return must(s.transformed(m2, True), "print position")


# ----------------------------------------------------------------- checks
def seated(s, support, drop=0.1):
    """(common volume in place, common volume when moved down by drop). A part that stands on the support
    gives (0, > 0); (0, 0) means it hangs above it."""
    t = s.copy()
    t.translate(V(0, 0, -drop))
    return interference(s, support), interference(t, support)


def max_radius(s, z_from, z_to, big=500.0):
    """Largest distance from the Z axis of anything the solid has between two heights: what must pass
    through a hole of the board when the part is inserted after the board."""
    part = s.common(box(-big, -big, z_from, big, big, z_to))
    return max(math.hypot(p.x, p.y) for p in part.tessellate(0.01)[0])


def room_under(env, footprint, z_board, z_top):
    """Height left above the board over a component footprint under an overhanging dam (the cone of a
    funnel); None when nothing of the dam is above that footprint."""
    cm = env.common(lift(footprint, z_board, z_top + 1))
    if cm.Volume < 1e-4:
        return None
    return min(p.z for p in cm.tessellate(0.02)[0]) - z_board


def gate_lengths(part, wall):
    """[(name, lift, length of wall that is lifted)] - the sealant has to fill these gaps."""
    return [(g.get("over", "?"), g["h"], part["ring"].common(gf).Area / wall) for g, gf in part["gates"]]


def pour_volume(cavity, z0, z1, *solids, big=500.0):
    """Volume of compound between two heights: the cavity (a solid of the free space of the cup) minus
    everything that takes room or stays dry there (housing features, board, dam bodies WITH their interior)."""
    s = cavity.common(box(-big, -big, z0, big, big, z1))
    for t in solids:
        s = s.cut(t)
    return s.Volume


# ----------------------------------------------------------------- plan over a screenshot
class Plan:
    """Dam contours drawn over a calibrated screenshot of the board (see shot_calib.py), on a 5 mm grid.
    cal   = (pixel x, pixel y of the editor origin, pixels per mm);
    shift = (dx, dy) added to editor coordinates to get the housing frame (the faces are in that frame);
    crop  = (x0, y0, x1, y1) window in editor millimetres; zoom - integer enlargement."""

    def __init__(self, image, cal, shift, crop, zoom=3):
        from PIL import Image
        self.cal, self.shift, self.crop, self.k = cal, shift, crop, zoom
        im = Image.open(image).convert("RGB")
        cx, cy, sc = cal
        self.bx = (max(0, int(cx + crop[0] * sc)), max(0, int(cy - crop[3] * sc)),
                   min(im.size[0], int(cx + crop[2] * sc)), min(im.size[1], int(cy - crop[1] * sc)))
        b = self.bx
        if b[2] - b[0] < 2 or b[3] - b[1] < 2:
            raise ValueError("Plan: the window lies outside the picture")
        self.im = im.crop(b).resize(((b[2] - b[0]) * zoom, (b[3] - b[1]) * zoom), Image.LANCZOS)

    def px(self, p):
        cx, cy, sc = self.cal
        return ((cx + (p[0] - self.shift[0]) * sc - self.bx[0]) * self.k, (cy - (p[1] - self.shift[1]) * sc - self.bx[1]) * self.k)

    def fill(self, face, rgb, alpha=215):
        from PIL import Image, ImageDraw
        ls = loops(face)
        mask = Image.new("L", self.im.size, 0)
        d = ImageDraw.Draw(mask)
        d.polygon([self.px(p) for p in ls[0]], fill=alpha)
        for hole in ls[1:]:
            d.polygon([self.px(p) for p in hole], fill=0)
        self.im.paste(Image.new("RGB", self.im.size, rgb), (0, 0), mask)

    def outline(self, face, rgb, width=2):
        from PIL import ImageDraw
        d = ImageDraw.Draw(self.im)
        for lp in loops(face):
            d.line([self.px(p) for p in lp] + [self.px(lp[0])], fill=rgb, width=width)

    def part(self, part, wall_rgb=(0, 230, 255), gate_rgb=(255, 150, 0)):
        """Wall footprint filled, lifted stretches (gates) in another colour."""
        self.fill(part["ring"], wall_rgb)
        for g, gf in part.get("gates", []):
            for f in part["ring"].common(gf).Faces:
                self.fill(f, gate_rgb, 255)
        self.outline(part["ring"], (255, 255, 255), 1)

    def save(self, path, title, legend):
        from PIL import Image, ImageDraw, ImageFont
        try:
            font = ImageFont.truetype("arial.ttf", 15)
        except Exception:
            font = ImageFont.load_default()
        d = ImageDraw.Draw(self.im)
        c, (dx, dy) = self.crop, self.shift
        for g in range(math.ceil(c[0] / 5) * 5, int(c[2]) + 1, 5):
            x = self.px((g + dx, 0))[0]
            d.line([(x, 0), (x, self.im.size[1])], fill=(255, 255, 255), width=1)
            d.text((x + 3, self.im.size[1] - 20), str(g), fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
        for g in range(math.ceil(c[1] / 5) * 5, int(c[3]) + 1, 5):
            y = self.px((0, g + dy))[1]
            d.line([(0, y), (self.im.size[0], y)], fill=(255, 255, 255), width=1)
            d.text((3, y + 2), str(g), fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
        out = Image.new("RGB", (self.im.size[0], self.im.size[1] + 64), (250, 250, 248))
        out.paste(self.im, (0, 64))
        d = ImageDraw.Draw(out)
        d.text((8, 6), title, fill=(20, 20, 20), font=font)
        d.text((8, 34), legend + "   grid 5 mm, editor coordinates", fill=(60, 60, 60), font=font)
        out.save(path)


# ----------------------------------------------------------------- self-test
def _selftest():
    import tempfile
    wall, z_floor, standoff, t_board, z_rim = 0.86, 15.0, 2.0, 1.6, 30.0
    zb0, zb1, zt = z_floor + standoff, z_floor + standoff + t_board, z_rim + 1.0
    r_cup, r_board, r_hole = 38.5, 36.5, 12.5
    board_f = face_disc(r_board).cut(face_disc(r_hole))
    slot = (-14.5, -29.3, -11.4, -15.1)
    board_f = one_face(board_f.cut(face_rect(slot)), "board")
    board = lift(board_f, zb0, zb1)
    boss = Part.makeCone(10.0, 8.0, 2.0, V(0, 0, z_floor))
    housing = cyl(44.0, z_rim).cut(cyl(r_cup, z_rim, (0, 0, z_floor))).fuse(boss)

    # a well that reaches the board edge, with one gate
    inner = face_rect((-23.0, -34.5, 6.0, -15.0))
    clip = face_disc(r_board - 0.15 - wall)
    w = well(inner, wall, zb1, zt, gates=[{"box": (-8.0, -15.5, -3.0, -13.5), "h": 1.2, "over": "D1"}], clip=clip, what="well")
    assert area_outside(w["ring"], board_f) < 0.01 + face_rect(slot).common(w["ring"]).Area, "wall off the board"
    assert abs(r_board - max_r(w["outer"]) - 0.15) < 0.01, "wall not clipped to the board edge"
    gl = gate_lengths(w, wall)
    full = lift(w["ring"], zb1, zt).Volume
    assert abs(full - w["solid"].Volume - gl[0][2] * wall * 1.2) < 0.01, "gate volume"
    assert abs(w["ring"].Area / w["inner"].OuterWire.Length - wall) < 0.05, "wall thickness"
    assert interference(w["solid"], board) < 1e-3
    print("well: volume %.1f mm3, seal perimeter %.1f, gate %s lifted %.1f over %.1f mm of wall"
          % (w["solid"].Volume, w["inner"].OuterWire.Length, gl[0][0], gl[0][1], gl[0][2]))

    # a rib under the slot
    r = rib(face_rect((slot[0] - 5, slot[1] + 1, slot[2] + 5, slot[3] - 1)), wall, z_floor, standoff - 0.2)
    fused = housing.fuse(r["solid"])
    assert abs(fused.Volume - housing.Volume - r["added_volume"]) < 0.5, "rib added volume"
    assert interference(r["solid"], board) < 1e-3 and zb0 - (z_floor + r["h"]) > 0.19

    # a funnel around the boss with two flat sides; one of them exactly tangent to the tube
    for dist_w in (11.11, 11.06):
        f = funnel(10.2, wall, z_floor, zb1 + 2.0, 40.0, zt, flats=[(180.0, dist_w), (270.0, 12.3)])
        a, b = seated(f["solid"], fused)
        assert a < 1e-3 and b > 0.5, "funnel does not stand on the floor"
        assert interference(f["solid"], board) < 1e-3
        rmax = max_radius(f["solid"], z_floor - 0.5, zb1)
        assert rmax < r_hole - 0.3 and abs(rmax - f["r_tube"]) < 0.01, "funnel does not pass the board hole"
        ex = extent(f["solid"])             # BoundBox would report the whole uncut cone here
        assert abs(ex[0] + dist_w) < 0.02 and abs(ex[1] + 12.3) < 0.02, f"flat walls not where asked: {ex}"
        assert abs(ex[3] - f["r_top"]) < 0.02 and abs(ex[2]- z_floor) < 1e-6 and abs(ex[5] - zt) < 1e-6
        near = room_under(f["env"], face_rect((13.0, -2.0, 15.0, 2.0)), zb1, zt)
        far = room_under(f["env"], face_rect((18.0, -2.0, 20.0, 2.0)), zb1, zt)
        assert near is not None and 2.0 < near < far, "room under the cone"
        assert room_under(f["env"], face_rect((-30.0, -2.0, -28.0, 2.0)), zb1, zt) is None
        # horizontal wall thickness: a section above the board is a ring `wall` wide
        zs = z_rim - 0.5
        area = f["solid"].common(box(-99, -99, zs, 99, 99, zs + 0.01)).Volume / 0.01
        length = sum(wr.Length for wr in f["env"].slice(V(0, 0, 1), zs))
        assert abs(area / length - wall) < 0.06, f"horizontal wall thickness {area / length:.3f}"
        p = to_print(f["solid"], flip=True)
        assert abs(p.BoundBox.ZMin) < 1e-6 and abs(p.Volume - f["solid"].Volume) < 1e-3
        print("funnel (west flat %.2f from the axis): volume %.1f mm3, top %.1f x %.1f, room under the cone %.2f / %.2f, "
              "print height %.1f" % (dist_w, f["solid"].Volume, f["top"].BoundBox.XLength, f["top"].BoundBox.YLength, near, far, p.BoundBox.ZLength))
    try:
        funnel(10.2, wall, z_floor, zb1 + 2.0, 40.0, zt, flats=[(180.0, 10.9)])
        raise AssertionError("a flat that cuts the tube was accepted")
    except ValueError:
        pass
    try:
        import fc_overhang
        for name, s in (("well", w["solid"]), ("funnel", f["solid"])):
            rows = [x for x in fc_overhang.overhangs(to_print(s, True), (0, 0, 1), 44.0) if x[0] >= 0.3]
            assert not rows, f"{name}: overhang in print position {rows}"
        print("overhangs rim down (limit 44 deg): none")
    except ImportError:
        print("fc_overhang.py not found: overhang check skipped")

    # pour volumes: first portion below the boss top, the rest up to the rim
    cavity = cyl(r_cup, z_rim - z_floor, (0, 0, z_floor)).cut(fused)
    dry_rib = lift(r["inner"], z_floor, zb0)
    v1 = pour_volume(cavity, z_floor, z_floor + 1.4, f["env"], dry_rib)
    v2 = pour_volume(cavity, z_floor + 1.4, z_rim, f["env"], dry_rib, board, lift(w["outer"], zb1, z_rim + 1))
    assert 3000 < v1 < math.pi * r_cup ** 2 * 1.4 and v2 > v1
    print("pour: first %.2f cm3, rest at most %.1f cm3" % (v1 / 1000, v2 / 1000))

    # plan over a synthetic screenshot
    from PIL import Image
    tmp = tempfile.mkdtemp(prefix="fc_dams_")
    cal = (500.0, 450.0, 10.0)
    Image.new("RGB", (1000, 900), (20, 40, 20)).save(os.path.join(tmp, "shot.png"))
    pl = Plan(os.path.join(tmp, "shot.png"), cal, (0.0, 0.0), (-40, -40, 40, 40), 2)
    pl.part(w)
    pl.fill(f["ring"], (0, 230, 255))
    pl.outline(f["top"], (0, 230, 255), 3)
    pl.outline(r["ring"], (255, 0, 255), 2)
    out = os.path.join(tmp, "plan.png")
    pl.save(out, "Plan", "cyan: wall on the board   orange: wall lifted over a neighbour   magenta: rib under the board")
    im = Image.open(out).convert("RGB")
    assert im.getpixel(pl.px((-23.0 - wall / 2, -25.0))[0:1] + (int(pl.px((0, -25.0))[1]) + 64,))[2] > 200, "wall not drawn"
    print("plan:", out, im.size)
    print("SELFTEST OK")


if __name__ == "__main__":
    _selftest()
