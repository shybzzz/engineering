# Ornaments and line art on a printed part

Decoration cut into or standing out of a face: the owner's line drawing (SVG), a pixel
(embroidery) band from a raster picture, a frieze around a rim. The drawing is the owner's:
never edit the file, keep a copy next to the generator, name its path in the params.

Helpers: `scripts/mesh_rework.py` (`read_svg_outline`, `line_art`, `thin_share`, `fit_scale`,
`prism`, `xz_prism` — mesh route, seconds), `scripts/fc_svg.py` (B-rep route, curves, logos) and
`scripts/mesh_relief.py` (reliefs on cylinders and cones as stitched mesh patches, section 5).

## 1. Choose the technique by how the face prints

| face in the print | technique | numbers that worked (0.4 nozzle, 0.2 layers) | limit to tell the owner |
|---|---|---|---|
| vertical wall | deboss 0.5–0.6 mm | grooves ≥ 0.4, gaps < 0.4 closed, hairlines < 0.3 dropped | every groove's top is a ceiling as deep as the recess |
| bed face, drawing **raised** in a shallow pocket (relief flush with the back, printed on the bed) | pocket = received depth, walls at 45° above a 0.06 lip, drawing 0.35 from the walls | strokes ≥ 0.42 (one line), hairlines < 0.14 left out, gaps < 0.2 closed, specks < 0.35 mm² dropped | a slicer drops raised lines thinner than a line; fine hatching is lost; the drawing also carries the pocket's ceiling (bridged area fell from ~600 to ~250 mm²) |
| bed face, drawing **engraved** | recess 0.6 (3 layers), no pocket | grooves ≥ 0.30, walls between grooves ≥ 0.30, hairlines < 0.08 left out | a groove is not dropped by the slicer, but under ~0.3 mm it can flow shut on the first layer; ceilings are bridges up to a few mm |
| face that is **vertical because the part stands on an edge** | fine grooves 0.4 deep (one line width) | grooves ≥ 0.20; ridges between grooves ≥ 0.16 in the layer / ≥ 0.12 along the build direction; hairlines < 0.04 left out | closest to the drawing (recess only 5–15 % bigger than drawn); ridges need the Arachne wall generator (classic drops them) and a layer no thicker than a level ridge; the other face of the part must then print standing too |
| top face | deboss 2–3 layers, or raised ≥ 2 layers | as for the wall | — |

Deboss rather than emboss on fitted or visible parts: the bounding box and the fit do not
change. Decide with the owner by showing the same drawing in two techniques, not by describing.

## 2. Line art from SVG

1. Read it (`read_svg_outline`: one path, M / L / Z, even-odd; curves → `fc_svg.py`). Note the
   declared size: a drawing made for 150 mm put on a 36 mm face has most of its line area in
   strokes thinner than a nozzle. **Measure before promising**: `thin_share(G, 0.2 / 0.3 / 0.4)`
   at the final size; 60–75 % under 0.3 mm means motifs will survive and hatching will not.
2. Size and place it: `fit_scale(G0, inner, grow)` — the largest size at which **the drawing
   itself**, not its bounding box, lies inside the face outline shrunk by the margin (1.0 mm).
   That gave a third more width than fitting the box on a plate with cut corners.
3. Orientation is a parameter, and the owner will have an opinion:
   - a wall seen from outside: as drawn; a face seen from behind: mirrored in x;
   - the back of a flat part: decide how it is turned over. Like a page (about the short
     axis) → a half turn, the drawing's top stays at the top of the front lettering; about the
     long axis → the drawing's top lands at the foot of the lettering. One switch for all
     variants, and a preview drawn "as seen in the hand" for the chosen value.
4. `line_art(G, min_stroke, min_gap, drop, min_island, min_hole)`:
   - hairlines are left out **first** (`drop`), otherwise thickened hatching fills in to a blob;
   - thin strokes are thickened in steps of half-width, wide ones stay as drawn (a result is
     `min_stroke … min_stroke + 0.1` wide; pointed ends and sharp corners gain a round of
     `min_stroke / 2`);
   - `wide_x`, `wide_gap`: separate limits along the layer and along the build direction for a
     face that is vertical in the print;
   - a plain closing + opening (`buffer(g).buffer(-g).buffer(-t).buffer(t)`) is enough for a
     large wall where only gaps and hairline ends need tidying.
5. The thresholds are picked by eye, not derived: draw a comparison sheet of 3–5 settings at
   20 px/mm and choose; one drawing may need its own `drop` (checklist ticks, page lines).
   Report recess area against the drawn area (+5…15 % fine grooves, +15…50 % bed engraving),
   islands and enclosed holes before / after, and what is lost (hatching, rays, leaf veins).
6. Repeats on a long face: the face's height sets the size, copies stand side by side with a
   **positive** gap (2 mm); with a negative gap the end scrolls merge into blobs. Say that the
   repeat count is your reading and give the parameter for a single copy.
7. Raised dots smaller than ~0.5 mm² (flower centres, eyes) are below what a nozzle lays
   reliably: list them.

