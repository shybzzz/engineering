# Enclosure for a circuit board or a stack of boards

Read this before designing a case around a development board, a module on a carrier board, or
any board the owner cannot or has not yet measured. It is route B work (`params.json` +
`derive()` + builders); the general rules of SKILL.md apply, this file adds what a board case
needs.

**Where the numbers come from.** One case built by these rules — a two-board stack (a module
board plugged into a carrier with a USB socket and two side buttons), two shells, a lens ring,
a shutter lever, a reset pin — was printed and assembled with no parameter changed after the
first build; the owner's report was "printed and assembled, all good". Printer and material
were not recorded, no caliper readings came back, and there was no feature-by-feature feedback
(lever feel, marks, card access). Treat the numbers as a starting point that worked once, and
still print the coupon first.

## 1. Dimensions of a board nobody has measured

The board is often not on the designer's desk. Do not wait for calipers and do not hide the
uncertainty either:

- **Sources, best first**: the manufacturer's drawing or datasheet; a parts library that models
  the board (e.g. the `vitamins` of NopSCADlib); the manual of a kit that contains it; photos,
  scaled by a known pitch (2.54 mm header pins, a connector of known size). A photo gives
  ±0.5 mm. Say which pages could not be opened; a search-result snippet is not a datasheet.
- **Every dimension is a parameter with its source** (`"_src"` next to the group) and a
  confidence grade in the README: *high* — two independent sources agree; *medium* — one
  source, or a photo; *low* — an assumption. Typical low ones: how far the plunger of a side
  button sticks out past the board edge (0.3–0.8 mm on photos), the height of a connector axis
  above the board, the thickness of a carrier board, the spacing of a stack (header socket
  8.5 + pin-strip plastic 2.5 = 11.0 mm), soldered pins under the lower board (2.0 mm), how far
  an inserted memory card sticks out.
- **A part that is not fixed to the board has no board coordinates**: a camera module on a
  flex, a display on a ribbon, a wire antenna. The case must locate it itself (section 2) and
  the parameter is only where its pocket goes.
- **"Measure before printing" table** in the README, on the assembled stack: what to measure,
  the parameter, the adopted value, **the deviation the design absorbs** (it follows from the
  clearances and pad sizes: "±1.0: the lever pad is flat over 4.5 mm, the plunger is ~2 mm"),
  and what to do outside it. First rows: does the board revision have this button at all, and
  on which side (revisions without it exist); is the image / display the right way up in the
  planned orientation (180° is a firmware setting, 90° is a different layout).
- `derive()` stops with the parameter's name when a value leaves the range in which the
  mechanism works (a plunger that sticks out less than 0.5 mm: the lever pad meets the board
  edge first).
- **The envelope model of the boards is built from the same unconfirmed numbers**: zero
  interference with it proves that the model agrees with itself, not with the board. Write
  exactly that under "not checked", and list what the envelope leaves out (small components,
  jumpers, the regulator).
- A **gauge** printed with the coupon: a bracket with a slot of board width + 2 × side
  clearance (27.5 for a 27.0 board). The coupon itself carries the case's own fits: tap and
  clearance holes, the pocket of the loose module in three sizes, the connector cut-out, the
  flexure leaf in three thicknesses (section 3).

## 2. Layout

- **Split the case through the axes of the side connectors and side buttons.** Every side
  opening is then a notch open towards the joint in each half: no supports, and the stack
  drops in from above. Both shells are printed with their outer wall on the bed.
- Joint: a half-lap, lip 1.2 high × 1.0 thick, 0.15 clearance. Walls 2.0, corners R7.
- **Clearances that absorbed photo-estimated dimensions**: 0.25 per side across the board,
  0.6 along it, 0.3 on the stack thickness, 0.8 behind the lowest soldered pins.
- **Boards without mounting holes**: the lower board lies on two rails along its long edges
  (measure-table row: no components on that 2 mm strip of its underside), with stops on the
  sides and ends; posts of the other shell press the upper board with a 0.3 mm gap. Nothing
  is glued.
- **A loose module** (camera on a flex) is located by a separate ring that passes through the
  front wall (hole = ring + 0.4): a square pocket of module + 0.2 per side, a channel for the
  flex (a 9 mm bridge 0.8 mm above the bed when the ring is printed flange-down), the lens
  recessed ≥ 1 mm inside the ring, a funnel wide enough not to vignette.
