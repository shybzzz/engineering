# -*- coding: utf-8 -*-
"""mesh_rework.py - rework an existing print mesh without a CAD kernel.

For a part that exists only as a mesh (a received STL, a voxel remesh with a million facets, a
low-poly model) and has to be changed for printing: measured, simplified to a justified facet
count, given a new feature, engraved with line art, smoothed.

Needs numpy, scipy, shapely >= 2, manifold3d >= 3, PIL; `crossings` also needs rtree and
`deviation` trimesh.  Run with the system Python: `python -B mesh_rework.py ...`
(`-I` hides the user site-packages).

    python -B mesh_rework.py                         self-test
    python -B mesh_rework.py check part.stl          size, volume, edges, parts, genus, really
                                                     crossing facets, layer-by-layer overhang
        [--layer 0.2] [--limit 45] [--up 0,-1,0] [--no-crossings]
    python -B mesh_rework.py simplify in.stl out.stl [--tol 0.03]

As a module:
    io        load_stl, write_stl, to_manifold, manifold_from, arrays
    checks    edge_check, pinched_edges, topology, volume, crossings, layer_overhang, deviation, report
    probes    sweep, elbow_path
    cleaning  weld_arrays, reweld, split_pinched_edges, simplify_clean, simplify_no_crossings
    2D        cs_to_shapely, shapely_to_cs, polygons, prism, xz_prism, prism_rounded
    line art  read_svg_outline, line_art, thin_share, fit_scale
    smoothing occupancy, iso_tets, smooth_solid
All lengths in millimetres, z is up (the build direction).
"""
import sys
sys.dont_write_bytecode = True
import os, re, json, struct, time, itertools
import numpy as np
import manifold3d as m3
from scipy import ndimage
from shapely.geometry import Point, Polygon, box as sbox
from shapely.ops import unary_union
from shapely import affinity
from PIL import Image, ImageDraw

_REC = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])


# ----------------------------------------------------------------------------- io
def load_stl(path):
    """Binary STL -> (n, 3, 3) float32 triangle vertices. A million facets take a second."""
    with open(path, "rb") as f:
        f.read(80)
        n = struct.unpack("<I", f.read(4))[0]
        return np.fromfile(f, dtype=_REC, count=n)["v"]


def manifold_from(verts, tris):
    M = m3.Manifold(m3.Mesh(vert_properties=np.ascontiguousarray(verts, np.float32),
                            tri_verts=np.ascontiguousarray(tris, np.uint32)))
    if M.status() != m3.Error.NoError:
        raise RuntimeError("not a manifold: %s" % M.status())
    return M


def to_manifold(tri_verts, pinched=0):
    """Triangle soup -> Manifold, welded by exact coordinates (what every slicer does).
    pinched: how many edges where the body touches itself (four facets on one edge) the source
    is known to have - see pinched_edges(). manifold3d 3.5 pairs the facets round such an edge
    itself and takes the weld as it is; with pinched=n the edges are split here first (material
    stays joined to material) and more than n of them is an error."""
    uniq, inv = np.unique(tri_verts.reshape(-1, 3), axis=0, return_inverse=True)
    t = inv.reshape(-1, 3)
    if pinched:
        uniq, t, n = split_pinched_edges(uniq, t)
        if n > pinched:
            raise RuntimeError("%d pinched edges, %d allowed" % (n, pinched))
    return manifold_from(uniq, t)


def arrays(M):
    mesh = M.to_mesh()
    return (np.asarray(mesh.vert_properties, np.float32)[:, :3].copy(),
            np.asarray(mesh.tri_verts, np.int64).copy())


def write_stl(path, verts, tris, header=""):
    """Binary STL through a temp file; retries while a sync client holds the file."""
    v = verts[tris].astype("<f4")
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    rec = np.zeros(len(v), dtype=_REC)
    rec["n"] = np.where(ln > 0, n / np.maximum(ln, 1e-30), 0).astype("<f4")
    rec["v"] = v
    tmp, err = path + ".tmp", None
    for _ in range(5):
        try:
            with open(tmp, "wb") as f:
                f.write(header.encode("ascii", "replace")[:80].ljust(80, b" "))
                f.write(struct.pack("<I", len(v)))
                rec.tofile(f)
            os.replace(tmp, path)
            return
        except OSError as e:
            err = e
            time.sleep(1.5)
    raise err


# ----------------------------------------------------------------------------- checks
def edge_check(tris):
    """(bad edges, degenerate facets): every directed edge once and its reverse once."""
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    nv = int(tris.max()) + 1
    key, rkey = e[:, 0] * nv + e[:, 1], e[:, 1] * nv + e[:, 0]
    u, c = np.unique(key, return_counts=True)
    bad = int((c != 1).sum()) + int((~np.isin(rkey, u)).sum())
    deg = int(((tris[:, 0] == tris[:, 1]) | (tris[:, 1] == tris[:, 2]) | (tris[:, 0] == tris[:, 2])).sum())
    return bad, deg


