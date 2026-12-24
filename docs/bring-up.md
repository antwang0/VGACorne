# Ordering, assembly and bring-up

## Before ordering

- [ ] Run `hardware/generate.py check` with `LIBHMK` set: it must end in
      `PASS` with nothing skipped. On a routed board an unconnected item
      counts as a DRC error.
- [ ] If you swapped mux channels while routing, run `generate.py firmware`.
- [ ] Run `hardware/generate.py fab` and upload `hardware/fab/<board>/` to
      JLC: the Gerber zip, then the BOM and CPL for assembly. The modules come
      as a 2 × 2 panel (`-panel-gerbers.zip`, `-panel-bom.csv`,
      `-panel-cpl.csv`): order them as "panel by customer", Standard
      assembly. For the first build order only `module_f446`. Check the parts'
      rotations in JLC's placement preview (hardware/README.md, *Ordering from
      JLC*).
- [ ] The VGA socket is the Amphenol FCI 10090929-S154XLF (the daughterboard
      footprint has its 1.2 mm pin holes), with Keystone 7229 jackscrews.
      Only 10 at LCSC; Digi-Key has thousands. Order four, two of them spare:
      the case cutout and the board are drawn round this exact part.
- [ ] Check stock for the DRV5055A3QDBZR. If it's short, switch to the
      MT9102ET (`SENSOR = MT9102ET` in `circuits.py`, then the steps in
      [sensors.md](sensors.md#changing-the-sensor)); it reads the other way
      round, which that also takes care of. See *Sensor polarity* below.
- [ ] Prefer DRV5055s on TI's newer LBC9 process: 2 mA typical instead of
      6 mA, see the [power budget](architecture.md#power-budget-usb-500-ma).
      - From ti.com, their packaging label says "Rev: C" and "CSO: RFAB".
      - Elsewhere, ask the distributor, or measure a few before buying all 44.
      - Assembly houses like JLC use whatever lot they stock; bring-up step 1
        tells you which you got. Either kind works.

## What to order

What it comes to: [cost.md](cost.md).

| Item | Qty | Notes |
|---|---|---|
| Main PCB (right half), 2-layer 1.6 mm | 1 | two-sided assembly (the trackpad FFC connector J5 is on top); J4 is bare landing pads for the module, soldered on by hand |
| MCU module, **4-layer 1.0 mm**, castellated holes | 1 | **STM32F446** (QMK / libhmk) for the first build; the AT32F405 (libhmk, 8 kHz) is the alternative; everything on top. Order options: **ENIG** (JLC plates castellations only with ENIG, no HASL), "Castellated holes: yes", and a 3313-prepreg 1.0 mm stack-up (JLC04101H-3313 or whatever the order page calls it today): the USB pair assumes ~0.1 mm from F.Cu to the In1 ground plane, and a 7628 stack, about twice as thick there, would make it ~120 Ω instead of 90. Ordered as the generated 2 × 2 panel (`vgacorne/panel.py`, 71 × 71 mm): rails with fiducials and tooling holes, each module on four 2 mm mouse-bite tabs on its 25 mm edges, at spots kept clear of parts and copper; no V-cuts, since the 19.4 mm edges carry the castellations. If JLC's review wants sturdier tabs, change `TAB` and the bites there. One panel makes four modules: keep at least one as a spare |
| Satellite PCB (left half), 2-layer 1.6 mm | 1 | two-sided assembly; the rotary encoder ENC1 on top is THT (LCSC C143785, check stock; the switch version C18164805 fits too). If JLC can't fit it, buy one and solder it by hand |
| VGA daughterboard, 33 × 13 mm, 2-layer 1.6 mm | 2 | any finish; bare boards will do. Hand-solder: DE-15, 10-wire pigtail, 0402 cap |
| DE-15 socket, Amphenol FCI 10090929-S154XLF | 2 + 2 spare | on the daughterboards. The spares are cheap; a replacement of another make would mean a new board and a new case cutout |
| 4-40 female jackscrews, 0.187" hex, 0.25" stud (Keystone 7229) | 4 | two per DE-15, through the case wall into its clinch nuts. Distributors list the part as "1 = 2 sets": check how many screws that is |
| Plates, left and right | 1 + 1 | two different shapes, not mirror images. **Aluminium, 1.5 mm**, from `plate-*.dxf`: leave it bare or bead-blasted; the grounded standoffs tie it to GND ([grounding.md](grounding.md)). Or FR4 at **1.6 mm** (JLC has no 1.5) from `hardware/fab/vgacorne-plate-*/`; the switch clips may be tight ([mechanical.md](mechanical.md#plate)) |
| Würth WE-SECF 331236362553 spring fingers (G1, G2; G3 on the left half) | 5 | aluminium case only; Farnell/RS/Mouser, no LCSC number, hand-soldered on the PCB underside |
| Case: tray + frame per half | 1 + 1 | print `mechanical/case-printed/`, or order `mechanical/case-machined/` in aluminium with its `.dxf` drawings ([mechanical.md](mechanical.md#3d-case)). For the right half, choose `case-right-*`, with the trackpad's bay, or [`case-right-compact-*`](mechanical.md#compact-right-case-no-trackpad), 34 mm narrower and without it |
| M2.5 × 12 button-head screws (ISO 7380, Ø4.7 head) | 17 | tray to frame: eight in the left half, nine in the right (eight in the compact right case) |
| M2.5 × 4.0 heat-set inserts (CNC Kitchen M2.5 "standard") | 17 | printed case only: one per screw |
| 1/4"-20 × 6.4 heat-set inserts (CNC Kitchen or ruthex "short") | 4 | printed case only: the tripod/Arca mounts |
| M3 × 5.7 heat-set inserts (CNC Kitchen or ruthex "standard") | 4 | printed case only: for a screwed-on palm rest. Worth fitting while the iron is hot, even without one |
| Stick-on rubber feet, ~10 mm across, **2 mm thick at most** | 9 | at the `FEET` marks in the case plan (5 right, 4 on the compact right case, 4 left). Thicker ones lift every key ([why that matters](mounting.md#on-the-desk)) |
| Tent wedges, 5, 10 or 15° (optional) | 1 + 1 | print `mechanical/tent-wedges/` (`tent-right-compact-*` for that case) once you've tried the keyboard flat. Plus four 1/4"-20 × 3/8" button-head screws, no longer, and nine more feet ([mechanical.md](mechanical.md#tent-wedges)) |
| Palm rests, flat, 5, 10 or 15° (optional) | 1 + 1 | print `mechanical/palm-rests/`, the angle of your wedges. Plus eight more feet, a 3 mm soft cover cut from `foam-palm-rest-*.dxf` and, for the tented ones, four M3 × 8 countersunk screws (DIN 7991 or ISO 10642) ([mechanical.md](mechanical.md#palm-rests)) |
| Steeper tent or desk mount (optional) | | a mini tripod with a ball head, or an arm with an Arca clamp ([mounting.md](mounting.md)) |
| HE switches (Gateron KS-20 magnetic, GEON Raw HE, ...) | 44 | 42 + the two mouse-button keys |
| Keycaps, MX stem | 42 × 1u + 2 × 1.5u | a Corne set has 40 × 1u: you need **two more**, for right click (top row) and left click (home row). Cherry or DSA profile, 18 mm wide: tall ones such as SA put the home row past 35 mm. The frame's edge is 0.9 mm away |
| Bourns PEC12R-4220F-N0024 encoder | 1 | knob beside B (left half); only if JLC doesn't fit it (ENC1 on the satellite) |
| Knob, ~16 mm across, ~11.5 mm tall, 6 mm D-shaft bore ≥ 9.5 mm deep | 1 | up to 17 mm across; a taller knob needs a ≥ 7.5 mm recess underneath for the encoder's collar ([mechanical.md](mechanical.md#mouse-column-and-rotary-encoder-left-half)) |
| M2 hex standoffs 3.5 mm, brass, **female–female** | 15 | plus 30 × M2 × 3 mm screws. The 15 on the plate side need a head ≤ Ø3.4 mm (the switch housings leave 1.72 mm radius at H7): NBK SNSS-M2-3-SD small-head socket cap (Ø3.0 × 2.0, 10 per bag, also via Misumi). The 15 under the PCB can be any M2 × 3 with a head up to Ø3.8 |
| 10-pin JST-SH (1.0 mm) pigtail, ~5 cm, plug on one end and bare wires on the other | 2 | plugs into J3, right in front of the daughterboard |
| VGA cable, male–male, fully wired | 1 | the classic blue monitor cable, **with pin 9**: some cheap ones leave it out ([which cable](architecture.md#which-cable)). Both ends plug into the back of the case, so 30 cm is enough; up to 3 m is fine |
| Azoteq TPS65-201A-S trackpad (optional) | 1 + 1 spare | at its end of life, so buy both now: Mouser and Keycapsss still had it in December 2026. If you can't get one, see the [alternatives](../firmware/pointing-devices.md#alternatives-to-the-tps65) |
| Trackpad cover, 1 mm glass or acrylic, 71 × 55 mm, ~7 mm corners | 1 | `mechanical/trackpad-plates/trackpad-cover.dxf`. Non-metal, matte/etched top; laser-cut black acrylic works, and a print from the `.stl` will do to start with. Plus **removable** 0.15 mm double-sided tape, 2 mm wide, for its rim |
| 6-pin 0.5 mm FFC, ~30 mm | 1 | trackpad to J5 (Jushuo AFC07-S06FCA-00, LCSC C262553, bottom contact). Same-side or opposite-side contacts: decide with the paper mock-up (*Trackpad*, step 2) |
| Round Cirque instead of the TPS65 (optional) | 1 | TM040040-2023-302 (I2C), or `-2024-` and remove its R1. Plus: `trackpad-cirque40-plate` and `-back` instead of the cover; the adapter board `fab/vgacorne-cirque-adapter/` (2-layer, 1.6 mm); a 30 mm 6-pin 0.5 mm FFC, contacts on the **same side** (type A); a 50 mm 12-pin 0.5 mm FFC, contacts on **opposite sides** (type B) |
| Display (optional) | | its own list, behind the [trackpad](display.md#what-to-order-trackpad) (a 1.09" OLED) or in the [compact right case](display.md#what-to-order-compact) (a nice!view or 0.91" OLED): the display, a small board, a cable, a pane and another frame |
| Clip-in modules: trackball, trackpad, blank (optional) | | their own [list](modules.md#what-to-order): a dock board, a contact board per module and printed parts |
| PORON: 3.18 mm 4701-30 (or 3 mm LE-20) for gaskets, 1.5 mm for case foam, 3.5 mm LE-20 for plate foam | | 32 gasket strips 10 × 4.5 mm (28 with the conductive ones below) and 4 of 10 × 3.7 mm; foams cut from the DXFs ([mechanical.md](mechanical.md#foam-and-gaskets)) |
| Conductive fabric-over-foam gasket, ~3.2 mm thick | 4 × 10 × 4.5 mm | aluminium case and plate only: under two plate tabs per half ([grounding.md](grounding.md#3-plate)) |
| Tag-Connect TC2030-CTX-NL cable and an SWD probe (optional) | 1 | only needed if the USB bootloader won't start; plugs onto J2 under the main PCB |

BOMs: `hardware/bom/*.csv`. R11–R13 are fitted and R14–R16 are not, whichever
sensor you use.

## Build order

Test everything on the bench before closing anything up. The module and the
pigtail are out of reach once the plate and the tray are on.

1. **Solder the hand-fitted parts.**
   - The spring fingers under both PCBs (aluminium case only).
   - ENC1, if JLC didn't fit it. Trim its pins to 2 mm either way.
   - The [daughterboards](#daughterboards) and their pigtails.
2. **Power up the main board, solder the module on and flash it:**
   [First power-up](#first-power-up-main-half-alone), then
   [Flashing](#flashing).
3. **Test both halves on the bench,** without plates, joined by the pigtails,
   the daughterboards and the VGA cable.
   - On the satellite, `5VL` should read at least 3.5 V and `3VA` 3.3 V. On the
     main board, `DET` should read 0.3 V. ([Test pads](#test-and-expansion-pads))
   - Hold a loose switch over each of the 44 sensors and press it: the
     reading should move. Turn the knob.
   - Trackpad: do steps 1 to 7 of [its section](#trackpad-optional-qmk) with the
     bare module, before you bond it to its cover.
4. **Build each sandwich.**
   - Screw the 3.5 mm standoffs onto the PCB from below: 7 on the right half,
     8 on the left.
   - Lay the plate foam in, if you use it, then the plate. Fix it with the
     small-head screws before the switches go in, while they're easy to reach.
   - Press the switches into the plate until both clips catch.
5. **Prepare the case.**
   - Printed case: melt the inserts in, flush.
   - Stick the case foam to the floor, and a gasket strip into every pocket:
     nine in the tray and nine in the frame, sticky side to the case. The short
     ones go behind T and Y.
   - Aluminium case: the tray's two bare pockets (`BARE_POCKETS` in the case
     plan) take the conductive strips instead.
   - Right half: drop the trackpad foam into the pocket beside the keys (not with a round Cirque: its
     [cable adapter](#round-cirque-instead) goes there).
6. **Lower the sandwich into the tray.**
   - **Plug the pigtail into J3 first.** It's on the PCB's underside.
   - Printed case: also solder the braid from the DE-15 to the G1 pads now
     ([grounding.md](grounding.md#3-plate)).
   - Lower the sandwich and the daughterboard together. The nine tabs land in
     their pockets, and the VGA socket drops into its cutout from above.
   - Screw the two jackscrews in from outside, finger-tight.
7. **Fit the frame.**
   - Right half: put the FFC into J5 first, and lead it up through the
     trackpad's opening as the frame goes on. With a [display](display.md), screw its board in
     now, and check that it comes up. The one behind the trackpad needs its lead soldered to the main board before step 6.
   - Hold frame and tray together, turn them over and start all the M2.5
     screws before tightening any. The gaskets push back a little, but the
     seam should close all round by hand. If it doesn't, something is trapped.
   - Then tighten the jackscrews.
8. **Fit the trackpad**, now bonded to its cover. Connect the FFC and test it
   once more ([step 9](#trackpad-optional-qmk)) before you tape the cover
   down.
9. **Keycaps, knob, feet.** Check that no keycap rubs on the frame when it's
   pressed at a corner.
10. **Check the finished keyboard.**
    - Aluminium case: measure from the case to the USB-C shell. Expect under
      1 Ω on the right half, and a few ohms at most on the left through the
      cable. The plate and the knob's shaft should read the same.
    - Go through [Sensor polarity and calibration](#sensor-polarity-and-calibration).

**Taking it apart again:**
- **Frame:** it lifts off with the trackpad in it, still tied to J5 by the
  FFC. Raise it just far enough to release the FFC at J5.
- **Sandwich:** take the jackscrews out first, since the VGA socket is held to
  the back wall. Then lift the sandwich and the daughterboard out together.
- **Module:** its edge sits under the plate. Remove the keycaps and the seven
  plate screws; the plate comes off with its switches, which aren't soldered.

## Daughterboards

1. Solder the DE-15 on the front, board locks included: they ground the
   shell. Clip its pin tails on the back to about 1.5 mm.
2. Try it in the case with the jackscrews before wiring. The flange should
   pull flat against the wall. Measure the board-to-flange distance: the
   design assumes about 6.1 mm.
3. On the back, solder the pigtail wires to pads 1–10. Pad 1 is marked by
   the silk bar and carries +5 V. Wire *n* must end up on pin *n* of the J3
   plug: a pigtail wired the other way round swaps +5 V and ground.
   Before you plug it in, check with a meter from the plug to the DE-15:

   | Plug pin | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9, 10 |
   |---|---|---|---|---|---|---|---|---|---|
   | DE-15 pin | 9 | 15 | 14 | 13 | 12 | 3 | 2 | 1 | 5–8, 10 and shell |

   Pin 1 must not connect to pins 9 and 10.
4. Leave JP1/JP2 bridged 1–2 (the default) unless your VGA cable lacks pin 9.
   In that case, cut both and bridge 2–3 on **both** boards: +5 V moves to
   pin 15, and `DET` is tied to GND, so the firmware can only tell an
   unplugged cable from its flat readings (see
   [architecture](architecture.md#vga-link-pinout)).

## First power-up (main half alone)

1. **Before soldering the module:** plug in USB through a USB meter and
   measure +5V, +3V3 (U3), +3.3VA (U2, the sensors) and +3.3VADC (U10, the
   ADC reference). +3V3 is also on J4 pad 11 and +3.3VADC on pad 10.
   - If only +3.3VA is missing, measure J4 pad 15 (SWDIO): it must be at 3.3 V,
     through R28. Low, it switches the sensors off.
   - The current now is almost all the 21 sensors. Divide it by 21: about
     2 mA each means LBC9 parts, about 6 mA the older LBC8 ones.
   - Much more than 6 mA each means the [power budget](architecture.md#power-budget-usb-500-ma)
     needs another look.
2. Solder the module on: J4 comes without solder (no paste, so no bumps to
   tilt it). Tack two opposite corner pads, check it sits flat and square on
   J4 with the pin-1 triangle and the "USB-C edge" arrow toward the USB-C,
   then solder the rest along both edges, all 24 pads. Neighbouring pads are
   0.27 mm apart on the module. Check 9–11 (the trackpad's RDY and +3V3) and 19–21 (USB
   D+ and D−) for bridges with a meter. Plug in again: expect
   the step 1 current plus 50–90 mA for the MCU.
3. Hold **BOOT** while plugging in. The factory DFU bootloader (AT32 or STM32)
   should enumerate. SWD (Tag-Connect J2) is the fallback; it needs the bottom
   tray off.

## Test and expansion pads

Bare pads on the main PCB's underside, each labelled in silk. With the case
assembled they are reachable with the tray off.

| Pad | Net | Expect |
|---|---|---|
| `5V` | +5V after the fuse | 4.75–5.25 V |
| `3V3` | digital 3.3 V (U3) | 3.3 V |
| `3VA` | analog 3.3 V (U2): sensors and muxes | 3.3 V; asleep with QMK, 0 V with a pulse of about 4 ms every 55 ms |
| `5VL` | +5 V to the satellite, after U8 and D1 | about 0.3–0.4 V under `5V` with the satellite drawing current; 0 V means U8 is limiting, or off for sleep like `3VA` |
| `GND` | ground | scope ground clip: solder a wire loop on |
| `S0` `S1` `S2` | mux select lines at the MCU | 3.3 V square waves, `S0` fastest; all low in reset or DFU |
| `LA` `LB` `LC` | this half's three mux outputs at the ADC | a staircase of eight levels per scan, each typically 1.1–1.4 V at rest and lower when pressed (higher, if the polarity turns out reversed) |
| `RA` `RB` `RC` | the satellite's three lines at the ADC, after the 100 Ω | the same; flat at 3.3 V with the cable out |
| `DET` | cable detect at the MCU | 0.3 V with the cable in, 3.3 V with it out, and 3.3 V for 140 ms after the left half powers up (its supervisor U3) |

To judge the settling delay, trigger a scope on `S0` and watch `LA`–`LC`:
each step must be flat before the next edge.

The satellite has nine more on its underside, by the link connector:

| Pad | Net | Expect |
|---|---|---|
| `5VL` | +5V_LINK as it arrives over the cable | about 0.1 V under the main half's `5VL` (the cable's drop) |
| `3VA` | the satellite's analog 3.3 V (its U2) | 3.3 V |
| `GND` | ground | scope ground clip |
| `S0` `S1` `S2` | the selects after R5–R7, at the muxes | the same square waves as on the main half; low with the cable out (R8–R10) |
| `OA` `OB` `OC` | the coax drivers' outputs, before the 75 Ω | the same staircases as `RA`–`RC` on the main half: into the ADC's high impedance the 75 Ω, the cable and the 100 Ω drop almost nothing once settled |

**Expansion pads.** Four larger pads in a row by the trackpad connector,
2.54 mm apart: `SCL`, `SDA`, `3V3`, `GND`. They are the trackpad's I2C bus
(400 kHz, 4.7 kΩ pull-ups on the board, 3.3 V only) for another
sensor: solder wires on. The [display behind the trackpad](display.md#behind-the-trackpad) uses them, at 0x3D. (The compact case's plugs into J5 instead.) Whatever goes there shares the bus with the
trackpad, so its address must differ, and it needs QMK: libhmk has no I2C
devices.

**Status LED.** The module's red LED is on PC6 and lights when the pin is
high. It is under the trackpad, so leave the pad out while you need it.
libhmk doesn't drive it. With QMK:

| Light | Meaning |
|---|---|
| steady | Caps Lock (adjust layer, right half): the firmware runs and the host talks to it |
| fast flicker | calibrating: hands off the keys |
| 1 short blink, pause | left half missing: no cable, or no supply over there |
| 2 | … no signals from it: no power, or its muxes don't switch |
| 3 | … an analog line, `LINK_A`/`B`/`C` |
| 4 | … a select line, `LINK_S0`–`S2` |
| 5 | … its supply sags |
| slow, even: 1 s on, 1 s off | a key's rest value is odd: `HE_DBG` says which |
| one or two long flashes, once | switched to the typing / gaming profile |

With Caps Lock on you see the same rhythms as gaps in the light. The first power-up
of the main half alone should flicker for about half a second, then blink once
every 1.6 s.

## Flashing

```sh
git clone https://github.com/peppapighs/libhmk && cd libhmk
git apply ../VGACorne/firmware/libhmk/detachable.patch
cp -r ../VGACorne/firmware/libhmk/keyboards/vgacorne_* keyboards/
python setup.py -k vgacorne_at32 && pio run       # or -k vgacorne_f446 for the STM32 module
```

Build the keyboard that matches the fitted module: the two differ in driver,
crystal and USB speed.

**QMK (STM32F446 module):** `make vgacorne:default:flash` from a QMK checkout
with `firmware/qmk/keyboards/vgacorne` linked in (see
[firmware/README.md](../firmware/README.md#qmk-stm32f446-module)). For bring-up,
build with `CONSOLE_ENABLE = yes`, run `qmk console`, press `HE_DBG`, and watch
each key's value, rest, bottom-out and distance as you press it. It also names
keys with a problem (`AT A SUPPLY RAIL`, `REST VALUE FAR FROM THE OTHERS`,
`NEVER KEPT STILL`), why the left half was last dropped, and how the trackpad's
reads go.

Flash over DFU (`pio run -t upload`, or WebUSB DFU as the libhmk README
suggests). After that, the `SP_BOOT` key (`QK_BOOT` in QMK) or hmkconf can
re-enter the bootloader. It is on the adjust layer, at the top-left and the
bottom-right corner: hold both thumb-layer keys, or raise and the key beside
it.

**The right half on its own.** With the cable out, everything needed at
bring-up is on the right half: raise and the key beside it reach adjust, which
has the bootloader key (bottom-right), Caps Lock (beside `F12`) and, in QMK,
`HE_DBG` (beside the bootloader key) and the profile switch `HE_PROF` (beside
that).

## Sensor polarity and calibration

1. Connect the satellite. Each key's rest value is learned at USB power-up,
   and the left half's again whenever the cable goes in: keep your hands off
   the keys meanwhile. libhmk's power-up calibration takes a fixed 500 ms;
   QMK's, and both firmwares' calibration after plugging in, finish once the
   keys have been still for 500 ms (a moving key restarts the wait).
2. Open [hmkconf](https://hmkconf.com) and watch the raw/distance view while
   pressing a key on each half.
   - If distance falls as you press, flip `invert_adc` in
     `hardware/vgacorne/circuits.py` (`SENSOR`), run `generate.py firmware` and
     reflash. No parts change.
   - Set `initial_rest_value` / `initial_bottom_out_threshold` from what you
     observe. The rest value is HE60's; the bottom-out threshold starts at 400
     counts and grows as keys are pressed further.
   - Note the raw value at bottom-out. With the DRV5055A3, if it stays within
     about 740 counts of mid-scale (2048), the field stays under ~40 mT and a
     DRV5055A2 would double the resolution ([sensors.md](sensors.md#notes)).
   - In QMK, press every key to the bottom three times: its depth is learned
     once three presses agree. Until then a key with a strong magnet actuates
     too early.
3. Check every key on both halves reaches full travel. If the whole left half
   stays dead with the cable in, a select or analog line probably isn't making
   it through (`HE_DBG` says which kind, see *Troubleshooting*). Beep out the VGA cable against the pinout table in
   [architecture.md](architecture.md#vga-link-pinout).
4. Hot-plug, with hmkconf (or `qmk console` and `HE_DBG`) open:
   - Unplug the cable while holding a left-half key. The key should release
     within a few milliseconds, and nothing on the left half should register
     while it's out.
   - Plug it back in. About half a second after you take your hands off, every
     left-half key should work again, with rest values like before.
   - In QMK, `HE_DBG` also prints why the left half was last dropped. In normal
     use that should only ever be "no cable".
   - If not, check that PC4 (`DET`) reads low with the cable in and high with
     it out: JP2 and cable pin 15.
5. Check that the firmware can tell your sensors apart. Write down the left
   half's 23 rest values (`HE_DBG` prints every key once when switched on; or
   read them in hmkconf) and work out their standard deviation. The fault checks compare channels to within 8 counts, and
   simulated boards trip them by chance about twice in a million at a spread
   of 30 counts, once in 3,000 at 15 and once in 100 at 10. Under 15, lower
   `SAME_SPREAD` in `hardware/vgacorne/firmware.py` in proportion (5 for a
   spread of 10), run `generate.py firmware` and reflash. Sensor noise is about
   4 counts, so much below 5 a real fault could go unnoticed.
   Look at the same list for the "a key's problem" light: with every magnet in,
   no key should be more than 120 counts from the middle one. If sound keys
   are, raise `HE_ODD_REST` in QMK's `config.h`. Then pull one keycap and switch: its
   key should be the one that is named after `HE_CALB`.
6. With a spare VGA cable or a breakout you can open, break one line at a time
   (`LINK_A`, then `LINK_S0`) while watching a text editor. The left half
   should go quiet without typing anything, and the right half should carry on.
   In QMK the status LED should count 3 for `LINK_A` and 4 for `LINK_S0`.
7. In QMK, switch profiles with `HE_PROF` and type a little in each. Then hold
   `HE_KEY`, tap one key, step it with `HE_ACTD`, and check with `HE_DBG` or by feel that
   only that key changed. Re-plug USB: profile and tuning should still be there.
8. In QMK, with `HE_DBG` on, note a key's rest value. Hold the keys around it down
   for ten seconds: its value should move by less than about 30 counts and its
   rest value not at all. If the value moves further, raise `HE_PULL_MAX` (64) in
   `config.h` well above it.

**After changing switches, magnets, the plate or O-rings:** in QMK, press
`HE_CALB` (adjust layer), keep your hands off for half a second, then press every
key to the bottom three times. Learned depths only grow by themselves, so keys that
now travel less would otherwise actuate too deep. In libhmk, recalibrate in
hmkconf.

## Rotary encoder (left half, QMK)

1. After soldering ENC1, trim its pins and mounting legs to about 2 mm below
   the PCB. They come through about 3 mm, close to the floor.
2. With the satellite powered, measure the `ENC` node (C5) while turning the
   shaft slowly: it should step between about 0, 1.0, 2.1 and 3.3 V. A level
   that never appears means a contact or one of R21-R24 is off.
3. In QMK the knob scrolls on the base layer, scrolls sideways on lower and
   changes the volume on raise. If it turns the wrong way, add
   `#define ENCODER_DIRECTION_FLIP` to `config.h`. One step per detent is the
   default (`ENCODER_RESOLUTION 4`); set it to 2 if an encoder gives two steps
   per detent.
4. libhmk has no encoder support: the two mouse keys work there, the knob
   doesn't.

## Trackpad (optional, QMK)

For the default Azoteq TPS65:

1. **Don't bond the module to its cover yet.** Its adhesive covers the whole
   face, so a dead module or a wrong turn would probably cost you both. Leave
   the backing on until step 8, and test the bare module on the bench.
2. Mock up the FFC with a paper strip first. Hold the module as it will sit: its
   connector near the back edge, on the half nearer the keys, right over J5.
   The strip drops from the connector straight into J5. Check that module pin 4
   (VDDHI) lands on J5's +3V3 pin. The fold decides the order.
3. With USB plugged in, measure 3.3 V between the module's VDDHI and GND pads.
4. QMK looks for the pad once a second until it finds one. If both axes come out
   reversed, add `AZOTEQ_IQS5XX_ROTATION_180` to the TPS65's `qmk_defines` in
   `trackpad.py` and regenerate (`_90`/`_270` if they come out swapped). Build
   with `CONSOLE_ENABLE = yes` and QMK's `POINTING_DEVICE_DEBUG` to see what the
   driver reads.
5. With `HE_DBG` on, look at the trackpad's line: about 100 reads a second,
   and next to none "without its data-ready line" or "unanswered". If the first climbs
   along with the reads, look at `RDY` with a scope: it should pulse high every 10 ms,
   also with no finger on the pad. The pad works without it, only less
   smoothly.
6. Move a finger to all four corners: the pointer should follow, the right way
   round. Tap once, then move: the left button must not stay held
   ([why it might](../firmware/pointing-devices.md#qmk-trackpad-in-its-own-thread)).
7. Hold **BOOT** and plug in once more with the pad fitted: DFU must still
   enumerate. The pad's RDY line now reaches the MCU (PB8). The F446's ROM
   bootloader isn't known to listen there; for the AT32's it hasn't been
   checked against Artery's documentation. If DFU fails only with the pad in,
   unplug the FFC to flash and remove R26.
8. **Unplug USB and bond the module** under the cover, centred, with a 3 mm
   margin all round, turned as in step 2. Try it dry first: you get one go.
9. With the keyboard assembled, repeat step 6: under the cover the pad reads
   a finger a little more weakly. Then:
   - Type while you circle a finger on the pad: no key should lag, and the
     pointer should keep moving.
   - Type a paragraph with your right hand where it naturally lies. The pointer
     shouldn't move or click. If it does, raise `TRACKPAD_TYPING_MS` (200) in
     `config.h`; if the pad feels dead after typing, lower it. `TP_TAP` (adjust
     layer, right half's bottom row) turns taps off.

### Swapping the trackpad

This is for a pad that is taped in. [Clip-in modules](modules.md) come out by hand.

1. Unplug USB. Take out the nine screws under the right half, lift the frame just
   far enough to release the FFC at J5, and take it off with the trackpad in it.
2. Push the pad out from below with your fingers. Warm a stubborn tape with a hair dryer.
   Clean the old tape off the ledge.
3. Prepare the new one. A TPS65 or another rectangular pad goes under a new
   `trackpad-cover`; the round Cirque goes in its own two plates
   ([mechanical.md](mechanical.md#trackpad-right-half)), with its
   [cable adapter](#round-cirque-instead).
4. A different model: set `MODEL` in `hardware/vgacorne/trackpad.py`, run
   `generate.py firmware`, build and flash.
5. Lead the FFC up through the opening, put the frame back, and test the pad before you tape it
   down.

### Round Cirque instead

Its cable adapter lies in the tray under the pad. Nothing here has been tried on real parts yet, so
measure before you power it.

1. If the pad is the SPI version (`-2024-`), remove its R1.
2. With the frame off ([steps 1 and 2 above](#swapping-the-trackpad)), take the trackpad foam out and lay
   the adapter in the tray's pocket: **J1** (6 pins) towards J5, **J2** (12 pins) away from the
   keys. Don't stick it down yet.
3. **30 mm cable, J5 to J1.** Bare side down in both. It runs straight through the slot in the
   tray's wall. Now stick the adapter down with thin foam tape, where that cable lies straight.
4. **50 mm cable, J2 to the pad.** Bare side down in J2. Lead the other end up through the
   opening and put the frame back. Hold the pad right way up: its connector is on the side away
   from the keys. Push the cable in with its bare side to the pad's edge; that connector has no
   latch. No twist anywhere.
5. **Unplugged, check with a meter** from the adapter's test pads to the labelled ones on the back of
   the pad: GND to GND, +3V3 to VDD, SDA to SDA, SCL to SCL, and no short from +3V3 to GND.
   If nothing connects at all, a cable is the wrong type: with these connectors that is
   harmless.
6. Plug USB in, and look for 3.3 V between the adapter's +3V3 and GND.
7. Set `MODEL = PADS["cirque40"]` ([step 4 above](#swapping-the-trackpad)), flash, and move a finger
   up, down, left and right before you tape the pad in.

## Sleep (QMK)

QMK switches the sensors off while the computer sleeps
([how](architecture.md#asleep)). Nothing here has run on a real board yet.

1. If you flashed or debugged over SWD, unplug USB for a moment first. The chip
   may still think a debugger is attached, and then the sensors stay on.
2. Note the current on a USB meter with nobody typing, then put the computer to
   sleep. It should fall to about 25–55 mA. The meter averages the short looks at
   the keys, so give it a few seconds. If it hardly falls, either the computer
   keeps the port active (try another port or computer) or `3VA` isn't switching.
3. Scope `3VA` on both halves: 3.3 V must be there within 2 ms of the start of a
   pulse on the right half and within 4 ms on the left. If not, raise
   `HE_POWER_UP_MS` or `HE_POWER_UP_REMOTE_MS`.
4. Wake the computer with a quick tap on a key of each half, a mouse-button key too. A
   knock on the desk, the knob and the trackpad shouldn't wake it. If nothing does,
   check that the computer lets a keyboard wake it (a setting in the BIOS or the
   device's power options).
5. Right after waking, both halves should type at once, with no flicker of the
   status LED: that would mean it is calibrating again.
6. Leave it asleep for a night. If it woke by itself, raise `HE_WAKE_DISTANCE`.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Left half dead, right fine | no +5 V on VGA pin 9 (cable variant → JP1/JP2), pigtail miswired, or U8 in current limit (a short on `+5V_LINK`): measure the `5VL` test pad. The firmware holds a left half without power released |
| Left half never comes alive, or drops out for half a second now and then, with the cable in | one of the firmware's fault checks ([list](architecture.md#signal-chain-details)). In QMK, `HE_DBG` prints which: *silent* = no power over there; *line* = `LINK_A`/`B`/`C`; *select* = `LINK_S0`–`S2`; *sag* = the left +3.3VA dips. Check that wire first. If the wiring is good, the sensors may rest too close together: lower `SAME_SPREAD` (line, select) or `SILENT_SPREAD` (silent) in `hardware/vgacorne/firmware.py` and regenerate |
| Left half keys stuck pressed after plugging the cable in late | libhmk built without `detachable.patch`, or `DET` not reaching PC4 (JP2, cable pin 15). Recalibrate in hmkconf or re-plug USB meanwhile |
| One key on the left dead | its sensor or 1 kΩ/4.7 nF filter. A lost `LINK_A/B/C` line takes the whole left half down, see above |
| Keys fine, trackpad dead | FFC reversed or folded the wrong way, the FFC seated more than a few seconds after power-up (re-plug USB), or, for a Cirque, an SPI pad with R1 still fitted. `HE_DBG` says whether QMK found one |
| Trackpad works but stutters | no data-ready signal: see *Trackpad*, step 5 |
| Trackpad ignores a touch now and then | it began within 200 ms of a key press, so it was taken for a hand brushing the pad: lift and touch again, or lower `TRACKPAD_TYPING_MS` |
| Trackpad moves but a tap doesn't click | taps are switched off: press `TP_TAP` |
| Keys actuate too deep, or never reach full travel, after changing switches | the old switches' depth is still stored: `HE_CALB`, then press every key to the bottom three times |
| Sensors dead, or both halves cut out, with an SWD probe on J2 | the probe holds SWDIO low, which is also the sensors' power switch: unplug it |
| Still draws its full current while the computer sleeps | a debugger was attached since power-up (re-plug USB), the computer doesn't suspend that port, or it runs libhmk, which keeps the sensors on |
| Status LED blinks | see *Status LED*: the rhythm says what is wrong. One blink and a pause is normal with the cable out |
| A key lets go when it shouldn't, or triggers too easily | the gaming profile is on (rapid trigger): press `HE_PROF`; or that key was tuned: `HE_KEY`, then `HE_DFLT` |
| Knob scrolls in bursts or backwards on some detents | a missing level on `ENC` (see *Rotary encoder*) |
| Keys trigger with the cable unplugged | libhmk without `detachable.patch`; or, with it, `DET` not going high (PC4 shorted) and R11–R13 missing, so the lines float |
| Rest value drifts when pressing on the plate | a standoff screw is loose, so the plate flexes against the PCB |
