"""Relief on a face of revolution without a boolean (numpy + scipy; shapely only for band_patch).

A closed mesh of a body of revolution (a tessellated FreeCAD solid, or revolve_mesh) loses the facets of
ONE face - the outside of a cylinder band or of a cone - and gets a patch in their place: a height-field
grid (a picture's brightness, a procedural pattern) or a flat drawing debossed and rolled onto the
cylinder. The patch is stitched to the vertices the neighbouring faces already have on the two boundary
circles, so the mesh stays closed and no boolean kernel is needed (works where manifold3d is not
available, and in seconds where a B-rep cut of a traced drawing runs for tens of minutes).

    P, F = shape_mesh(solid)                      # under FreeCAD's Python; or revolve_mesh(profile)
    rows, info = cylinder_rows(h01, r0, z0, height, depth, step)            # h01: 2D array 0..1, wraps in x
    P, F, info = replace_face(P, F, on_face, lower_key, rows_patch(rows))
    rows, info = cone_rows(height_fn, r_eave, z_eave, r_top, slope_deg, step, n_sym)
    patch = band_patch(recess, C, v0, v1, R, depth, z_mid)                  # shapely; save_patch / load_patch
    edge_check(F) == 0; volume(P, F); down_area(P, F); write_stl(path, P, F)

Outside faces only: the stitching winds (angle, up) right-handed, i.e. the normal points away from the
axis. The face must be bounded by two full circles (no port, hole or seam cut into it) and the relief
must stay clear of them; keep a plain margin at both ends (the `fade` arguments, the band's v0 / v1).

Self-test: python -B mesh_relief.py   (any Python with numpy + scipy; the band part needs shapely >= 2.1,
which FreeCAD 1.1's own Python has - check with an import before making a venv)
"""
import math, struct, sys

sys.dont_write_bytecode = True
import numpy as np

TAU = 2 * math.pi


# ------------------------------------------------------------------ mesh basics
def shape_mesh(shape, lin=0.03, ang=0.2):
    """FreeCAD shape -> (points, facets) as numpy arrays. Fine deflection: the boundary circles of the
    face that is replaced keep this tessellation."""
    import MeshPart
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=lin, AngularDeflection=ang, Relative=False)
    pts, fac = m.Topology
    return np.array([(p.x, p.y, p.z) for p in pts], float), np.array(fac, np.int64)


def revolve_mesh(profile, n=360):
    """Closed mesh of a profile [(r, z), ...] (closed polygon, r >= 0) turned about Z. No FreeCAD needed."""
    ids, pts = [], []
    for r, z in profile:
        if r < 1e-9:
            ids.append(np.full(n, len(pts))); pts.append((0.0, 0.0, z))
        else:
            a = np.arange(n) / n * TAU
            ids.append(len(pts) + np.arange(n))
            pts.extend(zip(r * np.cos(a), r * np.sin(a), np.full(n, z)))
    F = []
    m = len(profile)
    for i in range(m):
        A, B = ids[i], ids[(i + 1) % m]
        F.append(np.stack([A, np.roll(A, -1), B], 1)); F.append(np.stack([np.roll(A, -1), np.roll(B, -1), B], 1))
    F = np.concatenate(F)
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    P = np.array(pts, float)
    return (P, F) if volume(P, F) > 0 else (P, F[:, ::-1].copy())


def edge_check(F):
    """Directed edges not matched by exactly one reverse edge, plus degenerate facets (0 = closed, oriented)."""
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    n = int(F.max()) + 1
    code = e[:, 0] * n + e[:, 1]
    rev = e[:, 1] * n + e[:, 0]
    u, c = np.unique(code, return_counts=True)
    bad = int((c != 1).sum()) + int((~np.isin(rev, u)).sum())
    return bad + int((F[:, 0] == F[:, 1]).sum() + (F[:, 1] == F[:, 2]).sum() + (F[:, 0] == F[:, 2]).sum())


