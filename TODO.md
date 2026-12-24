# TODO

## Order the boards

Every board is routed and passes `generate.py check` (0 DRC errors, 0
unconnected items). Freerouting (`hardware/route.py`) routed everything but
the main board's USB pair; it has no differential pairs, so that was laid by
hand afterwards: 0.4 mm tracks 0.15 mm apart from the module's pads to the
vias beside the ESD array U4, with a trombone on `USB_DN` that matches the
lengths to 0.01 mm (41.46 vs 41.45 mm). The last 1–6 mm into U4 stay
single-ended, as the connector cluster leaves no room to move the vias.

A pre-fab review (2026-11-15: electrical, modules, footprints and JLC files,
layout, mechanical, firmware) found no blockers in the circuits; its fixes are
in: JLC rotation corrections in the CPL, select-line resistors and finger
placement for ESD, ground-only module undersides, a pin-1 mark on the modules,
and machinable case details.

Added since (2026-11-23): outside edge rounds and chamfers in the case CAD;
test pads, I2C expansion pads and a status LED on the modules; and in both
firmwares a shorter settling delay (libhmk), longer ADC sampling on the F446,
and holding a left half that is plugged in but has no power.

- [ ] **DRV5055A3QDBZR stock** (JLC 2, LCSC 0, TI out of stock on
      2026-11-15). On 2026-11-23 search listings disagreed (LCSC 1,244;
      Digi-Key backorder, possibly ~3,000 due 1 Dec 2026), and the live pages
      gave no figure: check JLC's part page for C266128 before ordering. If
      it's short, switch to the MT9102ET (C5447698): one line in
      `circuits.py`, already built and checked (no resistors to swap)
      ([sensors.md](docs/sensors.md#changing-the-sensor)).
- [x] Fix the **Before ordering** items of the [2026-11-23 audit](#audit-2026-11-23)
      below, then rerun `generate.py check` (2026-12-11; what was accepted or
      skipped is listed there).
- [x] **First MCU module: the F446** (decided 2026-12-22). The knob and
      trackpad only work in QMK, which only runs on it
      ([cost.md](docs/cost.md#before-paying)). The AT32 module stays in the
      repo for a later 8 kHz build.
- [x] **Main and satellite PCBs stay 1.6 mm** (decided 2026-12-22). By the
      magnet model in sensors.md, 1.2 mm would give about 1,090 counts of
      travel against 820 (+30 %), but the board flexes more, the case stack
      has to be re-derived, and the strongest switches (~90 mT) would pass the
      DRV5055A3's ±88 mT near the bottom. Measure the real travel at bring-up
      before reconsidering it for rev 0.2.
- [x] **Satellite U5 on KiCad 10.0.9** (2026-12-22): that release lengthened
      its TSSOP-14 footprint's pads from 1.475 to 1.55 mm, so `check` reported
      a mismatch and `fab` refused. U5 now matches, and the +3.3VA track beside
      pin 5 moved 0.05 mm to keep its clearance. `fab` writes every board
      again. With KiCad 10.0.8 or older the mismatch shows up the other way
      round: use 10.0.9.
- [ ] Run `hardware/generate.py fab` and order (see
      [bring-up](docs/bring-up.md#before-ordering)). Check the sensors, LQFPs,
      USB-C, FFC, encoder and the modules' LED in JLC's placement preview.
      Costs: [docs/cost.md](docs/cost.md) (about 950-1,220 for one aluminium
      unit, five board sets included).
- [ ] Before or at bring-up, check one sensor's polarity with your switch
      (`invert_adc`, [sensors.md](docs/sensors.md#notes)).

## Audit (2026-11-23)

Two read-only audits: five reviewers (electrical, boards and fab files,
firmware, mechanical, OLED), then ten (satellite board, VGA link, MCU modules,
magnetics, firmware configuration, sourcing and cost, ESD/EMC/grounding,
generator code, docs, layout and assembly). No blockers. Items marked ✓ were
confirmed against the code; the rest are reviewers' findings, some of them
estimates, so check each before acting on it.

### Tooling (first: these guard everything else)

Done 2026-12-11, each guard tested on a scratch copy (a deleted track, swapped
key labels, a sensor swap without regenerating the schematics, no `LIBHMK`):

- [x] `pcbs` refuses while a schematic is out of date with `circuits.py`, and
      `fab` runs DRC with schematic parity on every board first and writes
      nothing if one fails. The `generate.py` docstring gives the swap sequence.
- [x] `unconnected_items` fails the check on a routed board; DRC runs on
      refilled zones, as the Gerbers are made.
- [x] `generate.py firmware` follows each mux channel to its sensor and stops
      if the net name disagrees, or if tracing loses DET, I2C, the LED or the
      encoder.
- [x] `check` asserts the schematics' sensor MPN and fitted pulls match
      `circuits.SENSOR` (`invert_adc`).
- [x] Skipped checks are listed in the final line (`PASS (n skipped: ...)`).
- [x] `project.write_project` merges into the existing `.kicad_pro`.
- [x] BOM lines merged by LCSC number (BOOT and RESET: one feeder fee).
- [x] J4 pad check both ways; `CORRECTION_BY_FOOTPRINT` matches VQFN/WQFN and
      `SOT-23-x_...` names; `libhmk/tests/run.sh` always applies the repo's
      patch to the checkout's pristine HEAD files; fab.py's fee comment fixed.
- [ ] Add an explicit `CORRECTION` entry for the MT9102ET (C5447698) after
      checking JLC's preview; check one bottom-side TSSOP's rotation there too
      (the 270° turns are where a sign error would show).
- [ ] `sync_fields` can't remove a field dropped from `circuits.py` (pcbnew 10
      has no call for it): remove such a field by hand in KiCad.

### Before ordering: boards

Done 2026-12-11, by script on each routed board (stage scripts kept in
`~/.cache/vgacorne/b2/`); `generate.py check` passes with nothing skipped.

- [x] **Module panel:** `vgacorne/panel.py`, 2 × 2 (71 × 71 mm; 2026-12-12,
      was 3 × 3, so two assembled panels are 8 AT32F405s, not 18), rails
      widened to reach that (10.6 mm at the sides, 7.5 mm top and bottom) with
      three fiducials and four 1.152 mm tooling holes, 2 mm routed gaps; each
      module on four 2 mm tabs (three 0.5 mm mouse bites each) on its 25 mm
      edges, at "panel tab" rule areas clear of parts with copper 0.9 mm back.
      `fab` writes the panel's Gerbers, BOM and CPL (`R1_1` ... `R1_4`).
      (KiKit wasn't installed; this needs nothing new.)
- [ ] Panel: confirm with JLC's review that 2 mm tabs (about 0.75 mm of
      material left between the bites) are acceptable; `TAB`/`BITE_*` in
      `panel.py` if not. Check JLC's minimum assembled quantity for a panel
      (one panel is four modules: one keyboard and spares).
- [x] **Fiducials:** three per assembled side, board-only (not in BOM/CPL):
      main B and F, satellite B, link B (JLC places its C1), module panel rails.
- [x] **Standoffs:** 2.4 mm no-track/no-via rule areas round every standoff on
      main and satellite, and the tracks and vias inside them moved.
- [x] **J4 pad 9 is GND** (`MODULE_PINS`), on main and both modules. (Since
      2026-12-22 it carries the trackpad's RDY, see below.)
- [x] **Cable detect follows the left rail:** satellite U3 (MAX809S, 2.93 V,
      140 ms) drives Q1 (2N7002), which pulls `LINK_DET` low through R17 only
      while +3.3VA is good (architecture.md). Placed clear of G1.
- [x] **DET filter:** C20, 100 nF at the module side of R18 (the firmware
      debounce is still open below).
- [x] 1 nF on each ADC_R_x at the module side of R8-R10 (C21-C23). X7R, the
      existing 1n line (C1523), not C0G: as a reservoir for the sampling
      capacitor its voltage coefficient doesn't matter.
- [x] 100k pull-downs on the satellite's selects after R5-R7 (R8-R10).
- [x] U9 (SRV05-4) at J5: TP_SCL, TP_SDA, TP_NRST, VP on +3V3.
- [x] U7's VP on +3.3VA on both halves.
- [x] D2: SMF TVS footprint on VBUS, not fitted (`SMF5.0CA`); scope the
      hot-plug at bring-up and fit it if VBUS rings past ~5.5 V.
- [ ] Optional, skipped: 100-220 pF on LINK_S0-S2 at U6 (emissions); U8
      RC-delayed EN; a common-mode choke footprint on the USB pair.
- [x] Bootloader pins: 10k pull-ups on PC11 (F446 R5; AT32 R5) and PB10, PB3,
      PA8, PB4 (AT32 R6-R9), on the existing 10k line.
- [x] Decoupling: C32 at main U12 pin 16; satellite C32/C33 ~1.6 mm from
      U12/U13 pin 16; new 100 nF at U4 pin 5 (C24) and at U6/U7 VP (main
      C25/C26, satellite C6/C7; satellite C7 is ~4.6 mm of track from U7).
- [ ] Satellite U5's C4 (~4 mm of track) and U2's caps (~3 mm): not moved,
      the area is full. Fine for a 10 MHz op-amp and an LDO at these lengths.
- [x] Both modules: VDDA cap ground straight to VSSA; AT32 C5's ground apart
      from C8's; F446 C11 at pin 7.
- [ ] AT32 C9 (NRST) not moved: pin 7 is boxed in by Y1/C8 and the LQFP; its
      track runs on In2 between the planes.
- [ ] **F446 Y1 not moved:** the 3225 crystal needs 2.85 mm beside pins 5/6
      and there are 2.8. A 2016 8 MHz crystal (CL ~12 pF) would fit, a part
      change. As it is: 7.2/6.6 mm HSE traces at 8 MHz over the In1 ground
      plane, and NRST's In2 track passes under Y1 shielded by In1. Accepted
      for rev 0.1; check the HSE starts
      cleanly at bring-up, since the F446's USB needs it.
- [x] AT32 USB pair: F.Cu pour kept ≥ 0.5 mm back (rule area); USART1_RX on
      In2, R3 ~1.3 mm from D+.
- [x] Silkscreen: project minimum raised to 1.0 mm / 0.15 mm and every text
      on every board meets it, clear of the edges ("USB-C" on the modules).
      On the F446, Y1's library silk line touches U1's pin-1 triangle
      (tolerated; the mark is still legible).
- [ ] Main board USB pair: ~100 Ω, 5.5 mm near U4/F1 split across layers.
      Accepted for the first build: check that HS enumerates at bring-up.
- [x] HE_C0R2 vs the right G2: G2 moved to (267.6, 96.4), ≥ 4 mm from signal
      copper (case pads follow). Spreading the parallel analog/select runs was
      skipped: each needs a large reroute through dense areas.
- [x] G3, a third spring finger on the satellite, just below the encoder's
      floor pocket, ~7 mm from its lower leg (closer is inside the pocket).
- [x] Satellite test pads: `5VL`, `3VA`, `GND`, `OA`-`OC`, `S0`-`S2`
      (bring-up.md).
- [x] ENC1 on the `PEC12R-3x17F-Sxxxx` footprint: the switch version
      (C18164805) fits too (cost.md, mechanical.md).
- [x] DE-15: bring-up.md says Digi-Key (LCSC ~10).

### Before ordering: case

Done 2026-12-22, second round:

- [x] Left half: a ninth, short gasket tab behind T, like the one behind Y.
      Right-click flexes 0.42 mm under 5 N (was 0.56). Y is at 0.44: the 0.49
      below was scaled to the wrong tab.
- [x] Pocket in the right tray under the trackpad (`mechanical.pad_pocket`):
      71 g lighter, about 345 g. Optional foam for it: `foam-trackpad-right.dxf`.
- [x] FR4 plates: 1.6 mm, since JLC has no 1.5, and `generate.py fab` writes
      their Gerbers.

Done 2026-12-22 (`generate.py mechanical case`: no fit problems, every solid
sound):

- [x] Gaskets: the left half's side tab is beside M1 again and the right half
      has a ninth, short tab behind Y. The softest keys flex 0.56 mm (M1) and
      0.49 mm (Y) under 5 N; both were at about 0.8.
- [x] Trackpad counterbore 1.15 mm deep: `Pad.board_t` + `Pad.bond`.
- [x] Right half's back edge: one straight run.
- [x] The frame overhangs the gap round the plate (`mechanical.LIP`).
- [x] Wordmark engraved in the model, not only in the renders.
- [x] 2.5 mm chamfer along the front and thumb edge (2.0 printed).
- [x] `case3d.sound()` fails the build when the CAD kernel makes a bad solid.

Done 2026-12-11 (`generate.py mechanical case`: no fit problems):

- [x] Frame drawing: the tapped holes A1-A8 are marked `*`, "from the seam
      face"; the 1/4"-20 sockets say "thread mill only".
- [x] Right half tipped forward: `mechanical.feet()` now adds feet until every
      key's centre is within them (to 3 mm). The right half gets a fifth, under
      T2; T0/T1 come within 1.2 mm of the line to it. The feet stay 12 mm in
      from the outside, clear of the screw counterbores.
- [x] Trackpad ledge: 1.5 mm thick where it spans the cavity
      (`case3d.LEDGE`); mechanical.md says the printed frame needs
      supports there.
- [x] Plate to case: conductive fabric-over-foam in two gasket pockets per
      half (`BARE_POCKETS`: bare floors, on the drawing), bare tabs above;
      printed: a braid from a DE-15 board lock to the unfitted G1 land
      (grounding.md). The plate's own GND bond is the standoffs, as before.
- [x] Screw length on the drawing and in mounting.md: 5.5 mm into an aluminium
      socket, 6.4 mm into a printed one.

### Firmware

Done 2026-12-12. Both host tests cover each change, and each new check was
seen to fail with its fix taken out. QMK builds at 38.1 KB, libhmk at 34.4 KB
(AT32) and 38.1 KB (F446), no warnings.

- [x] ✓ QMK: keys never release at actuation ≤ 8. Release at
      `act > 2*HYST ? act - HYST : act/2`; the floors below also rule it out.
- [x] Floors: per sensor in `circuits.SENSOR` (DRV5055: actuation 0.3 mm, rapid
      trigger 0.1 mm; MT9102ET: 0.5 / 0.2 mm), generated into `he_wiring.h`.
      QMK clamps keycodes and settings read back from EEPROM. libhmk takes
      what hmkconf sends: the floors are in firmware/README.
- [x] ✓ QMK rest: each input calibrates once its keys have been still for
      500 ms (any key moving restarts it; 3 s cap), then rest follows slow
      drift within 8 counts and walks back a key held through calibration.
      `HE_CALB` acts on release.
- [x] ✓ QMK phantom press from one bad sample: median of three before the
      filter; bottom-out learned only after 8 scans past it.
- [x] Cable detect and `silent()` debounced (3 ms) in both firmwares; a shorter
      glitch freezes the left half's keys as they are.
- [x] libhmk hot-plug calibration: restarts while any key moves (transients of
      mating pins included), with the filters restarted from the readings.
- [x] Bottom-out ratchet: learning pauses while most keys of a mux read off
      rest together (libhmk: and for 100 ms after, as its filter is slow).
- [x] libhmk `silent()`: the encoder slot is read too (`detachable.signals`),
      and the 3 ms debounce stands in for N scans.
- [x] ✓ Layer and bootloader keys: raise + the key beside it reaches adjust,
      which has a second bootloader key, Caps Lock and (QMK) `HE_DBG` on the
      right half.
- [x] QMK NKRO on by default; fixed-point filter (no 3-count lag); learned
      bottom-out spans saved to EEPROM and restored at calibration.
- [x] MT9102ET builds: `filter_shift` 3 and higher floors, from `SENSOR`.
- [x] Keymaps: Left Alt (base, key 41), Caps Lock (adjust); libhmk's raise has
      the digits and unshifted symbols (its keycodes can't carry Shift); one
      default actuation (1.5 mm) for both, with libhmk's ignored
      `actuation_point` fixed in the patch.
- [x] QMK: PA0-PA5 analog in `early_hardware_init_post()`.
- [x] Tests: unused channels read GND; "row 3 is remote" comment fixed
      (libhmk `run.sh` was already done under Tooling).
- [x] firmware/README: libhmk's F446 flash erase stall, measuring QMK's scan
      time with a pin toggle.
- [x] `SILENT_SPREAD` is a generator setting for both firmwares; the delay
      note (10 µs for cables over 5 m) is with `ANALOG_DELAY_US`.
- [ ] Not done: libhmk keeps upstream's power-up calibration (a key held then
      stays dead until pressed deeper) and has no rest tracking; QMK has both.

### Docs

- [x] **Assembly procedure** (2026-12-22): *Build order* in
      [bring-up.md](docs/bring-up.md#build-order), with how to take it apart.
- [x] **Cable spec** (2026-12-22): [which cable](docs/architecture.md#which-cable),
      with a meter test and the `5VL` ≥ 3.5 V check.
- [ ] Flashing: split libhmk and QMK, add `pip install platformio
      "pydantic~=2.11"`, QMK's Python setup, `dfu-util` and udev, and what
      `dfu-util -l` should show; drop `dfu-suffix`.
- [ ] Trackpad swap steps (architecture.md:206): J5 needs re-placing in
      KiCad; add `case fab check`.
- [ ] mounting.md: the under-desk plan contradicts itself and aims the VGA
      plug at the desk edge; the back face doesn't point at the desk when
      tented; note recalibrating on a steel desk and a nylon washer on earthed
      arms.
- [ ] cost.md: re-sum "everything else" and the totals; feeder fee is per BOM
      line on Standard (fix fab.py's comment too); satellite may be one-sided
      (Economic if ENC1 is hand-fitted); shipping, duties; 10 daughterboards
      for five sets; F446 module line; the module line for the 2 × 2 panel.
- [x] TPS65 trackpad at its end of life (Azoteq's notice of May 2024):
      alternatives compared (2026-12-23), the Cirque TM040040 recommended
      ([comparison](firmware/pointing-devices.md#alternatives-to-the-tps65)).
- [ ] Ask Cirque about the TM065049-2 (65 x 49 mm, multi-touch): is there an I2C
      version, what does it cost, do they sell one or two? And which chip version
      the TM5957 has ([why](firmware/pointing-devices.md#alternatives-to-the-tps65)).
- [ ] Buy a TPS65 and a spare while Mouser has them. If that fails: a round Cirque
      and its cable adapter ([how](docs/bring-up.md#round-cirque-instead)).
- [x] Cable adapter for the round Cirque (2026-12-23): `vgacorne-cirque-adapter`, a small board in the
      tray under the pad. The Cirque's connector turned out to be upright, so its cable
      needs the tray's hollow. J5's cable got a slot in the tray's wall, for any pad.
- [ ] Cirque adapter, before ordering it: hold the pad and check which side of its
      connector has the contacts (Cirque: towards the pad's rim), and look at J2's
      place and turn in JLC's preview (taken over from the 6-pin connector).
- [x] Trackpad as a swappable part (2026-12-23): one fixed bay in the case, one
      connector on the board, and flat plates per pad (`mechanical/trackpad-plates/`).
      Only the firmware depends on the pad.
- [x] Clip-in modules for the bay (2026-12-23): dock, contact board and trackball sensor board, printed bodies
      for a 25 mm trackball, the TPS65 and a blank, and firmware that finds them ([modules.md](docs/modules.md)).
- [x] Lower trackball module (2026-12-24): a 19 mm ball on the same boards, 6 mm lower than the 25 mm one. Its
      check for putting the parts together showed that the 25 mm one's deck couldn't go on over the cup's lugs: its hole is wider now.
- [ ] Modules, before ordering their boards: measure the PMW3610's lens (LM18-LSI, its height over the
      board: no drawing found) and compare it with `Trackball.lens` in `modules.py`. Find the sensor
      with its lens in stock. Look at the connectors and the spring pins in JLC's preview.
- [ ] Modules, on the first printed case: does the latch hold and let go, and still after a week? Do all six pins meet
      their pads? Is the ball (2 mm above the keycaps for 19 mm, 8 for 25) in the hand's way? Then the ball's directions, how much
      forwards needs scaling (`TRACKBALL_FORWARD`), and whether the pointer drifts when pushed sideways.
- [x] Compact right case without the trackpad bay (2026-12-24): `case-right-compact-*`, 167 mm wide instead
      of 202, for the same board ([mechanical.md](docs/mechanical.md#compact-right-case-no-trackpad)), with its own tent wedges.
- [x] Display in the compact right case (2026-12-24): a small board on J5 that takes a nice!view or a 0.91" OLED, a second
      frame with a window, and the firmware ([display.md](docs/display.md)).
- [ ] Display, before ordering its board: lay a real nice!view on a 1:1 print of it. Do the parts on its back fall into the
      11.2 mm opening? Its drawing doesn't show them. Look at J1 in JLC's preview.
- [ ] Display, on the first one: is the picture the right way round, does the cable make its turn without
      pushing the board up, does the window frame the picture, and do reflections in the pane bother you?
- [x] Display behind the trackpad (2026-12-24): BuyDisplay's 1.09" OLED on a board of its own, with six wires to new pads on the
      F446 module, in the corner that the right case now fills in; a second frame with a window, and the firmware
      ([display.md](docs/display.md#behind-the-trackpad)). It was first drawn for a panel on the trackpad's bus, which no shop sells singly.
- [ ] Display behind the trackpad, before ordering its board: buy the panel, about $2, and lay it on a 1:1 print. It is drawn from
      the shop's data sheet, with nothing in hand. Look at J1 and J2 in JLC's preview: J2 has no rotation correction yet.
- [ ] Display behind the trackpad, on the first one: is the picture the right way up (`CORNER_LINES`, `CORNER_COLUMNS`)?
      Does the tail turn without a crease, does the lead lie flat enough under the trackpad, and does the pane hold on its thin rim? Is
      it bright enough, and too bright in the dark (`CORNER_CONTRAST`)? Compare the sensors' noise (`HE_DBG`) with the lead
      plugged in and not: its wires cross the processor's analog pins.
- [ ] Decide which right case to order in aluminium, after trying a printed one.
- [ ] Trackpad bay, on the first case: does the pad lose sensitivity at its
      edges, with the aluminium ledge 0.7 mm away? Does removable tape hold the cover,
      and does it come out again? Try a printed cover before paying for glass.
- [x] ✓ "The right half's analog muxes" in the three keyboard READMEs: it's
      the left half.
- [ ] Electrical doc fixes: LA-LC rest voltage (~1.4-1.55 V), RA-RC level with
      the MT9102ET (0 V); sensors.md "three 0402s" (six); architecture.md unpowered-satellite
      explanation and the PC-plug explanation; circuits.py:142 "1 nF" (C5 is
      100 pF).
- [ ] Mechanical doc fixes: grounding.md's hex "sits on the pad", the trackpad
      well wall (0.3 mm, not 3-4 mm); mechanical.md jackscrew gap (1.44),
      case-plan layer table (MOUNTS, MOUNT_ZONE, FEET); screw materials
      (stainless or brass).
- [x] Ordering table (2026-12-22): keycaps, plates, standoffs, encoder,
      daughterboard, debug cable, conductive gaskets, FR4 plate. Still to check
      when ordering: how many screws one Keystone 7229 is ("1 = 2 sets").
- [x] Bring-up (2026-12-22): case grounding checks, satellite power-up figures,
      pigtail continuity table.
- [ ] Minor: libhmk commit dates, encoder stock contradictions, historical
      DRV5055 stock in sensors.md, expansion-pad order, "reachable with the
      tray off" wording, unused and stale images in docs/img, README quick
      start ("Open … to route", build123d), firmware/README's "don't
      hand-edit" scope.

### Measure at bring-up

- [ ] Left +3.3VA with the real cable at low VBUS (supply headroom).
- [ ] VDDA vs VDD at USB unplug (separate LDOs).
- [ ] Hot-plug ring on +5V; ESD/dry-day test with and without the main G2
      finger.
- [ ] DET glitch margin with select activity; QMK scan time.

## Design review (2026-12-18)

Keep the current PCB architecture for the first prototype. Use measurements
from that build to decide which hardware changes justify another revision.

### P0 — Satellite fault handling

Temporary fault injections in the [QMK host test](firmware/qmk/tests/test_he_matrix.c)
gave the results below. Check them on hardware at bring-up. The frequency
of these faults in use is unknown.

| Simulated condition | Observed result |
|---|---|
| Hold any one satellite select bit low from startup | Tab produces two presses (Tab and A for S2) |
| Hold LINK_A at its disconnected pull level during calibration, then restore it | All eight keys on that input register as pressed |
| Reduce all satellite ADC readings by 5% for 15 ms after calibration, DET still asserted | All 23 satellite keys register as pressed |

Done 2026-12-22 in both firmwares, against simulated sensors only
([the checks](docs/architecture.md#signal-chain-details)). The host tests fail
on the old code and pass on the new, with either sensor polarity:

- [x] Add regression tests for all three cases in QMK and libhmk. Cover both
      sensor polarities, faults during use and recovery with a key held.
- [x] Detect a stuck select by looking for persistent matching channel pairs
      across the remote muxes. Check each analog input independently for
      invalid readings before accepting calibration.
- [x] Reject sudden common shifts across the satellite before reporting keys.
      Verify that real simultaneous presses and chords still work.
- [x] Suppress phantom presses, release stuck keys on confirmed failure and
      recalibrate affected inputs once stable. Keep the main half usable.
- [ ] On hardware: measure the spread of the sensors' rest values, which
      decides whether `SAME_SPREAD` (8 counts) is safe, and break lines one at
      a time ([bring-up](docs/bring-up.md#sensor-polarity-and-calibration)).
- [ ] Not covered: two select lines shorted to each other.

### Board changes that go with it (2026-12-22)

- [x] The cable-unplugged pulls no longer depend on the sensor: R11-R13 always,
      R14-R16 never.
- [x] The trackpad's RDY reaches PB8 on both modules: J5 pin 1, U9's fourth
      line, R26 (100 Ω), J4 pad 9. Routed by script on the main board and both
      modules; DRC, schematic parity and the ground pour's connectivity
      checked.
- [ ] Check Artery's bootloader note (FAQ0122 / UM0003) for PB8 on the
      AT32F405: it should not be one of the pins the ROM bootloader listens on.
- [x] QMK reads the trackpad in its own thread, when RDY says so
      ([pointing-devices.md](firmware/pointing-devices.md)). Not yet seen on a
      real pad: RDY's level and rhythm, taps, key timing.

### Lessons from other keyboards (2026-12-23)

The firmware is host-tested only, and nothing here has been printed or machined;
the hardware checks are in [bring-up.md](docs/bring-up.md).

- [x] QMK: a key's rest value no longer follows the pull of held neighbours'
      magnets, which left it wrong after they were let go.
- [x] QMK: a deeper bottom-out stays only after three presses agree, and the last
      0.2 mm reads as fully down.
- [x] QMK: a touch on the trackpad that starts while typing is ignored until it
      lifts; `TP_TAP` turns taps off.
- [x] QMK: the trackpad gets 300 ms to answer instead of 10, and init waits for
      its data-ready line.
- [x] libhmk: released keys no longer stay in the six-key list a BIOS reads
      (in `detachable.patch`; worth sending upstream).
- [x] Case and build guide: feet at most 2 mm, low keycaps, printable 5, 10 and
      15° wedges (`mechanical/tent-wedges/`), two M3 threads per tray for a palm
      rest, no advice to raise the back edge, and the trackpad is tested before
      it's bonded ([on the desk](docs/mounting.md#on-the-desk)).
- [x] Printable palm rests, flat and for each wedge (`mechanical/palm-rests/`).
- [ ] Print the lowest wedge pair and its palm rests and try them: do they rock,
      slide or ring, do the screws seat, and is the rest the right height and
      depth for your hands (`palm.TOP`, `mechanical.PALM_REST_Y1`)?
- [ ] On hardware: measure how far held neighbours pull a reading (calculated:
      up to 26 counts; `HE_PULL_MAX` is 64), and whether 200 ms suits typing beside
      the pad.

### P1 — Prototype and bring-up

- [ ] Print a jig that depresses a switch in known increments. Measure the
      travel curve with the intended plate, PCB and switch. Repeat after
      warm-up to assess drift and whether compensation needs adjusting.
- [ ] Before quoting CNC, try different gasket hardnesses and thumb positions
      with printed mock-ups. Keep plate-to-sensor spacing fixed. Try the printed
      wedges and palm rests, and a height-adjustable trackpad surround. (No study
      backs extending the innermost thumb key: only do it if the mock-up says so.)
- [ ] Test a light pipe from the module LED: it sits under the trackpad, with no
      window in the case.
- [x] Calibration, cable faults, key problems and profile changes each have
      their own rhythm on the LED, apart from Caps Lock, and `HE_DBG` names the
      keys with a poor calibration ([status LED](firmware/README.md#status-led)).
      At bring-up, check `HE_ODD_REST` against real rest values.

### P2 — Firmware, power and serviceability

- [x] QMK: per-key actuation and rapid trigger, in a typing and a gaming
      profile ([README](firmware/README.md#profiles-and-per-key-settings)).
      Modifiers, layer keys and mod-taps start without rapid trigger. libhmk has
      its own.
- [ ] Try the gaming profile's defaults (1.0 mm, 0.3 mm) on real switches.
- [x] Sensors of both halves off while the computer sleeps (2026-12-23): U2 and U8
      switched from SWDIO, the ADC reference on its own regulator (U10), QMK
      looks at the keys every 55 ms ([asleep](docs/architecture.md#asleep)).
      About 25-55 mA estimated, from 180-360.
- [ ] Sleep on a real board: current, supply ramp times, waking from both halves
      ([steps](docs/bring-up.md#sleep-qmk)). Then the MCU's STOP mode, to get under
      USB's 2.5 mA, and the same switch in libhmk.
- [ ] Measure USB current during enumeration, typing and idle.
      Compare with the [power budget](docs/architecture.md#power-budget-usb-500-ma),
      including the older DRV5055 estimate of 550 mA worst case.
- [ ] On the printed case, check that no keycap rubs on the frame's edge round
      the keys (0.87 mm away; `mechanical.LIP`), and how the front chamfer feels
      under the palms (2.0 mm printed, 2.5 in aluminium).
- [ ] Check recessed boot/reset access, engraved keyboard-link labels on both
      VGA ports and the blank module in the printed case.
      Consider a replaceable USB-C daughterboard for a future revision.

### P3 — Configurator

- [ ] Plan a shared configurator with live travel, sensor and cable diagnostics,
      calibration backup/restore, per-key tuning, profiles, encoder mapping
      and trackpad settings.

## Also open

Details are in the linked docs.

- [ ] **Case:** print `mechanical/case-printed/` and check the fit, then quote
      `mechanical/case-machined/` in aluminium (STEP + `.dxf` drawing). Tenting
      and under-desk mounting: the plan in [mounting.md](docs/mounting.md#plan-tented-under-the-desk).
      The grounding plan ([grounding.md](docs/grounding.md)) is in the boards
      and the drawings: order the four spring fingers and ask the shop to mask
      the `BARE` areas.
- [ ] **QMK:**
  - Add VIA and DKS/SOCD
    ([firmware/README.md](firmware/README.md)).
- [ ] **libhmk:** add the rotary encoder and the trackpad
      ([pointing-devices.md](firmware/pointing-devices.md)).
- [ ] **USB IDs:** request real PIDs to replace the pid.codes test IDs.
- [ ] **At bring-up:** confirm sensor polarity and calibration, test
      hot-plugging the VGA cable, check the settling delay on the `LA`–`LC`
      test pads, and fit QMK's travel curve to real sensor
      data ([bring-up.md](docs/bring-up.md)).