- Shift the boards off-centre when one side needs room for a lever and for fingers.
- **Screws, not snap-fits**, for a thing that will be dropped and reopened: a snap needs tuning
  per printer and breaks a shell when it fails. Four M3 × 16 from the back straight into
  plastic: pilot Ø2.8, clearance Ø3.4, head seat Ø6.6 with a 45° cone and a 0.4 mm cylinder
  (takes countersunk DIN 7991 and button-head ISO 7380), boss Ø7.5, 8.5 mm of thread in
  plastic. One of them can clamp an internal part (the lever's anchor, 6.0 mm of thread). A
  corner that cannot have a screw is held by the lap alone — say it. A self-tapped hole is
  good for a limited number of reassemblies; say that too.
- **Openings are sized for what goes through them, not for the connector**: the overmould of a
  micro-USB plug needs 13.5 × 8.5 (a 12 × 7.5 probe passes); a memory card that sticks out
  ~1.5 mm needs a recess in the wall wide enough for two fingertips (24 mm) with a 1.0 mm
  floor; an LED gets Ø8 with a chamfer; vent slots 1.6 mm; a strap eyelet Ø4.5.
- **Whatever is plugged in from outside and crosses the joint locks the case**: a card that
  passes through a window of one shell must come out before the shells are separated or
  closed. Make it step 1 of the assembly steps and a line under "limitations".
- Antenna end of the board: no screw or other metal near it (20 mm here), and name what the
  stack itself puts behind the antenna. RF performance in the case is "not checked" unless
  someone measured it.
- Say where the cable leaves and what that costs (a cable out of the bottom: the device does
  not stand on a table while plugged in).
- Bridges of the shells go into the print notes with their spans (a card-window ceiling of
  7.6 mm, the ceilings of debossed decoration), and the thinnest places as numbers (lap edge
  0.85, flexure leaf 1.2, recess floor 1.0).

## 3. Pressing the board's buttons from outside

A side-facing tact switch on the carrier is pressed by a printed lever; the least certain
dimensions of the whole case meet here, so the mechanism gets its own checks.

- **Lever with a flexure leaf instead of an axle**: an anchor block clamped by a case screw, a
  leaf 1.2 thick × 5 wide × 8 long (PETG preferred), an arm down to the switch with a flat
  pad facing the plunger, and a cap (9 × 7 mm, 2.8 mm proud) through a notch in the top wall.
- **At rest the pad is 1.2 mm away from the plunger**, and the lever is preloaded against a
  rest rib of the shell by 0.6 mm of its own bending: it is printed in the free pose and
  bent into place during assembly, so shaking does not tap the switch.
- **A hard stop shortly after actuation** (cap travel 1.2 mm to the click, 1.66 mm to the
  stop) bounds the force on the switch whatever the finger does. Put the computed numbers into
  the build report — lever ratio, travel to actuation with the arm's own deflection, force on
  the cap for the switch's force, the largest force the switch can see, the stress in the
  leaf (14 MPa at full travel here) — and label them as a calculation for an assumed modulus
  (2000 MPa), not a measurement.
- The lever builder takes a pose: as printed, at rest, pressed by an angle. **Sweep the
  rotation about the leaf in 0.25° steps**: zero common volume with shells and boards
  throughout, first contact with the plunger at the computed angle, and beyond the travel the
  stop must collide (> 0) — the stop proven both ways.
- **A button that is also a boot-strap pin** (held at power-on, the board enters its
  bootloader): the rest gap and the rest rib are what protects from it; tell the owner not to
  lay the device on the cap while powering it.
- **A fallback behind the same cap** when the onboard button's geometry is the weakest
  number: a pocket for a 6 × 6 tact switch under the cap (0.3 mm rest gap, two wires to a
  free GPIO and ground) and a lever variant without the pad, printed instead. Outside nothing
  changes. The installed switch then limits the cap travel, so the lever no longer reaches the
  onboard button — check that with the sweep too.
- A **recessed button** (reset): a loose printed push pin in guides on the joint plane, its
  end 1 mm below the side wall (a nail or a paper clip), 0.8 mm from the plunger at rest,
  stops in both directions, checked in three positions.
- Coupon: three leaves (0.8 / 1.2 / 1.6) to bend by 1.5–2 mm several times — no whitening, no
  permanent set — and the symptom table maps "too stiff", "rattles", "does not click",
  "clicks at power-on" to the leaf thickness, the preload, the travel and the rest gap.

## 4. Name and marks on the walls

- Lettering in route B: `fc_lib.text_solid(text, font, height, depth, max_width)` — a deboss
  tool from any TTF, Cyrillic included; the `height` argument is not the cap height (see the
  docstring), so size the word by its bounding box. An empty text switches the label off.
- A drawing on the **back** wall: its "right" is the assembly's −X. Place it with
  `fc_svg.place_on_plane(tool, origin, normal, up)` and render that wall straight-on to see
  that it reads unmirrored.
- **Choose a mark's size by what survives, then find a place for it.** Probe the thickened
  drawing in 2D at the candidate heights before choosing: a traced line-art logo whose strokes
  were thickened to 0.45 mm merged into a blob in its dense middle at 12 mm and read well at
  20 mm. The free area of a wall decides where the mark goes, not how small it may be; a
  second, simpler mark can take the smaller field.
- `derive()` checks for every mark and label: wall left under it (≥ 1.2 mm; 2.0 − 0.6 here), a
  margin (2 mm) to screws and their bosses, vents, eyelets, recesses, edges, corner radii and
  to the other marks. The build stops if the removed volume is not area × depth.
- A wall that lies on the bed takes a 0.5–0.6 mm deboss, but its ceilings are bridges at that
  height and the grooves are one line wide in the first layers: recommend elephant-foot
  compensation (0.1–0.15 mm) and list "do the fine grooves stay open on this printer" as not
  checked. (The general advice to keep marks off the bed face stands for floors too thin to
  leave 1.2 mm.)

## 5. Hand-over

The README of such a case: a status line (what has been printed and measured — update it when
the owner reports a print), the parts table with quantities and the variant printed *instead
of* another, hardware, layout with the coordinate frame, the sources and confidence table, the
measure-before-printing table, print notes, the coupon legend, numbered assembly steps (they
are a sequence: card out first, lever preload, "do not force the shells — check the module in
its pocket"), symptom → parameter, checked / not checked, known limitations.

"What hardware do I need, which hole diameters?" is answered from the parameters: screw count,
size and acceptable head types, pilot / clearance / head-seat diameters, thread engagement,
optional parts — with the note that the diameters are confirmed only by the coupon on the
owner's printer.

When the owner reports the print, record what exactly was confirmed (assembled; which
variant; printer and material if given) in the README status and in the project notes, and
ask once for the things only the print can tell: the feel of the lever, whether fine grooves
stayed open, anything filed or forced.
