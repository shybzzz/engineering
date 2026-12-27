---
name: potting-dams
description: Design printed dams that keep potting compound (electronics epoxy, polyurethane, silicone) away from the parts of a circuit board that must stay dry when the board is potted in a housing or cup — connectors, switches and spring contacts, buzzers and microphones, sensor windows, battery holders, a threaded or through hole under the board — as walls glued to the board (wells), a tube or funnel standing on the housing floor through a hole of the board, and ribs of the housing under a slot of the board; with board data read from PCB-editor screenshots when no CAD of the board exists, resin-path analysis (over, under and through the board), gates over low neighbours, pour stages and volumes, checks, plans laid over the board picture and the order of work. Use when the user asks to "pot the board", "fill it with epoxy / compound", "keep the resin out of the connector / switch / buzzer / hole", "make dams / barriers / a funnel / a well for the resin", "the resin got into …", "how much compound do I need". Ukrainian triggers: «залити плату компаундом / епоксидною смолою», «обмежувачі смоли / компаунду», «щоб смола не затекла в роз'єм / конектор / вимикач / кнопку / бузер / отвір», «зроби лійку / колодязь / бортик / рамку від смоли», «обвести тонкою стінкою», «смола затекла в …», «скільки компаунду треба».
---

# Dams for potting compound around a circuit board

A board sits in a printed (or machined) cup and the cup is filled with compound. Some places must
stay dry. You design the printed parts that keep the compound out of them, the changes of the
housing that go with them, and the order of work.

Build them as a route-B generator of `maker:printable-3d-model` (FreeCAD headless Python,
parameters in JSON, `derive()`, checks, read-back of every file): **load that skill too** — its
design, verification and hand-off rules apply unchanged. This skill adds what is specific to potting.

Where these rules come from: design sessions with an owner who corrected the first proposal; the
geometry passed every check, but the numbers below (clearances, gate heights, gaps for the
compound to flow) have **not yet been confirmed by a print and a real pour**. Treat them as
starting values, say so in the hand-off, and write back into this skill what a trial teaches.

Scripts in `scripts/`:

- `shot_calib.py` — millimetres from PCB-editor screenshots: fit a circle of known diameter
  (`fit`), lay a millimetre grid over a window (`grid`), read outline lines and pads by colour
  (`lines`, `blob`). System Python with numpy + Pillow. Self-test: no arguments.
- `fc_dams.py` — FreeCAD helpers: `well` (wall on the board, clipped to the board edge, with
  gates), `rib` (closed rib of the housing under the board), `funnel` (tube through a hole of the
  board + cone above it, flat on chosen sides), `to_print`, the checks `seated`, `max_radius`,
  `room_under`, `gate_lengths`, `pour_volume`, `extent`, and `Plan` (dam contours drawn over a
  calibrated screenshot). Needs `fc_lib.py` of `maker:printable-3d-model` next to it (it also looks
  in `../../printable-3d-model/scripts`). Self-test: `python.exe -B fc_dams.py` with FreeCAD's Python.

## 1. What to find out first

1. **The list of dry zones, from the owner**, each with what "dry" means there: no compound at
   all (a spring contact, a buzzer membrane), reachable after potting (a connector and the room
   its plug and latch need), or free passage (a threaded hole, a hole for a wire or a bolt).
2. **The board**: outline, holes and slots, the position and body of every component in and next
   to a dry zone, and **heights**. Best source first: a STEP of the assembled board; Gerber /
   drill / pick-and-place files; the PCB editor (coordinates it shows for a selected pad);
   screenshots of the editor (section 2); a photo with a ruler. With screenshots only, every body
   is its silkscreen outline and every height is an assumption: put them into the parameters as
   such and list them as unconfirmed (section 9).
3. **The housing**: the cup the board sits in, its floor, what the board rests on and how high
   above the floor (the gap **under** the board decides half of the design), the rim height, any
   hole or thread in the floor.
4. **The compound and the process the owner has in mind**: how thin it is, whether it is poured
   in one go or in stages, what they would use as sealant, and **in which order they want to put
   things in** — ask this before choosing shapes. Twice the first design was sent back for that
   alone: a part that had to go in before the board was wanted after it, and a separate part that
   had to be glued to the housing floor was wanted printed as part of the housing.