def pinched_edges(tris):
    """Edges where a closed mesh touches itself: four facets on one edge, two in each direction
    (a slot whose corner meets a wall, two bodies drawn edge to edge). Returns (edges (k, 2),
    other_bad): other_bad counts every remaining defect - open edges, flipped facets, three or
    more than four facets on an edge - and must be 0 for the mesh to be repairable by
    split_pinched_edges(). A slicer says `manifold = yes` for such a file, an edge check counts
    two bad edges per pinch and a CAD mesh kernel calls it non-manifold."""
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    nv = int(tris.max()) + 1
    fwd = e[:, 0] < e[:, 1]
    key = np.minimum(e[:, 0], e[:, 1]) * nv + np.maximum(e[:, 0], e[:, 1])
    u, inv = np.unique(key, return_inverse=True)
    inv = inv.reshape(-1)
    nf = np.bincount(inv, weights=fwd, minlength=len(u))
    nb = np.bincount(inv, weights=~fwd, minlength=len(u))
    pin = (nf == 2) & (nb == 2)
    other = int((~pin & ~((nf == 1) & (nb == 1))).sum())
    return np.stack([u[pin] // nv, u[pin] % nv], 1).astype(np.int64), other


def split_pinched_edges(verts, tris):
    """Give a mesh with pinched edges an ordinary two-facets-per-edge topology without moving anything.
    Round each such edge the four facets are paired so that each pair bounds material; then the
    facets round every vertex of such an edge are sorted into fans (joined through ordinary
    edges and through those pairs) and every fan after the first gets a private copy of the
    vertex. Chains of pinched edges are handled. Returns (verts, tris, number of pinched edges).
    Welding the result by coordinates brings the pinched edges back - that is the source's
    geometry: reweld(S, pinched=n) accepts them."""
    edges, other = pinched_edges(tris)
    if other:
        raise RuntimeError("%d edges are open, flipped or shared by 3 / 5+ facets: not a pinched-edge mesh" % other)
    if len(edges) == 0:
        return verts, tris, 0
    src = np.asarray(tris, np.int64)
    P = lambda i: np.asarray(verts[i], np.float64)
    mate = {}                                           # (edge, facet) -> the facet it bounds material with
    for a, b in edges:
        a, b = int(a), int(b)
        fi = np.where((src == a).any(1) & (src == b).any(1))[0]
        pa = P(a)
        ax = (P(b) - pa) / np.linalg.norm(P(b) - pa)
        items, ref = [], None
        for i in fi:
            c = [x for x in src[i] if x != a and x != b][0]
            w = P(c) - pa
            w = w - ax * (w @ ax)
            w /= np.linalg.norm(w)
            ref = w if ref is None else ref
            ang = np.arctan2(np.cross(ref, w) @ ax, ref @ w) % (2 * np.pi)
            p = [P(x) for x in src[i]]
            n = np.cross(p[1] - p[0], p[2] - p[0])
            items.append((ang, int(i), w, n / np.linalg.norm(n)))
        items.sort(key=lambda q: q[0])
        # material lies between two angular neighbours whose normals point away from their bisector
        solid = lambda p, q: (p[3] @ (p[2] + q[2])) < 0 and (q[3] @ (p[2] + q[2])) < 0
        if solid(items[0], items[1]) and solid(items[2], items[3]):
            pairs = ((0, 1), (2, 3))
        elif solid(items[1], items[2]) and solid(items[3], items[0]):
            pairs = ((1, 2), (3, 0))
        else:
            raise RuntimeError("cannot pair the facets round the pinched edge %s - %s" % (pa.round(3), P(b).round(3)))
        for i, j in pairs:
            mate[(a, b, items[i][1])] = items[j][1]
            mate[(a, b, items[j][1])] = items[i][1]
    out = src.copy()
    extra = []
    for vert in np.unique(edges):
        vert = int(vert)
        ring = [int(i) for i in np.where((src == vert).any(1))[0]]
        root = {i: i for i in ring}

        def find(i):
            while root[i] != i:
                root[i] = root[root[i]]
                i = root[i]
            return i
        spokes = {}                                     # other end of an edge at `vert` -> its facets
        for i in ring:
            for w in src[i]:
                if w != vert:
                    spokes.setdefault(int(w), []).append(i)
        for w, fs in spokes.items():
            if len(fs) == 2:
                root[find(fs[0])] = find(fs[1])
            else:
                key = (min(vert, w), max(vert, w))
                for i in fs:
                    root[find(i)] = find(mate[(key[0], key[1], i)])
        fans = {}
        for i in ring:
            fans.setdefault(find(i), []).append(i)
        for fan in list(fans.values())[1:]:
            extra.append(verts[vert])
            new = len(verts) + len(extra) - 1
            for i in fan:
                out[i] = np.where(src[i] == vert, new, out[i])
    v2 = np.concatenate([np.asarray(verts), np.asarray(extra, dtype=np.asarray(verts).dtype).reshape(-1, 3)])
    return v2, out, int(len(edges))


def topology(tris):
    """Shells and through holes of a closed mesh: {"parts", "genus"} (genus summed over parts).
    Compare the genus with what the part should have: a ring is 1, a letter 'B' adds 2."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    used, t = np.unique(tris, return_inverse=True)
    t = t.reshape(-1, 3)
    e = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    e = np.unique(e, axis=0)
    parts, _ = connected_components(coo_matrix((np.ones(len(e), np.int8), (e[:, 0], e[:, 1])),
                                               shape=(len(used), len(used))), directed=False)
    chi = len(used) - len(e) + len(t)
    return {"parts": int(parts), "genus": int(parts - chi // 2)}


def volume(verts, tris):
    """Signed volume in double (single-precision mesh kernels are off by 1e-4 of it)."""
    v = verts[tris].astype(np.float64)
    return float(np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum() / 6)


DEPTH = 1e-7      # mm: an edge must come out this far on both sides of a facet to count as crossing


def crossings(verts, tris):
    """Pairs of facets where an edge of one really passes through the inside of the other; one
    box (lo, hi) per pair. float64 on float32 coordinates: differences and products are exact,
    so the signs are reliable. This is the referee for a CAD mesh kernel that reports
    "self-intersections" on thin facets passing within a micrometre of each other."""
    from rtree import index
    v = verts[tris].astype(np.float64)
    lo, hi = v.min(1), v.max(1)
    pr = index.Property()
    pr.dimension = 3
    tree = index.Index(((i, (*lo[i], *hi[i]), None) for i in range(len(v))), properties=pr)
    I, J = [], []
    for i in range(len(v)):
        hits = [j for j in tree.intersection((*lo[i], *hi[i])) if j > i]
        I += [i] * len(hits)
        J += hits
    I, J = np.asarray(I, np.int64), np.asarray(J, np.int64)
    pair_pts = {}

    def pierce(A, B, ia, ib):                      # edges of A against triangles B
        a, b, c = v[B, 0], v[B, 1], v[B, 2]
        n = np.cross(b - a, c - a)
        nn = np.einsum("ij,ij->i", n, n)
        ok = nn > 0
        ln = np.sqrt(np.where(ok, nn, 1.0))
        for e in range(3):
            p, q = v[A, e], v[A, (e + 1) % 3]
            dp = np.einsum("ij,ij->i", n, p - a) / ln
            dq = np.einsum("ij,ij->i", n, q - a) / ln
            m = ok & (((dp > DEPTH) & (dq < -DEPTH)) | ((dp < -DEPTH) & (dq > DEPTH)))
            if not m.any():
                continue
            k = np.where(m)[0]
            t = dp[k] / (dp[k] - dq[k])
            x = p[k] + t[:, None] * (q[k] - p[k])
            ins = np.ones(len(k), bool)
            for u, w in ((a, b), (b, c), (c, a)):
                ins &= np.einsum("ij,ij->i", n[k], np.cross(w[k] - u[k], x - u[k])) / nn[k] > 1e-9
            for kk, xx in zip(k[ins], x[ins]):
                pair_pts.setdefault((int(ia[kk]), int(ib[kk])), []).append(xx)
    step = 200000
    for s0 in range(0, len(I), step):
        ii, jj = I[s0:s0 + step], J[s0:s0 + step]
        pierce(ii, jj, ii, jj)
        pierce(jj, ii, ii, jj)
    boxes = []
    for pts in pair_pts.values():
        pts = np.asarray(pts)
        boxes.append((pts.min(0), pts.max(0)))
    return boxes


def turned(M, up):
    """The body turned so that the model direction `up` points to +z, lowest point on z = 0."""
    u = np.asarray(up, np.float64)
    u = u / np.linalg.norm(u)
    a = np.array([1.0, 0.0, 0.0]) if abs(u[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e1 = np.cross(a, u)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(u, e1)
    v, t = arrays(M)
    w = v.astype(np.float64) @ np.stack([e1, e2, u], 1)
    w[:, 2] -= w[:, 2].min()
    return manifold_from(w, t)


def _hang(q, carried, allow):
    """How a flagged patch hangs. reach_mm: how far its farthest point lies from the layer below.
    kind: "bridge" - that point lies between carried material, the lines land on both sides and
    the reach is half the span; "tip" - it sticks out beyond what carries the patch, every line
    ends in the air and the reach is the whole unsupported length; "mid-air" - nothing below."""
    if carried.is_empty:
        return {"reach_mm": None, "kind": "mid-air"}
    pts = [Point(c) for c in np.asarray(q.exterior.segmentize(0.05).coords)[:-1]]
    d = [carried.distance(c) for c in pts]
    i = int(np.argmax(d))
    foot = q.buffer(0.05).intersection(carried)
    if foot.is_empty:
        return {"reach_mm": round(float(d[i]) + allow, 2), "kind": "mid-air"}
    kind = "bridge" if foot.convex_hull.buffer(0.01).contains(pts[i]) else "tip"
    return {"reach_mm": round(float(d[i]) + allow, 2), "kind": kind}


def layer_overhang(M, layer=0.2, limit_deg=45.0, min_area=0.05, up=None, where=None):
    """What a slicer flags: for every layer, the part of it lying further out than the layer
    below can carry (layer * tan(limit) + 0.03). Catches what a facet-angle test misses: a ring
    that starts in mid-air, feet of letters, ceilings of grooves on a vertical face.
    up: model direction that points up in the print (None = +z as modelled).
    where(polygon) -> name: sort the flagged patches by place (e.g. by centroid).
    Every patch also says how it hangs (reach_mm, kind - see _hang). The flagged AREA is small
    for a thin edge that starts in the air and grows sideways (a band across a channel on a
    leaning face: 0.3-1.2 mm per layer was under 1 mm2 in all); read max_tip_mm and
    max_bridge_span_mm for those, and compare them between the variants of the edge."""
    if up is not None:
        M = turned(M, up)
    reach = layer * np.tan(np.radians(limit_deg)) + 0.03
    bb = M.bounding_box()
    zs = np.arange(bb[2] + layer / 2, bb[5], layer)
    prev = M.slice(float(zs[0]))
    first = cs_to_shapely(prev)
    total, found, by_place = 0.0, [], {}
    for z in zs[1:]:
        cur = M.slice(float(z))
        grown = prev.offset(reach, m3.JoinType.Round, 2.0, 12)
        flagged = [q for q in polygons(cs_to_shapely(cur - grown)) if q.area >= min_area]
        carried = cs_to_shapely(grown) if flagged else None
        prev = cur
        for q in flagged:
            b = q.bounds
            total += q.area
            item = {"z_mm": round(float(z - layer / 2), 2), "area_mm2": round(q.area, 2),
                    "x_mm": [round(b[0], 1), round(b[2], 1)], "y_mm": [round(b[1], 1), round(b[3], 1)]}
            item.update(_hang(q, carried, reach))
            if where is not None:
                item["where"] = where(q)
                by_place[item["where"]] = by_place.get(item["where"], 0.0) + q.area
            found.append(item)
    found.sort(key=lambda f: -f["area_mm2"])
    fb = first.bounds if not first.is_empty else (0, 0, 0, 0)
    tips = sorted((f for f in found if f["kind"] == "tip"), key=lambda f: -f["reach_mm"])
    spans = [2 * f["reach_mm"] for f in found if f["kind"] == "bridge"]
    out = {"layer_mm": layer, "limit_deg": limit_deg, "flagged_total_mm2": round(total, 1),
           "patches": len(found), "worst": found[:8],
           "max_tip_mm": tips[0]["reach_mm"] if tips else 0.0, "worst_tips": tips[:5],
           "max_bridge_span_mm": round(max(spans), 2) if spans else 0.0,
           "mid_air_patches": sum(1 for f in found if f["kind"] == "mid-air"),
           "first_layer_mm2": round(first.area, 1),
           "first_layer_box_mm": [round(fb[2] - fb[0], 2), round(fb[3] - fb[1], 2)]}
    if where is not None:
        out["flagged_by_place_mm2"] = {k: round(a, 1) for k, a in sorted(by_place.items())}
    return out


def sweep(points, dia, segments=32):
    """A round wire, cable or gauge pin along a polyline of (x, y, z) points - the probe solid for
    "does it pass?": `(body ^ sweep(...)).volume()` must be 0. Run the same probe on the part
    before the change as well: there it must collide, or the probe tests nothing."""
    ball = m3.Manifold.sphere(dia / 2.0, segments)
    pts = [tuple(float(c) for c in p) for p in points]
    return m3.Manifold.batch_boolean([m3.Manifold.batch_hull([ball.translate(p), ball.translate(q)])
                                      for p, q in zip(pts[:-1], pts[1:])], m3.OpType.Add)


def elbow_path(axis_xy, z_from, z_run, bend_r, azimuth_deg, run, n=18):
    """Centre line of a wire that comes along a vertical axis from z_from, turns through a
    quarter circle of radius bend_r and runs `run` mm at height z_run in the direction
    azimuth_deg (0 = +x, 90 = +y). z_run = wire radius + 0.02 lays it on a surface at z = 0.
    Sweep azimuth_deg to get the fan of directions in which the wire can leave."""
    s = 1.0 if z_from > z_run else -1.0
    ca, sa = np.cos(np.radians(azimuth_deg)), np.sin(np.radians(azimuth_deg))
    tz = [(0.0, z_from), (0.0, z_run + s * bend_r)]
    for i in range(1, n + 1):
        a = np.radians(90.0 * i / n)
        tz.append((bend_r - bend_r * np.cos(a), z_run + s * (bend_r - bend_r * np.sin(a))))
    tz.append((bend_r + run, z_run))
    return [(axis_xy[0] + t * ca, axis_xy[1] + t * sa, z) for t, z in tz]


def deviation(src_tri_verts, verts, tris, n=60000, seed=1, keep=None):
    """One-sided distance: points of the source surface -> the new surface (needs trimesh).
    Run it both ways; 'source -> new' shows what vanished, 'new -> source' what was invented."""
    import trimesh
    pts = src_tri_verts.reshape(-1, 3)
    if keep is not None:
        pts = pts[keep(pts)]
    rng = np.random.default_rng(seed)
    pts = pts[rng.choice(len(pts), min(n, len(pts)), replace=False)].astype(np.float64)
    mesh = trimesh.Trimesh(verts.astype(np.float64), tris, process=False)
    _, d, _ = trimesh.proximity.closest_point(mesh, pts)
    return {"max_mm": round(float(d.max()), 4), "p999_mm": round(float(np.quantile(d, 0.999)), 4),
            "mean_mm": round(float(d.mean()), 4), "points": int(len(pts))}


def report(tri_verts, layer=0.2, limit_deg=45.0, up=None, with_crossings=True):
    """Everything about a file in one dict; the mesh is welded by exact coordinates first."""
    uniq, inv = np.unique(tri_verts.reshape(-1, 3), axis=0, return_inverse=True)
    t = inv.reshape(-1, 3)
    bad, deg = edge_check(t)
    pe, other = pinched_edges(t)
    r = {"triangles": int(len(t)), "points": int(len(uniq)),
         "size_mm": [round(float(x), 3) for x in uniq.max(0) - uniq.min(0)],
         "min_mm": [round(float(x), 3) for x in uniq.min(0)],
         "volume_mm3": round(volume(uniq, t), 1), "bad_edges": bad, "degenerate_facets": deg}
    if len(pe):                                    # the body touches itself there: report, do not repair
        r["pinched_edges"] = [[[round(float(x), 3) for x in uniq[a]], [round(float(x), 3) for x in uniq[b]]]
                              for a, b in pe[:20]]
        r["bad_edges_other_than_pinched"] = other
        if other == 0:
            uniq, t, _ = split_pinched_edges(uniq, t)
            bad = 0
    if bad == 0:
        r.update(topology(t))
        e = np.linalg.norm(uniq[t] - uniq[t[:, [1, 2, 0]]], axis=2)
        r["edge_mm"] = {"median": round(float(np.median(e)), 3), "max": round(float(e.max()), 3)}
        if with_crossings:
            r["really_crossing_pairs"] = len(crossings(uniq, t))
        try:
            r["layer_check"] = layer_overhang(manifold_from(uniq, t), layer, limit_deg, up=up)
        except RuntimeError as e:
            r["layer_check"] = str(e)
    return r


# ----------------------------------------------------------------------------- cleaning
WELD = 1e-5       # mm: vertices closer than this are one vertex (float32 resolves ~2e-6 at 25 mm)


def weld_arrays(v, t):
    """Weld vertices closer than WELD, drop the facets that collapse and the zero-thickness flaps
    this leaves (two facets on the same three vertices, facing opposite ways)."""
    from scipy.spatial import cKDTree
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    pairs = cKDTree(v.astype(np.float64)).query_pairs(WELD, output_type="ndarray")
    n = len(v)
    _, lab = connected_components(coo_matrix((np.ones(len(pairs), np.int8), (pairs[:, 0], pairs[:, 1])),
                                             shape=(n, n)), directed=False)
    first = np.unique(lab, return_index=True)[1]
    uniq, t2 = v[first], lab[t]
    t2 = t2[(t2[:, 0] != t2[:, 1]) & (t2[:, 1] != t2[:, 2]) & (t2[:, 0] != t2[:, 2])]
    flaps = 0
    while True:
        key = np.sort(t2, axis=1)
        _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
        inv = inv.reshape(-1)
        even = ((t2[:, 0] < t2[:, 1]).astype(np.int8) + (t2[:, 1] < t2[:, 2]) + (t2[:, 2] < t2[:, 0])) == 2
        n_even = np.bincount(inv, weights=even, minlength=len(cnt))
        drop = ((cnt == 2) & (n_even == 1))[inv]
        if not drop.any():
            break
        flaps += int(drop.sum()) // 2
        t2 = t2[~drop]
    used = np.unique(t2)
    remap = np.full(len(uniq), -1, np.int64)
    remap[used] = np.arange(len(used))
    return uniq[used], remap[t2], n - len(first), flaps


def reweld(S, pinched=0):
    """Run this on every boolean result before writing it. The STL stores float32 triangles and
    every program welds them by coordinates: vertices a boolean left closer than float32 can
    tell apart coincide there, and a CAD program then reads the file as non-manifold with dozens
    of components although a slicer accepts it. Weld them here and require every edge to be
    shared by exactly two facets.
    pinched: the number of pinched edges the SOURCE had (pinched_edges) - the result may keep
    that many and nothing else; the returned body has them split, the written file has them
    again. Without it such a result fails the first weld and goes on to the simplification
    steps below: the facet count drops and the pinch is rebuilt, or the call raises."""
    log = []
    for attempt in range(6):
        v, t = arrays(S)
        uniq, t2, merged, flaps = weld_arrays(v, t)
        clean = edge_check(t2)[0] == 0
        if not clean and pinched:
            pe, other = pinched_edges(t2)
            if other == 0 and len(pe) <= pinched:
                uniq, t2, _ = split_pinched_edges(uniq, t2)
                clean = True
        if clean:
            W = m3.Manifold(m3.Mesh(vert_properties=np.ascontiguousarray(uniq, np.float32),
                                    tri_verts=np.ascontiguousarray(t2, np.uint32)))
            if W.status() == m3.Error.NoError:
                parts = W.decompose()
                if len(parts) > 1:
                    W = m3.Manifold.compose([q for q in parts if q.volume() > 1e-3])
                return W
            log.append("attempt %d: edges ok, manifold3d says %s" % (attempt, W.status()))
        else:
            log.append("attempt %d: %d bad edges, %d merged vertices, %d flaps" % (
                attempt, edge_check(t2)[0], merged, flaps))
        S = S.simplify(2e-6 * 10 ** attempt)        # merges the near-coincident vertices properly
    raise RuntimeError("welding to float32 does not give a manifold: " + "; ".join(log))


def simplify_clean(M, tol):
    """Bounded-error simplification (the surface moves by at most tol); handles thinner than
    the tolerance collapse into zero-volume scraps, which are dropped."""
    S = M.simplify(tol)
    parts = S.decompose()
    keep = [p for p in parts if p.volume() > 1e-3]
    dropped = len(parts) - len(keep)
    if dropped:
        S = m3.Manifold.compose(keep)
    if S.status() != m3.Error.NoError:
        raise RuntimeError("simplify: %s" % S.status())
    return S, dropped


def box_union(boxes, pad):
    cubes = [m3.Manifold.cube(tuple(float(x) for x in (hi - lo + 2 * pad))).translate(tuple(float(x) for x in (lo - pad)))
             for lo, hi in boxes]
    return m3.Manifold.batch_boolean(cubes, m3.OpType.Add) if len(cubes) > 1 else cubes[0]


PADS = ((0.15, 0.30), (0.17, 0.34), (0.13, 0.27), (0.20, 0.39), (0.11, 0.23), (0.24, 0.45), (0.09, 0.31))


def simplify_no_crossings(raw, tol, max_iter=10, log=print):
    """Simplify, then look for facets that cross: features thinner than the tolerance (slots,
    steps, slits between letters) fold over, and a lower tolerance does not cure it. Such places
    are cut out before simplifying and put back with the exact source geometry. The two box
    sizes are varied until the seam welds cleanly in float32. Returns (Manifold, info)."""
    boxes, hist, scraps, pads_used = [], [], 0, None
    for it in range(max_iter):
        if boxes:
            last = None
            for cut, put in PADS:
                try:
                    S, sc = simplify_clean(raw - box_union(boxes, cut), tol)
                    v, t = arrays(S)
                    S = m3.Manifold(m3.Mesh(vert_properties=v, tri_verts=t.astype(np.uint32)))   # default tolerance again
                    S = reweld(S + (raw ^ box_union(boxes, put)))
                    pads_used = (cut, put)
                    break
                except RuntimeError as e:
                    last = e
                    if log:
                        log("      pass %d, %d patches, pads %s: %s" % (it, len(boxes), (cut, put), str(e)[-60:]))
            else:
                raise last
        else:
            S, sc = simplify_clean(raw, tol)
            S = reweld(S)
        scraps += sc
        v, t = arrays(S)
        found = crossings(v, t)
        hist.append(len(found))
        if not found:
            return S, {"tolerance_mm": tol, "triangles": int(len(t)), "crossing_pairs_per_pass": hist,
                       "exact_patches": len(boxes), "patch_pads_mm": pads_used,
                       "zero_volume_scraps_dropped": scraps}
        boxes += found
    raise RuntimeError("crossing facets remain after %d passes: %s" % (max_iter, hist))


# ----------------------------------------------------------------------------- 2D helpers
def polygons(geom):
    return [p for p in getattr(geom, "geoms", [geom]) if p.geom_type == "Polygon" and not p.is_empty]


def cs_to_shapely(cs):
    """manifold3d CrossSection (e.g. Manifold.slice(z)) -> shapely, holes by even-odd."""
    geom = Polygon()
    cont = [np.asarray(c, np.float64) for c in cs.to_polygons()]
    cont = [c for c in cont if len(c) >= 3]
    for c in sorted(cont, key=lambda c: -abs(Polygon(c).area)):
        geom = geom.symmetric_difference(Polygon(c).buffer(0))
    return geom


def shapely_to_cs(geom):
    cont = []
    for g in polygons(geom):
        cont.append(np.asarray(g.exterior.coords)[:-1])
        for r in g.interiors:
            cont.append(np.asarray(r.coords)[:-1])
    return m3.CrossSection(cont, m3.FillRule.EvenOdd)


def prism(geom, z0, z1):
    """A polygon drawn in (x, y), extruded from z0 to z1."""
    return shapely_to_cs(geom).extrude(z1 - z0).translate((0.0, 0.0, z0))


def xz_prism(poly_xz, y0, y1):
    """A polygon drawn in the (x, z) plane, extruded along y from y0 to y1."""
    return shapely_to_cs(poly_xz).extrude(y1 - y0).rotate((90.0, 0.0, 0.0)).translate((0.0, y1, 0.0))


def prism_rounded(plan, profile_xz, y0, y1, r, z0=-1e3, z1=1e3, sphere_segments=48, simplify=0.004):
    """A body that is a plan outline (x, y) cut by a side profile (x, z), with EVERY convex edge
    rounded by r: an opening with a ball. Plan and profile are shrunk by r with shapely (exact
    for a prism cut by a prism), the body is grown back with a sphere. About a second.
    The end that will sit inside another body must be made longer by r + 0.5 and trimmed after."""
    if r <= 0:
        return prism(plan, z0, z1) ^ xz_prism(profile_xz, y0, y1)
    plan_in, prof_in = plan.buffer(-r, 32), profile_xz.buffer(-r, 32)
    if plan_in.is_empty or prof_in.is_empty or plan_in.geom_type != "Polygon" or prof_in.geom_type != "Polygon":
        raise ValueError("r = %.2f is too big for this outline" % r)
    core = prism(plan_in, z0, z1) ^ xz_prism(prof_in, y0, y1)
    body = core.minkowski_sum(m3.Manifold.sphere(r, sphere_segments)).simplify(simplify)
    if body.status() != m3.Error.NoError or len(body.decompose()) != 1 or body.genus() != len(plan_in.interiors):
        raise RuntimeError("the rounded body is not one simple body")
    return body


# ----------------------------------------------------------------------------- line art
def read_svg_outline(path):
    """One <path> with M / L / Z only (traced line art), even-odd fill -> shapely geometry in
    SVG units, y down. For curves use fc_svg.py's parser and feed its polygons the same way."""
    s = open(path, encoding="utf-8").read()
    d = re.search(r'\sd="([^"]+)"', s).group(1)
    if set(re.findall(r"[A-Za-z]", d)) - set("MLZ"):
        raise RuntimeError("the SVG path has commands other than M / L / Z")
    geom = Polygon()
    for part in re.split(r"(?=M)", d):
        pts = np.array(re.findall(r"(-?[\d.]+)[ ,](-?[\d.]+)", part), float)
        if len(pts) >= 3:
            geom = geom.symmetric_difference(Polygon(pts).buffer(0))
    return geom


def thin_share(G, w):
    """Share of the drawing's area that lies in strokes thinner than w."""
    return G.difference(G.buffer(-w / 2, 8).buffer(w / 2 * 1.08, 8)).area / G.area


def line_art(G, min_stroke, min_gap, drop=0.0, min_island=0.0, min_hole=0.0, simplify=0.01,
             wide_x=1.0, wide_gap=None):
    """Line art -> something a nozzle can draw (raised lines, or grooves with ridges between).
    G is the drawing already at its final size, in mm.
    drop        hairlines thinner than this are left out FIRST (otherwise hatching, thickened,
                fills in to a blob);
    min_stroke  thinner strokes are thickened to it, in steps of half-width, so that strokes
                that are wide enough stay as drawn;
    min_gap     narrower gaps between strokes are closed;
    min_island / min_hole  specks are dropped, pin holes filled (mm^2).
    wide_x / wide_gap > 1: min_stroke / min_gap are the limits measured along y; along x they
    are that many times bigger (for a face that is vertical in the print: x = in the layer,
    y = the build direction). The drawing is squeezed in x, treated, stretched back."""
    sx = lambda g, f: affinity.scale(g, f, 1.0, origin=(0, 0)) if f != 1.0 else g
    wide_gap = wide_x if wide_gap is None else wide_gap
    if drop > 0:
        G = G.buffer(-drop / 2, 8).buffer(drop / 2 * 1.05, 8).intersection(G)
    G = sx(G, 1.0 / wide_x)
    r = min_stroke / 2
    step = 0.05 if r >= 0.15 - 1e-9 else 0.025
    steps = np.arange(step, r - 1e-9, step).tolist() + [r]
    parts, prev = [G], 0.0
    for rk in steps:
        thin = G.difference(G.buffer(-rk, 8).buffer(rk * 1.08, 8))     # half-width below rk
        if not thin.is_empty:
            parts.append(thin.buffer(r - prev, 8))
        prev = rk
    A = sx(sx(unary_union(parts), wide_x), 1.0 / wide_gap)
    A = sx(A.buffer(min_gap / 2, 8).buffer(-min_gap / 2, 8), wide_gap)
    keep = [Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area >= min_hole])
            for p in polygons(A) if p.area >= min_island]
    return unary_union(keep).simplify(simplify).buffer(0)