def volume(P, F):
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def down_area(P, F, limit_deg=44.0, zmin=0.05):
    """(area mm2 of facets facing the bed flatter than the limit, the flattest one in degrees from the
    bed, facet mask); z is up, facets lying on the bed are left out. Sum the mask per zone to say where."""
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    n = np.cross(b - a, c - a)
    ar = np.linalg.norm(n, axis=1) / 2
    ok = ar > 1e-12
    nz = np.zeros(len(F)); nz[ok] = n[ok, 2] / (2 * ar[ok])
    m = (nz < -math.cos(math.radians(limit_deg))) & ((a[:, 2] + b[:, 2] + c[:, 2]) / 3 > zmin)
    flat = 90.0 if not m.any() else float(np.degrees(np.arccos(np.clip(-nz[m].min(), -1, 1))))
    return float(ar[m].sum()), flat, m


def write_stl(path, P, F, header="mesh_relief"):
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    n = np.cross(b - a, c - a)
    l = np.linalg.norm(n, axis=1); l[l == 0] = 1
    rec = np.zeros(len(F), dtype=[("n", "<f4", 3), ("a", "<f4", 3), ("b", "<f4", 3), ("c", "<f4", 3), ("x", "<u2")])
    rec["n"], rec["a"], rec["b"], rec["c"] = n / l[:, None], a, b, c
    with open(path, "wb") as f:
        f.write(header.encode("ascii", "replace")[:80].ljust(80, b" "))
        f.write(struct.pack("<I", len(F)))
        f.write(rec.tobytes())


def compact(P, F):
    """Drop the vertices no facet uses (the ones of the removed face)."""
    used = np.unique(F)
    idx = np.full(len(P), -1, np.int64); idx[used] = np.arange(len(used))
    return P[used], idx[F]


# ------------------------------------------------------------------ stitching
def _zipper(a_lo, i_lo, a_hi, i_hi):
    """Triangles between two closed loops, each sorted by angle; winding (angle, up) right-handed."""
    n, m = len(i_lo), len(i_hi)
    al = np.append(a_lo, a_lo[0] + TAU); ah = np.append(a_hi, a_hi[0] + TAU)
    i = k = 0
    T = []
    while i < n or k < m:
        if k >= m or (i < n and al[i + 1] <= ah[k + 1]):
            T.append((i_lo[i], i_lo[(i + 1) % n], i_hi[k % m])); i += 1
        else:
            T.append((i_lo[i % n], i_hi[(k + 1) % m], i_hi[k])); k += 1
    return np.array(T, np.int64)


def rows_patch(rows):
    """Grid rows [(angles, points)], bottom to top -> patch for replace_face. Rows with equal counts are
    joined by quads, others (a cone whose column count drops towards the apex) by a zipper."""
    base, ids = 0, []
    for ang, pts in rows:
        ids.append((ang, base + np.arange(len(pts)))); base += len(pts)
    out = []
    for (a0, i0), (a1, i1) in zip(ids[:-1], ids[1:]):
        if len(i0) == len(i1):
            A, B, C, D = i0, np.roll(i0, -1), i1, np.roll(i1, -1)
            out.append(np.stack([A, B, C], 1)); out.append(np.stack([B, D, C], 1))
        else:
            out.append(_zipper(a0, i0, a1, i1))
    return {"P": np.vstack([p for _, p in rows]), "F": np.concatenate(out), "lo": ids[0], "hi": ids[-1]}


