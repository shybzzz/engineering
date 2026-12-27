# -*- coding: utf-8 -*-
"""Read millimetres from a screenshot of a PCB editor (Gerber viewer, layout editor) when no drill /
Gerber / STEP file of the board is at hand.

Every screenshot has its own scale and origin. Calibrate each one on a round feature of known
diameter (the board outline, a big mounting or centre hole): the fitted circle gives the pixel of a
known point and the pixels per millimetre. Then read coordinates on a millimetre grid laid over
the picture, or measure outline lines by colour.

    python -B shot_calib.py fit   <png> --seed CX CY R --d-mm 25 [--rgb 128,0,128] [--tol 40] [--origin-mm X Y]
    python -B shot_calib.py grid  <png> --cal CX CY S --mm X0 Y0 X1 Y1 [--zoom 3] --out <png>
    python -B shot_calib.py lines <png> --cal CX CY S --win PX0 PY0 PX1 PY1 --rgb 255,220,0 [--frac 0.4]
    python -B shot_calib.py blob  <png> --cal CX CY S --win PX0 PY0 PX1 PY1 --rgb 255,255,255
    python -B shot_calib.py            (self-test on a synthetic picture)

--seed    rough centre and radius of the circle in pixels (read them off the picture)
--cal     result of `fit`: pixel of the origin and pixels per millimetre
--origin-mm  editor coordinates of the centre of the fitted circle (default 0 0); `fit` then prints
          the --cal values for the editor's own origin
Editor Y points up, picture Y points down:  x_mm = (px - CX) / S,  y_mm = -(py - CY) / S.

Needs numpy and Pillow (system Python, or FreeCAD's python.exe, which ships both).
Accuracy: a circle of 150+ px radius is fitted to about 0.1 px; a line position read from its
colour is good to about half its width (0.05-0.1 mm at 15 px/mm). Check every calibration on a
second feature whose coordinates the editor shows (a selected pad or hole) before using it.
"""
import sys, os, math, argparse

sys.dont_write_bytecode = True
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def load(path):
    return np.asarray(Image.open(path).convert("RGB")).astype(int)


def colour_mask(a, rgb, tol):
    return (abs(a[..., 0] - rgb[0]) <= tol) & (abs(a[..., 1] - rgb[1]) <= tol) & (abs(a[..., 2] - rgb[2]) <= tol)


def fit_circle(xs, ys):
    """Least-squares circle through points → (cx, cy, r)."""
    A = np.c_[2 * xs, 2 * ys, np.ones_like(xs)]
    c = np.linalg.lstsq(A, xs ** 2 + ys ** 2, rcond=None)[0]
    return c[0], c[1], math.sqrt(c[2] + c[0] ** 2 + c[1] ** 2)


def fit_feature(a, seed, rgb, tol, band=12.0):
    """Circle fitted to the pixels of colour rgb that lie within `band` px of the seed circle.
    Returns (cx, cy, r, pixels used, rms residual in px)."""
    ys, xs = np.nonzero(colour_mask(a, rgb, tol))
    if len(xs) < 20:
        raise SystemExit("fit: fewer than 20 pixels of that colour - check --rgb / --tol")
    xs, ys = xs.astype(float), ys.astype(float)
    cx, cy, r = seed
    for _ in range(5):
        d = np.hypot(xs - cx, ys - cy)
        k = abs(d - r) < band
        if k.sum() < 20:
            raise SystemExit("fit: fewer than 20 pixels near the seed circle - check --seed")
        cx, cy, r = fit_circle(xs[k], ys[k])
        band = max(2.5, band / 2)
    res = np.hypot(xs[k] - cx, ys[k] - cy) - r
    return cx, cy, r, int(k.sum()), float(np.sqrt((res ** 2).mean()))


def to_mm(cal, px, py):
    return (px - cal[0]) / cal[2], -(py - cal[1]) / cal[2]


def to_px(cal, x, y):
    return cal[0] + x * cal[2], cal[1] - y * cal[2]


def _font(size):
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    return ImageFont.load_default()


