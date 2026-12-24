# Route D — reworking an existing mesh (numpy + manifold3d + shapely)

The part exists only as a mesh — a received or downloaded STL, a "repaired" voxel remesh with a
million facets, a low-poly model — and has to be changed for printing: a feature replaced, a
pocket recut, lettering smoothed, an ornament added, the facet count brought down. Converting
100 000+ facets to a B-rep, or FreeCAD booleans on them, are not practical (minutes to hours,
single precision); `manifold3d` does a boolean on a million facets in seconds and keeps the
result a manifold.

Everything below is in `scripts/mesh_rework.py` (self-test: no arguments). Import it; do not
re-derive it. It needs the **system** Python with numpy, scipy, shapely ≥ 2, manifold3d ≥ 3, PIL
and rtree (trimesh for `deviation`). Check first (`python -c "import manifold3d, rtree"`); when
installing packages is refused, work with what is there and say what is missing — a refused
`pip install` is not something to work around.

```
python -B mesh_rework.py check part.stl [--up 0,-1,0] [--layer 0.2]   # everything about a file
python -B mesh_rework.py simplify in.stl out.stl --tol 0.03          # justified facet count
```

## 1. Ground rules

- The source mesh is never overwritten; a new variant gets a new name (`<name>_print.stl`).
- One generator with a `PARAMS` block next to its output. **Every interpretation of the request
  is a parameter that undoes it** (`None` / `False` / `[]` = as received) and is named in the
  hand-over together with the reading that was not built.
- The design is not yours: what the request does not name stays as received, printability
  problems of the rest are reported, not fixed.