def replace_face(P, F, on_face, lower_key, patch):
    """Remove the facets whose three vertices satisfy on_face(points) and put the patch in their place.
    on_face(Q) -> bool per point: on the face, boundary circles included (tolerance ~1e-3 on the radius).
    lower_key(Qb) -> bool per boundary vertex: it belongs to the loop the patch's "lo" loop faces
    (the lower circle of a cylinder band, the eave circle of a cone).
    patch {"P", "F", "lo": (angles, ids), "hi": (angles, ids)}: an open band whose two edge loops are
    sorted by angle and do NOT lie on the boundary circles; each gap is closed by a zipper.
    Returns (P, F, info). Check edge_check(F) == 0 afterwards: a face with a hole or a seam cut into it
    has more than two boundary loops and does not close."""
    on = on_face(P)
    rem = on[F].all(1)
    if not rem.any():
        raise ValueError("replace_face: no facet lies on the face (check the radius / height test)")
    kept = F[~rem]
    bv = np.intersect1d(np.unique(F[rem]), np.unique(kept))
    low = lower_key(P[bv])
    loops = []
    for sel in (low, ~low):
        ids = bv[sel]
        ang = np.mod(np.arctan2(P[ids, 1], P[ids, 0]), TAU)
        o = np.argsort(ang)
        loops.append((ang[o], ids[o]))
    base = len(P)
    lo = (patch["lo"][0], patch["lo"][1] + base)
    hi = (patch["hi"][0], patch["hi"][1] + base)
    T = np.vstack([_zipper(loops[0][0], loops[0][1], lo[0], lo[1]), patch["F"] + base,
                   _zipper(hi[0], hi[1], loops[1][0], loops[1][1])])
    info = {"removed_facets": int(rem.sum()), "lower_loop": len(loops[0][1]), "upper_loop": len(loops[1][1]),
            "new_facets": len(T)}
    return np.vstack([P, patch["P"]]), np.vstack([kept, T]), info


# ------------------------------------------------------------------ height fields
def gray_height(g, lo_pct=7, hi_pct=50, hi_shift=-12.0, blur=2.0, soften=1.5):
    """Picture brightness (2D array, 0..255) -> height 0..1 that wraps in x. Dark = low. Everything above
    the hi level is flat at 1 (brick faces), everything below lo is flat at 0 (joints): the relief reads
    as the picture's structure, not as its noise."""
    from scipy import ndimage as ndi
    gb = ndi.gaussian_filter(np.asarray(g, float), blur, mode=("nearest", "wrap"))
    lo, hi = np.percentile(gb, lo_pct), np.percentile(gb, hi_pct) + hi_shift
    h = np.clip((gb - lo) / max(hi - lo, 1e-6), 0, 1)
    return ndi.gaussian_filter(h, soften, mode=("nearest", "wrap"))


def joint_rows(g, min_gap=40, level=0.45):
    """Rows (px) of the horizontal dark joints of a masonry-like picture: one minimum of the row
    brightness per joint. Cut the tile at joints, so that stacked copies meet in a joint."""
    from scipy import ndimage as ndi
    prof = ndi.gaussian_filter1d(ndi.gaussian_filter(np.asarray(g, float), 2).mean(1), 5)
    thr = prof.min() + level * (prof.max() - prof.min())
    out = []
    for i in range(1, len(prof) - 1):
        if prof[i] < thr and prof[i] <= prof[i - 1] and prof[i] < prof[i + 1]:
            if out and i - out[-1] < min_gap:
                if prof[i] < prof[out[-1]]:
                    out[-1] = i
            else:
                out.append(i)
    return out


def fit_courses(joints, mm_per_px, max_h_mm):
    """Height (px) of as many whole courses as fit max_h_mm when the tile joints[0]..joints[-1] is
    stacked; returns (height_px, courses)."""
    rows = len(joints) - 1
    if rows < 1:
        raise ValueError("fit_courses: fewer than two joints")
    edges = [0]
    while True:
        k = (len(edges) - 1) % rows
        nxt = edges[-1] + (joints[k + 1] - joints[k])
        if nxt * mm_per_px > max_h_mm:
            break
        edges.append(nxt)
    return edges[-1], len(edges) - 1