5. **The printer**: nozzle and line width. Walls are two perimeters unless the owner says
   otherwise (0.86 mm for a 0.4 nozzle in common profiles; take the slicer's two-line width).

## 2. Board data from screenshots

When the board exists only as editor screenshots:

- **Every screenshot has its own scale and origin.** Calibrate each with
  `shot_calib.py fit <png> --seed CX CY R --d-mm <diameter>` on a round feature of known diameter
  (board outline, the largest hole). `--origin-mm` takes the editor coordinates of that circle's
  centre when it is not the editor origin. Then **check the calibration on a second feature**
  whose coordinates the editor shows (a selected pad or hole): 0.02–0.05 mm of error at
  15 px/mm is what to expect; more means a wrong seed or a zoomed/perspective picture.
- Read positions on `shot_calib.py grid` crops (1 mm grid, zoomed 3–4×) and confirm outline
  rectangles with `lines` (give the colour of the silkscreen or outline layer). A line read by
  colour is good to half its width; state "±0.1" in the notes.
- Keep **editor coordinates** in the parameters, exactly as read, and move them into the housing
  frame in `derive()` with one shift (the centre of the mounting-hole pattern). A screenshot the
  owner adds later is calibrated the same way and its outlines join the component list.
- A rotated component (a buzzer at 39.5°) gets its own local axes: centre, angle, half-sizes.
- Which side a part is on is not visible in a top view: silkscreen colour and mirrored
  designators tell it. If a connector's outline is on the bottom silkscreen, ask.
- Record per screenshot: file, origin pixel, px/mm. The plans (section 7) are drawn on the same
  pictures with the same numbers, so a wrong calibration shows at once.

## 3. Think like the liquid: every path into every dry zone

For each dry zone list the paths and what closes each one. A wall around the zone closes only the
first.

| Path | Closed by |
|---|---|
| Over the board, from the side | a wall standing on the board, glued and sealed to it |
| Over the top of a wall | wall top above the final level (1 mm above the rim is a safe default) |
| Under a wall where it crosses a low component | nothing printed: a **gate** (section 4) filled with sealant |
| **Under the board**: the compound runs through the gap between board and floor, at the board edge and through every hole and slot | a barrier that **stands on the floor** (tube, rib), not one seated in the board |
| Through a slot or cut-out of the board inside the zone | a closed rib on the floor under it, or a plug |
| Up through a hole of the board from below (a central hole, a cable hole) | the same tube that protects the hole in the floor |
| Through vias and unsoldered through-holes inside the zone | not by printed parts: solder mask tenting, a dab of sealant from below, or a first pour that stays under the board — say which |
| Along the pins and through the body of a connector that is open underneath | sealant under the body before it is soldered, or accept; ask |
| By capillary action into gaps of 0.1–0.3 mm (thin compounds) | sealant in every designed gap; never rely on a gap being "small" |

The classic mistake, proposed by owners too: **a funnel pressed into a hole of the board does not
protect a hole in the floor under it.** The compound comes under the board from the edge, reaches
the hole from below and rises inside the funnel. Say so with this path, and offer the tube that
stands on the floor.

## 4. The parts

**The printed part is formwork; the seal is the bead of sealant that glues it down.** Design
every joint so that a bead can be put on it and seen.

### Well: a wall on the component side (`fc_dams.well`)

- Inner contour = the outlines of everything that stays dry + clearance (0.4–0.5 mm to silkscreen
  outlines; more where the body is not known). A polygon in editor coordinates in the parameters.
- **Clip the contour to the board edge** (board outline moved in by a margin of 0.15 + wall), so
  the wall stays on the board where the zone reaches the edge. Check the gap from the wall to the
  cup: ≥ 0.5 mm, or the well cannot go in with the board.
- **Where a wall would have to pass between two parts that leave less than wall + 2 × 0.2, it
  does not pass.** Merge the neighbours into one well and say what else stays unpotted because of
  it (a row of capacitors between a switch and a connector) — the owner decides if that is
  acceptable. A wall that "steps over" a part for its whole length is not a wall.
- **Gates**: where the wall crosses a low neighbour (SMD resistor, diode, transistor lead), lift
  its lower edge by the part's height + 0.3–0.5 (0.9–1.3 mm over small SMD) over the length of
  the crossing. Mark gates in their own colour on the plans; the sealant has to fill them, and the
  hand-off says where they are and how long (`gate_lengths`).
- A connector needs room for its **mating plug and latch**: a pocket in the contour on the latch
  side, and nothing above the plug's path. Ask which side the latch is on.
- Wall tops 1.0 mm above the rim of the cup by default (a parameter): a well that ends at the
  fill level gets flooded by a slightly generous pour.
- Corners of the contour become arcs of the wall radius outside; sharp inside. A corner of a
  component outline may be cut by a clipped wall by a few tenths: allow it explicitly per
  component (`cut_ok`) and report it, never silently.

### Tube or funnel through a hole of the board (`fc_dams.funnel`)

For a hole in the floor (thread, bolt, cable) under a hole of the board.

- It **stands on the floor** around the boss or hole (0.2 mm radial clearance to a boss that
  centres it) and passes the board hole with ≥ 0.3 mm of radial room, allowing for the offset
  between board and housing axes.
- **Before or after the board?** If it goes in after the board, nothing below the board top may
  be wider than the board hole (`max_radius` between floor and board top ≤ hole radius − 0.3).
  A flange on the floor seals better but forces "before the board" — the owner's order of work
  decides (section 1).
- Above the board it may flare into a cone, which keeps the opening wide for a tool or a bolt
  head: half-angle ≤ 45° from the axis (40° used), starting ≥ 2 mm above the board so it clears
  low SMD parts. **Cut it flat (vertical wall) on every side where something tall stands** — a
  battery holder, a neighbouring well — and keep ≥ 1.0–1.5 mm between it and a neighbouring dam,
  or the compound will not flow into the slit and leaves a void. ≥ 2 mm from the cone's rim to the
  cup wall for the same reason.
- Wall thickness is measured **horizontally** on the cone too, so each layer has two perimeters.
- A flat exactly tangent to the tube is allowed (valid solid, right volume in a test); it only
  leaves more faces (12 instead of 8 in a test with one flat), so 0.05 mm further out is the tidy choice.
- For every component under the cone compute `room_under` (height the cone leaves above the
  board over that footprint) and compare with its height + 0.3. For a part whose height is not
  known, report the room at its near edge and at the rim instead of passing or failing it.
- Its foot is sealed by the first pour if it is pushed in while that is liquid (the compound
  rises a little between tube and boss: keep that level below the boss top), otherwise by a bead
  put on the foot before it goes in.

### Rib of the housing under the board (`fc_dams.rib`)

For a slot or hole of the board **inside** a dry zone (a switch whose actuator passes the board):
the zone must be closed from below as well.

- A closed rib on the floor around the slot **and** the solder joints of the pins that belong to
  the zone (pad diameter + 0.4 around), chamfered corners where a peg or the cup wall is near.
- **If the housing is still to be printed, the rib is part of the housing**, not a separate part:
  it is sealed to the floor by itself and cannot be forgotten. Fuse it after the threads and other
  delicate features, sunk 0.5 into the floor, and compare the added volume with footprint × height.
  Give it an on/off parameter. A fit-test coupon of the housing carries the same rib.
- Its top ends **0.2 mm under the board**: the board must rest on its supports, not on the rib
  (assert `board height − rib top ≥ 0.1`); the gap is closed by a bead put on the rib before the
  board is seated. Ask how far the pins stick out under the board and how wide the joints are.
- Check: the slot and all pads lie fully inside the inner contour; gap to pegs / boss / cup wall.

### What not to print

No lids over wells unless asked (a lid traps air and hides the fill level). No plastic that only
fills room. A dam the compound cannot flow around on both sides is a void risk: merge it with its
neighbour or move it.

## 5. Order of work and pour stages

Design the parts **for a written order of work** and put that order into the hand-off; a
different order needs different parts. The order an owner agreed to for a board on pegs in a cup:

1. On the bench: glue the wells onto the board, bead all round from outside, gates filled.
2. First portion into the empty cup, outside any rib: depth ≥ 0.2 mm **below the lowest of** the
   boss top, the rib top and the board underside (a `derive()` check). It seals feet and stays
   out of everything.
3. Bead on the rib top; seat the board on its supports.
4. Push the funnel through the board hole down to the floor while the first portion is liquid.
5. After it has gelled, pour the rest up to the rim.

Report the volumes (`pour_volume`): first portion in cm³ and grams; the rest as an **upper
bound** when the components' volume is not known (say that it is not subtracted). Interior of
wells, of the funnel and of ribs is excluded. Density of the compound is a parameter.

## 6. Printing

- All dams print **upside down, rim on the bed** (`to_print(flip=True)`): gates become open
  notches on top, a funnel's cone narrows upwards (its inner face is 90° − half-angle from the
  bed), nothing needs support. Run `fc_overhang` with limit 44°: no rows.