- Several variants of one part (lying flat / standing on an edge, pocket / engraved back) are
  made from **one** simplified body: simplify once, then loop over the variants. Different
  printing positions may need different features (section 6 of the skill's SKILL.md, "Flat
  parts printed standing on a long edge"): one base body per position.

## 2. Measure before touching

`mesh_rework.py check` (or `report()`), then look at what the numbers say:

| number | reading |
|---|---|
| median edge 0.100, max 0.173 = 0.1·√3 | a voxel remesh on a 0.1 mm grid: stair-stepped bevels, ~1 M facets for a 50 mm part |
| `parts` > 1 on a part that should be one | separate closed shells sunk into each other (a name on a wall); the slicer unions them, a summed volume counts the overlap twice; union first |
| `genus` ≠ what the design has | extra tunnels in voxel lettering, or a hole that is capped; a ring is 1, each closed counter of a letter adds 1 |
| bed face not flat (facets with a vertex 0.01–0.08 above z = 0) | as modelled or left by a simplification; below half a layer it is left alone and reported |
| `really_crossing_pairs` > 0 | real self-intersection: find the place in a section before anything else |
| `pinched_edges` listed, `bad_edges` = 2 per pinch | the body touches itself along an edge (a slot corner that meets a wall): four facets on one edge. It is the author's geometry and a slicer accepts it — name the place in the hand-over, keep it, and pass the count on: `to_manifold(src, pinched=n)`, `reweld(S, pinched=n)` |

Finding features without a CAD kernel:

- outline of anything at a height: `cs_to_shapely(M.slice(z))` → shapely polygons (holes are
  interiors; a pocket in a face is a clockwise contour of the slice just under that face);
- levels of floors and ceilings: histogram of the centre z of facets whose normal is ±z,
  weighted by area — the biggest level is the face, the others are fillets and warps;
- where a plate ends and a lug or ring begins: the x at which the section's width drops.

Measure with numpy in double; mesh kernels of CAD programs are single precision and slow here.

## 3. The toolbox (manifold3d idioms that proved themselves)

| want | how |
|---|---|
| cut a feature off at a face | `M.trim_by_plane(normal, offset)` |
| a new feature from the author's outline | `M.slice(z)` → shapely (smooth the voxel steps: `simplify(0.06)` + buffer out / in / out) → `prism(geom, z0, z1)` |
| a wedge, a taper | plan prism `^` profile prism: `prism(plan, …) ^ xz_prism(profile, y0, y1)` |
| a pocket with leaning walls | `Manifold.hull_points` of three rectangles: mouth below the face, mouth at the lip, floor |
| every convex edge rounded | `prism_rounded(plan, profile, y0, y1, r)`: shrink plan and profile by r, `minkowski_sum(sphere)` — an opening with a ball, ~1 s |
| a lower part with the same proportions | `M.scale((1, 1, k))` — pockets, floors and letters scale together; say which features cannot (a lug that must climb at 45°) |
| tangent flanks at a given angle | sweep the outline: `unary_union([g, translate(g, dx, dy)]).convex_hull` |
| engraving / relief | `M - prism(A, face - depth, face + 1)` / `M + prism(A, …)`, A from `line_art` (see `surface-art.md`) |

**Coincident faces decide whether a boolean comes out clean.** Two rules, pick one per joint:

1. *Overlap for real*: the new body reaches 0.3 mm into solid material and starts 0.05 mm off
   any face it must not share (a filler under a pocket starts at z = 0.05, not 0).
2. *Or coincide exactly*: faces with bit-identical coordinates union cleanly (a cavity cut as
   a box and a piece clipped by the same box).

What fails is the middle: a new surface within microns of an old one (a filled pocket whose
walls lean by 0.07 mm, a rim with a 0.1 mm chamfer, a "flat" top warped by 0.06) leaves flakes
and zero-thickness membranes. Proof that a joint is clean: `|V(A ∪ B) − V(A) − V(B)| < 1e-3`
and a section through the seam is one outline without holes.

A feature whose edges are rounded starts 0.01 mm *inside* the face it grows from and its root
goes `overlap + r + 0.5` into the body; a root 0.05 mm in front of the face shows as a frame.

After every boolean: `reweld()` (float32 welding, flaps), then `crossings()` must be 0.

A source with pinched edges: plain `reweld()` cannot weld the result to two facets per edge, so
it falls through to its simplification steps — the whole mesh is re-meshed (21 000 → 19 000
facets in one case) and the pinch is rebuilt, silently. `reweld(S, pinched=n)` returns the exact
boolean result with the source's n pinched edges and refuses any other edge defect; the check of
the written file is then "the same pinched edges as the source, nothing else".

## 4. Replacing a region: cut a box out, put a body in

To redraw part of a mesh (smoothed lettering in a pocket, a rebuilt relief):

1. `rough` — a box around the region, cut **before** the simplification (the stepped surface
   never reaches the simplifier);
2. simplify the rest (section 5);
3. `cavity` — the same box 0.02 bigger, cut again: exact planar walls;
4. `piece` — the new body, clipped by the *same* box: its sides and bottom lie exactly on the
   cavity's faces; `reweld(hollow + piece)`.

The box's faces must run through solid material or free air only. "Fill the hole and cut the
new shape out of it" was tried first and dropped for the reasons in section 3.

## 4a. A tool made in a B-rep kernel, subtracted from the mesh

When the change needs what a mesh kernel does not have — a **constant-radius fillet on a curved
edge** (the rim of a bore cut by an oblique plane, the lip of a cylinder), a tangent blend — build
only the *tool* as a B-rep and keep the part a mesh:

1. Measure the feature from the mesh (axis, radii, floor and tooth levels, the arc on which the
   feature is free and where it runs into the rest of the part) and write the numbers into the
   params file as `measured`.
2. In the B-rep kernel (FreeCAD's Python) build the **idealised target** of the neighbourhood —
   e.g. a tube with the measured radii, cut by the new plane — and fillet it there, stage by stage
   with the per-stage radius retry of the skill's cable-channel rules. Let the idealised solid continue past the part
   (below the bed, above the top) so that every rim to be rounded is a closed edge between two
   real faces; a rim that lies in the solid's own end face gives run-outs.
3. `tool = envelope of the change − target`: everything near the feature that is not in the
   target. One subtraction then removes the teeth, the floor, the wedge and the fillet scraps
   together, and the result cannot have a seam between "the cut" and "the rounding".
4. Tessellate the tool finely (linear 0.004, angular 4°: ~20 000 facets), write it as STL to
   an ASCII temp folder, and in the system Python `result = reweld(source − tool)`.

Rules that made it work:

- **No surface of the tool may lie on a surface of the mesh.** Where the target repeats an
  existing cylinder, make it a hair different on purpose (bore +0.005 mm on the radius, outer
  radius +0.01) and take the *whole* surface with it (re-bore the channel over its full height
  rather than stop the tool somewhere on the old wall — the first leaves one clean surface, the
  second a 5 µm step and flakes). Say in the hand-over that the bore grew by 0.01 mm and why.
- The mesh's cylinder is a polygon (55 sides in one case): its flats lie up to `R·(1 − cos(π/n))`
  inside the true radius. Measure the radius from the vertices and oversize from there.
- **A fillet on a closed rim runs all the way round it**, also through the part of the rim that
  is buried in the rest of the part (a column that merges with a housing). Compute where the
  feature meets its neighbour, clip the tool there, and accept a fillet stage only if its scraps
  stay on the free side of that limit; let the radius retry go down until they do, and report
  "wanted 1.0, got 0.35, limited by the junction".
- Accept a fillet when the solid is valid, one solid, its box **has not grown** and the removed
  volume is plausible. "Box unchanged" is the wrong test: a rounded tip shrinks the box, and
  `BoundBox` of spline fillet faces is loose by tenths — use `optimalBoundingBox(False, False)`.
- The generator is two steps in two interpreters (`make_cutter.py` under FreeCAD's Python →
  `tool.stl` + `derived.json`; `apply_cut.py` under the system Python) joined by a `build.cmd` /
  `build.sh` that works in an ASCII temp folder and stops at the first non-zero exit code.
- `derive`-style guards raise with the parameter to change: cut angle below 45° from the bed,
  exit direction outside the free arc, a radius refused at every value.

## 5. A justified facet count

Not "as few as possible" and not millions: the tolerance is a fraction of what the printer
resolves, the facet count follows from it. `Manifold.simplify(tol)` moves the surface by at most
`tol`; **0.03 mm (1/7 of a 0.2 mm layer)** took voxel remeshes from ~1 000 000 to 20 000–45 000
facets. Report the tolerance and the measured deviation, both ways (`deviation`): 99.9 % and
maximum, and explain the maximum (usually a scrap or slit thinner than the tolerance that
vanished).

Gotchas, each paid for:

- Features thinner than the tolerance (0.05 mm slots between a letter and a wall, 0.03 mm
  steps, slits between letters) **fold over and leave really crossing facets**. Lowering the
  tolerance does not cure it (4 pairs left at 0.006 with 170 000 facets).
  `simplify_no_crossings` cuts those places out with small boxes, simplifies the rest and puts
  the exact source geometry back, varying the box sizes until the seam welds.
- A weld that fails in the same places with every box size is not cured by more sizes: it was
  zero-thickness flaps (two facets on the same three vertices), which `weld_arrays` now drops.
- 0.1 mm voxel steps at 45° are 0.035 mm off their mean plane — just over 0.03, so bevels keep
  their steps at that tolerance. Steps that must go are smoothed (section 6), not simplified.
- **Do not simplify a low-poly mesh** (a few thousand facets): there is nothing to justify and
  the simplifier tilts big bed facets within the tolerance (half of a bed face left z = 0 in a
  trial). Give it a threshold (`simplify_min_triangles`).
- Simplify before adding exact new features (lugs, pockets, engraving), so their faces stay
  exact: two triangles for a flat pocket floor.

## 6. Smoothing stepped or faceted lettering and relief

`smooth_solid(M, lo, hi, sigma)`: material-or-air is sampled from sections of the mesh on a
grid (0.1 mm cells, sub-sampled), blurred with a **3D** gaussian and the 0.5 level is drawn
again by marching tetrahedra (`iso_tets`: numpy only, watertight by construction, millions of
facets before the simplification that follows).

- Upright walls stay upright and flat tops flat; edges and inner corners get a radius of about
  `sigma`; slits narrower than ~1.3·sigma close. Blurring the height map instead was tried and
  rejected: it turns walls into ramps.
- `sigma` ≈ 1.2 × the voxel size (0.12 for a 0.1 mm grid). A low-poly letter drawn with few
  straight segments needs more (0.30) and still does not become a curve — say so; compare
  three values on previews, the upper limit is where counters of letters start to close.
- The blur rounds everything within 3·sigma, also what should stay sharp: either keep it
  outside the box or use the `edit` hook to set the field there (solid around a pocket must
  end *below* the pocket's rim, or the fillets in the pocket's upright corners stand up over
  the frame).
- Hand-over numbers: new surface → received (99.9 %, max), received → new (the maximum is a
  closed slit: name it), volume before / after (±0.3 %), and the count of islands and enclosed
  holes just under the tops before / after (a letter or a counter must not disappear silently;
  hairline slits between joined letters that close are listed).

A name that sticks out too far from a wall (an overhang when the box prints upright) is a
different job: take the clean outline as a section just behind the letters' face, grow and
smooth it, and build a distance-based "pillow" whose slope never exceeds the overhang limit;
fuse it with the body into one shell. A hairline stroke of the received lettering that would
vanish is redrawn at stroke width as a named interpretation.

## 7. Checks for a reworked mesh (adds to section 8 of the skill)

1. Own: `edge_check` 0 bad edges, `topology` parts and genus as designed, `crossings` 0 after
   every stage that can create them (simplification, each boolean).
2. Slicer: `prusa-slicer-console --info` on an ASCII-path copy → `manifold = yes`,
   `number_of_parts = 1`.
3. A CAD mesh kernel as a third opinion (FreeCAD `Mesh`: solid, no non-manifolds, one
   component). Its `hasSelfIntersections()` is single precision with a tolerance and **flags
   thin facets that pass within a micrometre of each other**; `crossings()` (or an exact
   rational re-test of the flagged pairs) is the referee — report "N flagged, 0 really cross".
   Do not run its `removeNeedles` / `fixCaps` / `fixDegenerations` on such a mesh: they create
   non-manifolds.
4. `layer_overhang` in **every printing position** the file is meant for (`up=`), split by
   place with `where=`; compare with the source mesh: "flagged 277 → 68 mm², what is left is …".
   A facet-angle test misses rings that start in mid-air and the feet of letters.
   The flagged area is small for a thin edge that grows sideways (under 1 mm² for a band whose
   edge ran 1–2 mm ahead of its support): for those read `max_tip_mm` and `worst_tips` (kind
   `tip`: the lines end in the air) against `max_bridge_span_mm` (kind `bridge`: they land on
   both sides), at the layer height the part is printed with.
5. What changed and what did not: bounding box, volume removed = area × depth for engraving,
   deviation outside the redrawn zones within the tolerance.
   A local change is proven **by volumes, not by vertices**: `removed = src − res`,
   `added = res − src`, and with `env` = the solid the change was allowed to touch (a cylinder a
   hair wider than the column) `(removed − env).volume()` and `added.volume()` are 0. The
   vertices of `src − res` include corners of zero-volume slivers far outside the change and
   raise false alarms. Split `removed` by zone (`removed ^ zone`) and compare each share with its
   formula (floor = π·r²·h) — a number that matches says the right thing was cut.
5a. Functional probes (`sweep`, `elbow_path`): a gauge pin 0.02 under the bore through the whole
   channel, a wire along its intended path — common volume 0 with the result **and > 0 with the
   source** (a probe that also passes the unchanged part tests nothing). For an exit, sweep the
   direction and the wire diameter and report the fan ("Ø1.9: ±55°, Ø2.5: ±15°") with the bend
   radius used; add the mounting surface as a solid when the part lies on one.
5b. The source file's hash before and after the build is the same.
6. First layer area and box when the part stands on an edge (bed contact).

## 8. Build mechanics

- A build of several parts × variants takes 10–30 min: run it in the background, accept a name
  fragment as an argument to build one part and a flag to build only some variants.
- Write `report.json` after **every** part: a failure in a later one must not lose the numbers
  of the earlier ones.
- Raise with the part's name and the number that broke an invariant (crossing pairs after a
  stage, a piece that is not one body, a tip thinner than the minimum) instead of writing a
  doubtful file.
- Previews without a renderer: a slice just above the bed drawn as the first layer "as seen in
  the hand", top and side z-buffer views, a close-up of each new feature from above, below and
  the side; for a standing variant draw it standing. Read them after every change.
- A facet-angle test errs both ways: it misses features that start in mid-air and it flags the
  lowest line of every rounded edge that points down (a strip flatter than 45° is inherent in a
  fillet). Judge those by the layer check: how far a layer reaches past the one below, on how
  many layers ("two layers reach ≤ 0.65 mm, limit 1.05") — and keep that limit in the params.
- Test in a scratch folder, then copy the generator next to its output, **run the build once
  more from there**, and compare the delivered scripts with the tested ones by hash. Read the
  previews that last build wrote, not an earlier copy lying in the scratch folder.
- Files written for a print standing on an edge are **written standing** (a pure rotation of
  the finished mesh after all checks made lying flat), so the slicer needs no re-orientation;
  say which files stand and which lie.
