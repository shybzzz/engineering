"""Modelled ISO metric threads for a FreeCAD (>= 1.0) B-rep generator: internal threads cut into a
solid with a volume check on every cut, the print compensation derived from a measured coupon, and a
nominal external thread as a fit probe. Copy next to your generator together with fc_lib.py.

    from fc_thread import compensation, cut_internal_threads, thread_fit_check, tidy
    c = compensation(10, 1.5, allowance_d=0.1, print_hole_error_d=-0.18)     # -> c["clear_r"]
    body, cut, analytic = cut_internal_threads(body, [
        dict(d=10, pitch=1.5, clear_r=c["clear_r"], za=0.0, top=9.0, chamfer_lo=True, chamfer_hi=True)], print)
    fit, bolt = thread_fit_check(body, 10, 1.5, c["clear_r"], za=0.0, z_from=-4.0, z_to=13.0)   # fit["ok"]
    body = tidy(body)

The thread axis is Z through the origin. `clear_r` moves the whole basic profile outwards on the radius
(a larger hole); the gap between the flanks of the model and a nominal external thread is clear_r / 2.
Why the code looks the way it does (each point was hit on real parts, see references/threads.md):
  - OCC booleans with a helical solid fail silently (nothing removed, or too much, result "valid"),
    so every cut is compared with the analytic groove volume and retried with the same helical solid
    in other positions along its own helix (SWEEP_VARIANTS);
  - the groove is cut from solid stock, the bore after it and the 45 deg lead-in cones last, each as
    its own cut; a lead-in cone is LEAD_EXTRA wider than the major diameter at the face, because a
    cone whose rim lies exactly on the major diameter makes many of the cuts fail.
Self-test: python.exe -B fc_thread.py   (FreeCAD's python; about a minute)
"""
import math, os, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fc_lib import FreeCAD, Part, V, box, cyl, cone, move, interference, mesh_of, mesh_report  # noqa: E402

TAN30 = math.tan(math.radians(30.0))
# (turn along the helix in degrees, trim margin beyond the thread ends, how far the profile dips towards
# the axis): the thread geometry is the same for every row, only the way OCC meets the surfaces differs
SWEEP_VARIANTS = [(0.0, 1.0, 0.15), (111.0, 0.37, 0.15), (0.0, 0.63, 0.15), (0.0, 1.0, 0.1), (203.0, 1.0, 0.1),
                  (37.0, 1.0, 0.15), (111.0, 0.37, 0.1), (203.0, 0.37, 0.15), (291.0, 0.37, 0.15), (37.0, 0.37, 0.15),
                  (0.0, 0.37, 0.15), (111.0, 0.63, 0.15), (203.0, 0.63, 0.1), (291.0, 0.63, 0.1), (37.0, 0.63, 0.1),
                  (0.0, 0.2, 0.15), (111.0, 0.2, 0.15), (203.0, 0.2, 0.1), (291.0, 1.0, 0.15), (111.0, 1.0, 0.15)]
VOLUME_TOL = 0.005
LEAD_EXTRA = 0.2     # radius of a lead-in cone at the face = major radius + this


# ----------------------------------------------------------------- profile and compensation
def thread_radii(d, pitch, clear_r=0.0):
    """(minor radius, major radius) of the internal basic profile d x pitch moved outwards by clear_r."""
    H = math.sqrt(3) / 2 * pitch
    return d / 2 - 5 * H / 8 + clear_r, d / 2 + clear_r


def compensation(d, pitch, allowance_d, print_hole_error_d):
    """Radial profile shift for a printed internal thread.
    print_hole_error_d: measured crest diameter of a printed coupon minus the crest (minor) diameter
        of the model it was printed from; negative when the printer makes holes smaller. Measure it
        for every thread size: it is not the same for a small and a large hole.
    allowance_d: how much larger than the basic profile the printed thread should come out.
    Returns clear_r for the model and the three crest diameters (nominal, model, expected in print)."""
    H = math.sqrt(3) / 2 * pitch
    clear_r = round((allowance_d - print_hole_error_d) / 2, 4)
    nominal = d - 5 * H / 4
    return {"clear_r": clear_r, "minor_d_nominal": round(nominal, 4), "minor_d_model": round(nominal + 2 * clear_r, 4),
            "minor_d_printed_expected": round(nominal + 2 * clear_r + print_hole_error_d, 4)}