def wrap_strip(tile, wrap, height_px, shift=1 / 3):
    """A picture that does not tile -> a strip that closes around the ring and is height_px tall:
    [tile | mirrored tile] * wrap/2 (wrap must be even), vertical repeats turned by `shift` of the
    circumference each so the repeat does not show as a column. Row 0 is the top."""
    if wrap % 2:
        raise ValueError("wrap must be even: picture + mirrored picture close the ring")
    strip = np.hstack([np.hstack([tile, tile[:, ::-1]])] * (wrap // 2))
    reps = int(math.ceil(height_px / tile.shape[0]))
    stack = np.vstack([np.roll(strip, int((reps - 1 - k) * strip.shape[1] * shift), axis=1) for k in range(reps)])
    return stack[stack.shape[0] - height_px:]


def cylinder_rows(h, r0, z0, height, depth, step, fade=0.6, max_rise=0.9):
    """Grid rows for a band on a cylinder of radius r0 from z0 to z0 + height. h: 2D array 0..1, row 0 =
    top, columns wrap once around. The surface goes from r0 (h = 0) out to r0 + depth; the body must
    carry the band at r0 (the low level) with a plain step to its neighbours.
    fade: the relief runs out to 0 over this distance at both ends. max_rise: one-sided slope limit per
    row going up, as a share of the row height - 0.9 keeps every bed-facing slope steeper than 45 deg
    (the part is printed with z up); None switches it off."""
    from scipy import ndimage as ndi
    nz = max(8, int(round(height / step)))
    nc = max(64, int(round(TAU * (r0 + depth) / step)))
    zs = (np.arange(1, nz) / nz) * height                            # inner rows only
    th = np.arange(nc) / nc * TAU
    R, C = np.meshgrid((1 - zs / height) * (h.shape[0] - 1), th / TAU * h.shape[1], indexing="ij")
    hh = ndi.map_coordinates(np.asarray(h, float), [R, C], order=1, mode="grid-wrap") * depth
    hh *= np.clip(np.minimum(zs, height - zs) / fade, 0, 1)[:, None]
    if max_rise:
        dz = height / nz
        hh[0] = np.minimum(hh[0], max_rise * dz)
        for i in range(1, len(zs)):
            hh[i] = np.minimum(hh[i], hh[i - 1] + max_rise * dz)
    rows = [(th, np.stack([(r0 + hh[i]) * np.cos(th), (r0 + hh[i]) * np.sin(th), np.full(nc, z0 + z)], 1))
            for i, z in enumerate(zs)]
    return rows, {"grid": [len(zs), nc], "mean_h": round(float(hh.mean()), 3), "max_h": round(float(hh.max()), 3)}


def cone_rows(height_fn, r_eave, z_eave, r_top, slope_deg, step, n_sym=1, fade=0.8):
    """Grid rows for the outside of a cone that narrows upwards, from the eave circle (r_eave, z_eave) to
    r_top. height_fn(theta, t, r) -> height in mm along the outward normal (arrays; t = distance up the
    slope from the eave, r = local radius). n_sym: number of repeats around; the column count is a
    multiple of 4 * n_sym and is halved twice towards the apex, so the facets stay near `step`."""
    ca, sa = math.cos(math.radians(slope_deg)), math.sin(math.radians(slope_deg))
    L = (r_eave - r_top) / ca
    nt = max(8, int(round(L / step)))
    nc0 = max(1, int(round(TAU * r_eave / step / (4 * n_sym)))) * 4 * n_sym
    rows, hmax, hsum, cnt = [], 0.0, 0.0, 0
    for i in range(1, nt):
        t = L * i / nt
        r = r_eave - t * ca
        nc = nc0 if r > r_eave / 2 else (nc0 // 2 if r > r_eave / 4 else nc0 // 4)
        th = np.arange(nc) / nc * TAU
        h = height_fn(th, t, r) * min(1.0, t / fade, (L - t) / fade)
        hmax = max(hmax, float(h.max())); hsum += float(h.sum()); cnt += nc
        rn = r + h * sa                                              # outward normal = (sin a, cos a)
        rows.append((th, np.stack([rn * np.cos(th), rn * np.sin(th), z_eave + t * sa + h * ca], 1)))
    return rows, {"rows": nt - 1, "cols_eave": nc0, "slope_len": round(L, 1), "max_h": round(hmax, 2),
                  "mean_h": round(hsum / cnt, 2)}


# ------------------------------------------------------------------ a flat drawing rolled onto a cylinder
def mirror_ring(half, w, n_repeat):
    """A half tile (shapely geometry, x from 0 to w between two mirror axes of the drawing) -> the whole
    ring of n_repeat periods: half, mirrored half, half, ... The seams fall on the symmetry lines."""
    from shapely import affinity
    from shapely.ops import unary_union
    mir = affinity.scale(half, -1, 1, origin=(0, 0))
    tiles = [affinity.translate(half, k * w) if k % 2 == 0 else affinity.translate(mir, (k + 1) * w)
             for k in range(2 * n_repeat)]
    return unary_union(tiles).buffer(0.003, join_style=2).buffer(-0.003, join_style=2)


def band_patch(recess, C, v0, v1, R, depth, z_mid, col_mm=2.5, start_deg=0.0, grid=1e-4):
    """Deboss a flat drawing into the outside of a cylinder. recess: shapely geometry in the unrolled
    plane (x = arc length 0..C with C = 2 pi R, v = height about z_mid), already covering the whole
    ring; v0 < v1: the band that is replaced - keep it a little inside the flat of the face.
    The band is triangulated in columns col_mm wide (flat facets follow the cylinder), raised level and
    recess floor separately, with no added vertices, on a snapping grid, plus the recess walls.
    Returns a patch for replace_face with extras: "Pflat" (the same vertices without the recess - the
    reference for the volume check), "area" (mm2 of recess after clipping), "bounds" (v of the drawing).
    Needs shapely >= 2.1. Where the tracing step runs in another Python than the build: save_patch there,
    load_patch in the build."""
    import shapely
    from shapely import affinity
    from shapely.geometry import box
    from shapely.geometry.polygon import orient
    from shapely.ops import unary_union

    def polys_of(g):
        if g.is_empty:
            return []
        if g.geom_type == "Polygon":
            return [g]
        return [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon" and p.area > 1e-7]

    C = round(C, 4)
    ncol = int(round(C / col_mm))
    cw = C / ncol
    s = 0.37 * cw                                       # keeps symmetry seams off the column lines
    O = unary_union([affinity.translate(recess, s), affinity.translate(recess, s - C)])
    v0, v1 = round(v0, 4), round(v1, 4)
    O = shapely.intersection(shapely.set_precision(O, grid), box(0, v0, C, v1), grid_size=grid)
    ids, pts, tris = {}, [], []

    def vid(x, y, lvl):
        xr = round(x, 4)
        if abs(xr - C) < 2e-4:
            xr = 0.0
        key = (xr, round(y, 4), lvl)
        i = ids.get(key)
        if i is None:
            i = ids[key] = len(pts)
            pts.append(key)
        return i

    for j in range(ncol):
        a, e = round(j * cw, 4), (C if j == ncol - 1 else round((j + 1) * cw, 4))
        col = box(a, v0, e, v1)
        rec = shapely.intersection(O, col, grid_size=grid)
        rai = shapely.difference(col, O, grid_size=grid)
        for geom, lvl in ((rai, 0), (rec, 1)):
            for poly in polys_of(geom):
                for t in shapely.constrained_delaunay_triangles(poly).geoms:
                    c = list(t.exterior.coords)[:3]
                    if (c[1][0] - c[0][0]) * (c[2][1] - c[0][1]) - (c[2][0] - c[0][0]) * (c[1][1] - c[0][1]) < 0:
                        c = c[::-1]
                    tris.append([vid(x, y, lvl) for x, y in c])
        for poly in polys_of(rec):                      # walls along the drawing's outline, not on column lines
            poly = orient(poly, 1)
            for ring in [poly.exterior] + list(poly.interiors):
                c = list(ring.coords)
                for (xa, ya), (xb, yb) in zip(c[:-1], c[1:]):
                    if (abs(xa - a) < 1e-6 and abs(xb - a) < 1e-6) or (abs(xa - e) < 1e-6 and abs(xb - e) < 1e-6):
                        continue
                    at, ab, bt, bb = vid(xa, ya, 0), vid(xa, ya, 1), vid(xb, yb, 0), vid(xb, yb, 1)
                    tris.append([ab, bt, bb]); tris.append([ab, at, bt])
    pts = np.array(pts)
    F = np.array(tris, np.int64)
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    ang = pts[:, 0] / R + math.radians(start_deg)
    r = R - depth * pts[:, 2]
    z = z_mid + pts[:, 1]
    out = {"P": np.stack([r * np.cos(ang), r * np.sin(ang), z], 1),
           "Pflat": np.stack([R * np.cos(ang), R * np.sin(ang), z], 1), "F": F,
           "area": float(O.area), "bounds": (float(O.bounds[1]), float(O.bounds[3])) if not O.is_empty else (0.0, 0.0)}
    for name, v in (("lo", v0), ("hi", v1)):
        sel = np.where((np.abs(pts[:, 1] - v) < 1e-6) & (pts[:, 2] == 0))[0]
        a_ = np.mod(ang[sel], TAU)
        o = np.argsort(a_)
        out[name] = (a_[o], sel[o])
    return out


def save_patch(path, patch, **meta):
    """Patch -> .npz; meta = the parameters it was made for (the build compares them and refuses a stale file)."""
    np.savez(path, P=patch["P"], Pflat=patch["Pflat"], F=patch["F"], lo_ang=patch["lo"][0], lo_ids=patch["lo"][1],
             hi_ang=patch["hi"][0], hi_ids=patch["hi"][1], area=patch["area"], **meta)


def load_patch(path):
    z = np.load(path)
    p = {"P": z["P"], "Pflat": z["Pflat"], "F": z["F"], "lo": (z["lo_ang"], z["lo_ids"]),
         "hi": (z["hi_ang"], z["hi_ids"]), "area": float(z["area"])}
    return p, {k: z[k].item() for k in z.files if z[k].ndim == 0 and k != "area"}


# ------------------------------------------------------------------ self-test
def _selftest():
    rad = lambda q: np.hypot(q[:, 0], q[:, 1])
    # a cup: tray rim at r 50 (chamfered), tube band at r 20 between two steps, cone roof on top
    prof = [(0, 0), (49, 0), (50, 1), (50, 19), (49, 20), (47, 20), (47, 2.4), (21, 2.4), (21, 8), (20, 9), (20, 59),
            (21, 60), (21, 64), (40, 64), (40, 65.5), (6, 65.5 + 34 * math.tan(math.radians(50))), (0, 110)]
    P, F = revolve_mesh(prof, 720)
    assert edge_check(F) == 0 and volume(P, F) > 0, "revolve_mesh"
    v0 = volume(P, F)

    # 1. picture-like height field on the tube band
    yy, xx = np.mgrid[0:120, 0:400]
    g = 200.0 - 170.0 * ((((yy + 15) % 30) < 5) | (((xx + 50 * (((yy + 15) // 30) % 2)) % 100) < 6))
    j = joint_rows(g, min_gap=15)
    assert len(j) == 4, j
    hpx, courses = fit_courses(j, 50 / (j[-1] - j[0]) / 2, 50)
    assert courses >= 5, courses
    h = gray_height(wrap_strip(g[j[0]:j[-1]], 2, hpx), hi_shift=-5)
    rows, bi = cylinder_rows(gray_height(wrap_strip(g[j[0]:j[-1]], 2, hpx), hi_shift=-5, blur=0.3, soften=0.0), 20, 9, 50, 0.6, 0.3)
    P, F, i1 = replace_face(P, F, lambda q: (np.abs(rad(q) - 20) < 1e-3) & (q[:, 2] > 9 - 1e-6) & (q[:, 2] < 59 + 1e-6),
                            lambda q: q[:, 2] < 34, rows_patch(rows))
    assert edge_check(F) == 0, "band not closed"
    v1 = volume(P, F)
    assert 0 < v1 - v0 < TAU * 20.3 * 50 * 0.6, (v0, v1)
    _, _, dm = down_area(P, F)                                       # by zone: the test body has a flat eave
    cen = P[F].mean(1)
    ar = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1) / 2
    area = float(ar[dm & (cen[:, 2] > 9) & (cen[:, 2] < 59) & (rad(cen) < 20.8)].sum())
    assert area < 1.0, "cylinder_rows left bed-facing slopes on the band: %.2f mm2" % area
    hs = gray_height(wrap_strip(g[j[0]:j[-1]], 2, hpx), hi_shift=-5, blur=0.3, soften=0.0)   # sharp joints
    rows_raw, _ = cylinder_rows(hs, 20, 9, 50, 0.6, 0.3, max_rise=None)
    Pr, Fr, _ = replace_face(*revolve_mesh(prof, 720), lambda q: (np.abs(rad(q) - 20) < 1e-3) & (q[:, 2] > 9 - 1e-6)
                             & (q[:, 2] < 59 + 1e-6), lambda q: q[:, 2] < 34, rows_patch(rows_raw))
    _, _, dr = down_area(Pr, Fr)
    cr = Pr[Fr].mean(1)
    arr = np.linalg.norm(np.cross(Pr[Fr[:, 1]] - Pr[Fr[:, 0]], Pr[Fr[:, 2]] - Pr[Fr[:, 0]]), axis=1) / 2
    raw = float(arr[dr & (cr[:, 2] > 9) & (cr[:, 2] < 59) & (rad(cr) < 20.8)].sum())
    assert raw > 10 * max(area, 0.1), "the slope limiter has nothing to do in this test: %.2f" % raw

    # 2. procedural pattern on the cone
    ta = math.tan(math.radians(50))
    fn = lambda th, t, r: 0.8 * (0.5 + 0.5 * np.cos(12 * th)) * (0.6 + 0.4 * np.mod(t / 8.0, 1.0))
    rows, ti = cone_rows(fn, 40, 65.5, 6, 50, 0.5, n_sym=12)
    on = lambda q: (np.abs(q[:, 2] - (65.5 + (40 - rad(q)) * ta)) < 2e-3) & (rad(q) > 6 - 1e-3) & (rad(q) < 40 + 1e-3)
    P, F, i2 = replace_face(P, F, on, lambda q: rad(q) > 23, rows_patch(rows))
    assert edge_check(F) == 0, "cone not closed"
    v2 = volume(P, F)
    assert v2 > v1, (v1, v2)
    print("height fields: band %s, +%.0f mm3; cone %s, +%.0f mm3; closed" % (bi["grid"], v1 - v0, ti["cols_eave"], v2 - v1))

    # 3. a drawing debossed into the rim (needs shapely)
    try:
        import shapely
        from shapely.geometry import Point, box
    except Exception as e:
        print("band_patch skipped (no shapely in this Python: %s)" % type(e).__name__)
    else:
        C = TAU * 50
        w = C / 24
        half = Point(0.45 * w, 0).buffer(4.0).difference(Point(0.45 * w, 0).buffer(2.0)).union(box(0, -6, 2.0, 6))
        patch = band_patch(mirror_ring(half, w, 12), C, -8.7, 8.7, 50, 0.5, 10.0)
        face = lambda q: (np.abs(rad(q) - 50) < 1e-3) & (q[:, 2] > 1 - 1e-6) & (q[:, 2] < 19 + 1e-6)
        low = lambda q: q[:, 2] < 10
        Pf, Ff, _ = replace_face(P, F, face, low, dict(patch, P=patch["Pflat"]))
        P, F, i3 = replace_face(P, F, face, low, patch)
        assert edge_check(F) == 0 and edge_check(Ff) == 0, "rim not closed"
        removed = volume(Pf, Ff) - volume(P, F)
        expected = patch["area"] * 0.5 * (1 - 0.5 / 100)
        assert abs(removed / expected - 1) < 0.01, (removed, expected)
        print("band_patch: %d facets, recess %.0f mm2, removed %.1f mm3, expected %.1f; closed"
              % (len(patch["F"]), patch["area"], removed, expected))
    P, F = compact(P, F)
    assert edge_check(F) == 0
    print("mesh_relief self-test OK: %d facets" % len(F))


if __name__ == "__main__":
    _selftest()