Cutting: `M - prism(A, face - depth, face + 1)` (for a wall facing ±y draw A in (x, z) and use
`xz_prism`). FreeCAD route: faces with holes from nesting, extrude, cut all prisms as **one
compound** (`body.cut(Part.makeCompound(solids))`, no `removeSplitter` afterwards); a
sequential fuse of hundreds of prisms is far slower.

**The check that proves a recess**: removed volume = area × depth (× number of faces),
exactly on a flat face. It shows that every copy was cut and nothing else changed.

## 3. A pixel (embroidery) ornament from a raster picture

- A hand-made picture is rarely on an exact grid (cells 14–19 px, drifting pitch): do not
  re-grid it into a cell matrix, it fails. Use the traced silhouette; at ~0.9 mm per cell the
  irregularity is ~0.1 mm, below print resolution.
- Clean up: threshold at 128, drop black specks and fill white pin holes by pixel count.
- Pick motifs by **connected component** (8-connectivity, `scipy.ndimage.label`) and a
  bounding-box rule, not by rectangular crops — borders dip into the motif row. Motifs fused
  with a border need a hand-drawn mask.
- A band's border is often broken somewhere: find its one clean stretch between two symmetry
  points and **mirror-tile** it to any length.
- Keep the cell ≥ 0.8 mm for a 0.4 nozzle and **one scale for all elements** (mixed cell sizes
  read as a mistake). If the band does not fit the face at that cell size, compose from its
  motifs instead of shrinking: say which motifs go where and which are left out, with the
  numbers that force it.
- Method on a flat face: rasterise the face outline at 0.05 mm, erode by the margin (distance
  transform), affine-warp the motif masks onto it (rotation along the face's long axis is fine;
  no stretching or tapering of cells). Elements that cross the margin are **dropped whole**;
  only a long line may be clipped, and then ended deliberately.
- Blur (sigma ~1.2 px) and re-threshold before tracing, so diagonally touching cells become a
  neck or a gap, never a pinch point; trace with `contourpy`, simplify by ~0.7 px.
- On the opposite face use the mirror image: the composition follows the part, not the viewer.
- Single light cells inside dark motifs are ~0.75 mm islands: they need the slicer's
  thin-wall handling (Arachne).

## 4. Around a cylinder (rims, rings)

- A rim is where a whole band fits. **Mirror tiling closes the ring**: tile = one half of the
  band between two symmetry centres plus its mirror image, so the seam falls on symmetry lines.
  Scale follows from the circumference: `mm_per_px = 2·π·R / (n_repeat · period_px)`; choose
  `n_repeat` so that the cell stays ≥ 0.8 mm and the band fits the wall height; the same count
  on stacked tiers lines the motifs up.
- Exact wrap with planar tools: a point at arc length u goes to the tangent-plane coordinate
  `R·sin((u − uc)/R)`; extrude straight prisms along the radius at uc, deeper than needed, and
  fuse a ring `[…, R − depth]` back, so the floor is a true cylinder at constant depth.
- On a body of revolution prefer the stitched patch of section 5 (`mesh_relief.band_patch`): no
  boolean, seconds, and it needs neither a B-rep cut nor `manifold3d`.
- Where the cut has to be a B-rep one, use the symmetry instead of one huge boolean: cut only a half-tile wedge, mesh it, drop the
  triangles on the two cut planes and assemble the mirrored / rotated copies welded **by vertex
  index** — 30 s instead of a boolean with ~50 000 faces. Do not split the wedge into several
  prism directions (separately simplified outlines leave sliver facets).
- **A name or a logo on the side of a free-form body of revolution** (a handle): extrude the flat
  drawing as one straight prism along the radius through the middle of the mark, from inside the
  body to outside it, and cut it with `fc_lib.deboss(body, prism, inner, area, depth)`, where
  `inner` is the same outline with every radius reduced by the depth — constant depth, no thin
  skin solid. The body must be built from an arc chain (`fc_lib.arc_chain`), not a spline surface,
  or the cut silently fails. A straight projection stretches the drawing by 1/cos towards its
  upper and lower edge: +6 % at a half-angle of 20°, +22 % at 35° (a 16 mm logo on Ø31) — fine for
  a name 8 mm tall, stated in the hand-over for a logo; beyond ~35° wrap it as above. Text along the
  axis reads with the part lying down: map text x → axis, text y → across, depth → towards the
  viewer, and check the close-up for mirroring. Depth 0.4 (one line): on a part printed standing
  the upper wall of every letter is a ceiling that deep.
- Depth 0.5 mm on a vertical wall; walls and recesses narrower than a line width closed /
  dropped (`min_feature` 0.4); rotate the revolved body so its seam is not under the tools.
- Checks: removed volume per half tile = area × depth on the B-rep; the assembled mesh closed,
  no self-intersections, slicer `manifold = yes`; mesh volume against the exact solid within
  ~0.6 % (chords).

## 5. Relief on a body of revolution without a boolean (`mesh_relief.py`)