def grid(path, cal, mm, zoom, out):
    """Crop the window mm = (x0, y0, x1, y1) and lay a 1 mm grid over it (every 5th line white)."""
    x0, y0, x1, y1 = mm
    im = Image.open(path).convert("RGB")
    a, b = to_px(cal, x0, y1), to_px(cal, x1, y0)
    bx = (max(0, int(a[0])), max(0, int(a[1])), min(im.size[0], int(b[0])), min(im.size[1], int(b[1])))
    if bx[2] - bx[0] < 2 or bx[3] - bx[1] < 2:
        raise SystemExit("grid: the window lies outside the picture")
    c = im.crop(bx).resize(((bx[2] - bx[0]) * zoom, (bx[3] - bx[1]) * zoom), Image.LANCZOS)
    d, f = ImageDraw.Draw(c), _font(13)
    for xm in range(math.ceil(x0), math.floor(x1) + 1):
        px = (to_px(cal, xm, 0)[0] - bx[0]) * zoom
        d.line([(px, 0), (px, c.size[1])], fill=(255, 255, 255) if xm % 5 == 0 else (120, 220, 255), width=1)
        for ty in (2, c.size[1] - 18):
            d.text((px + 2, ty), str(xm), fill=(255, 255, 255), font=f, stroke_width=2, stroke_fill=(0, 0, 0))
    for ym in range(math.ceil(y0), math.floor(y1) + 1):
        py = (to_px(cal, 0, ym)[1] - bx[1]) * zoom
        d.line([(0, py), (c.size[0], py)], fill=(255, 255, 255) if ym % 5 == 0 else (120, 220, 255), width=1)
        for tx in (2, c.size[0] - 28):
            d.text((tx, py + 1), str(ym), fill=(255, 255, 255), font=f, stroke_width=2, stroke_fill=(0, 0, 0))
    c.save(out)
    return c.size


def _runs(flags):
    out, s = [], None
    for i, v in enumerate(flags):
        if v and s is None:
            s = i
        if not v and s is not None:
            out.append((s, i - 1))
            s = None
    if s is not None:
        out.append((s, len(flags) - 1))
    return out


def lines(a, cal, win, rgb, tol, frac):
    """Straight outline lines of colour rgb inside the pixel window win = (px0, py0, px1, py1): a column
    (row) counts as a line when at least `frac` of it has that colour. Returns (x positions of vertical
    lines, y positions of horizontal lines), in mm, each as (position, line width in mm)."""
    x0, y0, x1, y1 = win
    sub = colour_mask(a, rgb, tol)[y0:y1, x0:x1]
    cols, rows = sub.sum(0), sub.sum(1)
    vx = [(to_mm(cal, (s + e) / 2 + x0, 0)[0], (e - s + 1) / cal[2]) for s, e in _runs(cols > frac * (y1 - y0))]
    hy = [(to_mm(cal, 0, (s + e) / 2 + y0)[1], (e - s + 1) / cal[2]) for s, e in _runs(rows > frac * (x1 - x0))]
    return vx, hy


def blob(a, cal, win, rgb, tol):
    """Centre and bounding box, in mm, of the pixels of colour rgb inside the pixel window."""
    x0, y0, x1, y1 = win
    ys, xs = np.nonzero(colour_mask(a, rgb, tol)[y0:y1, x0:x1])
    if len(xs) == 0:
        raise SystemExit("blob: no pixels of that colour in the window")
    c = to_mm(cal, xs.mean() + x0, ys.mean() + y0)
    lo, hi = to_mm(cal, xs.min() + x0, ys.max() + y0), to_mm(cal, xs.max() + x0, ys.min() + y0)
    return {"centre_mm": c, "bbox_mm": (lo[0], lo[1], hi[0], hi[1]), "pixels": int(len(xs)),
            "size_mm": ((xs.max() - xs.min() + 1) / cal[2], (ys.max() - ys.min() + 1) / cal[2])}


def _rgb(s):
    v = tuple(int(t) for t in s.split(","))
    if len(v) != 3:
        raise argparse.ArgumentTypeError("colour as R,G,B")
    return v