- The parts are light (a gram or two each): give the mass per part and the total.
- One file per part in print position; an assembly STEP in the housing frame **for viewing
  only**; the board alone (bare plate with holes and slots, in the same frame) as its own
  STEP/STL — owners ask for it to try the parts in CAD or to print a dummy board.

## 7. Checks and pictures

In the generator (exit code 0 only if all pass):

- each dam: one valid closed solid; common volume with housing and with board = 0;
- well: wall footprint outside the board (or over a hole) = 0 mm²; gap to board edge and to cup;
  every dry feature inside the inner contour with ≥ 0.2 to the wall; seal perimeter; gate lengths;
- funnel: `seated` gives (0, > 0); `max_radius` at board level; gaps to boss, board hole, wells,
  cup wall; top opening size;
- rib: slot and pads inside; top below the board; added volume;
- components by role — `inside:<dam>` (must lie in the inner contour), `near` (no wall may touch
  its envelope; under a cone: height ≤ room − 0.3), `unknown` (report distance, wall footprint
  inside its outline, room under a cone; never fail, never pass);
- pour depths and volumes; read-back of every file; slicer `--info`: manifold, one part.
- Measure extents on a tessellation (`extent`): `BoundBox` of a cone cut by planes returns the
  box of the **whole** cone, so a "flat wall is where asked" check on `BoundBox` fails or lies.