def groove_volume(d, pitch, clear_r, length, chamfers=0, lead_extra=LEAD_EXTRA):
    """Analytic volume of the internal thread groove (between the minor and the major diameter) over
    `length`. chamfers: how many ends carry a 45 deg lead-in cone; at the radius r it removes the
    groove over the length r_maj + lead_extra - r."""
    r0, r1 = thread_radii(d, pitch, clear_r)
    n, s = 400, 0.0
    for i in range(n):
        r = r0 + (i + 0.5) * (r1 - r0) / n
        s += (pitch / 8 + 2 * (r1 - r) * TAN30) * 2 * math.pi * r * (r1 - r0) / n * (length - chamfers * (r1 + lead_extra - r)) / pitch
    return s


# ----------------------------------------------------------------- solids
def thread_sweep(d, pitch, clear_r, z0, z_lo, z_hi, turn_deg=0.0, e=0.15):
    """Helical solid with the trapezoid of the ISO basic profile (60 deg): the groove of the internal
    thread d x pitch moved outwards by clear_r, trimmed by the planes z_lo and z_hi. With clear_r = 0
    the same solid is the ridge of a nominal external thread. Phase: the groove axis passes through
    (x > 0, y = 0, z0 + k * pitch). The solid is always trimmed by a cylinder. turn_deg moves it along
    its own helix (same geometry, surface seams elsewhere); e is how far the profile dips towards the
    axis so that the cut does not end on the bore surface."""
    r_min, r_maj = thread_radii(d, pitch, clear_r)
    hw_maj, hw_in = pitch / 16, 3 * pitch / 8 + e * TAN30
    if hw_in >= pitch / 2 - 0.02:
        raise ValueError("neighbouring turns of the thread merge: lower e")
    zs = z0 - pitch * (math.ceil((z0 - z_lo) / pitch) + 2)
    turns = math.ceil((z_hi - zs) / pitch) + 1
    helix = Part.makeHelix(pitch, turns * pitch, r_min)
    helix.translate(V(0, 0, zs))
    pts = [V(r_min - e, 0, zs - hw_in), V(r_maj, 0, zs - hw_maj), V(r_maj, 0, zs + hw_maj), V(r_min - e, 0, zs + hw_in)]
    s = Part.Wire(helix).makePipeShell([Part.makePolygon(pts + [pts[0]])], True, True)
    if s.Volume < 0:
        s.reverse()
    if turn_deg:
        s.rotate(V(0, 0, 0), V(0, 0, 1), turn_deg)
        s.translate(V(0, 0, pitch * turn_deg / 360.0))
    s = s.common(cyl(r_maj + 0.5, z_hi - z_lo, (0, 0, z_lo)))
    if not s.isValid() or len(s.Solids) != 1:
        raise RuntimeError("helical solid of thread %gx%g is invalid" % (d, pitch))
    return s


def lead_chamfer(r_min, r_maj, z, up, lead_extra=LEAD_EXTRA):
    """45 deg lead-in cone: radius r_maj + lead_extra on the plane z, narrowing in the direction up
    (+1 / -1) to 0.3 inside the bore; it sticks 0.3 out of the face."""
    r_face = r_maj + lead_extra
    h = (r_face - r_min) + 0.3
    over = 0.3
    if up > 0:
        return cone(r_face + over, r_face - h, h + over, (0, 0, z - over))
    return cone(r_face - h, r_face + over, h + over, (0, 0, z - h))


def must(s, what):
    if not s.isValid() or len(s.Solids) != 1:
        raise RuntimeError("after step '%s' the body is invalid or fell into %d solids" % (what, len(s.Solids)))
    return s