def _selftest():
    import tempfile
    S, CX, CY = 14.9621, 477.65, 283.16
    # drawn pixel by pixel: PIL's own ellipse snaps to whole pixels, which would spoil the reference
    yy, xx = np.mgrid[0:800, 0:960].astype(float)
    pic = np.zeros((800, 960, 3), np.uint8)
    pic[abs(np.hypot(xx - CX, yy - CY) - 12.5 * S) < 1.0] = (128, 0, 128)
    rect = (-22.33, -28.33, -14.38, -16.13)                 # a component outline, mm
    a, b = to_px((CX, CY, S), rect[0], rect[3]), to_px((CX, CY, S), rect[2], rect[1])
    inside = (xx > a[0] - 1) & (xx < b[0] + 1) & (yy > a[1] - 1) & (yy < b[1] + 1)
    core = (xx > a[0] + 1) & (xx < b[0] - 1) & (yy > a[1] + 1) & (yy < b[1] - 1)
    pic[inside & ~core] = (255, 220, 0)
    pad = (-18.94, -17.77)
    p = to_px((CX, CY, S), *pad)
    pic[np.hypot(xx - p[0], yy - p[1]) < 18.0] = (255, 255, 255)
    tmp = tempfile.mkdtemp(prefix="shot_calib_")
    src = os.path.join(tmp, "shot.png")
    Image.fromarray(pic).save(src)
    arr = load(src)
    cx, cy, rr, n, rms = fit_feature(arr, (470.0, 290.0, 180.0), (128, 0, 128), 40)
    cal = (cx, cy, rr / 12.5)
    print("fit: centre %.2f %.2f  r %.2f px  n %d  rms %.2f px  ->  %.4f px/mm" % (cx, cy, rr, n, rms, cal[2]))
    assert abs(cx - CX) < 0.6 and abs(cy - CY) < 0.6, "centre off"
    assert abs(cal[2] - S) / S < 0.004, "scale off"
    w = [int(v) for v in (a[0] - 20, a[1] - 20, b[0] + 20, b[1] + 20)]
    vx, hy = lines(arr, cal, w, (255, 220, 0), 40, 0.4)
    print("lines: x", [round(v[0], 2) for v in vx], " y", [round(v[0], 2) for v in hy])
    assert len(vx) == 2 and len(hy) == 2
    assert abs(vx[0][0] - rect[0]) < 0.12 and abs(vx[1][0] - rect[2]) < 0.12
    assert abs(hy[0][0] - rect[3]) < 0.12 and abs(hy[1][0] - rect[1]) < 0.12
    bl = blob(arr, cal, [int(p[0] - 30), int(p[1] - 30), int(p[0] + 30), int(p[1] + 30)], (255, 255, 255), 20)
    print("blob: centre %.2f %.2f (drawn at %.2f %.2f), size %.2f x %.2f mm" % (*bl["centre_mm"], *pad, *bl["size_mm"]))
    assert abs(bl["centre_mm"][0] - pad[0]) < 0.08 and abs(bl["centre_mm"][1] - pad[1]) < 0.08
    size = grid(src, cal, (-27, -34, 12, -10), 3, os.path.join(tmp, "grid.png"))
    assert size[0] > 1000 and os.path.getsize(os.path.join(tmp, "grid.png")) > 1000
    print("grid:", size, os.path.join(tmp, "grid.png"))
    print("SELFTEST OK")


def main(argv):
    if not argv:
        return _selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fit", "grid", "lines", "blob"])
    ap.add_argument("png")
    ap.add_argument("--seed", nargs=3, type=float)
    ap.add_argument("--d-mm", type=float)
    ap.add_argument("--origin-mm", nargs=2, type=float, default=[0.0, 0.0])
    ap.add_argument("--rgb", type=_rgb, default=(128, 0, 128))
    ap.add_argument("--tol", type=int, default=40)
    ap.add_argument("--cal", nargs=3, type=float)
    ap.add_argument("--mm", nargs=4, type=float)
    ap.add_argument("--win", nargs=4, type=int)
    ap.add_argument("--zoom", type=int, default=3)
    ap.add_argument("--frac", type=float, default=0.4)
    ap.add_argument("--out")
    o = ap.parse_args(argv)
    if o.cmd == "fit":
        if not (o.seed and o.d_mm):
            ap.error("fit needs --seed and --d-mm")
        a = load(o.png)
        cx, cy, r, n, rms = fit_feature(a, o.seed, o.rgb, o.tol)
        s = r / (o.d_mm / 2)
        ox, oy = cx - o.origin_mm[0] * s, cy + o.origin_mm[1] * s
        print("picture %d x %d px" % (a.shape[1], a.shape[0]))
        print("circle: centre %.2f %.2f px, r %.2f px, %d pixels, rms %.2f px" % (cx, cy, r, n, rms))
        print("--cal %.2f %.2f %.4f      (pixel of the editor origin, px/mm)" % (ox, oy, s))
        return 0
    if not o.cal:
        ap.error(o.cmd + " needs --cal")
    if o.cmd == "grid":
        if not (o.mm and o.out):
            ap.error("grid needs --mm and --out")
        print("written", o.out, grid(o.png, o.cal, o.mm, o.zoom, o.out))
        return 0
    if not o.win:
        ap.error(o.cmd + " needs --win")
    a = load(o.png)
    if o.cmd == "lines":
        vx, hy = lines(a, o.cal, o.win, o.rgb, o.tol, o.frac)
        print("vertical lines   x, mm (width):", ", ".join("%.2f (%.2f)" % v for v in vx) or "none")
        print("horizontal lines y, mm (width):", ", ".join("%.2f (%.2f)" % v for v in hy) or "none")
    else:
        b = blob(a, o.cal, o.win, o.rgb, o.tol)
        print("centre %.3f %.3f mm; bbox %.2f %.2f %.2f %.2f mm; size %.2f x %.2f mm; %d pixels"
              % (*b["centre_mm"], *b["bbox_mm"], *b["size_mm"], b["pixels"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