def fit_scale(G0, inner, grow=0.0, flip_x=False, flip_y=True):
    """Largest scale (mm per drawing unit) at which the drawing ITSELF, not its box, lies inside
    the outline `inner`, centred on the outline's box. Returns (scale, placed geometry).
    flip_y: SVG y runs down. flip_x: mirror, for a face seen from behind. A back face read
    after turning the part over like a page is flip_x and flip_y both inverted (a half turn)."""
    b, ib = G0.bounds, inner.bounds
    cx, cy = (ib[0] + ib[2]) / 2, (ib[1] + ib[3]) / 2
    k = min((ib[2] - ib[0]) / (b[2] - b[0]), (ib[3] - ib[1]) / (b[3] - b[1]))
    G0 = affinity.translate(G0, -(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2)
    for _ in range(200):
        G = affinity.translate(affinity.scale(G0, -k if flip_x else k, -k if flip_y else k, origin=(0, 0)), cx, cy)
        if G.buffer(grow, 4).within(inner):
            return k, G
        k *= 0.99
    raise RuntimeError("the drawing does not fit the outline at any size tried")


# ----------------------------------------------------------------------------- smoothing a solid
def occupancy(M, lo, hi, cell=0.1, cell_z=None, ss=4, zsub=2):
    """Material (1) or air (0) on a grid, sampled from sections of the mesh and averaged over
    each cell (ss x ss pixels, zsub levels). Returns F[z, y, x], origin (centre of cell 0, 0, 0)
    and spacing (dx, dy, dz)."""
    cell_z = cell if cell_z is None else cell_z
    nx, ny = int(np.ceil((hi[0] - lo[0]) / cell)), int(np.ceil((hi[1] - lo[1]) / cell))
    nz = int(np.ceil((hi[2] - lo[2]) / cell_z))
    f = cell / ss
    area = lambda q: 0.5 * float(np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]))
    F = np.zeros((nz, ny, nx), np.float32)
    for k in range(nz):
        for j in range(zsub):
            z = lo[2] + (k + (j + 0.5) / zsub) * cell_z
            cont = [np.asarray(q, np.float64) for q in M.slice(float(z)).to_polygons()]
            cont = [q for q in cont if len(q) >= 3]
            if not cont:
                continue
            im = Image.new("L", (nx * ss, ny * ss), 0)
            dr = ImageDraw.Draw(im)
            # PIL puts pixel centres on integer coordinates and fills edges inclusively: map with -0.5
            for q in sorted(cont, key=lambda q: -abs(area(q))):        # big first: holes lie in islands
                dr.polygon([((x - lo[0]) / f - 0.5, (y - lo[1]) / f - 0.5) for x, y in q],
                           fill=255 if area(q) > 0 else 0)
            F[k] += (np.asarray(im, np.float32) / 255.0).reshape(ny, ss, nx, ss).mean((1, 3)) / zsub
    return F, (lo[0] + cell / 2, lo[1] + cell / 2, lo[2] + cell_z / 2), (cell, cell, cell_z)


