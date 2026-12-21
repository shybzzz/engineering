"""Split a plate STL into parts: shells that touch or are sunk into each other stay together.

Usage:  python -P -E stl_split_parts.py <file.stl> <out_dir> [--tol 0.2] [--png preview.png] [--write]

A part is what a gap separates from everything else. Authors often draw one part as several
closed shells (a lug pushed into a wall, a plate laid on a face), so a slicer's "split to
objects" takes the part to pieces. This script
  1. finds the shells (triangles connected through shared vertices),
  2. measures the gap between every near pair of shells and tests whether one pokes into the other,
  3. joins shells closer than --tol (mm) into one part and numbers the parts left to right,
  4. prints the table (shells, size, volume, distance to the nearest other part) and, with
     --png, draws a top and an oblique view, one colour per part,
  5. with --write copies the ORIGINAL 50-byte triangle records of every part into
     <out_dir>/<name>_part<N>.stl: coordinates, position and normals are untouched.
Without --write no STL is written: read the table and the picture first.
Then prove the result with stl_same.py (bit for bit) and a slicer's --info.

Needs numpy, scipy, trimesh and rtree from the user site-packages (hence -P -E, not -I);
matplotlib for --png. Without rtree the gaps are only sampled and the inside test is skipped:
the script says so, and the result must then be checked on the preview. Binary STL only.
"""
import argparse, os, sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

REC = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
REFINE_BELOW = 3.0      # mm: sampled gaps below this are refined with the exact point-to-surface distance
NEAR_BBOX = 10.0        # mm: pairs whose boxes are farther apart get the box distance as a lower bound
CLOSEST = 300           # sample points per direction that go into the exact refinement
COLS = ["#4c9ed9", "#f28e2b", "#59a14f", "#e15759", "#b07aa1", "#edc948", "#76b7b2", "#9c755f"]


