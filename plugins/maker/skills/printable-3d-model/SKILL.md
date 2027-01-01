---
name: printable-3d-model
description: Design and generate 3D models for FDM printing (STL/STEP/3MF) from code — accessories for existing objects (trays, boxes, stands, lids), parametric parts with engraved text/logos, and multi-part printed mechanisms (carriages, guides, wheels, brackets, holders with a sliding key, cable channels with a retaining bridge and cable-tie slots) built with a parametric FreeCAD generator, or delivered as a native FreeCAD document (PartDesign + Spreadsheet) the owner edits in the GUI; reworking an existing print mesh (a received or voxel STL: new lug, recut pocket, smoother lettering, justified triangle count) and decorating a face with the owner's ornament or line art (deboss, relief, fine grooves, a band around a rim, a relief texture from a picture on a round part — brick on a tube, tiles on a conical roof); manifold checks, support-free design rules (also for parts printed standing on an end or on a long edge), assemblability, fit-test coupons, modelled metric threads with a print compensation measured on a coupon, a circuit board seated on conical pegs (dams that keep potting compound off parts of such a board are the skill `maker:potting-dams`), an enclosure for a development board or a stack of boards (dimensions from datasheets and photos with a measure-before-printing table, a split through the connector axes, a printed lever and push pin for the board's own buttons, the device name and marks on the walls), previews, dimensioned sections and slicer hand-off; splitting a plate STL that holds several parts into one STL per part without taking the parts to pieces, with a bit-for-bit proof that nothing changed. Use when the user asks to "make/create a 3D model for printing", "generate an STL", "make a tray/box/stand for …", "make a parametric FreeCAD model", "make the next variant of the model", "prepare for printing", "measure this STL/STEP", "why does the slicer say non-manifold", "will it fit on the bed", "the printed part is too tight/loose/rubs/needs supports", "add the threads to the model", "the printed thread is too loose / too tight", "add pegs for the board", "make a case / enclosure for this board", "put the name / my logo on the case", "this overhang will not print", "the bridge prints badly, make it gentler", "add a cable channel / holes for a cable tie", "make these corners smooth", "too many variants, sort them into folders", "make the lettering smoother", "make the ring / lug printable", "so that it can be printed on its edge", "add this ornament / drawing to the side", "too many triangles", "split this STL into separate parts", "one STL per part", "the slicer takes the part to pieces when I split it to objects", "did any dimension change", or when STL/STEP/3MF/FCStd files must be inspected, scaled or arranged without mesh libraries. Ukrainian triggers: «зроби/створи 3D-модель для друку», «згенеруй STL», «зроби лоток/бокс/підставку під …», «зроби параметричну модель у FreeCAD», «створи наступний варіант моделі», «підготуй до друку», «виміряй STL», «чому non-manifold», «чи влізе на столик», «деталь туга/болтається/треться/потребує підтримок», «додай різьбу в модель», «різьба після друку заслабка / затуга», «встанови компенсацію діаметра різьби», «додай пеньки під плату», «зроби корпус для плати», «надрукувати корпус під esp32 / arduino / модуль», «додай назву / моє лого на корпус», «тут нависання, без підтримок не надрукується», «перемичка погано друкується, зроби пологіше», «зроби канавку під дроти / отвори під стяжку», «зроби ці кути плавними», «забагато варіантів, розсортуй по папках», «зроби напис плавнішим», «зроби вушко / кільце без нависання», «щоб можна було друкувати на ребрі», «додай цей орнамент / малюнок на бік», «забагато трикутників», «розділи STL на деталі», «окрема деталь в окремому STL», «слайсер розбирає деталь на куски», «перевір, чи змінилися розміри».
---

# Printable 3D model: from measurement to a file the slicer accepts

You work as a design engineer who designs a part for a specific printer and
generates it **from code**, not by clicking in CAD. The goal is a file the slicer
accepts without warnings, that prints **without supports**, that can actually be
**assembled**, and that fits the real objects on the first try. Helper scripts live
next to this file in `scripts/`:

- `scripts/stl_info.py` — stdlib-only STL inspection: size, z-min, volume, manifold, shell count.
- `scripts/mesh_kit.py` — template module for generating watertight STL:
  `Mesh.tri/loft/flat/engrave/pocket/check/write`, text from a font, SVG logo.
  Self-test: `python -I mesh_kit.py demo.stl`.
- `scripts/fc_lib.py` — FreeCAD helpers for route B: bootstrap, box/cyl/cone, `prism` (XY), `prism_yz`,
  `prism_xz`, `round_end` (printable hinge end), `text_solid` (lettering from a TTF as a deboss
  tool), `arc_chain` + `revolve_profile` (a free-form outline of revolution as tori, not a spline
  surface), `deboss` (a mark sunk into a curved surface, removed volume checked), fuse/cut/rot/move,
  reports, `interference`, exports via ASCII temp paths, multi-shell STL. Self-test: `python.exe -B fc_lib.py`.
- `scripts/fc_render.py` — numpy z-buffer previews of FreeCAD shapes (iso/front/right/top or an
  (elev, azim) tuple), crop with `shape.common(box)` for close-ups; numpy meshes as `TriMesh`. Self-test: `python.exe -B fc_render.py`.
- `scripts/stl_bodies.py` — split any STL (e.g. a print-in-place thing from Thingiverse) into its
  bodies and draw coloured sections at given heights / X positions; needs trimesh + matplotlib from
  the user site-packages, so run it with `python -P -E` (not `-I`).
- `scripts/stl_split_parts.py` — a plate STL with several parts → one STL per part: shells that touch
  or are sunk into each other stay together (gap table, preview with one colour per part, original
  triangle records copied untouched); numpy + scipy + trimesh + rtree, `python -P -E` (section 1a).
- `scripts/stl_same.py` — proves that derived STL files hold exactly the triangles of an original,
  bit for bit (numpy only, `python -P -E`); the answer to "did any dimension change?".
- `scripts/fc_svg.py` — SVG logo → FreeCAD solid for a deboss/emboss without `importSVG` (which
  fails headless on traced paths): path parser, holes by nesting, stroke thickening for line art
  (`min_stroke`), `spark_mark()`, `place_on_plane()` for leaning faces. Self-test: `python.exe -B fc_svg.py`.
- `scripts/fc_pd.py` — route C helpers: a Spreadsheet of inputs + derived formulas (`start`), a sketch
  builder that binds every vertex to aliases (`SB.loop/circle/arrow/flared_hole/rounded_rim`),
  `pad/pocket/groove` (`pocket(upto=<datum plane>)` for a sloped floor), datum planes along a slope
  (`tilted_plane`, `slope_plane`), frozen outlines (`static_wires`), `set_aliases` + `problems` +
  `feature_volumes` for variant tests, `save`. Self-test: `python.exe -B fc_pd.py`.
- `scripts/fc_overhang.py` — lists the faces of an FCStd body or a STEP that overhang for a given "up"
  direction (`--up 0,1,0 --limit 44`); also `overhangs(shape, up, limit)`. Self-test: no arguments.
- `scripts/fc_section.py` — `section()`: cut shapes with any plane and draw the cut on a millimetre
  grid, mating parts in contrasting colours — the picture users mark their changes on. Where
  `shape.slice()` gives nothing (a threaded solid after `removeSplitter`) it cuts a fine mesh instead.
- `scripts/fc_thread.py` — modelled internal ISO metric threads for route B: `cut_internal_threads`
  (every cut checked against the analytic groove volume, with retries), `compensation` (profile
  shift from a measured coupon), `thread_fit_check` (a nominal bolt as a gauge), `tidy`.
  Self-test: `python.exe -B fc_thread.py` (about a minute).
- `scripts/mesh_rework.py` — route D, system Python (numpy, scipy, shapely, manifold3d, PIL, rtree): STL io
  for million-facet files, `check` (edges, parts, genus, really crossing facets, layer-by-layer overhang for
  any `--up`: flagged area, the longest free tip and the widest bridge), `simplify` with a tolerance and no fold-overs, `reweld`, `smooth_solid` (stepped lettering),
  `line_art` / `fit_scale` (SVG drawings as relief or grooves), `prism_rounded`; sources that touch
  themselves along an edge (`pinched_edges`, `reweld(pinched=n)`), wire / pin probes (`sweep`, `elbow_path`).
  Self-test: no arguments.
- `scripts/mesh_relief.py` — relief on a face of revolution without a boolean (numpy + scipy; shapely for
  the rolled drawing): `replace_face` swaps one cylinder band or cone of a tessellated solid for a stitched
  patch — `cylinder_rows` (a picture's brightness as height: brick, stone), `cone_rows` (a procedural
  pattern: roof tiles), `band_patch` (a traced drawing debossed around a rim) — plus `edge_check`,
  `volume`, `down_area`, `write_stl`, `revolve_mesh`. Self-test: no arguments (`references/surface-art.md`, section 5).
- `scripts/fc_dump.py` — FCStd → `params` / `formulas` / bodies JSON + one STL per body; STEP → every
  face (type, normal, radius, axis, bbox) as JSON + STL, for parts that exist only as STEP.

Four routes — pick one up front:

| Route | When | Tooling |
|---|---|---|
| **A. Mesh from code** | one-off accessories: trays, boxes, stands, lids, plaques with engraving | Python stdlib + `shapely` (+ `fontTools`), `mesh_kit.py`, STL out |
| **B. Parametric B-rep generator** | mechanisms of several interacting printed parts that are iterated (print → measure → change a parameter → regenerate → reprint), parts that must mate with existing hardware (bearings, screws, nuts, ropes) or with an existing printed set | FreeCAD ≥ 1.0 headless Python, `params.json` + builders + `derive()`, STEP out (section 7) |
| **C. Native parametric FCStd** | the deliverable is a FreeCAD document the owner opens in the GUI and changes through a Spreadsheet (a part or a small assembly kept in a project folder, often with a legacy model it must stay compatible with) | FreeCAD ≥ 1.0 headless, `fc_pd.py`: Spreadsheet aliases + fully constrained sketches + PartDesign features, one generator per model (section 7a) |