def cut_internal_threads(s, specs, log=None):
    """Cut internal threads into the body s, one after another. The body must be SOLID where each
    thread goes (no pilot hole): the helical groove is cut first, the bore along the minor diameter
    after it, the lead-in cones last.

    Each spec is a dict:
      d, pitch, clear_r   thread and radial profile shift (see compensation())
      za, top             the thread runs from z = za to z = top; phase: the groove axis passes
                          through (x > 0, y = 0, za + k * pitch)
      closed_top          the thread ends in material at the plane `top` (blind hole)
      bore_top            how far the bore goes (default `top`; above the body for a through thread)
      keep                a solid the bore must not touch
      chamfer_lo / _hi    45 deg lead-in cones at za / top (the faces the thread opens on)
      lead_extra          how much wider than the major radius a lead-in cone is at the face
                          (default LEAD_EXTRA; keep it >= 0.1)
    Every groove volume is compared with the analytic one (0.5 %); on a mismatch the rows of
    SWEEP_VARIANTS are tried in turn and the build stops if none gives the right volume.
    Returns (body, total groove volume removed, analytic volume)."""
    total, total_exp = 0.0, 0.0
    for sp in specs:
        r_min, r_maj = thread_radii(sp["d"], sp["pitch"], sp["clear_r"])
        closed = sp.get("closed_top", False)
        b_top = sp.get("bore_top", sp["top"] if closed else sp["top"] + 1.0)
        extra = sp.get("lead_extra", LEAD_EXTRA)
        tools = [cyl(r_min, b_top - sp["za"] + 1.0, (0, 0, sp["za"] - 1.0))]
        if sp.get("chamfer_lo"):
            tools.append(lead_chamfer(r_min, r_maj, sp["za"], +1, extra))
        if sp.get("chamfer_hi"):
            tools.append(lead_chamfer(r_min, r_maj, sp["top"], -1, extra))
        if sp.get("keep") is not None:
            tools = [t.cut(sp["keep"]) for t in tools]
        expect = groove_volume(sp["d"], sp["pitch"], sp["clear_r"], sp["top"] - sp["za"], len(tools) - 1, extra)
        ref = s
        for t in tools:
            ref = must(ref.cut(t), "thread bore")
        tried, done = [], None
        for n_try, (turn, margin, e) in enumerate(SWEEP_VARIANTS, 1):
            try:
                tool = thread_sweep(sp["d"], sp["pitch"], sp["clear_r"], sp["za"], sp["za"] - margin,
                                    sp["top"] if closed else sp["top"] + margin, turn, e)
                out = s.cut(tool)
                for t in tools:
                    out = out.cut(t)
                removed = ref.Volume - out.Volume
            except Exception as ex:
                tried.append("%s: %s" % ((turn, margin, e), str(ex)[:50]))
                continue
            if out.isValid() and len(out.Solids) == 1 and abs(removed - expect) <= VOLUME_TOL * expect:
                done = out
                break
            tried.append("%s: %.1f" % ((turn, margin, e), removed))
        if done is None:
            raise RuntimeError("thread %gx%g: expected %.1f mm3 removed, tried: %s" % (sp["d"], sp["pitch"], expect, tried))
        if log:
            log("  thread M%gx%g: groove %.2f mm3, analytic %.2f, boolean variant %d of %d"
                % (sp["d"], sp["pitch"], removed, expect, n_try, len(SWEEP_VARIANTS)))
        s, total, total_exp = done, total + removed, total_exp + expect
    return s, total, total_exp


def male_probe(d, pitch, z0, za, zb):
    """Nominal external thread d x pitch between za and zb, in phase with an internal thread cut with
    the same z0 (its `za`). The ridge volume is checked against the analytic one like every cut."""
    r_core, r_maj = thread_radii(d, pitch, 0.0)
    core = cyl(r_core, zb - za, (0, 0, za))
    expect = groove_volume(d, pitch, 0.0, zb - za)
    tried = []
    for turn, margin, e in SWEEP_VARIANTS:
        try:
            s = core.fuse(thread_sweep(d, pitch, 0.0, z0, za, zb, turn, e))
        except Exception as ex:
            tried.append("%s: %s" % (turn, str(ex)[:50]))
            continue
        added = s.Volume - core.Volume
        if s.isValid() and len(s.Solids) == 1 and abs(added - expect) <= 0.01 * expect:
            return s
        tried.append("%s: %.1f" % (turn, added))
    raise RuntimeError("male probe %gx%g: expected %.1f mm3 added, tried: %s" % (d, pitch, expect, tried))


def thread_fit_check(body, d, pitch, clear_r, za, z_from, z_to):
    """Screw a nominal external thread (z_from..z_to, in phase with the thread cut at za) into the body.
    Proves the thread both ways: the nominal bolt does not collide, the same bolt moved by half a pitch
    does, and the smallest gap is the flank gap clear_r / 2 (smaller if the probe ends near a face)."""
    probe = male_probe(d, pitch, za, z_from, z_to)
    out = {"nominal_male_mm3": interference(body, probe),
           "male_shifted_half_pitch_mm3": interference(body, move(probe, dz=pitch / 2)),
           "min_gap": round(body.distToShape(probe)[0], 3), "flank_gap_expected": round(clear_r / 2, 3)}
    out["ok"] = bool(out["nominal_male_mm3"] == 0 and out["male_shifted_half_pitch_mm3"] > 0
                     and out["min_gap"] <= out["flank_gap_expected"] + 0.02)
    return out, probe


