# Modelled threads in a printed part

A thread that a turned part carried "by drawing" (M82x2‑6H next to a plain bore in the STEP) must
exist as geometry in a printed one. This file covers internal ISO metric threads cut into a FreeCAD
B-rep body (route B), the compensation that makes the printed thread come out at the intended size,
and the coupon that measures it. Helper: `scripts/fc_thread.py` (self-test: `python.exe -B fc_thread.py`).

Not covered, because it was not built: printed external threads (`male_probe()` is the nominal
profile, used only as a gauge), tapered and multi-start threads.

## 1. What to ask and what to read from the files

- A STEP or STL exported from CAD shows a thread as a plain cylinder; the designation and the depth
  are only on the drawing (PDF). The bore in the model may be the major diameter (Ø82 for M82x2) or
  the tap drill (Ø9 for M10x1.5) — do not take it for the thread size.
- What screws into each thread: a bought bolt, a turned part with a toleranced thread, another
  printed part. A thread that mates with metal is compensated on the printed side only.
- Whether the mating part must seat on a face at the end of the thread; in the print position that
  face may be a ceiling printed over supports (section 4).

## 2. Geometry

ISO basic profile, H = 0.866·P. Internal thread: major diameter D, minor (crest) diameter
D1 = D − 1.0825·P; the groove is a trapezoid 3P/4 wide at the minor and P/8 at the major diameter.

One parameter per thread moves the whole profile outwards on the radius: `clear_r`. The hole grows
by 2·`clear_r` on every diameter, and the gap between its flanks and a nominal external thread is
`clear_r`/2 (the flank is 30° from the radial plane).

Lead-in: a 45° cone at every face the thread opens on. Thread run-out at a blind end: the groove
simply ends in material at the plane `top` (`closed_top`), the bore ends there too.

## 3. Cutting the thread in OCC — what works

`fc_thread.cut_internal_threads(body, specs, log)` does all of this; the rules matter when the
helper is changed or bypassed. Counts are attempts that gave the analytic groove volume, FreeCAD 1.0,
threads M6x1 … M82x2, through and blind.

| order of operations | right |
|---|---|
| helical groove from **solid** stock → bore along the minor diameter → each lead-in cone as its own cut, cone rim 0.1–0.2 **wider** than the major radius at the face | 54 of 54 |
| lead-in cones first → groove → bore, same oversize cones | 54 of 54 |
| the same separate cuts with the cone rim **exactly on** the major diameter | 29 of 50 |
| bore and cones fused into one tool, cone rim exactly on the major diameter | 2 of 50 |
| bore first, groove into the bored hole | 25 of 54 |
| groove tool and bore tool as one compound in a single cut, or fused into one negative | 0–15 of 50 |

- **The failures are silent.** The result is a valid single solid from which nothing was removed,
  or far too much, or to which material was added (removed volume 0, +1800, −5300 mm³ where
  330 was due). Therefore **every thread cut is compared with the analytic groove volume**
  (`groove_volume()`, tolerance 0.5 %) and the build stops when none of the retries matches. Do not
  remove this check, and do not replace it with `isValid()`.
- **Retries** (`SWEEP_VARIANTS`): the same helical solid moved along its own helix, with another
  trim margin and another dip towards the axis. The geometry is identical, the surface seams land
  elsewhere. With the first row of the table the first variant is normally enough; a thread whose
  lower end started inside solid material (cut before the cavity next to it existed) needed
  variant 16 of 20.
- **Never let a tool edge lie on the major diameter.** The degenerate case above is a cone whose
  rim on the face coincides with the cylinder of the groove bottom. The same applies to any later
  cut on the threaded body (a counterbore, a relief, a cut-away).
- The helical solid is always trimmed by a cylinder between two planes before use, and it dips
  0.1–0.15 mm inside the minor diameter so that the cut does not end on the bore surface.
- Several threads in one body are cut one after another, each with its own volume check. If one
  refuses in the combined body, cut it in a simple piece of its own (a hub, a ring) and fuse the
  pieces; check the fused volume against the sum minus the overlap.
- **Any later boolean on a threaded body is suspect in the same way**: a quarter cut-away for a
  render came out wrong without an error. Compare volumes, or take pictures another way (top
  views, sections).
- `removeSplitter()` on a threaded solid: use `fc_thread.tidy()` (it works on a copy and keeps the
  result only if it is one valid solid of the same volume). After it, `shape.slice()` on that solid
  returns nothing or open wires; `fc_section.cut_loops()` falls back to a section of a fine mesh.