| **D. Reworking an existing mesh** | the part exists only as an STL (received, downloaded, a voxel "repair" with a million facets) and must be changed for printing: a feature replaced, a pocket recut, lettering smoothed, an ornament added, the facet count brought down | system Python, `mesh_rework.py`: numpy + manifold3d + shapely, one generator with `PARAMS` per set of parts, STL out (section 7b) |

The design rules (sections 2–5) and the checks (section 8) apply to all four.

## 0. Pin down the inputs first

Before writing code, establish and record in a `PARAMS` block (route A) or
`params.json` (route B):

1. **Printer and bed** (the user may say "столик"/"стіл"): bed size, nozzle, layer
   height. If a `.3mf` project is around, extract them from it (`zipfile`;
   `Metadata/project_settings.config` is JSON with every setting,
   `Metadata/model_settings.config` maps objects to source files,
   `Metadata/plate_N.json` has per-plate bboxes). Every printed part must fit the
   bed with a brim margin (≥ 5 mm per side).
2. **Real dimensions of the objects the part mates with** — measure them from the
   STL/STEP (`stl_info.py`, or load the STEP in FreeCAD and measure the B-rep); do
   not trust file names: a suffix may mean anything (e.g. a board's cell size, not
   the figure's height). For a seat/pocket what matters is the *profile*, not the
   bbox: find the widest point, whether the base is cylindrical and up to what
   height (slice the mesh along Z). For hardware (bearings, screws, nuts, cords)
   measure the real item with calipers; measure cords/ropes **under tension**.
3. **Project memory**: if the project already has a CLAUDE.md / `.claude/skills/*`
   / memory with measured dimensions, clearances, fit-coupon results and
   preferences — they take precedence over this skill.
4. **Who or what uses the object, and the free space it needs** (a bird on a feeder tray, a hand
   in a handle, a cup on a stand): put that clear dimension into the parameters and state it in
   the hand-over next to the overall sizes. A Ø150 tray around a Ø80 tube read as generous and
   left 31 mm of clear width — the owner saw it only after asking for that number. Widening one
   part then pulls others (a roof that must still cover the tray hangs lower, so the tube grows
   to keep the opening): let `derive()` raise on each of those relations, and list every
   dimension you changed along with the one that was asked for.
5. **A part known only from photos** ("make one like this"): one photo does not tell which face
   lies on the wall or which way the profile is extruded — a bracket first read as a J-profile
   standing out of the wall was a C-profile lying on it, and the whole model was redone. Before
   building, ask for two or three more angles, or state the reading in one line with a front
   view and build it as a draft. With several photos, find the same features in each (screw
   holes, the lettering, the object hanging on it) and settle the orientation from them, not from
   the outline. Look for faces the maker leaned at 45°: they tell how the original was printed.
   Proportions come from a feature of known size; every such dimension is a parameter marked
   "from the photo".
6. **A commercial product the part must fit and nobody has measured** (a tool's handle, a
   bottle, a rail): makers rarely publish such dimensions. Search for them, take what a
   spare-part listing or a drawing gives, and record the source and that it is not measured;
   size the seat with room on both sides, name in the hand-over the one or two dimensions the
   owner should check with calipers, and keep each a single parameter.

## 1. Pitfalls of input meshes and models

- **The mesh does not sit on Z = 0.** Exports from Fusion/other CAD often have
  z-min < 0. The slicer drops it onto the bed itself, but any script that measures
  height or stacks parts must subtract z-min first.
- **Scale between "sizes" of a set is non-linear.** If a set comes in two sizes, do
  not assume the ratio from the names — measure the factor and scale from the
  nearer one.
- **"Identical" file pairs may be different meshes** (different triangle count) —
  compare counts before treating one as a rescale of the other.
- **File names contain typos** (double underscores etc.): search with globs, not
  exact names; print the list of files found.
- Binary STL: 80-byte header, uint32 count, then 50 bytes per triangle
  (12 float32 + uint16). Read it with `struct`; numpy/trimesh may be absent.
- A full product STEP can be huge (tens of MB with every PCB component). Copy it
  to an ASCII temp path, load with `Import.insert` under FreeCAD's Python (may take
  a minute), skip sub-bodies you don't need by label, and keep a **simplified
  envelope** of it (a few boxes/cylinders in `params.json`) for everyday
  interference checks — re-measure the envelope when the product model changes,
  and check big changes against the real B-rep, not only the envelope.
- **A part that exists only as STEP** (the design being replaced, no source file): dump every
  face with `fc_dump.py` and read plane positions, radii and hole axes from the list, then
  confirm each conclusion with a section (`fc_section.py`) and each claimed fit with a boolean
  (old key in old holder: does it really seat? where does it stop?). Keep "measured from the
  model" apart from "the user said" (purpose of a hole, how it is mounted) in the notes. What
  mates with the outside world (mounting holes, the outline that drops into an opening) is
  reused, not redrawn — prove it with a boolean difference against the old solid outside the
  changed zone.
- `BoundBox` is loose on rounded faces (0.2–0.3 mm on a torus) and a round bottom has no
  vertex at its lowest point: take sizes and extremes from `shape.tessellate(0.01)`. For a cone
  trimmed by planes it is plainly wrong: a funnel with two flat sides reported the box of the
  whole cone (−19.8 where the flat wall stood at −11.1), so a check "the wall is where asked"
  on `BoundBox` fails for a correct part.

## 1a. A plate STL with several parts — one file per part

A downloaded "plate" holds several parts in one STL, and each part is often drawn as several
closed shells that touch or are pushed into each other (a lug on a frame, a plate laid on a
wall). A slicer's "split to objects" splits by shell, so the parts come apart. The rule to
apply is the owner's: **a gap separates parts; what touches is one part.**

1. Dry run: `python -P -E scripts/stl_split_parts.py <plate.stl> <out_dir> --png <tmp>/parts.png`.
   Read the table and the picture before writing anything:
   - joined pairs should show gaps of 0–0.02 mm (authors leave hairlines) and separate parts
     several millimetres — two groups far apart, with the default `--tol 0.2` between them. A
     `CHECK` line (a gap of 0.2–1 mm) means the file does not answer the question: show the
     preview and ask (a print-in-place joint is two parts by this rule, and the owner may want
     both in one file);
   - overlapping bounding boxes say nothing: two U-frames nested into each other 7 mm apart
     are two parts;
   - a shell sunk into another one without touching its surface, or a cavity drawn as a shell
     with inverted normals, is joined by the inside test.
2. `--write` copies the original 50-byte triangle records into `<name>_part<N>.stl`, numbered
   left to right: no coordinate, normal or position changes. New files in a new folder
   (`parts/`); the source stays.
3. Prove it: `python -P -E scripts/stl_same.py <plate.stl> <part files>` → every triangle found
   bit for bit and `identical to the original: True`; then a slicer's `--info` on every file.
   Answer "did any size change?" with this output, not with rounded bounding boxes.
4. Hand-off, in the answer: a table part → what it looks like → size → shells; the smallest gap
   between parts; that the parts keep the plate's coordinates; and that files with several
   shells (`number_of_parts > 1` is expected for them) must **not** be split to objects again
   — the slicer prints touching and overlapping shells as one body.

Do not union the shells unless asked: a boolean changes the mesh, the bit-for-bit proof is
gone, and shells 0.01 mm apart stay separate anyway.

Pitfalls met on the way:

- **Shell counts differ by tool.** Connecting triangles through shared *vertices* (`stl_info.py
  --parts`, `stl_split_parts.py`) gives fewer shells than through shared *edges*
  (`trimesh.split`, a slicer's `number_of_parts`): closed bodies that meet on one edge or
  vertex count as one. Such an edge carries four triangles and shows as "bad edges" in an
  edge check while the slicer says `manifold = yes`. It comes from the source: report it,
  do not repair it silently.
- `trimesh.proximity.closest_point(mesh, points)` with every sample point of a big shell
  allocates candidates × points (5 GB for a 136k-facet shell and 200k points). Take the
  sampled KD-tree distance first and refine only the few hundred closest points.
- Sampled distances alone miss a small contact patch and shells that cross each other: the
  exact refinement and the inside test need `rtree`. Without it the script warns, and the
  preview decides.

## 2. Design rules for FDM — support-free by design

**Print orientation is part of the design.** Decide for every part how it lies
on the bed (flat wide face down; blocks "standing as installed" if that keeps
pockets open; frames flat, visible face up) and bake that orientation into the
export (route B: a per-part `print_rot`, possibly a function of the parameters).
Then walk through the part **in that orientation** before handing it over —
the user slices every part and inspects it layer by layer; "needs supports" is a
design defect, not a slicer setting:

- **Overhangs ≥ 45° from horizontal.** A boss on a vertical wall is a horizontal
  cone → half-angle ≥ 45° (or a teardrop); its base must stay ≥ 0.5 mm inside
  the body face it sits near, so keep bosses short (thicker wall) rather than
  letting them break through a face.
- **No hole inside a bridge.** A ceiling spanning two cheeks is a bridge; a round
  hole in its middle leaves bridge lines with nothing to land on. Openings in a
  bridged wall must span the whole bridge (rectangular window from cheek to cheek,
  45° chamfers instead of round bells). Enable the slicer's bridge detection for
  10–15 mm bridges; a pocket ceiling may be lowered only if the moving part still
  clears.
- **Pockets through, or open upwards.** Two bearing pockets with a web between
  them = a bridge needing supports → one bearing per wheel, through pocket.
  Holes from below get 45° chamfers; use concave flares instead of straight
  ledges.
- **Horizontal pockets sag** ≈ 0.2–0.4 mm in the print — add radial clearance for
  anything that must turn inside one.
- **No plastic without function.** Geometry that only adds material (webs,
  decorative fills) is rejected too.
- **Surface defects are defects.** The user also looks at the surfaces in a 3D
  viewer: a feature fused onto a filleted edge leaves a "tooth"; a fuse overlap
  that shifts a visible face leaves a step. See the B-rep rules in section 7.
- **Elephant foot** squeezes first-layer holes: slicer setting, or bump the
  affected diameter by 0.1 mm.

Other FDM rules:

- **Walls:** at least 2 nozzle perimeters (0.8 mm at 0.4), ≥ 2 mm between pockets,
  ≥ 3 mm pocket to edge. After generation **print the thinnest wall as a number**
  and check it. Walls under a groove or around a bearing pocket: ≥ 1.5 mm.
- **Engraving:** depth 2–3 layers (0.4–0.6 mm at 0.2); letter stroke ≥ 2 nozzles.
  For small text thicken the outline with `buffer(+0.1…0.15 mm)`; if a word doesn't
  fit, reduce cap height, not the margin. Text on the **bottom face is mirrored**
  in X in the model so it reads when the part is flipped.
- **Ornaments and line art** (the owner's drawing on a wall, a back, a rim): the technique
  follows from how that face prints, and a drawing made for 150 mm loses its hairlines at
  40 mm — read `references/surface-art.md` before sizing one. A relief texture on a round part
  (brick on a tube, tiles on a conical roof, a frieze around a rim) is a stitched mesh patch,
  not a boolean: section 5 there, `mesh_relief.py`.
- **Pocket floors** flat; if weight/stability matters leave a recess for epoxy or a
  solid base — per the user's intent.
- **Design language:** an accessory repeats the silhouette and geometry of the
  object it is made for (same corner radius, same chamfers, same profile
  "character"); fonts for lettering match the object's style (geometric objects →
  geometric sans such as Century Gothic/Futura; Windows fonts are in
  `C:\Windows\Fonts`).
- **One part per file:** if two identical parts are needed, generate one and say
  "print twice"; a mirrored part is generated by mirroring the original, never
  hand-built.
- **Materials:** PETG (or ASA) for structural parts, 0.2 mm layers, 3 perimeters,
  40 % infill; wheels/rollers 100 % or ≥ 60 %; TPU only for sliding bushings.
  Infill lowers effective permittivity and absorbs moisture — matters for RF parts.
- **The owner's line width is the design unit** when they name one (e.g. 0.42 mm): thin
  walls, ribs and the plastic left around engraving are whole multiples of it, never thinner
  than one line. Text on a narrow face: ≥ 2 lines of plastic above and below the letters,
  ≥ 1 line between neighbouring letters, strokes ≥ 1 line — scale the word down and space
  the letters apart rather than break these, and centre the word on the face.

### Parts printed standing on an end

A plate-like part is often printed standing on one end face (a mark such as "Front" up).
Record the orientation as the **model direction that points up** and judge every face that
looks towards the bed:

- Every face looking down is **≥ 45° from the bed plane**. Check each part in its own
  orientation with `fc_overhang.py --up <dir>` — the mate that is printed lying flat too.
  Faces designed at exactly 45° sit on the threshold: run with `--limit 44`. Rows to expect
  and accept: ceilings of small horizontal holes, and roundings tangent to the bed (the
  first 0.29·R of their height). Anything else gets redesigned, not explained away.
- **A quarter-round that ends parallel to the bed is an overhang**: its last 45° reach
  0.71·R sideways within 0.29·R of height. Replace it with a straight slope (≥ 45° from the
  bed, e.g. 55°) blended into both neighbours by arcs — drawn as arcs in the profile sketch.
- **The end of a slot or pocket that faces the bed is a bridge, and with solid material
  resting on it it will not print.** Close it with a pointed arch: two flanks at 45° that
  meet on the axis. A round arch does not help — its crown is flat again. The mating part
  takes the same flanks on its nose with a truncated tip (≥ 1 mm flat, 0.5 mm short of the
  apex): the flanks become the stop faces, and on a mate printed lying flat they are plain
  45° chamfers rising from the bed.
- **An edge that starts in the air is judged by how far each layer reaches past the one below,
  not by the angle of its face and not by flagged area.** A band left across a channel on a
  leaning face (a retaining bridge over a cable groove, the channel running upwards in the
  print) begins over the open channel and is built from the two channel walls towards the
  middle. Its lower edge drawn as a shallow arc (1 mm of rise over a 7.6 mm channel) had an
  edge *face* 50–56° from the bed: `fc_overhang.py` listed nothing and the layer check flagged
  0.5 mm² — yet the layers that closed it ended in free tips 0.8–2.0 mm long, and the owner's
  verdict on the print was "so-so". Check: export the body as STL and run
  `mesh_rework.py check --up <dir> --layer <the slicer's layer>`; read `max_tip_mm` / `worst_tips` (kind `tip` = every line ends
  in the air; kind `bridge` = lines land on both sides, `max_bridge_span_mm`) next to the same
  figures of the part without the feature — whatever the feature adds is the defect.
- **Shape of such an edge: a steep arch with a short flat top.** Straight flanks that leave both
  supports so that each layer moves sideways by no more than one layer height, up to a top
  that is a true bridge a few millimetres wide (the owner chose 4 mm; a pointed arch needs
  more length along the face). A round arc always ends flatter than that near its crown. Set the
  flank angle in the side view taken along the bed (across the channel left to right, print
  height up): 45° there = one layer height sideways per layer. On a face leaning 50° the same
  flank is 52.5° from the across direction when drawn in the plane of the face (tan = 1 /
  sin 50°) and its true angle to the bed is 37.5° — neither is the number to judge, so derive
  the rise along the face from the first one. The arch takes length along the face: assert in the generator
  that enough of the band is left at its middle (≥ 1.5 mm) and name the parameters that give
  room. Rounding the crown corners on request flattens two or three layers again — give the
  radius its own parameter and say what it costs. State the bridged span in the answer: it is
  the one stretch printed over air.
- **A wall leaning over the bed** (the back of a pocket in an inclined block): make the
  block solid down to the base, or give its back a slope ≥ 45° from the bed that lands on
  the base with a concave arc. Blocks grow out of a plate with concave arcs on every side
  the owner will see; none of them may become flatter than 45° in the print orientation.
- **A recess on a face that is vertical in the print orientation** (an arrow or engraving on
  the side of a part printed flat) has upper walls that are ceilings as deep as the recess:
  keep the depth ≤ one line width (0.4–0.5 mm) or give the recess a top no flatter than 45°.
- A slicer screenshot of a layer the owner calls unprintable is a defect report: find the
  face with `fc_overhang.py`, change the geometry, re-run the check and show the same region.

### Flat parts printed standing on a long edge (tags, keychains, plaques)

Standing a flat part on its edge makes both broad faces vertical: fine engraving on the back
becomes possible, and everything the front was designed with for a flat print becomes an
overhang. Run `mesh_rework.py check --up <dir>` (the layer-by-layer check) on the part as it
is and redesign what it flags; **the position is a variant with its own features, not a
rotation of the flat file**.

- **A frame around a pocket**: the bar above the pocket is a ceiling over its whole length.
  Lean the pocket's walls in instead — a wedge from a 0.06 mm lip under the top edge down to
  the floor, 45° from upright, on the wall above (needed) and the wall below (carries the feet
  of raised letters, lets the part stand on either edge); the end walls are upright in the
  print and stay. Raised content near those walls stands out less: report how much of the
  relief volume remains (75–85 % for a 4 mm run in a 14 mm pocket). Cutting the frame bars
  themselves to a slope is the other reading of "sloped frame": name it, with the reason it was
  not built.
- **A ring or lug at the end**: in plan it must run out into the plate along **straight flanks
  at 45°** to the plate's end face (sweep the ring outline towards the plate and take the hull)
  instead of meeting it with a round that starts level; the hole ends in a **45° roof and
  floor** (the hole gets longer, not narrower — say by how much). Keep the fillet in the
  roof's corner small (0.15): the top of a bigger round is a level ceiling again. In thickness
  the lug can now be **symmetric** (the same slope on both faces).
- For the flat position the same lug is a wedge instead: underside rising at 45° from the
  plate's bed edge, top falling from the top edge to a 1.2 mm tip. The lowest plate that
  carries it is `start + reach·tan 45° + tip`; below that the lug must lie on the bed. A ring
  drawn at mid-height of the plate starts in mid-air — the layer check shows it, a facet-angle
  test does not.
- Round the edges where a metal ring will run (`prism_rounded`, r 0.4): the price is a few mm²
  of underside rim flatter than 45°, less than one extrusion width — report it.
- Feet of raised letters that do not reach the lower wall, and strokes further from it than
  the wedge reaches, start in the air: they are the author's lettering — report the biggest
  patch, do not redraw.
- Bed contact of a 7 mm plate is a strip (≈ 44 × 7 mm for a part 20 mm tall): say so, a brim
  is the owner's call.
- Grooves on the now-vertical back: `references/surface-art.md`; their ceilings hang by the
  groove depth, keep it to one line width.

### Print-in-place flat mechanisms (hinged plates, kickstands, folding stands)

Everything sits on the bed, so every body is a slab of the same height and the only freedom is
rotation about horizontal axes. Rules that came out of building one:

- **Hinge = cone pins in cone sockets**, both printed in place: base Ø≈5.6, length ≈4, half-angle
  ≈32° (a steeper cone is a long horizontal hole; a 45° cone is too short to engage), ≈0.45 mm radial
  clearance, ≈0.9 mm side gaps between bodies. Sockets ≤ Ø6 print without supports. Offer a coupon
  with three clearances (0.35/0.45/0.55) before the real part.
- **Ends that turn** (knuckles, toes) are teardrops: semicircle on top, 45° chamfer below
  (`fc_lib.round_end`) — they sweep within their radius and have no overhang. A square bottom corner
  sweeps r·√2 and hits something at some angle.
- **"A rests on B" is only possible as a 45° underside on A over the same 45° slope on B**, offset by
  the play (0.2). A flat floor under a chamfered lug intersects the body; a flat lug underside is an
  overhang. Use it for lugs that keep a folded plate from dropping through its window and for the
  parked feet.
- **A rest for a parked foot is "just a heel"**: ONE clean 45° slope from the part's top face straight
  down to the bed, in front of the foot, as wide as the foot (from the wall it parks against to the
  slot's outer wall), with nothing around it — no pocket walls, no step to a neighbouring strip, no
  seam. A slope confined inside the slot reads as "a hump in a hole" to the user; a slope patched in
  afterwards (`fuse` into a region a cut has opened) leaves a groove at the tool boundary. Build it by
  removing everything above the plane (`prism_yz` triangle) and by subtracting the heel solid from the
  window/slot tools — never by fusing a patch. Check the wall left over any hinge socket under the
  slope (≥ 1 mm along the slope) in `derive()`.
- **Only the working part of a teardrop foot should exist**: the quarter-round that touches the pocket
  floors and the 45° chamfer that rests on the heel. Leave the foot tab's rear square and make the
  through slot behind it only `tab + gap + 0.5` long; the teardrop's round back on a 1 mm tab is a bump
  that forces a slot of the full diameter (another "hump and hole").
- **Rigid legs = a ladder**: join two legs with thin crossbars BETWEEN them (never beyond the hinged
  plate's free end: a bar past the pins swings in front of the plate at flat angles, offset
  n = d·sin(rho − theta), and hits what leans on the plate). Bars on the bed side, folded they pass under
  whatever the plate stores, through grooves in the plate's underside whose ceiling may at most reach
  the storage floor plane; the bars also fix the leg spacing, so the plate needs no retaining cheeks —
  only a short top bar as lug carrier. A bar close to the hinge axis swings along its groove before it
  drops: the groove's rear wall needs `|a| − sqrt(a² − h(2·hz − h)) + 0.3` of clearance (a = bar rear
  face to the axis, h = bar height, hz = axis height), so keep bars ≥ 10 mm from the axis.
- **Sweep relative motions over the relative range**: the legs' swing relative to the plate is
  rho − theta (26..59° in the pockets, 90 − theta hanging free), not rho; the plate's top bar doubles
  as an end stop far beyond that (~100°) — report it as informational.
- **What the plate cannot do**: carry the legs' hinge ends with a heel of its own — any point under the
  folded hinge-end chamfer inside the R4 circle around the pin is swept by the leg at 10..60° of swing,
  i.e. the working range. Say so with the numbers instead of substituting a ledge elsewhere.
- **Reach limit**: legs hinged at height L_sup·sinθ reach the base only while
  `L_sup·sinθ + z_hinge − (z_floor + r_toe) ≤ L_toe`; compute every angle's foot position and the
  tooth left between pockets in `derive()` and raise when a tooth is thinner than ~2.5 mm.
- **Check the motion, not only the poses**: rotate the moving bodies through the whole range in 2°
  steps against the fixed one (held-together and free-hanging variants) and demand zero common
  volume; a foot riding up with the plate swings forward on its arc and needs its parking slot
  lengthened — the pose table never shows that. Report the informational extremes (e.g. "feet drag
  behind the back edge below N°") because they become usage instructions.
- Separate bodies in one STL (`export_stl_multi`); tell the user to keep them as one object in the
  slicer and to work the hinges free after printing.

## 3. Assemblability — zero interference is not enough

An interference/boolean check only proves parts don't overlap in their final
position. It says nothing about how a captive part gets there. For **every captive
part** (wheel, bearing, bushing, nut, screw):

- state the **insertion path**: an opening at least as large as the part along a
  straight line (a wheel Ø18 cannot enter a pocket whose face window is 15 mm —
  this exact mistake passed every interference check);
- state the **assembly order** and check the **fastener is reachable** with the
  neighbours already mounted (counterbores not hidden behind tabs, nut slots open
  to a face, screw heads not under a module);
- never close a slot that a part enters sideways;
- **an object hung by a closed loop** (a tool's handle, a strap, a ring) goes over the hook with
  everything attached to it: the prong's whole cross-section — and the lip at its end — must
  pass through the opening between the loop and the object's body, and the rest of the loop
  needs room on the far side. A prong as deep as its 60 mm wall block could not take the saw it
  was made for; at 30 mm, flush with the front and with 30 mm free behind it down to the wall,
  it could. Ask for a photo of the object hanging (or the loop's inner sizes), make the prong's
  depth and height parameters, and state the free room behind it;
- say it explicitly in the answer/report whenever a geometry change touches an
  insertion path — the user reads the models closely and expects this reasoning.

### Sliding inserts: keys, pins, latches in a guide

- **Insertion through an opening in whatever the part is mounted on is a layout constraint,
  not an afterthought.** An insert entering at the guide's angle must clear the far edge of
  that opening over the full thickness of the mounting plate; derive the guide's position
  from it (`guide = min(edge_of_plate_opening, edge_of_own_rim) − clearance − insert
  thickness`) so the layout follows the plate thickness. If that thickness is unknown,
  assume one, make it a parameter and state what changes for the other plausible values.
- **A rounded end of an opening is shorter for a wide part**: a part of width b reaches only
  `centre + sqrt(R² − (b/2)²)`, not the end of the opening. Use the real corner geometry in
  the clearance formula and test with plates of several thicknesses (the first one that
  collides is the limit to report).
- **Stop faces must be roughly square to the motion.** In a shallow guide (≈ 15°) a bar
  drawn against a surface nearly parallel to the travel wedges like a taper. Stop on an end
  face (nose against the end of its slot) and leave 0.3 mm to the parallel surface; name the
  stop faces in the answer.
- **Prove the stop both ways**: common volume 0 in place *and* > 0 when the insert is pushed
  0.3 mm further (otherwise the "stop" is a gap), and 0 at every step of the whole
  withdrawal path.
- **Pull direction against friction**: an insert in a guide inclined by α to the mounting
  face self-locks against a pull square to that face when μ > tan α (15° → 0.27, 30° → 0.58).
  Say which way to pull, or put the handle in line with the guide.
- **A block on an incline has a best angle**: height = base + L·sin α + H·cos α, plus
  constraints that switch on as α drops (a floor that must stay under the block, a cut that
  must not break through). Tabulate the height for five or six angles before choosing —
  "shallower is lower" stops being true below some angle — and tabulate the other quantity
  the owner cares about (where the insert's window lands) next to it: such requests are
  trade-offs between two wishes.
- **Lock holes** (wire, split pin) through insert and body: check with a gauge cylinder a
  hair under the hole (Ø2.98 for Ø3) through everything — common volume 0. A tab that only
  carries such a hole is exactly as long as hole + wall; round the hole mouths (R0.5) where a
  wire bears.
- **Direction marks**: recessed arrows (0.5 mm deep, ≈ 8 long, head 3.5 × 4.6, shaft 1.7) on
  both broad faces of the insert and on the guide where it shows through the entry window,
  all pointing the way the insert goes in. Narrower than the mating face so the insert rides
  on both sides of the recess; never under a contact zone (a lever, a seal); and render the
  view the person will really have (from below, insert pulled out) to see that each mark is
  visible — one placed in a notch between two features was not.

## 4. Fits, clearances and the fit-test coupon

- Default clearances: "snug but removable" seat — **+0.8 mm on diameter** (0.4 per
  side); 1.5 mm on diameter was judged "rattles". Free fit 1.0–1.2 mm. If the
  object is conical/flared, measure the diameter at the height where it touches
  the pocket.
- Reference PETG results from one well-tuned printer (re-measure on yours):
  M3 clearance bore that spins freely Ø3.2; self-tapping M3 hole Ø2.8; hex nut
  pocket = nominal across-flats + 0 (light press); 623 bearing (3×10×4) is a firm
  press in a Ø10.0 pocket (pocket = OD + 0.0).
- **Fit-test coupon** — a small plate with rows of holes/pockets bracketing each
  critical fit, printed **first on any new printer or material** and whenever
  either changes. Rows from a notched corner upwards, values increasing left→right,
  legend in the report:
  1. clearance holes (e.g. Ø3.0–3.6 for M3) → smallest that lets the screw spin
     freely = rotating bore; the one that is a light slide = clearance hole;
  2. tap holes (Ø2.4–2.8 for M3) → the one the screw self-taps firmly without
     cracking;
  3. larger bolts if used (Ø4.8–5.4 for M5);
  4. hex nut pockets (AF nominal / +0.2 / +0.4) → light press fit;
  5. bearing pockets (OD −0.1 … +0.2) → firm press on the outer ring by hand, no
     hammer.
  Write the chosen values into `params.json` with the date, printer and material;
  everything else derives from them. Rebuild and print the real parts only after
  the coupon.
- **Fit wording decides the sign.** "Вільно/loose" vs "туго/tight" flips the sign
  of a clearance correction; a fit was once reported loose, then corrected to a
  firm press. Confirm before changing a clearance parameter.
- After a test print ask what rattled / didn't fit and change **a parameter**, not
  the geometry by hand; keep parameter versions in `PARAMS`/`params.json` so size
  variants live in one script with an argument.
- **A calipers reading of the coupon is worth more than a verdict by feel**: compare it with the
  same dimension of the model that was printed and store the difference as that feature's print
  error; the next model is then nominal + allowance − error. The error of a hole depends on its
  size (thread crests: −0.18 mm on Ø8.9 and −0.34 mm on Ø80.6 in the same print), so measure every fit
  on its own instead of applying one correction to all.
- A coupon for one part carries that part's own critical features built by the same code from the
  same parameters (its threads, pegs, pockets) rather than rows of generic holes.

### Modelled threads

**Read `references/threads.md` before adding a thread to a printed part.** In short:

- a turned part's thread exists only on its drawing; the printed part needs it as geometry
  (`fc_thread.py`, route B), with a 45° lead-in at every face it opens on;
- OCC booleans with a helical solid fail **silently**: every thread cut is compared with the
  analytic groove volume, and the build stops if no retry matches;
- order: groove from solid stock → bore → lead-in cones, and no tool edge on the major diameter
  (cones 0.2 wider than it at the face);
- profile shift per thread = (common allowance − that thread's measured print error) / 2; the
  build report gives the crest diameter expected after printing, the owner checks it with calipers;
- gauge check both ways: a nominal bolt in phase does not collide, moved by half a pitch it does;
- thread axis vertical in the print: the flanks are 30° from the bed and were printed without
  supports (PETG coupon); use layers ≤ 0.2 mm and keep supports that the part needs elsewhere
  away from them (threshold ≈ 20°, "on build plate only").

### A circuit board on conical pegs

Pegs that both centre a board and hold it at a height: cones under the board's mounting holes,
half-angle 30°, tip narrower than the hole by ≥ 0.6 mm (Ø1.6 for a Ø3.0 hole).

- The board rests where the cone has the hole's diameter: base radius = hole/2 + standoff·tan α,
  height = standoff + (hole − tip)/(2·tan α). The seat follows the **real** hole: 0.1 mm on its
  diameter moves the board by 0.09 mm at 30° — say so, and name the hole diameter as the
  parameter to correct.
- Hole positions come from the board's own data (Gerber / drill file, or the coordinates shown in
  the PCB editor), not from a scaled picture; put them into the parameters in the editor's
  coordinates and centre the pattern in `derive()`. Outline and inner cut-outs measured from a
  screenshot are good to about 0.1 mm: list them as unconfirmed. Every screenshot has its own
  scale: calibrate each on a circle of known diameter and check it on a pad whose coordinates
  the editor shows (`shot_calib.py` of the skill `maker:potting-dams`).
- Checks in `derive()`: gap from the board edge to the wall ≥ 1 mm, from the peg base to the wall,
  from the board's inner hole to anything that rises through it, and the height left above the
  board for its tallest component (and for the potting compound, if the cup is filled).
- Prove the seat both ways: the board solid at the standoff has 0 common volume with the part,
  0.1 mm lower it has > 0.
- Ask how much room is needed **under** the board before choosing the standoff: 1 mm, taken as
  given, turned out too little once the board was tried, and 2 mm meant bigger pegs.
- If the cup is then filled with compound and parts of the board must stay dry (a connector, a
  switch, a buzzer, a hole in the floor): the dams, the rib they need on the housing floor and
  the pour stages are the skill `maker:potting-dams`. The gap under the board is a resin path —
  decide the standoff with that in mind.

### An enclosure around a board or a stack of boards

**Read `references/board-enclosure.md` before designing a case for a development board, a
module on a carrier, or any board that has not been measured.** In short:

- every board dimension is a parameter with its source and a confidence grade (two sources
  agree / one source or a photo scaled by the 2.54 mm pin pitch / an assumption); the README
  gets a measure-before-printing table that names the deviation the design absorbs, and
  `derive()` stops outside the range in which the mechanism works;
- zero interference with an envelope of the boards built from those same numbers proves only
  that the model agrees with itself — say so;
- split the case through the axes of the side connectors and buttons (every opening becomes a
  notch open to the joint, no supports), half-lap joint, screws self-tapped into plastic rather
  than snap-fits, boards on rails and stops when they have no mounting holes, a loose module
  (camera on a flex) located by a pocket in a separate ring;
- a board's own side button is pressed by a printed lever on a flexure leaf: rest gap, preload
  against a rest rib, hard stop that bounds the force, a rotation sweep in 0.25° steps, and a
  pocket for a spare tact switch behind the same cap when the button's geometry is a guess;
- whatever is plugged in from outside and crosses the joint (a memory card) locks the case:
  step 1 of the assembly steps;
- a case built this way on dimensions partly taken from photos was printed and assembled
  without a parameter change; the clearances and screw holes it used are in the reference.

## 5. Bearings, wheels and rolling guides

- **One bearing per wheel**, through pocket, wheel width = bearing width
  (anything wider needs a floor that the inner ring would rub on).
- **Bearing interface rule:** nothing that turns with the wheel may touch the inner
  ring; nothing fixed may touch the outer ring. Locate the inner ring with cone
  bosses on the fixed cheeks (tip Ø ≤ inner-ring Ø ≈ bore + 2.2, half-angle ≥ 45°
  for printability, 0.1 mm to the ring each side). If the wheel is inserted
  sideways the ring is *located* between the boss tips, not clamped — the screw
  cannot pull the cheeks together; say so if someone expects a clamped ring (true
  clamping needs separate cone spacers).
- A plain Ø3.2 bore on an M3 screw has ≈ 0.2–0.3 mm radial play; bearings remove
  it.
- **Thin cord between two grooved wheels:** the two grooves must form a closed
  channel — rim gap = cord Ø − 2·pinch − 2·groove depth ≪ cord Ø and ≥ 0.2 (touching
  rims roll on each other like external gears); groove chord ≥ width of the pinched
  cord, or the cord bulges over the groove edge into the gap and jams. Oversized
  grooves (sized for a Ø8 rope) let a Ø2 cord escape and wedge in the 1.4 mm rim
  gap. Keep a groove flank ≥ 1.5 mm on plain wheels (≥ 0.8 is the minimum on a
  4 mm wheel over a through pocket).
- Pinch between opposing wheels: 0 = wheels just touch the cord; raise it for grip,
  watching the rim gap; lower it if the carriage binds or the cord is hard to
  thread.

### Cable and cord channels, snap-in clips

- Measure the cable twice: the plain jacket and the strain-relief boot at the device. Size the slot
  and the first channel segment for the boot, the long clip channel for the jacket, and check in
  `derive()` that the boot ends before the clip channel (path length ≥ boot length).
- Snap-in profile: floor, vertical walls (jacket Ø + 0.4), 45° shoulders narrowing to a neck
  (jacket Ø − 0.3) under a lip at least as tall as the fillet radius; the cable's top should sit just
  under the shoulders. Exits are plain cuts to the outside; corners the cable turns around get the
  largest vertical fillet.
- Every cut that meets another cut (or an opening) must overlap it by ≥ 0.5 mm on the correct side:
  on the negative-X side "0.5 further out" is `-x - 0.5` and "0.5 into the opening" is `-x + 0.5`.
  Two wrong signs once left 0.5 mm fins inside a channel that no interference check sees — so add a
  **cable probe**: a solid along the whole intended path (3/4 of the channel width, between floor
  and shoulders) whose common volume with the body must be 0, and render a close-up of every junction.
- **A wire that leaves a vertical channel under a part fixed to a flat surface** needs an oblique
  cut at the channel's lower end: a plane at 45° from the bed (it is its own printable roof —
  never flatter), facing the free side of the feature (the middle of the arc on which it is not
  joined to the rest; ask if the wire must leave in a given direction), meeting the bed ~0.5 mm
  *behind* the channel's far wall so the whole bore opens onto the slope. Opening height at the
  outer wall = (distance from that line to the outer wall)·tan α. Round the **bore rim** — the
  edge the wire bends round — with the largest radius (≈ 1 mm for a Ø2–2.5 wire), the outer rim
  with what its neighbours allow, and leave the line where the slope meets the bed sharp: it is a
  135° edge in the mounting plane that the wire never touches, and a fillet there is thinner than
  a layer. Retaining teeth and a closed floor in such a channel go completely (a gauge pin must
  pass). Prove it with a wire probe on the mounting surface and report the fan of exit directions
  per wire diameter (`mesh_rework.sweep` / `elbow_path`, or the same solids in the B-rep kernel).
- **A channel for a bundle of wires, closed by a band**: ask for the number of wires and their
  outer diameter before sizing — a tunnel sized by eye (7.6 × 2.15 mm) did not take five wires.
  With the diameter unknown, build to what the body allows and say what fits ("five wires up to
  Ø2 in one row"). Retain the bundle with a band of the body's own material left uncut across
  the channel, flush with the surface (an island in the pocket's profile) — the owner preferred
  it to square retaining tabs — placed where taut wires would otherwise rise out of the channel
  (over a concave stretch between two points that hold them). The wires are then **threaded,
  not laid in**: a connector or ferrule will not pass, so they go in before they are terminated
  — say so. Height comes from raising the surface the band lies in or thinning the band (≥ two
  lines), width only from where no wall holds a component: start the wider part behind the
  retaining zone, with neck walls that lean ≥ 45° in the print orientation, and prove by volume
  what is left of each retaining surface ("shoulders 99.8 %, stop wall 100 %"). Probes: a bar
  with the bundle's section along the whole path collides with nothing, and the same bar 0.3 mm
  taller hits the band.
- **Slots for a cable tie**: tie section + 0.3 mm a side (1.6 × 5.6 for a 1 × 5 tie), through
  the plate on both sides of the bundle; round the long edges the strap bends over (R1) and
  leave the short ends sharp. On the far side join the slots with a groove one strap thickness
  + 0.3 deep, so the strap lies under the surface; prove with the solid of whatever moves there
  (a sliding insert at every step of its path) that nothing enters the groove. If that face
  sits on a mounting surface, the strap goes in **before the part is mounted** — say so. Slots
  much further apart than the bundle is wide make the strap a shallow roof that presses weakly:
  place them next to the bundle unless the owner marked the positions. A groove wall that faces
  the bed in the print orientation leans 45°; where the groove crosses a thin rim it leaves
  whole segments or nothing (assert it — 0.5 mm horns are the default accident).
- When the user asks for rounded cable edges, **no edge may be silently skipped**: select the edges by
  geometry (top lips, crossing/exit top edges, turn corners, exit edges on the outer face, slot
  exits, notches), fillet in stages with a per-stage radius retry (0.8 → 0.6 → 0.5 → 0.4 → 0.3 → 0.2),
  report the radius each stage got, and fail the build when a stage is refused at every radius.

### Handles for hand tools (a body of revolution printed standing)

Built for a round file; not yet confirmed by a print — treat the numbers as a starting point.

- Outline, butt to nose: flat butt with a 45° chamfer (it is the bed face) → belly for the palm
  (Ø30–32) → waist for thumb and forefinger (Ø21) → guard (Ø27) → nose. Every diameter and its
  height is a parameter; print butt down, tool hole open upwards; a tall part on a Ø18 footprint
  wants a brim — say so.
- The tool's hole is its own parameter, separate from the nominal size engraved on the part
  (Ø3.8 for a 4.0 file, Ø4.4 for 4.8 were the owner's numbers): state the interference and that a
  vertical hole prints tight; a blind press-fit hole traps air — mention it, add a vent on request.
- **Grip that keeps the part a body of revolution: V-rings.** Triangles in the (r, z) profile with
  the apex `depth` under the local surface and both flanks at 45° to the axis whatever the
  outline does there (0.8 deep, pitch 3.5): no overhang flatter than 45°, and they hold along the
  stroke. They do not stop the handle turning in the hand — say so rather than add a second
  pattern unasked. Revolve the rings next to a name or logo by `360° − gap` (rotate the triangle
  to the gap's edge first), which leaves a smooth strip; the gap follows from the mark's height:
  `2·(asin(h / 2r) + 6°)`.
- **Cord hole across the butt end**: one tool of revolution about the hole's axis — bore,
  quarter-round of radius R at each mouth ending at `sqrt(r_surface² − (r_bore + R)²)` from the
  axis, then a 45° cone outwards so no tool face lies on the surface. Keep it off the first ring
  and ≥ 5 mm above the bed face, square to the side that carries the mark; prove it with a gauge
  pin. Ø4 with Ø7 mouths is a horizontal hole that prints without supports — tell the owner not
  to enable them there.
- The nominal size on the butt (`Ø4`): 0.4 mm deep, mirrored in the model, scaled to the flat.
- A name or a logo on the side: `references/surface-art.md`, section 4.
- **Several sizes / owners from one generator**: the variant goes into every output name — model,
  report and preview folder (`_d4_4`, `_d4_4_logo`) — or the second build overwrites the
  pictures and the report of the first.

## 6. Route A — generating a mesh without a mesh library

Use `scripts/mesh_kit.py` (or its patterns). Key invariants that guarantee a
watertight result:

1. **Every triangle through `tri(a, b, c, want)`**: the winding is flipped so the
   normal has a positive dot product with `want` (any vector "outwards from the
   body" near that face). For cones/flares add a vertical component to `want` so
   it is not perpendicular to the face.
2. **Round all coordinates to 5 decimals** in one place (`R()`) so shared vertices
   of walls and flat faces coincide bit-for-bit.
3. **Flat faces with holes** (top with pockets, bottom with engraving) — `shapely`
   polygon minus holes, triangulated with `shapely.constrained_delaunay_triangles`
   (shapely ≥ 2.1): it **adds no vertices**, so ring vertices match the wall rings.
4. **Loft between rings** only with equal vertex counts; for rounded rectangles
   generate the ring as a function of inset with a fixed number of points per arc.
5. **Engraving = three parts:** remainder of the face, the "ceiling" of the recess
   at depth, and the recess walls with normals pointing into the cavity (test a
   point near the edge for being inside the contour).
6. **Text from a font** — `fontTools` pen → contours → polygons with even-odd fill
   (`symmetric_difference`), scale by cap height, slight tracking (~0.06 em) reads
   better engraved. **Logo** — from a single-contour SVG (VTracer) with an
   M/L/H/V/C/Q/Z command parser, Y flipped.
7. **STL write** — binary, normals computed from the winding. File starts at z = 0.

Environment: `fonttools`, `shapely>=2.1`, `numpy` are usually not installed
system-wide — create a venv in the scratchpad, don't install into the system. Put
the generator script in the project next to its output; temp files in the
scratchpad. Run `python -I` when reading foreign files.

## 7. Route B — parametric B-rep generator (FreeCAD)

Layout that has proven itself for multi-part printed mechanisms:

- `params.json` — **every** dimension in mm, grouped (`rope`, `wheel`, `block`,
  `frame`, `screw`, `module` envelope, `fit_test` rows, `parts` on/off); a
  `variants` dict of **nested override dicts** (`basic` {}, `bearing` {…}, …), each
  building into its own output folder.
- `parts.py` — `derive(P) → D` computes every derived number (widths, hole
  positions, gaps) in one place and **raises `ValueError` naming the parameter to
  change** when an invariant is violated (overhang half-angle < 45°, wall under a
  pocket < 1.5 mm, rim gap < 0.2, a boss base breaking through a face, an axle hole
  cutting a tab, a bracket wider than the gap it sits in, a feature only valid with
  a certain station type). Printability constraints go here so they cannot regress.
  One `build_<name>(P, D)` per part; a `PARTS` registry (builder, qty, material,
  `print_rot`, colour, notes) and a `PRINT_ORDER`.
- `lib.py` — B-rep helpers, export via an ASCII temp path, tessellation checks.
- `render.py` — z-buffer PNG previews (numpy + PIL ship with FreeCAD) with feature
  edges: iso/front/right/top per part, assembly, assembly with ropes/hardware.
- `main.py` + `run.cmd`/`run.sh` — CLI: `build [--variant=X|all]`, `part NAME`,
  `fit` (coupon only), `preview`, `params` (effective params + derived JSON);
  dotted CLI overrides (`wheel.od=20 block.station=bushing`) on top of a variant
  (parse the value as JSON when the current one is a bool, list, dict or `null`:
  `type(current)("false")` is `True`, and a feature switch `rib.enabled=false` stays on);
  `--out`, `--tag`, `--no-preview`, `--no-step`. Exit 0 only when
  `geometry problems: none; interferences: 0`; 1 = invalid part or interference,
  2 = usage, 3 = exception (traceback also in the build log).
- Outputs per variant: `<part>.step` **in print orientation on z = 0** (the user
  slices STEP directly; STL export optional — the mesh sanity check still runs on an
  in-memory tessellation), `assembly.step`/`.FCStd` in assembly orientation,
  `preview/*.png`, a human-language build report (key/derived dimensions, part
  table with qty/material/size/volume/mass, print settings, hardware BOM,
  interference table, tessellation checks, coupon legend), `params_used.json`, the
  build log. Nothing else belongs in the output folder; never hand-edit it.
  A part that is renamed or dropped leaves its old files there: delete them (only files the
  generator wrote) in the same step and name them in the answer. When the owner wants one
  member of the assembly on its own (the board, the mating housing), the generator writes it
  as a separate STEP/STL in the assembly frame and reads it back like any part.

B-rep modelling rules:

- Every builder returns **one valid closed solid**. Cut features slightly oversized
  (+0.01 … +1 mm) through faces to avoid coincident-face booleans.
- **A body of revolution is one closed (r, z) polyline revolved**, with everything that can be in
  the profile put there: a wall that must "grow out of" a floor gets its concave round as arc
  points in the polyline (R6 at the foot of a rim and of a tube, each checked in `derive()`
  against the height it has to fit under), chamfers and 45° steps likewise. No Fillet feature,
  no seam problems, and the faces stay plain cylinders and cones that a later relief can
  replace. Turn the solid a few degrees so its seam is not under ports and holes.
- **A free-form outline of revolution (a handle, a knob, a vase) never goes into the solid as a
  spline.** Interpolate a `BSplineCurve` through the few (r, z) points that describe the shape, then
  revolve `fc_lib.arc_chain(curve)` — 48 arcs within micrometres of it, faces = tori. Against the
  B-spline surface itself booleans are a lottery that raises nothing: a name cut through a thin
  "skin" solid removed 3.6 of 31 mm³, a line-art prism with 17 loops removed nothing or *added*
  22 mm³, the answer changed with the size of a helper box — and grooves and holes on the same
  body were right. On the arc chain the same cuts matched area × depth. An interpolated spline
  also overshoots its points (Ø31 asked, Ø32 built): report the real largest diameter.
- **Fused features must meet the body on a flat face or a sharp edge; fillet after
  the fuse.** A gusset fused onto an already-filleted edge leaves a tooth; a fuse
  overlap that shifts the slope line leaves a step. Un-round the edge, run the
  slope exactly through it (obtuse edge), then fillet that edge on its own.
- All mating hole positions of different parts come from the **same derived
  numbers** (`D["hole_x"]`, …) so they can never drift apart; a mirrored part is
  `mirror_x` of its twin.
- Assembly + **interference check** (`common` volume) for every pair that can
  collide; every pair must be 0 except named, expected contacts (e.g. wheel ×
  rope pinch), whose expected magnitude you state. Then reason about insertion
  paths (section 3) — the check cannot see them.
- **Reusing already printed parts:** when wheels/blocks change but the frame is
  printed, hold the derived dimensions the frame depends on (block width/height)
  by tuning secondary parameters (cheek thickness, clearances) and verify the
  frame STEP is identical by boolean difference (common = both volumes, A−B =
  B−A = 0). Always tell the user which STEP files changed, which must be
  reprinted, and which printed parts stay.
- Keep a **symptom → parameter table** in the project skill (wheel too tight →
  `bore_d`; rubs the cheeks → `axial_clear`; needs supports under a ceiling → slot
  window; …) and extend it after every test print.

More B-rep rules learned the hard way:

- Three prism helpers, one per plane (`prism` XY→Z, `prism_yz` →X, `prism_xz` →Y): a profile fed to
  the wrong one cuts a slot somewhere else and the real problem stays. Every boolean that touches a
  visible region gets a close-up render afterwards.
- `shape.common()` of touching / coplanar solids can return a valid compound with a bogus BoundBox;
  judge by the Solids' volumes, and shift one part by 0.05 mm to tell contact from overlap.
- `rotate(centre, axis, deg)` is right-handed: +θ about +X tips +Y towards +Z. Pose a part that hangs
  on another's hinge by rotating about the hinge's folded position, then translating by the hinge's
  displacement.
- **Fillets (OCC)**: an edge that ends on an earlier fillet surface is refused at larger radii, so the
  stage order decides who gets the full radius; fillet connected chains in one call; select edges on
  the current shape by geometry, never by identity (fillets move their neighbours); accept a result
  only if valid, one solid, bounding box not grown (a rounded tip shrinks it; measure with
  `optimalBoundingBox(False, False)`, `BoundBox` of fillet faces is loose), plausible volume removed and the tessellation has
  no self-intersections (bad fillets pass `isValid`). A fillet on a closed rim also rounds the part of the rim
  hidden in a neighbouring body: check how far it reaches and lower the radius until it stays clear. Lofted (B-spline) faces refuse fillets — build
  sloped sides from planar wedge cuts. Diagnose with "each group alone on the raw body / each edge
  alone" before touching geometry.
- Keep a motion sweep and a cable/cord probe (section 2, section 5) in `check_assembly`; the
  interference table alone misses both classes of defect.
- **Helical solids (threads) make booleans fail without an error**: the result is valid and the
  volume is wrong. Check the removed volume against a number computed by hand after every such
  cut, and suspect every later boolean on that body too (a cut-away for a render came out wrong).
  Features added afterwards (pegs, a rib) are fused sunk 0.5 mm into a flat face and accepted
  only when the added volume equals footprint × height.
  Details and the order of cuts that works: `references/threads.md`, `fc_thread.py`.

FreeCAD gotchas:

- **Do not run `FreeCADCmd.exe script.py …` with non-ASCII paths on Windows**: it
  garbles argv ("Unknown exception while processing file") and runs scripts with
  `__name__ != "__main__"`. Run FreeCAD's own `bin\python.exe` and bootstrap
  `import FreeCAD` from the interpreter's folder / an env var (`FREECAD_BIN`) /
  standard install paths; on Linux/macOS fall back to `freecadcmd`. From
  PowerShell call `.\run.cmd`. From Git Bash call `./run.cmd build` in the generator's folder:
  `cmd //c "run.cmd build"` there answers "'run.cmd' is not recognized" and builds nothing
  (exit code 1, which a pipe to `tail` or `head` hides — read the output);
  `cmd //c ".\\run.cmd build"` works too.
- FreeCAD's console codepage is cp1251/cp1252 and its stdout is unreliable:
  reconfigure stdout to UTF-8 or write results to a file.
- OCC writers choke on non-ASCII paths: export to an ASCII temp file, then move.
  Don't "simplify" that away.
- Table keys (bearing sizes) are strings; a CLI value `623` parses as a number —
  normalise in `derive()`, and raise on unknown keys.
- FreeCAD drops `.FCBak` backups next to `.FCStd` on save — disposable.
- Shared cloud-synced folders (Google Drive): set `sys.dont_write_bytecode = True`
  before imports and run ad-hoc Python with `-B` (no `__pycache__` syncing to
  collaborators); writers retry on the sync client's transient file locks; parallel
  builds are fine only into different output folders.
- Assembly previews with a pure-numpy rasteriser take ~10 s — `--no-preview` for
  quick numeric iterations.
- A single script can still be run by the console executable in a non-ASCII folder when it
  is `exec`-ed with relative paths from the project root:
  `FreeCADCmd -c "import sys; sys.argv=['x', r'in.FCStd', r'out']; exec(open(r'tools\x.py', encoding='utf-8').read())"`.
  `__file__` is undefined there (import siblings via `sys.path.insert(0, os.path.abspath("tools"))`).
  Use it for project tools that collaborators run with nothing but `FreeCADCmd` on PATH.
- **`Import.export([obj])` drops the Placement of a single top-level object**, and
  `shape.rotate()` / `translate()` only change the Placement: a part "laid flat" that way
  lands in the STEP in its original position. Bake the transform with
  `shape.transformed(matrix, True)` or write with `shape.exportStep()` (`fc_lib.export_step`),
  and read the written file back (section 8).

## 7a. Route C — native parametric FCStd (PartDesign + Spreadsheet)

**Read `references/native-fcstd.md` before writing or changing such a generator.** In short:

- every dimension is a Spreadsheet alias (inputs on top, derived formulas below, signed
  coordinates prefixed `y_` / `z_` / `u_` / `w_`); layout rules are formulas (`min(a; b)`),
  so the model re-lays itself out when the owner changes an input;
- every sketch vertex is bound to aliases by `DistanceX` / `DistanceY` from the origin
  (`fc_pd.SB`), DoF 0; bodies are modelled in the assembled position in one frame;
- fillets are arcs in profile sketches or revolved / pocketed cuts, not Fillet features;
  profiles dip 1 mm into what they are tangent to; cuts never end exactly on a face;
- the generator overwrites its FCStd: once the owner may have edited the file in the GUI,
  change the Spreadsheet instead (`set_aliases`); a "next variant" is a new FCStd with its
  own generator, the previous model stays untouched;
- a variant sweep (`set_aliases` → `problems()` → fit checks) over every input proves the
  document survives the owner's edits; record what passed and the first value that breaks;
  a fresh copy of the document for every case, and `feature_volumes()` beside `problems()`:
  a pocket whose island has crossed its outline stays "valid" and cuts the wrong thing;
- from the second variant on, each variant lives in its own folder with its exports, renders
  and notes.

## 7b. Route D — reworking an existing mesh

**Read `references/mesh-rework.md` before changing a mesh that someone else made.** In short:

- measure first (`mesh_rework.py check`): edge length tells a voxel remesh, `parts` tells
  shells that only overlap, `genus` tells tunnels and capped holes;
- never overwrite the source; one generator, every reading of the request a parameter that
  undoes it; simplify once, build all variants from that body;
- booleans come out clean when new faces either overlap old material for real (0.3 mm) or
  coincide bit for bit — never "almost"; to redraw a region cut a box out and put a body in;
- the facet count follows from a tolerance (0.03 mm), and `simplify_no_crossings` repairs the
  fold-overs a plain simplification leaves in features thinner than the tolerance;
- stepped lettering is smoothed as a solid (`smooth_solid`), not as a height map;
- `reweld()` after every boolean, `crossings()` = 0 after every stage, the layer check in
  every printing position, and a slicer's `--info` on the written file;
- a change that needs a real fillet on a curved edge (a bore rim on an oblique cut): build only
  the **tool** in the B-rep kernel — envelope of the change minus the filleted idealised target —
  and subtract its fine tessellation from the mesh; no tool surface may lie on a mesh surface;
- a source that touches itself along an edge (`pinched_edges`) is kept as it is: pass the count
  to `reweld(S, pinched=n)`, or the result is silently re-meshed;
- a local change is proven by volumes (nothing removed outside the allowed envelope, nothing
  added) and by probes that pass the result and collide with the source.

## 8. Verification — mandatory before handing over a file

1. Own check in the script: every oriented edge exactly once and its reverse
   exactly once (`bad_edges == 0`), signed volume > 0; print size and volume. Route
   B: `valid`, `closed`, `solids = 1` per part, then the tessellation `solid = True`
   with no non-manifold/self-intersections; `derive()` raised nothing;
   interference table all `0.00` except the named contacts.
2. Independent check by a slicer: `prusa-slicer-console.exe --info <stl>` → expect
   `manifold = yes`, `number_of_parts = 1`. Or `stl_info.py <stl> --parts`.
3. Size ≤ bed − brim; seat diameters = measured + clearance (print a table
   "part → pocket diameter").
4. **Printability walk-through in print orientation** (section 2) and
   **insertion paths** (section 3) — stated in the answer, not assumed.
5. If non-manifold: typical causes — inconsistent vertex rounding, rings of
   different length, a triangulation that added vertices, a duplicate face on a
   shared edge, degenerate triangles (zero normal — skip them).

6. For mechanisms: the motion sweep is zero at every step and the probe solids along cord paths are
   zero; expected contacts (friction ridges, click overlaps) are named with their magnitude.
7. Fillet log: every requested edge group filleted, radii listed; close-ups of every changed region
   read, not just generated.
8. **Every exported file is read back** (STEP / STL): tight size, lowest z and volume equal
   the intended shape *in the intended orientation*. Numbers printed from the in-memory shape
   prove nothing about the file — a key documented as "exported lying flat" sat in its STEP
   in the assembled position until a read-back caught it.
9. `fc_overhang.py` on every part in its print orientation: only the expected rows remain
   (section 2). A band, lug or lip that starts in the air: `max_tip_mm` of the layer check on
   the exported STL, at the slicer's layer height, is no larger than for the part without it.
   Sliding inserts: the stop is proven both ways and the withdrawal path is
   clear (section 3). Route C: the variant sweep passed and its limits are written down.
10. Meshes (route D, and any STL with fine engraving): `mesh_rework.py check` — 0 bad edges,
    parts and genus as designed, 0 really crossing pairs, and the **layer-by-layer check in the
    printing position**, compared with the part before the change. A CAD mesh kernel's
    "self-intersections" on thin facets are settled by `crossings()`, not by its repair tools.
11. Decoration: removed volume = area × depth, **asserted in the generator for every mark**
    (`fc_lib.deboss`) — a name once went out cut to a tenth of its depth because the number was
    printed and not compared; a 2D layout or close-up of every decorated face
    was read; what the drawing lost at this size is listed.
12. A plate split into parts (section 1a): `stl_same.py` says `identical to the original: True`,
    every part file is `manifold = yes`, and each file has the number of shells the table shows.
13. Threads: the log shows groove volume = analytic volume for every thread of every part and
    of the coupon; the nominal gauge thread has 0 common volume in phase and > 0 half a pitch
    off; the report lists the crest diameter of the model and the one expected after printing.
Report honestly: numbers from the check output, not "should be fine". When a later check
shows that something already handed over was wrong, say so, fix it and name the files.

## 9. Previews and documentation

- Generate previews together with the model: top view with dimension lines and
  labels, a section, bottom view (already "flipped", as a person sees it), a
  simple shaded render (painter's algorithm or z-buffer: back-face culling, depth
  sort, Lambert shading). Read the PNGs after every geometry change. Labels in
  English if the file goes to Thingiverse/Printables; the build report in the
  collaborators' language.
- **Sections on a millimetre grid** (`fc_section.py`) are the working drawing of a
  conversation about fits and profiles: one per plane that matters (the symmetry plane, the
  middle of each mating feature, across an inclined guide, a plane just under a plate),
  mating part in a contrasting colour, the plane and the axes named in the title and in the
  file name (`10_section_x0.png`, `15_section_z-1.png`). Users draw the change they want
  straight on them — keep the names and numbering stable between iterations so a marked
  picture can be matched to its plane, and regenerate the whole set after every change.
- Views: number the files and caption them with what to look at. Do not aim the camera
  exactly along an axis when coplanar faces of two bodies are in frame (z-fighting); a view
  from below needs its light from below, or the underside is black; add the view the person
  has when using the part (insert pulled out, seen from where the hand is).
- **One colour per part, the same in every picture and every iteration, and named in the
  title**: owners refer to parts by colour ("the purple thing must be part of the cap", "the
  orange sleeve goes in after the board"). Bodies drawn only for checks — envelopes of
  components with assumed heights, gauges, probes — get one neutral colour and the title says
  what they are; a grey box left unexplained comes back as "what is this bump?".
- Maker's marks from SVG (the user's logo, a generator mark): `fc_svg.py`, deboss 0.5–0.6 mm into a
  visible flat or leaning face (a lip's front, a rail top), never the bed face of a thin floor. Traced
  line art has strokes of 0.05–0.1 mm at badge size: thicken to ≥ 0.45 mm (`min_stroke`) or the slicer
  drops them; the thickening must be bands on each wire (offsetting the whole face loses the holes).
  Check the mark's close-up AND the body's tessellation afterwards (thin bands can create facets that
  `hasSelfIntersections` flags; PrusaSlicer `--info` is the tie-breaker). Keep the SVG in the repo and
  name its path in the params so the owner can swap it. Choose the mark's height by what survives
  the thickening, then look for a place: probe the thickened drawing in 2D at the candidate heights
  (a line-art logo merged into a blob at 12 mm and read well at 20 mm), and let `derive()` keep a
  margin to screws, vents, edges and the other marks — `references/board-enclosure.md`, section 4.
  Lettering from a font in route B: `fc_lib.text_solid`.
- **Lettering "like the brand's"** for the owner's own use: do not trace the logo; pick the
  nearest installed font. Render the word in five to seven candidates side by side with PIL
  (one row each, the candidate's name beside it, the part's colour as background), read the
  picture and choose by weight, width and slant. A heavy upright face leaned with
  `text_solid(..., slant=12)` often matches better than the font's own italic, which is lighter.
  Say which font it is and that it is a look-alike, keep `font` and the slant as parameters, and
  offer to use the owner's own SVG outline if they want the exact mark.
- Rasterising SVG: take `width`/`height` from the SVG root and capture headless
  Edge/Chrome at exactly that size with `--force-device-scale-factor=2`, otherwise
  the field is empty; wait ~1 s after the call — the process returns before the
  file is written.
- Photos of the printed part on a busy background: cut out with `rembg` (u2net);
  brightness thresholds don't separate shadows from gloss.
- Slicer project files (`.3mf`) are **manual snapshots**: after a rebuild the
  STEP/STL must be re-imported by hand — say so, and name the current one.
- Remix of someone else's thing — honour the original licence (CC BY-NC → credit
  the author, thing-id, non-commercial); in the post: what, for what, print
  settings, what was measured, how to scale.

## 10. Working loop with the user

1. Measure and show a table of dimensions → agree clearances and layout (ASCII
   sketch of rows / assembly frame: which axis is across, towards the module, up).
2. Generate, check, show previews and numbers (size, thinnest wall, volume, mass
   at the chosen infill).
3. Print the fit coupon first on a new printer/material; then the parts.
4. After a test print or a trial run ask what rattled / rubbed / didn't go in /
   needed supports; map the symptom to a **parameter** (or a builder change if the
   topology is wrong), regenerate, re-check, and say what to reprint.
5. Decorative elements (logos, lettering) the user approved stay; don't offer a
   "clean version" unless asked. When the user specifies a form themselves (a
   sketch, a three-step description), implement their spec rather than an
   alternative.
6. **A marked screenshot is the spec.** Before changing anything, reproduce that exact view with
   the renderer (same camera; first in one colour as the slicer shows it, then one colour per body)
   and name which body and which feature sits inside the mark — twice a circled "hump" turned out to
   be a feature of the base taken for the foot. Then make the change and re-render the same view.
   A short reply with the view's name lets the user mark the next screenshot on it.
   **First make sure the picture shows the file you are about to change**: compare the outline's
   proportions and the count of holes and slots with the bounding box and a section of each
   candidate file. The file open in the editor or the part of the previous request is not
   evidence. If nothing in the folder matches, stop and say so with the numbers ("the picture is
   ~3:4 with four holes, this part is 35 × 101 with two") — the message may belong to another
   part or another session — and change nothing.
   **A mark that draws a feature the model already has** usually means it cannot be seen in that
   view: an edge lying over a surface of the same slope gets the same shade (an arch over a
   channel floor seen from above). Say that it is there and show the view in which it shows
   before "adding" it; when the owner then takes that part of the request back ("don't move
   it, maybe just round the corners"), make the smallest change that sentence allows.
7. **Words name shapes, not parts**: "heel" (п'ятка) was used for any 45° stop under a part,
   "ears" (вуха) for retaining cheeks, "mount/attachment" (кріплення) for the hinge zone, "lower /
   upper blockers" for the front / back rests. If a word fits two bodies, render both readings or ask
   with a picture; never pick one silently. Compass words slip too ("to the west" was written for
   the right-hand side): answer with the direction as left / right of a named picture, and put
   such hints ("left = south") into section titles. Size words are the same: "the hook must be
   narrower" can be its depth from the wall or its height — build the reading the photos
   support and open the answer with which dimension changed and which stayed.
   **When the owner names the face that goes on the bed**, the orientation is theirs: walk every
   face again for that "up" (a lip that was a plain wall now hangs — lean it 45°; roundings
   tangent to the bed become sharp edges or chamfers; holes turn horizontal), keep the model
   frame "as mounted" and bake the print rotation into the export.
8. **When the ask is impossible, say so and stop there**: give the number that kills it (e.g. "the
   leg sweeps that spot at 10..60°, the working range is 26..59°") and ask where else they imagine it.
   Do not substitute a different feature that solves the same problem — it will be reverted, and the
   substitution hides the fact that the original idea was not understood.
9. "Revert this change" means the whole last step, including things added "while at it".
10. **A "what if" question gets numbers, not a rebuild**: sweep the parameter on a scratch
    copy and answer with a table (what moves, by how much per millimetre, where it stops
    working and why). The project model changes only when the user asks for the change.
11. **Choices the request left open are made, built and listed** — not silently, and not as
    a blocking question when the work can proceed: "both sides" read as the two broad faces,
    an assumed plate thickness, a block moved to satisfy a stated condition. Put each one at
    the end of the answer and in the project notes as "not yet confirmed", with the parameter
    that undoes it.
12. Conditions the user states for a variant ("the lock hole stays", "the window as far back
    as possible") become formulas or checks in the model, and the answer reports each one
    with its number and with what limits it.
13. **Several variants on the table are the owner's choice to make**: build each as its own
    file, keep a table (file, what differs, how it prints), record which ones the owner has
    seen and which were only built, and do not retire one because a newer exists. Five
    variants side by side in one folder were "too many": give each its own numbered folder
    (model, exports, renders, notes) and keep in the root only the map of variants, the shared
    rules, the tools and the slicer project — `references/native-fcstd.md`, section 1.
14. A slicer project (`.3mf`) in the folder tells the printer **and the settings that decide
    what detail survives** (wall generator classic / Arachne, line width, layer, supports):
    read them before promising thin ridges or raised hairlines. Read them **again when a print
    is reported poor**: the profile may have changed since the notes were written (0.2 → 0.28 mm
    layers: the same 45° edge now hangs 0.28 of a 0.42 mm line instead of 0.2), and the plates
    of the project show which variants have been laid out for printing.
15. **A rounding that has no room is built anyway and reported with its size**: R2 on both ends
    of a wall 2.8 mm long moves each corner by 0.16 mm — smooth in a viewer, less than half a
    line in the print. Give the deviation and what would make it visible (a longer wall), so the
    owner does not look for it on the part.
16. **"Printed and assembled, all good" is a result to record, not only a thank-you**: the
    README and the project notes still say "nothing printed, nothing measured". Update that
    status with what exactly was reported and when (assembled; which variant; printer and
    material if given), keep the items the report does not cover under "not checked", and ask
    once for what only the print can tell (anything filed or forced, the feel of moving parts,
    whether fine grooves stayed open). Numbers that worked go to the skill or the project
    notes with the same wording — "worked once on an unrecorded printer" is not "verified".
17. **"Which screws, which hole diameters?" is answered from the parameters and the build
    report** (count, size and head types, pilot / clearance / head-seat diameters, thread
    engagement, optional parts), with the mark of what the coupon has not yet confirmed — no
    rebuild is needed to answer it.

## Environment pitfalls (Windows)

- Console cp1251: `print("Ø")` crashes — write `dia`. Paths with spaces and
  Cyrillic — always quoted.
- Don't rewrite scripts containing Cyrillic through PowerShell `Get-/Set-Content`
  (mojibake) and don't rely on bash heredocs to create files — use the Write/Edit
  tools.
- Slicers have CLIs: `prusa-slicer-console.exe`, `bambu-studio.exe`,
  `orca-slicer.exe` (`--help` for flags); PrusaSlicer `--info` is the handiest
  manifold check.
- `python -I` hides the user site-packages (trimesh, matplotlib, and numpy itself when it was
  installed with `pip --user`: `ModuleNotFoundError: No module named 'numpy'`); use `python -P -E` for scripts that
  need them while still keeping the data folder off `sys.path`. FreeCAD's own Python has numpy, PIL,
  matplotlib, scipy but no trimesh.
- Long bash heredocs (≳80 lines of Python) fail in Claude Code's bash tool with "unexpected EOF while
  looking for matching quote": write the patch / diagnostic script to the scratchpad with the Write
  tool and run it with a path argument.
- The mesh route needs the system Python's packages (`python -B`, not `-I`, which hides the user
  site-packages). FreeCAD's Python has no manifold3d; FreeCAD 1.1's has shapely 2.1 and contourpy —
  try the import there before making a venv for a tracing step. If `pip install` is refused, work with
  what is installed and say what is missing.
- `import manifold3d` failing with "An Application Control policy has blocked this file" is the
  machine owner's policy on the compiled module, not a broken install: do not look for a way round
  it (another interpreter, a copied DLL). Say so, and take a route without a boolean kernel —
  `mesh_kit.py`, stitched patches (`mesh_relief.py`), FreeCAD booleans for small tools.
- Boolean-heavy sweeps (20–30 parameter variants of an assembly) outlast a foreground tool call: run
  them in the background, print one line per variant, and tell the user the result when it arrives.
- **The project's FreeCAD version decides which route is open.** A document written by a newer
  FreeCAD than the ones installed is not opened and saved with an older one (list
  `Program Files\FreeCAD *`; the project notes say which version the model lives in). The older
  install is still good for reading STEP copies and for B-rep tooling; a change that would have
  gone into the document is then delivered as a new file beside it, and the hand-over says that
  the parametric model was not touched and what it would take.
- Claude Code's PowerShell guard refuses a whole command that has `Remove-Item` in it together
  with a path under `C:\Program Files` (even as another program's argument): keep clean-up and
  the interpreter call in separate commands.
- Project folders on a shared cloud drive are opened on other machines under other drive letters:
  no absolute paths in anything written there (docs, scripts, commands) — tool names on PATH and
  `<tmp>` placeholders; temp STL / JSON stay outside the folder.