def read_records(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(80)
        cnt = int(np.frombuffer(f.read(4), "<u4")[0])
        if size != 84 + 50 * cnt:
            raise SystemExit(f"{path}: not a binary STL (ASCII or truncated) - save it as binary first")
        return np.fromfile(f, REC, count=cnt)


def sample(tri, n, rng):
    """n points spread over the triangles by area, plus every vertex."""
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    verts = np.unique(tri.reshape(-1, 3), axis=0)
    if area.sum() <= 0:
        return verts
    t = tri[rng.choice(len(tri), n, p=area / area.sum())]
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return np.vstack([t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0]), verts])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("stl"); ap.add_argument("out_dir")
    ap.add_argument("--tol", type=float, default=0.2, help="shells closer than this (mm) are one part")
    ap.add_argument("--png", default="", help="write a preview, one colour per part")
    ap.add_argument("--write", action="store_true", help="write <name>_part<N>.stl into out_dir")
    a = ap.parse_args()

    import trimesh
    try:
        import rtree  # noqa: F401
        exact = True
    except Exception:
        exact = False
        print("WARNING: rtree is missing - gaps are sampled only and the inside test is skipped; "
              "check the grouping on the preview")

    rec = read_records(a.stl)
    tri = rec["v"].astype(np.float64)                        # (n, 3, 3), record order
    flat = tri.reshape(-1, 3) + 0.0                          # -0.0 -> 0.0
    uv, inv = np.unique(flat, axis=0, return_inverse=True)
    faces = inv.reshape(-1, 3)
    nv = len(uv)
    g = coo_matrix((np.ones(2 * len(faces), bool),
                    (np.r_[faces[:, 0], faces[:, 1]], np.r_[faces[:, 1], faces[:, 2]])), shape=(nv, nv))
    _, vlab = connected_components(g, directed=False)
    flab = vlab[faces[:, 0]]
    order = np.argsort(-np.bincount(flab))                   # shell ids: most triangles first
    masks = [flab == k for k in order]
    n = len(masks)
    print(f"{os.path.basename(a.stl)}: {len(rec)} triangles, size "
          f"{np.round(flat.max(0) - flat.min(0), 2).tolist()}, z-min {flat[:, 2].min():.2f}, shells {n}")

    shells, lo, hi, closed = [], [], [], []
    for i, m in enumerate(masks):
        f = faces[m]
        ids, sub = np.unique(f, return_inverse=True)
        s = trimesh.Trimesh(vertices=uv[ids], faces=sub.reshape(-1, 3), process=False)
        shells.append(s); lo.append(uv[ids].min(0)); hi.append(uv[ids].max(0))
        e = np.sort(np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
        cnt = np.unique(e, axis=0, return_counts=True)[1]
        closed.append(bool(np.all(cnt % 2 == 0)))            # no free edge: the inside test is meaningful
        many = int((cnt > 2).sum())
        print(f"  shell {i:3d}: triangles {len(f):7d} closed {int(closed[-1])} vol {s.volume:11.1f} mm3 "
              f"min {np.round(lo[-1], 2).tolist()} max {np.round(hi[-1], 2).tolist()}"
              + (f"  ({many} edges shared by 4+ triangles: closed bodies meeting on an edge)" if many else ""))
    lo, hi = np.array(lo), np.array(hi)

    rng = np.random.default_rng(1)
    pts = [sample(tri[m], int(min(400000, max(4000, s.area * 8))), rng) for m, s in zip(masks, shells)]
    trees = [cKDTree(p) for p in pts]

    def closest(a_, b_):
        """sampled gap from shell a_ to shell b_ and the sample points of a_ nearest to b_"""
        dk, _ = trees[b_].query(pts[a_])
        return float(dk.min()), pts[a_][np.argsort(dk)[:CLOSEST]]

    def gap(i, j):
        box = float(np.linalg.norm(np.maximum(0, np.maximum(lo[i] - hi[j], lo[j] - hi[i]))))
        if box > NEAR_BBOX:
            return box                                       # lower bound, far from any decision
        di, pi = closest(i, j)
        dj, pj = closest(j, i)
        d = min(di, dj)
        if exact and d < REFINE_BELOW:
            # exact only for a few hundred points: closest_point on every sample needs gigabytes
            d = min(d, float(trimesh.proximity.closest_point(shells[j], pi)[1].min()),
                    float(trimesh.proximity.closest_point(shells[i], pj)[1].min()))
        return d

    D = np.full((n, n), np.inf)
    for i in range(n):
        for j in range(i + 1, n):
            D[i, j] = D[j, i] = gap(i, j)

    inside = np.zeros((n, n), bool)                          # i pokes into (or sits inside) the solid j
    if exact:
        for i in range(n):
            for j in range(n):
                if i == j or not closed[j] or np.any(lo[i] > hi[j]) or np.any(lo[j] > hi[i]):
                    continue
                sel = pts[i][:: max(1, len(pts[i]) // 3000)]
                hit = shells[j].contains(sel)
                inside[i, j] = hit.sum() >= 3 and hit.mean() > 0.001

    parent = list(range(n))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for i in range(n):
        for j in range(i + 1, n):
            if D[i, j] < a.tol or inside[i, j] or inside[j, i]:
                parent[find(j)] = find(i)
                why = "one inside the other" if inside[i, j] or inside[j, i] else "touching"
                print(f"  join shells {i} + {j}: gap {D[i, j]:.3f} mm, {why}")
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    parts = sorted(groups.values(), key=lambda q: (min(lo[i][0] for i in q), min(lo[i][1] for i in q)))
    pmask = [np.any([masks[i] for i in q], axis=0) for q in parts]
    print(f"shells {n} -> parts {len(parts)}")

    doubt = []
    for k, q in enumerate(parts, 1):
        plo, phi = lo[q].min(0), hi[q].max(0)
        near = [(D[i, j], j) for i in q for j in range(n) if j not in q]
        dmin = min(near)[0] if near else float("inf")
        bound = ">=" if dmin > NEAR_BBOX else ""
        print(f"part {k}: shells {q} triangles {int(pmask[k - 1].sum())} size {np.round(phi - plo, 2).tolist()} "
              f"min {np.round(plo, 2).tolist()} vol {sum(shells[i].volume for i in q) / 1000:.1f} cm3 "
              f"nearest other part {bound}{dmin:.2f} mm")
        if dmin < 1.0:
            doubt.append((k, dmin))
    for k, d in doubt:
        print(f"CHECK: part {k} is only {d:.2f} mm from another part - a print-in-place joint or one part "
              f"drawn with a gap? look at the preview and ask before writing")
    assert sum(int(m.sum()) for m in pmask) == len(rec), "a triangle was lost or counted twice"

    if a.png:
        os.makedirs(os.path.dirname(os.path.abspath(a.png)), exist_ok=True)
        draw(a.png, [tri[m] for m in pmask])
        print("wrote", a.png)

    if a.write:
        os.makedirs(a.out_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(a.stl))[0]
        for k, m in enumerate(pmask, 1):
            path = os.path.join(a.out_dir, f"{base}_part{k}.stl")
            head = f"part {k} of {len(parts)}".encode("ascii").ljust(80, b" ")
            with open(path, "wb") as f:
                f.write(head); f.write(np.uint32(m.sum()).tobytes()); f.write(rec[m].tobytes())
            print("wrote", path, os.path.getsize(path))
    else:
        print("dry run: nothing written (add --write)")
    return 0


def draw(png, part_tris):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    from matplotlib.colors import to_rgb

    def view(ax, R, title):
        polys, cols, depth = [], [], []
        for k, t in enumerate(part_tris):
            t = t @ R.T
            nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            ln = np.linalg.norm(nrm, axis=1)
            keep = (nrm[:, 2] > 0) & (ln > 0)
            t, nrm = t[keep], nrm[keep] / ln[keep, None]
            light = np.clip(nrm @ np.array([0.35, 0.25, 0.9]), 0, 1)
            cols.append(np.array(to_rgb(COLS[k % len(COLS)]))[None, :] * (0.35 + 0.65 * light[:, None]))
            polys.append(t[:, :, :2]); depth.append(t[:, :, 2].mean(axis=1))
            c = t.reshape(-1, 3)
            ax.text((c[:, 0].min() + c[:, 0].max()) / 2, c[:, 1].max() + 4, f"part {k + 1}", ha="center",
                    va="bottom", fontsize=13, color=COLS[k % len(COLS)], weight="bold")
        polys, cols, depth = np.concatenate(polys), np.concatenate(cols), np.concatenate(depth)
        o = np.argsort(depth)
        ax.add_collection(PolyCollection(polys[o], facecolors=cols[o], edgecolors="none", antialiaseds=False))
        ax.autoscale(); ax.set_aspect("equal"); ax.margins(0.04); ax.set_title(title); ax.grid(True, lw=0.3)

    t = np.radians(55)                                       # camera 35 deg above the horizon, from the front
    tilt = np.array([[1, 0, 0], [0, np.cos(t), np.sin(t)], [0, -np.sin(t), np.cos(t)]])
    fig, axes = plt.subplots(2, 1, figsize=(20, 20))
    view(axes[0], np.eye(3), "top view (XY, mm), one colour per part")
    view(axes[1], tilt, "oblique view from the front")
    plt.tight_layout(); plt.savefig(png, dpi=60); plt.close(fig)


if __name__ == "__main__":
    sys.exit(main())