def iso_tets(F, level, origin, spacing):
    """The closed surface of {F > level} by marching tetrahedra: six per cell with the same
    diagonals in every cell, every vertex on a grid edge and shared through that edge, so the
    mesh is watertight by construction. F[z, y, x] must be <= level on the whole border.
    Returns vertices (x, y, z) and triangles with normals pointing out of {F > level}."""
    nz, ny, nx = F.shape
    Ff = np.ascontiguousarray(F, np.float64).ravel().copy()
    Ff[Ff == level] = level - 1e-7
    insf = Ff > level
    ins = insf.reshape(F.shape)
    any_, all_ = np.zeros((nz - 1, ny - 1, nx - 1), bool), np.ones((nz - 1, ny - 1, nx - 1), bool)
    for dz, dy, dx in itertools.product((0, 1), repeat=3):
        s = ins[dz:nz - 1 + dz, dy:ny - 1 + dy, dx:nx - 1 + dx]
        any_ |= s
        all_ &= s
    act = np.argwhere(any_ & ~all_)
    base = (act[:, 0] * ny + act[:, 1]) * nx + act[:, 2]
    off = lambda d: (int(d[0]) * ny + int(d[1])) * nx + int(d[2])
    unit = np.eye(3, dtype=np.int64)
    pos = lambda q: np.stack([q % nx, (q // nx) % ny, q // (nx * ny)], 1).astype(np.float64)
    ea, eb, towards = [], [], []
    for perm in itertools.permutations(range(3)):
        d1 = unit[perm[0]]
        d2 = d1 + unit[perm[1]]
        nodes = np.stack([base, base + off(d1), base + off(d2), base + off((1, 1, 1))], 1)
        s = insf[nodes]
        cnt = s.sum(1)
        for k_in in (1, 2, 3):
            sel = cnt == k_in
            if not sel.any():
                continue
            nn = np.take_along_axis(nodes[sel], np.argsort(~s[sel], axis=1, kind="stable"), 1)   # inside first
            pairs = {1: [((0, 1), (0, 2), (0, 3))], 3: [((3, 0), (3, 1), (3, 2))],
                     2: [((0, 2), (0, 3), (1, 3)), ((0, 2), (1, 3), (1, 2))]}[k_in]
            pi = pos(nn.reshape(-1)).reshape(-1, 4, 3)
            out = pi[:, k_in:].mean(1) - pi[:, :k_in].mean(1)
            for tri in pairs:
                ea.append(np.stack([nn[:, q[0]] for q in tri], 1))
                eb.append(np.stack([nn[:, q[1]] for q in tri], 1))
                towards.append(out)
    ea, eb, towards = np.concatenate(ea), np.concatenate(eb), np.concatenate(towards)
    lo, hi = np.minimum(ea, eb), np.maximum(ea, eb)
    uk, inv = np.unique(lo.reshape(-1) * np.int64(Ff.size) + hi.reshape(-1), return_inverse=True)
    a, b = uk // Ff.size, uk % Ff.size
    t = np.clip((level - Ff[a]) / (Ff[b] - Ff[a]), 0.02, 0.98)      # never on a grid node: no zero-area facets
    V = pos(a) + t[:, None] * (pos(b) - pos(a))
    tris = inv.reshape(-1, 3)
    tv = V[tris]
    flip = np.einsum("ij,ij->i", np.cross(tv[:, 1] - tv[:, 0], tv[:, 2] - tv[:, 0]), towards) < 0
    tris[flip] = tris[flip][:, [0, 2, 1]]
    return V * np.array(spacing) + np.array(origin), tris


def smooth_solid(M, lo, hi, sigma, cell=0.1, cell_z=None, simplify=0.02, edit=None, log=None):
    """The part of the body inside the box lo..hi, smoothed AS A SOLID: the occupancy is blurred
    with a 3D gaussian of radius sigma and the 0.5 level is drawn again. Voxel steps and facets
    go, upright walls stay upright and flat tops flat, every edge and inner corner gets a radius
    of about sigma, slits narrower than ~1.3 sigma close. (Blurring a height map instead turns
    walls into ramps.)
    The field is sampled 3 sigma beyond the box, so the piece's faces on the box are exact
    planes: choose the box so that its faces run through solid material or free air only, then
    `reweld((M - box) + piece)` has no seam. edit(F, origin, spacing) may change the field
    before the blur (e.g. make a region solid so that a fillet does not climb over a rim).
    Returns (piece, info); the piece is simplified with simplify_no_crossings."""
    cell_z = cell if cell_z is None else cell_z
    lo, hi = np.asarray(lo, np.float64), np.asarray(hi, np.float64)
    pad = np.array([np.ceil(3 * sigma / cell) + 2, np.ceil(3 * sigma / cell) + 2, np.ceil(3 * sigma / cell_z) + 2])
    sp = np.array([cell, cell, cell_z])
    F, origin, spacing = occupancy(M, lo - pad * sp, hi + pad * sp, cell, cell_z)
    if edit is not None:
        F = edit(F, origin, spacing)
    if sigma > 0:
        F = ndimage.gaussian_filter(F, (sigma / cell_z, sigma / cell, sigma / cell), mode="nearest")
    F[0] = F[-1] = 0.0
    F[:, 0] = F[:, -1] = 0.0
    F[:, :, 0] = F[:, :, -1] = 0.0
    V, T = iso_tets(F, 0.5, origin, spacing)
    raw = manifold_from(V, T)
    S, info = simplify_no_crossings(raw, simplify, log=log) if simplify else (raw, {})
    box = m3.Manifold.cube(tuple(float(x) for x in hi - lo)).translate(tuple(float(x) for x in lo))
    piece = S ^ box
    info.update({"sigma_mm": sigma, "cell_mm": [cell, cell, cell_z], "iso_triangles": int(len(T)),
                 "piece_triangles": int(piece.num_tri()), "piece_volume_mm3": round(piece.volume(), 2)})
    return piece, info, box


# ----------------------------------------------------------------------------- self-test / CLI
def _selftest():
    ok = lambda name, cond, extra="": print("  %-46s %s %s" % (name, "ok" if cond else "FAILED", extra)) or cond
    good = True
    cube = lambda x0, y0, z0, x1, y1, z1: m3.Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))

    # a plate with a staircase "bevel" in 0.1 mm steps (what a voxel remesh looks like) and a hole
    plate = cube(0, 0, 0, 30, 12, 3)
    stairs = m3.Manifold.batch_boolean([cube(4 + 0.1 * i, 2, 3 - 0.01, 16 - 0.1 * i, 10, 3 + 0.1 * (i + 1))
                                        for i in range(25)], m3.OpType.Add)
    hole = prism(Polygon([(22 + 2 * np.cos(a), 6 + 2 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 49)[:-1]]), -1, 4)
    M = reweld(plate + stairs - hole)
    v, t = arrays(M)
    good &= ok("edge check, one part, genus 1", edge_check(t) == (0, 0) and topology(t) == {"parts": 1, "genus": 1},
               str(topology(t)))
    v0 = volume(v, t)
    good &= ok("volume in double", abs(v0 - M.volume()) < 1e-2, "%.3f" % v0)

    # STL round trip
    import tempfile
    p = os.path.join(tempfile.gettempdir(), "mesh_rework_selftest.stl")
    write_stl(p, v, t, "mesh_rework self-test")
    r = report(load_stl(p))
    good &= ok("STL read back", r["triangles"] == len(t) and r["bad_edges"] == 0 and abs(r["volume_mm3"] - v0) < 0.1
               and r["really_crossing_pairs"] == 0)
    os.remove(p)

    # crossings: two boxes poked through each other without a boolean
    a, b = arrays(cube(0, 0, 0, 2, 2, 2)), arrays(cube(0.7, 0.9, 1.1, 3, 3, 3))
    good &= ok("crossings finds a real intersection", len(crossings(np.concatenate([a[0], b[0]]),
                                                                    np.concatenate([a[1], b[1] + len(a[0])]))) > 0)

    # a body that touches itself along an edge: two towers on a plate, corner to corner
    towers = cube(0, 0, -1, 2, 2, 0) + cube(0, 0, -0.5, 1, 1, 2) + cube(1, 1, -0.5, 2, 2, 2)
    tv, tt = arrays(towers)
    soup = tv[tt]
    wu, winv = np.unique(soup.reshape(-1, 3), axis=0, return_inverse=True)
    wt = winv.reshape(-1, 3)
    pe, other = pinched_edges(wt)
    good &= ok("pinched edge found", len(pe) == 1 and other == 0 and edge_check(wt)[0] == 2, "%d pinched" % len(pe))
    Tw = to_manifold(soup, pinched=1)
    sv1, st1, _ = split_pinched_edges(wu, wt)
    good &= ok("split pinched edge: same volume, one body", abs(Tw.volume() - towers.volume()) < 1e-6
               and len(Tw.decompose()) == 1 and edge_check(st1)[0] == 0 and len(sv1) == len(wu) + 1)
    # the same edge as a chain of two: a vertex in its middle, on all four facets
    a_, b_ = int(pe[0][0]), int(pe[0][1])
    mid = len(wu)
    wu2 = np.concatenate([wu, ((wu[a_] + wu[b_]) / 2)[None].astype(wu.dtype)])
    wt2 = []
    for f in wt.tolist():
        if a_ in f and b_ in f:
            k = [x for x in f if x not in (a_, b_)][0]
            while f[2] != k:
                f = f[1:] + f[:1]
            wt2 += [[f[0], mid, k], [mid, f[1], k]]
        else:
            wt2.append(f)
    wt2 = np.asarray(wt2, np.int64)
    sv2, st2, n2 = split_pinched_edges(wu2, wt2)
    good &= ok("chain of pinched edges splits", n2 == 2 and edge_check(st2)[0] == 0
               and abs(manifold_from(sv2, st2).volume() - towers.volume()) < 1e-6, "%d edges" % n2)
    bored = reweld(Tw - prism(Polygon([(0.5 + 0.2 * np.cos(a), 0.5 + 0.2 * np.sin(a))
                                       for a in np.linspace(0, 2 * np.pi, 25)[:-1]]), -2, 3), pinched=1)
    bv, bt = arrays(bored)
    p = os.path.join(tempfile.gettempdir(), "mesh_rework_selftest_pinched.stl")
    write_stl(p, bv, bt, "mesh_rework self-test, pinched")
    r = report(load_stl(p))
    os.remove(p)
    good &= ok("boolean + reweld keeps only the source's pinch", len(r.get("pinched_edges", [])) == 1
               and r["bad_edges_other_than_pinched"] == 0 and r.get("genus") == 1 and "layer_check" in r,
               "genus %s" % r.get("genus"))
    try:
        same = reweld(Tw - cube(5, 5, 5, 6, 6, 6)).num_tri() == Tw.num_tri()
    except RuntimeError:
        same = False
    good &= ok("reweld without the allowance: raises or re-meshes", not same)

    # probes: a pin through a hole, a wire that has to turn under a closed hole
    block = cube(-5, -5, 0, 5, 5, 10) - m3.Manifold.cylinder(9, 1.3, 1.3, 48).translate((0, 0, 1))
    pin = sweep([(0, 0, 12), (0, 0, 2.4)], 2.5)
    wire = sweep(elbow_path((0, 0), 12, 1.0, 3.0, 0.0, 8.0), 1.9)
    slot = block - cube(-1.3, -1.3, -1, 1.3, 1.3, 2) - cube(0, -1.3, -1, 6, 1.3, 5.5)
    good &= ok("probes: pin passes, wire needs the opening", (block ^ pin).volume() < 1e-9
               and (block ^ wire).volume() > 1.0 and (slot ^ wire).volume() < 1e-9,
               "%.2f -> %.4f mm3" % ((block ^ wire).volume(), (slot ^ wire).volume()))

    # layer check: a T - the arms start in mid-air; and the same T lying on its back prints clean
    T_ = cube(0, 0, 0, 4, 4, 10) + cube(-5, 0, 6, 9, 4, 10)
    lc = layer_overhang(T_, where=lambda q: "left" if q.centroid.x < 2 else "right")
    good &= ok("layer check flags the arms of a T", 35 < lc["flagged_total_mm2"] < 41
               and set(lc["flagged_by_place_mm2"]) == {"left", "right"}, "%.1f mm2" % lc["flagged_total_mm2"])
    good &= ok("the T lying on its back is clean", layer_overhang(T_, up=(0, -1, 0))["flagged_total_mm2"] == 0)
    good &= ok("the arms of the T are tips 5 mm long", lc["max_tip_mm"] == 5.0 and lc["max_bridge_span_mm"] == 0.0,
               "tip %.2f" % lc["max_tip_mm"])
    # a lintel on two posts is a bridge (lines land on both sides); a thin band whose edge closes
    # a 6 mm gap in steps of 1 mm per layer is under 1 mm2 of flagged area, and all of it is tips
    gate = cube(0, 0, 0, 3, 4, 8) + cube(9, 0, 0, 12, 4, 8) + cube(0, 0, 8, 12, 4, 10)
    lg = layer_overhang(gate)
    good &= ok("a lintel on two posts is a 6 mm bridge", 5.9 <= lg["max_bridge_span_mm"] <= 6.0 and lg["max_tip_mm"] == 0.0,
               "span %.2f" % lg["max_bridge_span_mm"])
    walls = cube(0, 0, 0, 3, 4, 12) + cube(9, 0, 0, 12, 4, 12)
    band = m3.Manifold.batch_boolean([cube(3, 0, 8 + 0.2 * i, 4 + i, 0.3, 12) + cube(8 - i, 0, 8 + 0.2 * i, 9, 0.3, 12)
                                      for i in range(3)], m3.OpType.Add)
    lb = layer_overhang(walls + band)
    good &= ok("a thin edge growing 1 mm a layer: small area, 1 mm tips", lb["flagged_total_mm2"] < 1.5
               and 0.95 <= lb["max_tip_mm"] <= 1.05, "%.1f mm2, tip %.2f" % (lb["flagged_total_mm2"], lb["max_tip_mm"]))

    # simplification with a bound
    S, info = simplify_no_crossings(M, 0.03, log=None)
    sv, st = arrays(S)
    good &= ok("simplify 0.03: closed, no crossings", edge_check(st)[0] == 0 and info["crossing_pairs_per_pass"][-1] == 0
               and abs(volume(sv, st) - v0) < 0.01 * v0, "%d -> %d triangles" % (len(t), len(st)))

    # smoothing the staircase as a solid and putting it back without a seam
    piece, si, box = smooth_solid(M, (2, 1, 2), (18, 11, 6), 0.12, cell=0.1, log=None)
    rest = M - box
    J = reweld(rest + piece)
    jv, jt = arrays(J)
    seam = abs(J.volume() - rest.volume() - piece.volume())
    good &= ok("smoothed piece joins without a seam", edge_check(jt)[0] == 0 and seam < 1e-3
               and topology(jt) == {"parts": 1, "genus": 1} and len(crossings(jv, jt)) == 0,
               "seam %.5f mm3, %d triangles" % (seam, len(jt)))
    good &= ok("smoothing keeps the volume", abs(J.volume() - v0) < 0.01 * v0, "%.2f -> %.2f" % (v0, J.volume()))
    n = np.cross(jv[jt][:, 1] - jv[jt][:, 0], jv[jt][:, 2] - jv[jt][:, 0]).astype(np.float64)
    ar = 0.5 * np.linalg.norm(n, axis=1)
    c = jv[jt].mean(1)
    bevel = (c[:, 0] > 4.6) & (c[:, 0] < 5.9) & (c[:, 1] > 3) & (c[:, 1] < 9) & (c[:, 2] > 3.3)
    tilt = np.degrees(np.arccos(np.clip(n[bevel, 2] / (2 * ar[bevel]), -1, 1)))
    good &= ok("the staircase became a 45 deg slope", abs(np.average(tilt, weights=ar[bevel]) - 45) < 4
               and np.percentile(tilt, 5) > 25, "mean %.1f deg" % np.average(tilt, weights=ar[bevel]))

    # line art: a thick bar, a thin line, a hairline and a narrow gap
    from shapely.geometry import LineString
    G = unary_union([sbox(0, 0, 10, 1.0), sbox(0, 2, 10, 2.12), sbox(0, 3, 10, 3.03), sbox(0, 4, 10, 4.5),
                     sbox(0, 4.6, 10, 5.1)])
    A = line_art(G, 0.42, 0.2, drop=0.05, min_island=0.1)
    cut = A.intersection(LineString([(5, -1), (5, 6)]))             # widths in the middle of the strokes
    ys = sorted((round(s.bounds[1], 2), round(s.bounds[3], 2)) for s in getattr(cut, "geoms", [cut]))
    good &= ok("line art: thicken, drop hairline, close gap", len(ys) == 3 and ys[0] == (0.0, 1.0)
               and 0.42 <= ys[1][1] - ys[1][0] <= 0.47 and ys[2] == (4.0, 5.1), str(ys))
    good &= ok("thin_share", abs(thin_share(G, 0.3) - (1.2 + 0.3) / G.area) < 0.02)

    # the drawing itself must fit, then engrave it: removed volume = area x depth
    ring = Polygon([(np.cos(a), np.sin(a)) for a in np.linspace(0, 2 * np.pi, 65)[:-1]],
                   [[(0.8 * np.cos(a), 0.8 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 65)[:-1]]])
    k, placed = fit_scale(ring, sbox(1, 1, 21, 11).buffer(-1.0), grow=0.1)
    good &= ok("fit_scale", abs(k - 3.9) < 0.1 and placed.within(sbox(2, 2, 20, 10)), "%.3f mm per unit" % k)
    E = reweld(M - prism(placed, -1.0, 0.6))
    ev, et = arrays(E)
    good &= ok("engraving removes area x depth", abs((v0 - volume(ev, et)) - placed.area * 0.6) < 0.02
               and edge_check(et)[0] == 0 and topology(et)["genus"] == 1)

    # a wedge-shaped lug with a hole, every edge rounded
    plan = sbox(-6, -3, 2, 3).union(Polygon([(-6 + 3 * np.cos(a), 3 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 65)[:-1]]))
    plan = plan.difference(Polygon([(-6 + 1.3 * np.cos(a), 1.3 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 49)[:-1]]))
    prof = Polygon([(-9, 2.5), (2, 0.25), (2, 6.75), (-9, 3.7)])
    sharp, rnd = prism_rounded(plan, prof, -4, 4, 0.0), prism_rounded(plan, prof, -4, 4, 0.4)
    lo_ = layer_overhang(rnd.trim_by_plane((-1.0, 0.0, 0.0), -1.0), limit_deg=45.0)
    good &= ok("rounded prism: one body, one hole, smaller", rnd.genus() == 1 and 0.9 * sharp.volume() < rnd.volume() < sharp.volume(),
               "%.1f -> %.1f mm3, layer check %.1f mm2" % (sharp.volume(), rnd.volume(), lo_["flagged_total_mm2"]))
    print("self-test:", "passed" if good else "FAILED")
    return 0 if good else 1


def main(argv):
    if not argv:
        return _selftest()
    opt = {a.split("=")[0].lstrip("-"): (a.split("=")[1] if "=" in a else True) for a in argv if a.startswith("--")}
    pos = [a for a in argv if not a.startswith("--")]
    # also accept "--key value"
    for i, a in enumerate(argv):
        if a.startswith("--") and "=" not in a and i + 1 < len(argv) and not argv[i + 1].startswith("--") \
                and a.lstrip("-") in ("layer", "limit", "up", "tol"):
            opt[a.lstrip("-")] = argv[i + 1]
            pos.remove(argv[i + 1])
    if pos[0] == "check" and len(pos) >= 2:
        up = tuple(float(x) for x in opt["up"].split(",")) if "up" in opt else None
        for path in pos[1:]:
            r = report(load_stl(path), float(opt.get("layer", 0.2)), float(opt.get("limit", 45.0)), up,
                       "no-crossings" not in opt)
            print(json.dumps({"file": os.path.basename(path), **r}, indent=1, ensure_ascii=True))
        return 0
    if pos[0] == "simplify" and len(pos) == 3:
        src = load_stl(pos[1])
        S, info = simplify_no_crossings(to_manifold(src), float(opt.get("tol", 0.03)))
        v, t = arrays(S)
        write_stl(pos[2], v, t, "simplified, tolerance %s mm" % opt.get("tol", 0.03))
        info.update({"source_triangles": int(len(src)), "volume_mm3": [round(volume(*arrays(to_manifold(src))), 1),
                                                                        round(volume(v, t), 1)]})
        print(json.dumps(info, indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
