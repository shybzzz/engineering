"""Prove that STL files hold exactly the triangles of an original, bit for bit.

Usage:  python -P -E stl_same.py <original.stl> <derived1.stl> [<derived2.stl> ...]

For "did any dimension change?" after a plate was split into parts, or after a tool that was
only supposed to re-save a file. Reads the raw float32 vertex coordinates straight from the
binary files (numpy only, no mesh library that could round or weld anything) and compares
triangles as rows of bits: same coordinates, same winding, any starting vertex.
Prints per derived file how many of its triangles exist in the original and its size, then
whether all derived files together are the same multiset of triangles as the original
(nothing lost, added or doubled). Stored normals are not compared: they follow from the vertices.
Exit code 0 only when the multisets are identical.
"""
import os, sys

import numpy as np

REC = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])


def read(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(80)
        cnt = int(np.frombuffer(f.read(4), "<u4")[0])
        if size != 84 + 50 * cnt:
            raise SystemExit(f"{path}: not a binary STL (ASCII or truncated) - save it as binary first")
        return np.fromfile(f, REC, count=cnt)["v"] + np.float32(0)      # -0.0 -> 0.0


def rows(v):
    """Each triangle rotated so that its smallest vertex comes first (winding kept), as 36 raw bytes."""
    idx = np.arange(len(v))
    first = np.zeros(len(v), int)
    for k in (1, 2):
        cur, cand = v[idx, first], v[:, k]
        less = np.zeros(len(v), bool); eq = np.ones(len(v), bool)
        for ax in range(3):
            less |= eq & (cand[:, ax] < cur[:, ax])
            eq &= cand[:, ax] == cur[:, ax]
        first[less] = k
    order = (first[:, None] + np.arange(3)[None, :]) % 3
    r = np.ascontiguousarray(v[idx[:, None], order].reshape(-1, 9))
    return r.view(np.dtype((np.void, 36))).ravel()


def main(argv):
    if len(argv) < 2:
        print(__doc__); return 2
    orig = read(argv[0])
    derived = [read(p) for p in argv[1:]]
    allrows = np.concatenate([rows(orig)] + [rows(d) for d in derived])
    _, ids = np.unique(allrows, return_inverse=True)
    ids = ids.reshape(-1)
    k = int(ids.max()) + 1
    co = np.bincount(ids[:len(orig)], minlength=k)
    p = orig.reshape(-1, 3)
    print(f"original {os.path.basename(argv[0])}: {len(orig)} triangles, "
          f"size {np.round(p.max(0).astype('f8') - p.min(0), 4).tolist()}")
    cd, pos = np.zeros(k, int), len(orig)
    for path, d in zip(argv[1:], derived):
        c = np.bincount(ids[pos:pos + len(d)], minlength=k); pos += len(d)
        cd += c
        p = d.reshape(-1, 3)
        print(f"  {os.path.basename(path)}: {len(d)} triangles, found in the original bit for bit: "
              f"{int(np.minimum(c, co).sum())}/{len(d)}, size {np.round(p.max(0).astype('f8') - p.min(0), 4).tolist()}, "
              f"min {np.round(p.min(0).astype('f8'), 4).tolist()}")
    missing = int(np.maximum(co - cd, 0).sum())
    extra = int(np.maximum(cd - co, 0).sum())
    same = missing == 0 and extra == 0
    print(f"together: {int(cd.sum())} triangles; of the original in no file: {missing}; "
          f"not in the original or doubled: {extra}; identical to the original: {same}")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