Pictures (regenerate all after every change, keep names and numbers stable):

- **Plans over the board screenshots** (`fc_dams.Plan`): wall footprints filled, gates in a
  second colour, funnel tube and top rim, rib outline, 5 mm grid in editor coordinates — one of
  the whole board and one close-up per dry zone. This is what the owner checks against the board.
- Sections on a millimetre grid through each dry zone and through the funnel axis, with the
  component envelopes drawn in.
- Renders: assembly; the view with the board removed (what stands on the floor); the print
  positions; the view the owner sketched, if they sent one.
- **Say in every title what each colour is, and that grey boxes are component envelopes with
  assumed heights.** Owners ask "what is this grey bump next to the connector" about an envelope
  of a transistor pin; the answer is in the legend or it is a question. Keep one colour per part
  through all pictures and iterations: owners name parts by colour ("the purple thing goes into
  the cap", "the orange sleeve must go in after the board").
- Compass words are ambiguous in a conversation (an owner wrote "west" for the right-hand side):
  define north/east = up/right **of the board picture** once, and put "left = south" style hints
  into section titles.

## 8. Parameters and the symptom table

One JSON for the dams, beside the housing's parameters; board and housing dimensions are **read
from the housing's file**, never repeated (a rib that is part of the housing lives in the
housing's parameters). Typical blocks: `wall`, `top_above_rim`, `edge_margin`; per well the
rectangles of its members, `clear`, `gates`, `latch_pocket`; `funnel` (`id`, `flare_above_board`,
`flare_half_angle_deg`, limits per side, `gap_to_well`, `top_r_max`); `components.items` (name,
box or local rectangle, assumed height, role); `screenshots` (file, origin pixel, px/mm); `pour`
(`first_depth`, density). CLI overrides must parse booleans and `null` as JSON (`enabled=false`).

Keep a **symptom → parameter** table in the project notes for the first trial on a real board:

| Symptom | Parameter |
|---|---|
| A wall sits on a component that is not in the list | add a gate and the component |
| The well does not go over its components | `clear`, or that member's rectangle |
| The plug does not latch | `latch_pocket` |
| The funnel does not go over the boss / through the board | `funnel.id` |
| The cone sits on a component | `flare_above_board` ↑, `flare_half_angle_deg` ↓, or a flat on that side |
| Compound does not get between two dams | the gap parameter between them ↑ |
| A solder joint lands on the rib | rib `clear`, `chamfer`, pad positions |
| The board rests on the rib | rib gap to the board ↑ |
| Walls should end level with the rim | `top_above_rim = 0` |

## 9. What to tell the owner, and what stays unconfirmed

In the answer: the parts table (what each does, how it prints), **why** each is built that way
(the resin path it closes), the order of work, the volumes, where the gates are, and the list of
things you assumed. Typical unconfirmed points — list those that apply, each with its number:

- body outlines taken from silkscreen; all heights; what a battery holder or connector really
  occupies (a wall standing inside its silkscreen outline by x mm);
- which side a connector is on, whether its plug has a latch and where;
- whether leaving the merged-in neighbours unpotted is acceptable;
- how far pins stick out under the board and how wide their joints are;
- a part of unknown height under a cone (room at its near edge and at the rim);
- vias and open holes inside dry zones are not sealed by anything printed;
- the height the dams stand above the rim; the shape read from the owner's sketch;
- anything added that was not asked for (a rib on the coupon), with the switch that removes it.

**Nothing is proven until the parts were tried on a real board**: say that the first trial is
dry (no compound): parts on the board, plug in the connector, board in the cup, funnel in.
A dropped or renamed part leaves its old files in the output folder: delete them (only
generator output) and say so.