- Tessellate threads fine (linear 0.01, angular 0.1) for the STL and for mesh checks.

## 4. Checks beyond the volume

- `thread_fit_check()`: a nominal external thread in phase with the cut one has **0** common
  volume with the body, the same thread moved by half a pitch has **> 0** (otherwise the "thread"
  is a plain oversize bore), and the smallest distance equals `clear_r`/2 (or the end gap, if the
  probe stops short of a floor).
- Wall left outside the thread root (outer radius − major radius − `clear_r`) ≥ 2 mm, in `derive()`.
- Print position, thread axis vertical: the flanks are 30° from the bed, so each 0.2 mm layer
  reaches 0.35 mm past the one below. `fc_overhang.py` and the layer check list them — expected
  rows. A coupon with M82x2 and M10x1.5 printed this way in PETG without supports came out clean
  enough to measure, and its M82x2 went onto the mating part. Print at 0.2 mm or finer (at 0.28 the reach is 0.48 mm, more than a line), and if the
  part needs supports elsewhere (the ceiling of a threaded cup), set them to "on build plate only"
  with a threshold of about 20°, so that the flanks get none.
- A ring-shaped first layer (the rim around a large thread is ~2 mm wide): say that a brim is
  advisable.
- FreeCAD's mesh flag `self_intersections: True` shows up on some threaded builds: settle it with
  `mesh_rework.py check` and a slicer's `--info` on the written STL (SKILL.md, section 8).

## 5. Compensation from a measured coupon

A printer makes holes smaller, and **by a different amount for a small and a large thread**.
Measured on one PETG printer (0.4 nozzle), crest diameter across the turns with calipers:

| thread | model crest Ø | printed | print error on Ø |
|---|---|---|---|
| M10x1.5 | 8.876 | 8.7 | −0.176 |
| M82x2 | 80.635 | 80.3 | −0.335 |

So the model profile of each thread is

    clear_r = (allowance_d − print_hole_error_d) / 2

- `print_hole_error_d` — **per thread**, measured: printed crest diameter minus the crest (minor)
  diameter of the model that was printed. Keep it in that thread's parameter block with the date.
- `allowance_d` — one value for all threads: how much larger than the basic profile the printed
  thread should be. It is the only number the owner tunes by feel.
- `fc_thread.compensation()` returns `clear_r` and the three crest diameters (nominal, model,
  expected after printing); write them into the build report — the expected one is what the owner
  compares the next calipers reading with.
- A per-thread `clear_r` in the parameters overrides the calculation for that thread.

Procedure:

1. First coupon with a guessed shift (the first guess here, 0.4 on the radius for M82x2 and 0.25
   for M10x1.5, was **too loose** by feel).
2. The owner measures every thread across the crests and tries it on the real mating part.
3. Enter each measurement as `print_hole_error_d` of its thread; set `allowance_d` (0.15 on the
   diameter puts the crest diameter in the middle of the 6H field of M10x1.5, 8.376…8.676, and
   inside that of M82x2, 79.835…80.210; an owner who had felt the loose first coupon chose 0.07);
   rebuild; print the coupon again before the part. How 0.07 prints is not known yet.
4. Afterwards: thread tight or will not start → raise `allowance_d` by 0.1; wobbles → lower it;
   only one thread off → that thread's `clear_r`; a new calipers reading differs from the expected
   diameter → correct that thread's `print_hole_error_d` by the difference.

When the owner asks for "the same compensation for both threads" and the measurements then show
different errors, keep the **allowance** common and the measured errors separate, and say so: the
model shifts differ, the printed result is the same nominal + allowance.

Sweep the profile shifts once (0.2…0.6 for the large thread with 0.1…0.4 for the small one) to
know that every value the owner may ask for builds and passes the checks.

## 6. The coupon for a threaded part

A ring with the large thread, a hub with the small one, spokes between them, plus every other fit
of the part that can be tried by hand (pegs for a board, a pocket). It carries **the same code and
the same parameters** as the part, costs a fifth of the material and prints without supports.

- Model it upside down and flip it: spokes on the bed, threads opening upwards.
- The ring's thread stops at the plane of the spokes (`closed_top`, `keep=<spokes and hub>`); a
  groove that runs through the junction leaves the spokes hanging on a thread crest.
- Check the fused volume, read the exported files back, and run the same fit checks as on the part.
- Reprint it after every change of a fit, and record each coupon (date, parameters, measurements,
  the owner's verdict) in the project notes.