For a texture from a picture (old brick, stone, bark), a procedural pattern (roof tiles) or a
traced drawing around a rim of a part that is otherwise a B-rep. One face of the tessellated
solid is taken out and a mesh patch is stitched in its place to the vertices the neighbours
already have on the two boundary circles: no boolean kernel at all. A B-rep cut of a traced
drawing around a Ø150 rim (32 tool compounds) had not finished after 25 minutes; the patch
takes seconds, and it is the route left when `manifold3d` cannot be loaded.

Prepare the smooth model for it:

- the face is bounded by **two full circles** and nothing is cut into it: keep ports, holes and
  slots out of the band, with plain stretches of wall for them above and below;
- model the band at the relief's **low** level (mortar, recess floor) and step out to the
  neighbours — a plinth below, a cornice above — with 45° cones, so the raised relief ends
  flush with them; check the wall left behind the low level (≥ 2 mm) in `derive()`;
- the relief fades to zero over 0.6–0.8 mm at both ends (`fade`), a rolled drawing stays
  ≥ 0.3 mm inside the flat of the face; a band that does not fit stops the build with the
  parameters to change (face height, repeat count).

Three kinds of patch:

- **Picture → height field on a cylinder**: `gray_height` (brightness clipped between two
  percentiles: joints flat at 0, faces flat at 1, so the structure prints and the noise does
  not), `cylinder_rows`. A photo-like texture rarely tiles: `wrap_strip` closes the ring with
  picture + mirrored picture (`wrap` even; it also sets the scale, mm/px = circumference /
  (wrap · width)), cuts whole courses at joint centres (`joint_rows`, `fit_courses`) and turns
  each vertical repeat by a third of the circumference so the repeat does not read as a column.
  Depth 0.6 mm, grid step 0.3 mm. `max_rise` limits how fast the surface may move outwards from
  one row to the next going up, so no slope facing the bed is flatter than 45°.
- **Procedural pattern on a cone** (`cone_rows` with your `height_fn(theta, t, r)`): describe the
  structure seen in the owner's reference picture (ridge tiles, pans between them, overlapping
  courses, round end caps at the eave) instead of projecting the picture — a flat picture does
  not map onto a cone. Heights are along the cone's normal; the number of repeats around is the
  parameter, feature widths follow the local pitch `2·π·r / n`, heights are capped in mm.
- **Traced drawing debossed into a rim**: trace as in section 3, `mirror_ring` (section 4),
  `band_patch`, `save_patch` → `load_patch` in the build, which refuses a patch made for other
  parameters. The mirror axes and the period of a frieze picture are measured, not guessed:
  correlate the binarised picture with its left-right flipped copy over all shifts and take the
  peaks (≥ 0.98), then confirm the period by a shifted self-correlation.

Checks, and what they showed on a Ø200 body with a frieze and a brick band (830 000 facets):

- `edge_check` = 0 after every replacement, then an independent `stl_info.py` on the written file.
- Deboss: removed volume = recess area × depth × (1 − depth / 2R), measured against **the same
  patch without the recess** (`Pflat`). Against the original tessellation it read 4.9 % low — the
  difference of the chords, not a defect.
- Height field: added volume of the right order (mean height × face area).
- `down_area` summed by zone, with the expected figure stated: the ceilings of 0.5 mm deep
  grooves are bed-facing by design (about a third of the recess area) and belong in the
  hand-over; the brick band must be near zero (a few mm²) and everything else exactly zero.
- Share of recess in grooves and of raised area in ridges narrower than a line width, at the
  final scale (1–3 % was accepted), printed by the tracing step together with a layout PNG.

Hand-over: the **STL carries the relief, the STEP of the same part stays smooth** — say which
file to print. Previews: `fc_render.TriMesh(points, facets, keep=…)`; render assemblies from a
coarser relief (step 0.9 mm) and close-ups from the mesh that is printed, with `edges=False`;
ragged spikes along a `keep` crop are the crop, not geometry. When the part is resized, keep the
drawing's scale by changing the repeat counts (and the part's height by whole courses), not by
stretching. Numbers here come from builds checked as above; none of them is a print result.

## 6. Working with the owner on a decoration

- **Ask whether the owner has a picture before drawing motifs yourself**: a hand-drawn frieze
  was replaced by the owner's own file one message later. A reference picture for a texture is
  read for its structure; say which technique each picture got (traced as drawn / brightness as
  height / rebuilt procedurally).
- Iterate in 2D: a layout PNG in seconds (`… layout`), the 3D build in minutes. Read the PNG and
  zoomed crops before building.
- Show the layout or the renders and **name what was left out** — the owner drew it and will
  notice. A rebuilt border differs from the drawing: say so before being asked.
- "Add it nicely" has many readings: the first composition is a proposal. Record in the
  project notes that it was not yet reviewed, and once approved it stays — later builds keep
  it unless a change is asked for.
- "Pocket", "frame", "back" name different things for different people (the recess of the
  drawing itself vs the big pocket it stands in): when a word fits two features, show both
  readings or ask with a picture.
- When each part of a set gets its own drawing by theme, the assignment is the owner's; keep it
  as a `files` map in the params.
- State the limits honestly with every hand-over: which thresholds were picked on screen, what
  detail is lost, and that it was **not tried on a print** until it has been.