def tidy(s):
    """Merge the faces that booleans have split. Returns the cleaned shape, or s itself when the
    cleaned one is not a valid single solid of the same volume."""
    try:
        r = s.copy().removeSplitter()
        if r.isValid() and len(r.Solids) == 1 and abs(r.Volume - s.Volume) < 1.0:
            return r
    except Exception:
        pass
    return s


# ----------------------------------------------------------------- self-test
def _selftest():
    c = compensation(10, 1.5, 0.07, -0.176)
    assert c == {"clear_r": 0.123, "minor_d_nominal": 8.3762, "minor_d_model": 8.6222, "minor_d_printed_expected": 8.4462}, c
    r0, r1 = thread_radii(82, 2)
    assert abs(2 * r0 - 79.835) < 1e-3 and r1 == 41.0

    # 1. through thread with both lead-ins in a bush
    bush, cut, exp = cut_internal_threads(cyl(10, 9), [
        dict(d=10, pitch=1.5, clear_r=c["clear_r"], za=0.0, top=9.0, chamfer_lo=True, chamfer_hi=True)], print)
    assert abs(cut - exp) <= VOLUME_TOL * exp
    fit, _ = thread_fit_check(bush, 10, 1.5, c["clear_r"], 0.0, -4.0, 13.0)
    print("  M10x1.5 through:", fit)
    assert fit["ok"] and abs(fit["min_gap"] - c["clear_r"] / 2) < 0.02, fit
    tight, _ = thread_fit_check(cut_internal_threads(cyl(10, 9), [dict(d=10, pitch=1.5, clear_r=0.0, za=0.0, top=9.0)])[0],
                                10, 1.5, 0.0, 0.0, -4.0, 13.0)
    assert tight["min_gap"] < 0.01, tight                                   # no shift: flanks touch

    # 2. blind thread in a cup, closed by the cup floor
    cup, cut, exp = cut_internal_threads(cyl(20, 14), [
        dict(d=30, pitch=2, clear_r=0.2, za=0.0, top=10.0, closed_top=True, chamfer_lo=True)], print)
    assert abs(cut - exp) <= VOLUME_TOL * exp
    fit, _ = thread_fit_check(cup, 30, 2, 0.2, 0.0, -5.0, 9.95)
    print("  M30x2 blind:", fit)
    assert fit["ok"], fit
    assert abs(cup.common(cyl(20, 4, (0, 0, 10))).Volume - math.pi * 400 * 4) < 0.5, "the floor above a blind thread must stay whole"

    # 2a. two threads at the same height in one body (ring with spokes and a hub), small one first
    spokes = box(-19.5, -4, 6, 19.5, 4, 8)
    keep = spokes.fuse(cyl(9, 7, (0, 0, 1)))
    ring, cut, exp = cut_internal_threads(cyl(22, 8), [
        dict(d=10, pitch=1.5, clear_r=0.123, za=1.0, top=8.0, chamfer_lo=True, chamfer_hi=True),
        dict(d=36, pitch=2, clear_r=0.2, za=0.0, top=6.0, closed_top=True, bore_top=9.0, keep=keep, chamfer_lo=True)], print)
    assert abs(cut - exp) <= VOLUME_TOL * exp and ring.isValid() and len(ring.Solids) == 1

    # 3. the result survives clean-up, meshing and a second thread at another height
    both, cut, exp = cut_internal_threads(cyl(20, 14), [
        dict(d=30, pitch=2, clear_r=0.2, za=0.0, top=10.0, closed_top=True, chamfer_lo=True),
        dict(d=10, pitch=1.5, clear_r=0.123, za=10.0, top=14.0, chamfer_lo=True, chamfer_hi=True)], print)
    assert abs(cut - exp) <= VOLUME_TOL * exp
    t = tidy(both)
    assert t.isValid() and len(t.Solids) == 1 and abs(t.Volume - both.Volume) < 1.0 and both.isValid()
    rep = mesh_report(mesh_of(t, 0.01, 0.1))
    print("  mesh:", rep)
    assert rep["solid"] and not rep["non_manifold"] and rep["components"] == 1, rep
    print("fc_thread self-test OK")


if __name__ == "__main__":
    _selftest()
