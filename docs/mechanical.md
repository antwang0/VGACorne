# Mechanical design

All numbers here come from `hardware/vgacorne/mechanical.py` (`STACK` and the
constants at the top). Change them there and re-run `generate.py mechanical`.

![Case plan, right (main) half](../hardware/mechanical/case-plan-right.svg)

![Top view render](img/render-top.jpg)

## Mounting concept

Hall-effect switches are **not soldered**. The plate holds them, and their
two plastic pegs locate them in the PCB. The sensor measures the distance
from the magnet in the stem to the PCB underside, so if the plate flexed
relative to the PCB, the rest position would drift.

So the build is two assemblies:

1. **Sandwich:** plate + PCB, bolted together with **M2 standoffs**
   (3.5 mm hex, 3.5 mm tall, brass): seven on the right half, eight on the
   left, whose mouse column gets its own. They sit in the gaps between switch
   bodies, and the positions are shared by the PCB, plate and foam
   (`geometry._STANDOFFS`). Each takes two M2 × 3 screws, 30 in all; see
   [Plate](#plate) for the head size limit on the plate side.
2. **Case:** CNC aluminium top frame + bottom tray. The sandwich floats between
   them on **gaskets** around nine plate tabs per half.

Flexing the gaskets moves the whole sandwich, not the magnet-to-sensor
distance, so you get gasket feel without the actuation point wandering.

## Stack-up

Heights are from the underside of the case.

| z (mm) | Surface |
|---|---|
| 0.0 | case underside (the printed build's floor goes 2 mm lower) |
| 2.5 – 3.5 | floor pockets under the USB-C and the encoder's pins (`FLOOR_POCKETS`) |
| 3.5 | floor top (3.5 mm floor) |
| 3.5 – 5.0 | case foam, 1.5 mm PORON, then 1 mm of air to the parts above it |
| 3.5 – 6.5 | bosses for the two 1/4"-20 mounts, stopping 1 mm under the PCB |
| 6.0 | underside of the parts over the foam: sensors, muxes, regulators (up to 1.45 mm) |
| 7.5 | PCB underside (the USB-C hangs 3.26 mm below it, over a foam relief and a floor pocket) |
| 9.1 | PCB top |
| 12.6 | plate underside (MX spec: plate top is 5.0 mm above the PCB top) |
| 14.1 | plate top |
| 13.4 – 18.1 | trackpad module, its connector and the FFC fold, in their well (right half) |
| 9.1 – 11.8 | MCU module (under the trackpad): soldered flat, 1.0 mm board, 1.6 mm LQFP |
| 14.2 – 19.2 | encoder body top (flush with the plate) and the ~7 mm collar round its shaft (left half) |
| 19.6 – 31.1 | encoder knob (left half): clears the collar, top about 2 mm above the keycaps |
| 15.1 | underside of the frame's edge round the keys: 1.0 mm over the plate |
| 17.6 | underside of the 1.5 mm roof over the VGA bay and USB-C ear |
| 17.95 – 19.1 | 0.15 mm of tape and the 1 mm trackpad plate, flush with the top (right half); its well below opens down to the seam |
| 19.1 | top of case (frame 5 mm above the plate) |

The frame height is set by the parts under the roof: the VGA bay needs more
than the DE-15's 12.55 mm flange (it gets 14.1 mm). The MCU module is 2.7 mm
tall and sits 1.6 mm under the trackpad's well.

**Key height.** A Cherry-profile cap's top is about 15 mm above the plate. On
2 mm feet that puts the home row about 31 mm above the desk in aluminium and
33 mm printed. Try to stay under 35 mm ([why](mounting.md#on-the-desk)):
- **Feet:** 2 mm thick at most.
- **Keycaps:** Cherry or DSA profile. SA caps stand about 7 mm taller.

**No typing angle.** The case is level on purpose: raising the back edge bends
the wrists back. If you want a slope, raise the **front** by
`depth × tan(angle)`: the case is 116 mm deep, so 4° takes 8 mm.

## Foam and gaskets

Every soft layer has its own DXF. Use **PORON** (Rogers' open-cell
polyurethane foam) for the gaskets, the case foam and the plate foam.

| Layer | File | Use | Thickness | Alternatives | Avoid |
|---|---|---|---|---|---|
| **Gaskets:** a strip above and below each plate tab, 10 × 4.5 mm: 16 per half, plus two of 10 × 3.7 mm behind T (left) or Y (right) | tabs in `plate-*.dxf`, pockets in `case-plan-*.dxf` | **PORON 4701-30** (Very Soft, 320 kg/m³; 25 % CFD about 35 kPa) | 3.18 mm (Rogers' standard 0.125") | Softer: Rogers Inoac **LE-20**, 3.0 mm. Firmer: **PORON 4701-40**, 3.18 mm, or BISCO HT-800 silicone foam. | Solid silicone: 10–30× stiffer (table below). Silicone "socks" would need different tabs and cast 20A parts. |
| **Case foam:** on the floor under the PCB | `foam-case-*.dxf` | **PORON** 4701-30 or -40 at 1.57 mm, or LE-20 sheet, adhesive on one side | 1.5 mm | 2 mm EVA, which is cheap | Anything that reaches the parts: a 2 mm sheet plus tolerance and adhesive leaves only about 0.3 mm of air. A solid silicone pad: heavy, overkill. |
| **Trackpad foam** (optional): in the tray's pocket under the trackpad | `foam-trackpad-right.dxf` | any soft open-cell foam; it only stops the pocket sounding hollow. Leave it out with the round Cirque: its cable adapter lies there | 5–6 mm | offcuts of the other foams, stacked | More than 6 mm: J5's cable comes through the wall 6.6 mm above the pocket's floor. |
| **Plate foam** (optional): between plate and PCB | `foam-plate-*.dxf` | **PORON LE-20** 3.5 mm plate-foam sheet, or 4701-30 at 3.18 mm, which leaves 0.3 mm | ≤ 3.5 mm | 3.5 mm EVA cut from the DXF by a service | Anything thicker than the 3.5 mm gap: 10 % oversize pushes plate and PCB apart with roughly 50–90 N per half, which can bow the PCB and shift the Hall readings. Firm EVA. |
| **Switch pads** | – | **None** | – | – | IXPE/PE pads: the switches aren't soldered, so a pad pushes each one up against its plate clips, and the rest heights vary key to key. |
| **Palm rest cover** (optional) | `foam-palm-rest-*.dxf` | cork, EVA foam or leather, self-adhesive | 3 mm: level with an aluminium case's top | – | hard or sharp-edged sheet |
| **Feet** | `FEET` in `case-plan-*.dxf` | stick-on rubber or silicone bumpers, about 10 mm across | 2 mm at most | – | thicker ones: they lift every key ([key height](#stack-up)) |

**Gasket options.** The figures are for 16 strips of 45 mm² squeezed 25 %;
the two short ones add about 1 N of clamp.
- **Case clamp:** the force on the case screws. The strips above and below each
  tab work in series through the tab, so it's half the sum of all 16.
- **Flex:** for a 5 N bottom-out in the middle of the keys, and on the softest
  key, Y. Right-click (M1) is at 0.42 mm and the pinky corners are at
  0.35–0.45 mm. M1 and Y were at 0.7–0.8 mm before the left half's side tab moved up
  beside M1 and both halves got their short tab behind T and Y.

| Option | Grade | 25 % CFD | Per strip | Case clamp per half | Flex, middle / Y |
|---|---|---|---|---|---|
| **Use** | PORON 4701-30-20125-04 (3.18 mm) | 35 kPa (21–55) | 1.6 N | about 13 N | 0.14 / 0.44 mm |
| Softer | Rogers Inoac LE-20 (3.0 mm) | 20 kPa | 0.9 N | about 7 N | 0.25 / 0.77 mm; a hard press on an edge key lets the top strip go slack |
| Firmer | PORON 4701-40-20125-04 (3.18 mm) | about 80 kPa | 3.6 N | about 29 N | 0.06 / 0.19 mm |
| Don't | solid silicone, Shore 30–40A, 3 mm | – | 18–46 N | 140–370 N | almost none; loads a printed case heavily |

- **Squeeze:** the pockets are drawn for 3.18 mm strips at 25 %. A 3.0 mm LE-20
  strip is squeezed about 20 %, so it's a little softer than its row says.
- **Thickness tolerance:** foam thickness is ±10 %. Measure your sheet, and tune
  with strip thickness, not by changing the pockets.
- **Adhesive:** put PSA (pressure-sensitive adhesive) on the case side only. It
  adds 0.05–0.13 mm.

**Buying.** Rogers itself sells big rolls, and gives samples of up to 10 sheets
of 8.5 × 11 in per grade (ask solutions@rogerscorp.com). Small amounts:

| Item | Source | Price |
|---|---|---|
| LE-20 strips, 25 × 4.5 × 3 mm, sold as "stickers" (cut each to 10 mm) | KPrepublic | $3.90–5.40 per 5-pack (snippet) |
| LE-20 strip, 80 × 4 × 3 mm | MaxCustom | €3.55 each |
| LE-20 sheets, 1 / 2 / 3 mm | SwagKeys | about $5.50 (snippet) |
| PORON 2 or 3 mm sheet, 17 × 5 in | Thock King | $6.95 (snippet) |
| KBDfans "module foam", 3.5 mm PORON plate foam with adhesive | KBDfans | ? |
| 4701-40, 1/8 in with PSA, 12.4 × 9.4 in, box of 10 | eBay surplus | $17.95 + shipping (snippet) |
| 4701-30 / 4701-40 rolls, with or without PSA | iTapeStore, LGS Technologies | $120+ minimum |

**Cutting:**

| Layer | How |
|---|---|
| Gaskets | By hand: 32 pieces of 10 × 4.5 mm and four of 10 × 3.7 mm, from strips or sheet, with a printed stop jig. No DXF needed. |
| Case foam | Print `foam-case-*.dxf` at 1:1 (check a 50 mm square first), tape it to the release liner and cut with a fresh blade and a steel rule, in several light passes. A Cricut Maker (up to 2.4 mm) or Silhouette Cameo 5 (up to 3 mm) cuts it from the DXF. |
| Plate foam | PORON: a Cameo, or by hand with a printed 14 mm jig for the switch holes and leather punches for the standoffs. EVA: send the DXF to CustomKBD, Upgrade Keyboards or Ponoko. |

- **Don't laser-cut PORON or EVA at a makerspace.** Polyurethane gives off
  hydrogen cyanide, and most makerspaces ban both.
- **Don't laser-cut silicone:** it chars. Use a die or waterjet.
- **When preparing a DXF for a service,** add 0.2–0.3 mm round switch holes and
  standoffs.

**Fit rules:**
- **Clearance:** the case foam must never touch the PCB or the parts under it.
  If it does, it preloads the gaskets and kills the flex. Keep the 1 mm of air
  (`foam_gap`); the parts hang 1.5 mm below the PCB (`bottom_parts`). Thicker
  foam needs a taller case.
- **Reliefs:** the case foam has reliefs for the connectors and buttons (read
  from the PCB file), the standoff screw heads and the mount bosses.
- **Magnetics:** foams, silicone, aluminium, brass and FR4 are all fine.
  **Don't use a steel plate or steel weights.** Use brass for weights and
  standoffs. Any small static field distortion (e.g. stainless screws) is
  calibrated out, but brass or titanium M2 screws near the sensors are nicer.
  - **No magnets under the case.** A MagSafe tenting stand's magnet sits 7–9 mm
    under the sensors. It shifts the keys above it by about a full keypress
    whenever it's attached or removed ([mounting.md](mounting.md#why-not-magsafe)).
  - A steel tripod screw in the 1/4"-20 sockets is about 12 mm from the
    nearest sensor and unmagnetised, so it should be negligible. Check the key
    readings in hmkconf's debug view the first time you mount a half.

## Plate

- `plate-left.dxf` / `plate-right.dxf`: 14.0 mm switch cutouts (0.3 mm
  corner radius), 2.2 mm standoff holes, eight 10 × 4.5 mm gasket tabs
  and a ninth, 3.7 mm long, behind T (left) or Y (right). The
  standoffs are grounded on the PCB, so an aluminium plate is grounded through
  them ([grounding.md](grounding.md)). On the
  right half the plate stops at the keys: the trackpad sits over the inner
  column beside it, with the MCU module under it and the VGA bay behind. On the left half
  it covers the mouse column too, including a switch cutout for the rotary
  encoder.
- Aluminium 5052 or 6061 at 1.5 mm, waterjet/laser. POM or PC for a softer
  bottom-out.
- **FR4:** `hardware/mechanical/plate-{left,right}/*.kicad_pcb` are
  board-outline-only KiCad projects; `generate.py fab` writes their Gerbers.
  Order them **1.6 mm** thick, since JLC has no 1.5 mm FR4. That is 1.44–1.76 mm
  with its ±10 %, and the switch clips are made for 1.5 ± 0.1 mm: try a switch
  in the plate before you build with it. An aluminium plate is the safer choice.
- **Switch cutouts:** 14.0 +0.1/−0. Undersize cutouts crack switch housings
  or won't take them; ask the plate maker for that tolerance.
- Like the Corne, the 1.5u thumb key needs no stabiliser.
- **Plate screws:** the standoff screws on the plate side sit in the gaps
  between the switches' top housings (about 15.6 mm square on the plate top).
  At the col1/col2 bottom-row standoff there is only 1.72 mm from the screw's
  centre to a housing, and 1.81 mm at the col2/col3 and col4/col5 standoffs,
  so **the head must be no larger than Ø3.4 mm** (and no taller than about
  2 mm, under the keycap skirts). An ISO 7380 M2 button head is Ø3.5 and a
  DIN 912 / ISO 4762 cap head Ø3.8: both too big. Use small-head socket caps,
  **NBK SNSS-M2-3-SD** (Ø3.0 × 2.0 mm head, A2-70 stainless, also sold through
  Misumi), which leave 0.2 mm. The 15 screws under the PCB can be the same, or
  any M2 × 3 with a head up to Ø3.8 × 2.0 mm (the case foam has Ø6 reliefs
  for them).

## Case (CNC aluminium)

`case-plan-*.dxf` layers (`-right-compact` has no `TRACKPAD*` or `CABLE_SLOT`):

| Layer | Meaning |
|---|---|
| `OUTER_WALL` | outside of the case: one smooth profile, with a flat back face at the ports |
| `INNER_WALL` | cavity: PCB outline + 0.75 mm, plus the VGA bay |
| `GASKET_POCKETS` | tab pockets (tab + 0.5 mm): gasket seat in the tray below, frame above. The one behind T (left) or Y (right) runs on into the VGA bay |
| `PLATE` | plate outline with tabs, for reference |
| `ROOF` | where the frame's top covers the cavity, 1.5 mm thick: over the tab, the VGA bay and the USB-C ear, and 0.9 mm wide round the keys. What it leaves open is the keys' opening |
| `LIP` | where that edge round the keys comes down to 1.0 mm over the plate |
| `DAUGHTERBOARD` | plan-view envelope of the vertical VGA board |
| `MCU_MODULE` | the soldered MCU module on the tab, under the trackpad |
| `PORTS` | DE-15 D cutout (plan: its 19.74 mm top width) and USB-C opening (right half), through the back face |
| `JACKSCREWS` | the two Ø3.2 mm 4-40 jackscrew holes, 24.99 mm apart: U-slots in the tray, open to the seam |
| `FLOOR_ACCESS` | Ø3 mm floor holes under the BOOT and RESET buttons (right half) |
| `FLOOR_POCKETS` | 1 mm pockets in the floor top under the USB-C (right half: its courtyard + 1.0 mm) and the encoder's pins (left half: pads + 1.5 mm), corners r ≥ 1.5 |
| `TRACKPAD` | counterbore for the trackpad's plate, 71.4 × 55.4 mm, 1.15 mm deep (right half) |
| `TRACKPAD_WELL` | well under it for the pad and its cable, 66.4 × 50.4 mm, right through the frame: over the tab and PCB tongue it opens into the cavity, outside the cavity it stops on the tray's top |
| `TRACKPAD_POCKET` | pocket in the tray under the trackpad and on into the corner behind it, from the seam down to the floor (z 12.6 to 3.5). It saves weight and gives the pad's cable and the [display](display.md)'s board room. 3 mm of wall all round, corners r 5 |
| `CABLE_SLOT` | slot through the top of the wall between J5 and that pocket, 10 mm wide, down to z 8.5: J5's cable goes straight out through it |
| `DISPLAY_POCKET`, `DISPLAY_SCREWS` | both right cases, tray: room for the [display](display.md)'s cable, and two M2.5 threads for its board. Compact: a pocket from the seam down to z 8.2. Full: a trough down to the floor, from the trackpad's pocket into the cavity |
| `DISPLAY_HOLLOW`, `DISPLAY_PANE`, `DISPLAY_WINDOW` | both right cases, frame with a window: the hollow over the display's board; the recess for the pane, 1.1 mm deep; the opening in it. Compact: hollow up to the roof, opening 11.3 × 26.3 mm. Full: hollow up to z 15.95, and to 17.2 over the display; opening 26.1 × 11.4 mm |
| `WORDMARK` | the engraved letters on the left half's roof: 0.4 mm deep, 0.6 mm strokes |
| `BARE` | left unanodised ([grounding.md](grounding.md)): the seam face (the wall ring: tray top and frame underside) and the DE-15 flange seat inside the back wall |
| `BARE_FLOOR` | Ø8 bare pads on the floor top under the spring fingers (G1/G2, and the satellite's G3) |
| `BARE_POCKETS` | the two gasket pockets, farthest apart, whose tray floor stays bare for a conductive gasket under the plate tab ([grounding.md](grounding.md#3-plate)) |

Each half is a **bottom tray** and a **top frame**, split at the plate's
underside (see [3D case](#3d-case) below). Grounding the aluminium parts, the plate and the
knob is planned in [grounding.md](grounding.md). The tray carries the floor, the walls
and the lower tab pockets. The frame carries the edge around the keys, the
upper tab pockets and the **1.5 mm roof** (`ROOF`), which covers the VGA bay,
the tab and the USB-C ear. Eight M2.5 screws per half, nine in the full right one, come up from below through
the wall thickness, clear of the gasket pockets. The left half is about
150 × 116 mm. The right half is 202 × 116 mm, whichever trackpad you fit, or
167 × 116 mm in the [compact case](#compact-right-case-no-trackpad) without one.

Milling:

- **Outside:** one continuous profile. No concave radius is under 25 mm, and
  the convex corners are at least 6 mm, so a large cutter can finish it in a
  single pass. The walls are 7.25 mm thick, with at least 3 mm behind every
  gasket pocket. They don't bulge around each pocket. The right half's back
  edge is one straight run from the port face to the outer corner, like the
  left's, rather than following the columns' stagger behind it.
- **Back face:** flat and 1.6 mm thick behind the VGA bay and USB-C, so both
  plugs mate fully. The ports are plain through-cuts from one side setup; no
  counterbores are needed.
- **Inside:** no radius under 1.5 mm (a 3 mm end mill), floor pockets
  included. The only exceptions are the port cutouts through the 1.6 mm back
  face (r 1.0). The inner side's gasket pocket is on the 1.5u thumb key's inner
  edge on the right half (below the trackpad) and on the mouse column beside M1
  on the left. The pocket behind T and Y goes right through the 3.5 mm ledge
  between the plate and the VGA bay: a web behind it would be 0.5 mm thick. The tab in
  it stops 1.3 mm short of the daughterboard's envelope, so keep the pigtail's
  bend inside that.
- **Webs:** at least 1.5 mm everywhere in the back face: 1.6 mm between each
  jackscrew slot and the D cutout, 1.76 mm under the USB-C opening.

### The corner behind the trackpad

The full right case fills this corner in: its back runs straight from the VGA plug to the inner corner
(r 10), as deep as the ports' face. The corner is hollow, and closed by the frame's top. It can take a small
[display](display.md#behind-the-trackpad): the tray has the threads and the room for it
either way, so you can swap `case-right-frame` for `case-right-frame-display` later. The clip-in
modules, trackpad plates and palm rests don't change.

### Compact right case (no trackpad)

![The keyboard with the compact right case, rendered](img/render-top-compact.jpg)

If you don't want a trackpad or a [clip-in module](modules.md), print or order
`case-right-compact-{tray,frame}` in place of `case-right-{tray,frame}`.
Nothing has been built yet, in either shape.

| | Compact | With the trackpad bay | Left half |
|---|---|---|---|
| Size | 167 × 116 mm | 202 × 116 mm | 150 × 116 mm |
| Aluminium | about 350 g | about 360 g | about 280 g |

- **The same inside:** main board, plate, foams, gaskets, screws, spring fingers
  and firmware don't change, and neither do the palm rests. Without a display J5 stays empty; QMK
  looks there once a second and finds nothing.
- **Different:** the tray and frame, eight screws instead of nine, no trackpad foam, four feet instead of five, and its own
  [tent wedges](#tent-wedges) (`tent-right-compact-*`), which are 9 mm lower at
  the inner end at 15°.
- **Why it isn't as narrow as the left half:** the board has a tongue for the
  trackpad's connector, 20 mm long. The inner side runs straight past it, 3 mm from
  the cavity, then follows the tilted thumb key's edge down to the front
  (`mechanical._compact_side`).
- **Why it is hardly lighter:** its inner corners are solid, where the other tray has a
  pocket. That saves a milling step and leaves room for two of the eight screws on that side.
- **You can change your mind:** move the board and plate into the other case. The case
  is all you'd have to buy or print again.
- **It can have a display:** `case-right-compact-frame-display` is the same frame with a window
  over a small [display](display.md), which takes J5. The tray has the cable's pocket and two threads
  for it either way, so you can swap the frame later.

### VGA daughterboard

![Daughterboard front/back](img/link-top.png) ![](img/link-bottom.png)

![VGA and USB-C plugs in the back face (render)](img/render-port.jpg)

- 33 × 13 mm board standing on edge in the **bay** at the inner-back corner,
  behind the inner column and column 5, with the DE-15 facing out of the back.
  The cable leaves backwards, away from your hands and out of the gap between
  the halves.
- The bay starts 4.5 mm further back than column 5 needs
  (`geometry.BAY_BACKSET`). That room is what lets the trackpad sit right
  beside Y/H/N; both halves share it, so their backs line up.
- The vertical DE-15F on the front is an **Amphenol FCI 10090929-S154XLF**:
  4-40 clinch nuts with board locks. The footprint is KiCad's vertical HD-15
  with the 1.2 mm pin holes and 3.1 mm board-lock holes Amphenol asks for
  (`lib/vgacorne.pretty`).
- Solder its board locks: they tie the shell to GND, and the jackscrews tie
  the case to the shell.
- The back carries 10 solder pads for a **10-pin JST-SH pigtail**, plus the
  cable-variant jumpers. Clip the DE-15's pin tails to about 1.5 mm first:
  they come through on the same side as the pads.
- The board sits about 6.1 mm (±0.3) behind the flange face on Amphenol's
  drawing. That drawing doesn't make clear which flange face it measures
  from, so check it on the first part: the 13 mm envelope leaves about
  3–4 mm for the pigtail's bend. The pigtail plugs
  into `J3`, which sits on the edge of the inner tab directly in front of the
  board, so a short (~5 cm) pigtail is enough.
- Two **4-40 female jackscrews** (Keystone 7229: 0.187" hex, 0.25" stud) go
  through the back face into the clinch nuts. Their holes are U-slots in the
  tray, open up to the seam, and the frame closes them: a round hole would have
  left only 0.5 mm of wall above it. The hex bears on about 2 mm of wall beside
  the D cutout. They clamp the flange to the
  inside of the wall; that's the only fixing, and it sends cable forces
  straight into the case. The cable's thumbscrews thread into them.
  - A board-lock part can stop a long stud, so use a 0.25" one.
  - Keystone's figures come from distributor listings; check that the stud
    pulls the flange tight before it bottoms.
- The back face is 1.6 mm thick here, so the plug mates fully without a relief.
- Centre the shell about 7 mm above the floor top: the flange (12.55 mm) sits
  between the floor and the roof, with 14.1 mm clear.
- `PORTS` has the standard D-shaped rear-mount cutout for shell size E (from
  Spectrum Control's D-sub panel-cutout table): 19.74 mm wide at the top,
  11.18 mm tall, 10° flanks (15.80 mm at the bottom), r 1.0, on the jackscrews'
  centreline, wide side up like the connector. A 20.5 × 11.4 mm rectangle left
  only 0.65 mm between it and each jackscrew hole. Check it against your
  connector's datasheet.
- At full mating the plug's shell reaches about 1 mm into the 1.6 mm wall.
  That is the most D-sub makers allow with standard hardware, so the
  jackscrews' hex must be no taller than 4.8 mm (0.189"), or the plug won't
  seat. Keystone 7229's is 0.187".

### Trackpad (right half)

The case has a **fixed bay** that takes any pad up to 65.8 × 49.8 mm, so you can
swap it later. `BAY` in `hardware/vgacorne/trackpad.py` sets the opening and the
connector; the case and the boards never depend on which pad you pick.

- **Placement:** landscape, right beside Y/H/N over the inner column, so the
  index finger slides straight onto it. It spans the three rows: the moved VGA
  bay sets how far back it can go and the tilted 1.5u thumb key how low, which
  puts its middle about 3 mm behind the H row. It keeps 3 mm of aluminium to
  the VGA bay and the outside edge, and 3.9 mm to the keys' opening.
- **Plate:** whatever the pad, what you see is one 71 × 55 × 1 mm plate with
  corners of about 7 mm, flush in the `TRACKPAD` counterbore. It must not be metal.
  - The counterbore is 1.15 mm deep (drawn +0.1/−0): the 1.0 mm plate on
    0.15 mm of double-sided tape. If yours come out different, change
    `Bay.plate_t` and `Bay.bond` before ordering: a plate that stands proud
    catches the finger.
  - It rests on a ledge 2.5 mm wide (1.3 mm at the corners), which leaves room for
    2 mm tape. Use a removable one.
- **Well:** the pad hangs in `TRACKPAD_WELL`, 66.4 × 50.4 mm, corners r 1.6. A TPS65
  has 0.7 mm to the aluminium all round, Cirque's slightly larger TM5957 0.3.
  - It goes right through the frame: stopping it at a TPS65's depth left a
    0.8 mm aluminium web over the tray outside the cavity, which was useless to
    mill and a 45 mm bridge to print.
  - A pad may hang 6.4 mm below the case top. That clears the tray's walls by
    0.1 mm and the MCU module by 0.9; a TPS65 clears the module by 1.6.
- **Holding a pad:** three flat parts, in `trackpad-plates/` (`generate.py mechanical`
  makes the DXFs, `generate.py case` the STEP and STL files). Print them flat
  without supports, or have them cut from sheet.

  | Part | Thick | For |
  |---|---|---|
  | `trackpad-cover` | 1 mm | a TPS65 or another rectangular pad: glue it underneath, centred. Glass or acrylic feels best; a print will do to start with |
  | `trackpad-cirque40-plate` | 1 mm | the round Cirque: it sits flush in the hole |
  | `trackpad-cirque40-back` | 2 mm | behind that plate: the Cirque's rim rests on it. It needs `vgacorne-cirque-adapter` too (*Cable*, below) |

  - For the round one, cover the back plate with the same 0.15 mm tape and press the front
    plate and the Cirque onto it. Both are 1 mm thick, so they end up level.
  - A rectangular Cirque goes under the plain cover too. Cirque wants its pads supported from
    behind, and with 0.7 mm beside it a frame would have nothing to hold it by.
  - The plain cover without a pad under it also closes the bay.
- **Clip-in modules** (optional) use the same bay without tape: a 19 or 25 mm trackball, a trackpad or a
  blank cover that you swap by hand. They hook under the frame's edge and meet a small
  board on the floor of the tray's pocket. The case needs no change for them: [modules.md](modules.md).
- **Checked in 3D:** the plates, both pads we have firmware for, and the two rectangular Cirques
  ([which](../firmware/pointing-devices.md#alternatives-to-the-tps65)) against the tray and frame.
- **Cable:** J5 sits on a PCB tongue under the bay, at the back edge nearer the keys. That
  suits the TPS65, whose ZIF connector is 9.2 mm in from a long edge and 25.3 mm from an
  end: turn the module so that is the back edge and the end nearer the keys, and a short
  6-pin 0.5 mm FFC folds down into J5.
  - J5's mouth faces the front, 1.9 mm from the tray's wall, and the wall is 2.5 mm higher than the
    cable. The last few millimetres of an FFC are stiff, so a slot in the wall (`CABLE_SLOT`)
    lets it straight out into the tray's pocket, where there is room to turn it back.
- **Cable adapter for the round Cirque:** `vgacorne-cirque-adapter`, 45.6 × 21.7 mm, lies on the
  floor of the tray's pocket, on 0.5 mm of foam tape. It goes in through the well.
  - The Cirque's connector is upright, so its cable comes straight down. The pad stands right
    way up, which puts that connector over the pocket (15.6 mm below the case top), not over the
    wall (6.5) or the MCU module (7.3).
  - **To J5:** 30 mm, 6 pins, bare on the same side at both ends (type A).
  - **To the pad:** 50 mm (40 also fits), 12 pins, bare on opposite sides (type B). As a
    springy strip it lies in the pocket without bending tighter than r 2. A 60 mm one would run
    into the other cable.
- J5 is bottom-contact and Azoteq doesn't say which side the pad's contacts are
  on. A paper mock-up decides between a same-side and an opposite-side FFC.
- **Case:** the outside profile wraps the pad with the same 25 mm minimum
  concave radius. The pad is why the right half is 51 mm wider than the left.

### Mouse column and rotary encoder (left half)

- The inner column beside T/G/B is exactly one key wide, in line with column
  5's rows: M1 (right click) beside T, M0 (left click) beside G and a rotary
  encoder beside B.
- **Encoder:** a Bourns PEC12R-4220F-N0024, upright with a 20 mm shaft, 24
  detents, no bushing and no push switch. Its 12.4 × 13.4 mm body stands on
  the PCB through an ordinary 14 mm switch cutout in the plate, like a key.
  Its body top is flush with the plate top.
  - The board has KiCad's footprint for the bushing version with a push
    switch (`-3x17F-Sxxxx`): the same pads plus two switch holes 14.5 mm
    from A. So the `-N` part and the `-S` ones (LCSC C18164805 for the
    S0024, per the 2026-11 review) both fit, whichever is in stock; the switch pins stay
    unconnected. The `-4`'s mounting legs are narrower than the footprint's
    slots, so the signal pins locate it.
  - Its pins and legs come through about 3 mm: trim them to about 2 mm after
    soldering.
- **Knob:** 16 mm across and 11.5 mm tall, on the 6 mm D-flat shaft, pushed on
  to leave 2 mm above the shaft end.
  - Above the body, a ~7 mm collar round the shaft rises to 10.1 mm above the
    PCB. The flat runs from 13 mm to the shaft end at 20 mm.
  - The knob's underside clears the collar by 0.4 mm, and its D-bore (at least
    9.5 mm deep) grips the whole flat. Its top is about 2 mm above the keycaps.
  - A taller knob needs a recess at least 7.5 mm across underneath for the
    collar, or it sits higher.
  - It clears the left-click and B keycaps by 2 mm and the 1.5u thumb keycap by
    1.5 mm. A knob up to 17 mm across still leaves 1 mm.
- **Foam:** the plate foam has a switch-sized cut at the encoder, plus its
  pins. The case foam has a relief under its pins and legs, and the floor a
  1 mm pocket (`FLOOR_POCKETS`).
- **Standoff:** one extra M2 standoff between G, B, left click and the encoder,
  since the mouse column's plate would otherwise hang 20 mm off column 5.

### MCU module

- 19.4 × 25 mm castellated module, soldered flat onto landing pads J4 on top
  of the main PCB's tab, under the trackpad (see
  [architecture.md](architecture.md#mcu-modules)). It is 2.7 mm tall and
  1.6 mm below a TPS65, so the case needs no room for it. The
  back of the right half tapers from the keys, over the whole trackpad.
- A short PCB tongue from the tab reaches under the pad for its connector J5.
  It stays inside the pad's footprint.
- Changing module means desoldering it (hot air); the main PCB fits either.

### USB-C (right half)

The receptacle is on the PCB underside, on a small ear of the PCB that
reaches the back face behind column 4, beside the DE-15.
- **Position:** it overhangs the ear's edge by 0.46 mm, as HRO's drawing
  intends (`geometry.USB_OVERHANG`). That puts its face 1.9 mm inside the back
  face and its centre about 5.8 mm above the case underside (`USB_Z`).
- **Opening:** a fully seated plug's overmould stops about 0.45 mm short of
  the receptacle face (USB Type-C R2.5: a 6.65 mm plug in a 6.20 mm
  receptacle), so it goes ~1.4 mm into the 1.6 mm wall. The opening in `PORTS`
  is therefore 13.95 × 8.1 mm: the largest overmould the spec allows
  (12.85 × 7.0 mm) plus 0.55 mm all round for the floating sandwich. It is a
  plain through-cut.
- **Plug limit:** the receptacle face is 1.89 mm behind the back face, so the
  plug's overmould has to enter the opening. A straight plug whose overmould
  is larger than about 13.9 × 8.0 mm, or any right-angle plug, stops on the
  back face before it seats fully. Most cables are within the spec's
  12.85 × 7.0 mm; check chunky ones (some braided or 240 W cables) first.
- **Floor:** the shell hangs to 0.74 mm above the floor top, so the floor has a
  1 mm pocket under it (`FLOOR_POCKETS`: the courtyard + 1.0 mm, corners
  r 1.5), and gasket travel can't bottom it out.

## 3D case

![3D case, right half: frame above, tray below](../hardware/mechanical/case-right.svg)

`generate.py case` (`vgacorne/case3d.py`, needs build123d) extrudes the
case-plan layers into a tray and a frame per half, in two builds, and the same again
for the [compact right case](#compact-right-case-no-trackpad) (`<side>` is `right-compact`). Both right cases have a
second frame, `frame-display`, with a window for a [display](display.md). Everything is in `hardware/mechanical/`. The outlines are true lines and arcs, within 0.05 mm
of the 2D plan.

| Build | Files per half | For |
|---|---|---|
| `tapped` | `case-machined/case-<side>-{tray,frame}.step`, plus a `.dxf` drawing of each part's holes, threads and bare areas | aluminium: CNC 6061, or printed AlSi10Mg |
| `inserts` | `case-printed/case-<side>-{tray,frame}.step` and `.stl` | FDM prints (PLA, ABS/ASA, nylon) with heat-set inserts |

| Part | Height | Contents |
|---|---|---|
| Tray | 0 – 12.6 mm | 3.5 mm floor with `FLOOR_ACCESS` holes and 1 mm `FLOOR_POCKETS`; walls (`OUTER_WALL` − `INNER_WALL`); lower tab pockets, 2.4 mm deep; the pocket under the trackpad and the cable slot into it (right half); two 1/4"-20 mounts in bosses; two M3 palm-rest threads in the front wall (`PALM_MOUNTS`); the lower part of the ports and both jackscrew U-slots |
| Frame | 12.6 – 19.1 mm | walls; upper tab pockets up to 16.5 mm; 1.5 mm roof over `ROOF`; the edge round the keys, down to 15.1 mm; the wordmark (left half); trackpad counterbore and well, right through (right half); the upper part of the DE-15 cutout, closing the jackscrew slots |

- **Seam:** at the plate's underside, so the tab sits in the frame's pocket and
  the lower gasket strip in the tray's.
- **Gaskets:** each pocket gives 6.27 mm for the 1.5 mm tab and two 3.18 mm
  PORON strips, which is 25 % compression ([Foam and gaskets](#foam-and-gaskets)).
- **Screws:** eight **M2.5 × 12 button heads (ISO 7380, Ø4.7 head)** in the left half and nine in the right
  (eight in the compact one), from below, placed automatically on the wall's midline clear of
  the gasket pockets, ports and trackpad. The same places and screws in both
  builds. The heads sit 1 mm above the floor's top, up Ø5.0 counterbores
  (Ø5.2 printed), which leave 1.1 mm of skin to the outside and the cavity
  (1.0 printed) in the 7.25 mm wall. M3 heads needed Ø6.0 and left 0.6 mm,
  which an edge break would cut through. Each screw reaches 3.9 mm into the
  frame.
- **Edge round the keys:** it overhangs the 0.75 mm gap round the plate and
  0.15 mm of the plate itself, so no gap shows from above. It ends 1.0 mm over
  the plate, more than the squeezed gaskets can push the plate up, and
  0.87 mm from the keycaps (it was 1.77 mm without the overhang). The caps dip
  2 mm into the opening when pressed. **Check on the printed case** that no
  cap rubs, above all wide or tall-skirted ones: the fit check allows for
  18.0 mm caps sitting 0.5 mm off centre. `mechanical.LIP` sets the overhang.
- **Wordmark:** 3.5 mm capitals over the VGA bay on the left half, cut 0.4 mm
  deep with a 0.6 mm cutter (`mechanical.wordmark`). The drawing asks for it
  after anodising, which leaves bright letters as in the renders. Cut before
  anodising, they come out in the case's colour, which may save a setup.
- **Outside edges:** modelled, so the STEP files and the renders show them.
  - *Front and thumb edge:* a 2.5 mm chamfer where the palms rest, 2.0 mm on
    the print (its wider insert holes would leave 0.4 mm of skin beside a
    2.5 mm one; this leaves 0.7). It runs out just round the outer front corner
    and on the thumb cluster's inner side.
  - *Rest of the top:* a 1.5 mm round on the frame. That is the most that keeps the
    1.6 mm back face and the 1.5 mm roof behind it at full thickness, and it
    leaves 1.5 mm of flat top beside the trackpad.
  - *Seam:* a 0.3 mm chamfer on each part, a 0.6 mm groove that hides any
    step between tray and frame.
  - *Underside:* a 0.5 mm chamfer, the most the screw counterbores allow
    (they are 1.1 mm in from the outside).
- **Mounts:** two 1/4"-20 sockets per half for tripods, tenting heads and desk
  arms (see [Tenting and desk mounting](#tenting-and-desk-mounting)). Each sits
  in a 15.4 mm boss that rises from the floor to 1 mm under the PCB, in a
  spot its underside leaves clear (`geometry.mounts`). The PCB generator keeps
  parts out of these spots, the case foam has a relief round each, and the fit
  check fails if a part on the PCB moves onto one.
- **Palm rest:** two M3 threads in the underside of each front wall, 88 mm
  apart, one under the pinky columns and one under the thumb keys
  (`mechanical.PALM_X`). A loose palm rest stays flat on the desk when the half
  tilts; one screwed on here tilts with it.
  - The holes mirror between the halves, so one bracket design fits both.
  - Nothing else underneath comes within 8 mm of a hole: a bracket can be 16 mm
    wide. A screw may go 6 mm in.
  - The [printable palm rests](#palm-rests) use them.
- **Weight**, in 6061: about 280 g for the left half and 360 g for the right
  (the `tapped` build), 10 g less with the frame for a display. The tray's pocket under the trackpad saves 85 g there.
  The compact right one is about 350 g.
- **Fit check:** `generate.py case` and `check` fail if a wall is under 3 mm away from
  the back face. They also build what goes inside as solids
  and fail if any runs into the tray or frame:
  - the PCB, every part under it (from the board file) and the standoff screw heads;
  - the plate with its tabs;
  - the daughterboard;
  - the MCU module;
  - the trackpad plate, and every pad the bay is meant to take;
  - the round Cirque's cable adapter, and the room both its cables need;
  - the encoder, its collar and the knob;
  - each right case's display on its board, its cables and their turns, and the pane;
  - the keycaps, pressed, up to 0.5 mm off centre.

  The bodies are inset 0.05 mm, so parts that touch by design pass: the DE-15
  flange against the back wall, the plate on the seam. Both commands also fail
  if the CAD kernel built a part wrong without saying so (`case3d.sound`: faces
  inside out, a mesh with gaps or the wrong volume). It did at some radii of
  the front chamfer's run-out.

### The two builds

| | `tapped` (aluminium) | `inserts` (FDM) |
|---|---|---|
| Frame screw holes | M2.5 × 0.45: 2.05 mm drill, 5.3 mm deep, thread mill or bottoming tap, ≥ 4.5 mm full thread (the screw reaches 3.9 mm, 4.25 at its length tolerance); 1.2 mm left under the top face, 0.6 under a drill point | 4.2 mm × 5 mm (CAD size) for an M2.5 × 4.0 insert: CNC Kitchen M2.5 "standard" (4.0 mm hole, the same as the M3 insert's) |
| Tray screw holes | 2.9 mm through, counterbore 5.0 × 4.5 mm | 3.1 mm through, counterbore 5.2 × 6.5 mm (CAD sizes) |
| 1/4"-20 mounts | #7 (5.1 mm) hole, 6.0 mm deep with a **flat bottom** (a drill point would break through the 0.5 mm left under the boss top), **thread mill only**, ≥ 4.5 mm full thread; a screw may reach 5.5 mm in at most | 8.2 mm × 7.4 mm (CAD size) for a 1/4"-20 × 6.4 "short" insert (CNC Kitchen or ruthex) |
| Palm-rest threads | M3 × 0.5: 2.5 mm drill, 8.0 mm deep, thread mill or bottoming tap, ≥ 6 mm full thread | 4.2 mm × 6.7 mm (CAD size) for an M3 × 5.7 insert (CNC Kitchen or ruthex "standard", 4.0 mm hole) |
| Floor | 3.5 mm | 5.5 mm: 2 mm more underneath, so the 6.4 mm insert fits under the PCB |

Both meet ISO 1222 for the tripod socket: at least 5.5 mm deep with 4 mm of
full thread; tripod screws stand 4.5 mm proud, so the tapped socket asks for
4.5 mm. A plug tap can't give that in a blind hole: its 3–5 chamfered threads
take 4–6 mm at 1.27 mm pitch, and even a bottoming tap's 1.5–3 threads plus
its tip leave too little of the 6.0 mm, so the sockets are thread-milled. The
frame's M2.5 holes (0.45 mm pitch, 5.3 mm deep for 4.5) can take a bottoming
tap. The drawings say so and give full-thread depths as minimums. A tripod or
Arca screw longer than 5.5 mm would push on the 0.5 mm skin under the boss: the
drawing gives that limit too. The printed floor is thicker all
over rather than in a pad round the mounts, because the rest of a padded floor
would overhang the print bed.

**Printing** (`inserts`):
- **Orientation:** print the tray floor-down and the frame upside down (top on
  the bed). The tray needs no supports. The frame needs them in one place:
  the trackpad counterbore's ledge, a 2.5 mm cantilever 1.15 mm above the bed
  (the well under it is open right through). Use supports touching the build
  plate only, and check the ledge is flat after removing them, since the
  plate sits on it. The ledge is 1.5 mm thick where it spans the cavity
  (`case3d.LEDGE`; the roof alone would leave 0.35 mm under the counterbore).
  The compact frame needs none. A frame with a window for a [display](display.md) needs a little more, in the pane's recess.
  The wordmark prints on the bed as two 0.2 mm layers; its 0.6 mm strokes may
  partly close up.
- **Calibrate the holes first:** print a coupon with 4.0–4.3 mm and 8.0–8.4 mm
  holes. Printed holes come out about 0.2 mm under their CAD size.
- **Installing the inserts:** use an iron at about 225 °C for PLA and 265 °C for
  ABS/ASA (nylon about print temperature + 10–20 °C). Press them flush, never
  recessed. The frame's go in from the seam side, the mounts' and the palm
  rest's from underneath.
- **Material:** PLA softens around 55–60 °C, so keep it out of a hot car. ASA or
  ABS is the better everyday choice. For nylon pick PA12: PA6 creeps and
  weakens when it absorbs water.
- **Edges:** the printed parts have chamfers where the aluminium ones have a
  round: 1.0 mm round the frame's top (a round on the bed comes out rough),
  2.0 mm along the front and thumb edge,
  0.3 mm each side of the seam and 0.5 mm round the underside, which takes up
  most of an elephant foot.

**Aluminium** (`tapped`):
- **CNC** (JLCCNC, PCBWay, Xometry): none of them reads threads from a STEP
  file. Send each STEP together with its `.dxf`, which tabulates every hole and
  thread, outlines the `BARE` areas, gives the tolerances that matter (back
  face 1.6 +0/−0.1, gasket pocket depths ±0.05, trackpad counterbore
  +0.1/−0), and shows the back wall from inside with the D cutout, jackscrew
  slots and bare flange seat. Tick "threads" on the order. Ask
  for the tapped holes and the `BARE` areas to be masked when anodising (or
  skimmed after), and chem-filmed. JLCCNC doesn't anodise threads under M5.
- **Printed AlSi10Mg (SLM):** JLC3DP doesn't offer aluminium; PCBWay and
  Xometry do. Printed holes come out undersize, so drill to the tap-drill size
  and tap afterwards. Use cutting taps, since the alloy is not ductile. Xometry
  takes thread and Helicoil callouts from the drawing.

Not modelled; tell the machinist or add them later:
- The break on the edge round the keys and on the inside edges (0.2–0.5 mm,
  a note on the drawing). Leave the trackpad counterbore's rim sharp so the
  plate's gap stays a hairline.
- Rubber feet. `FEET` in the case plan marks a spot near each corner, outside the
  mount zone and clear of the screw counterbores, and more until every key's
  centre lies within the feet (`mechanical.feet`): the right half gets a fifth
  under its thumb cluster, which the corners and the mount zone left
  unsupported (pressing T2 tipped it forward). Use stick-on feet about 10 mm
  across and at most 2 mm thick.
- Brass weights.

### Tent wedges

`generate.py case` also writes a printable wedge per half for 5, 10 and 15° of
tent (`tent-wedges/tent-<side>-<angle>.{step,stl}`, from `vgacorne/tent.py`).
Each follows the case's outline, so the case looks like it carries on down to
the desk. The same wedge fits the aluminium and the printed case, but the compact right
case needs its own: `tent-right-compact-<angle>`. None has been printed yet.

| | Flat | 5° | 10° | 15° |
|---|---|---|---|---|
| Home row above the desk, index finger (aluminium) | 31 mm | 41 mm | 48 mm | 56 mm |
| The same, printed case | 33 mm | 43 mm | 50 mm | 58 mm |
| Wedge at its inner end, left / right half | – | 15 / 19 mm | 28 / 37 mm | 41 / 55 mm |
| The same, compact right case | – | 16 mm | 31 mm | 46 mm |
| Plastic for the pair, at most (PLA) | – | 135 g | 190 g | 245 g |

- **Print it** with the flat side that meets the tray on the bed, without
  supports. The right one is 199 × 113 mm. The sloped side comes out in steps:
  sand the round pads where the feet go.
- **Fit it** with two 1/4"-20 × 3/8" **button-head** screws, no washers. They
  reach 5.0 mm into the sockets; a longer screw would push on the skin above
  an aluminium half's socket. A taller head would all but touch the desk
  at 5°.
- **Feet** go on the wedge, on its round pads. Take the tray's own feet off
  first, or they hold it away from the wedge.
- **Still reachable:** BOOT and RESET through two holes, and the palm rest's
  threads through the slots along the front. To open the case, take the wedge
  off: it covers the case screws.
- **Checked** with the case: each wedge is one sound solid, its screws and feet
  fit, and no key press can tip it, with the keys leaning outwards as they do
  when tented.

### Palm rests

Also from `generate.py case`: a printable palm rest per half
(`palm-rests/palm-rest-<side>-<flat|5|10|15>.{step,stl}`, from
`vgacorne/palm.py`). It follows the case's front edge from the outer corner to
the thumb cluster, 0.8 mm away, and ends 133 mm from the home row, so the heel of
the hand lies on it and the wrist doesn't. The right one fits the compact case too.
None has been printed yet.

- **On a wedge (5, 10, 15°):** two lobes reach through the wedge's slots to the
  M3 threads, so the rest tilts with the half. Use the one with the wedge's
  angle. Each takes two M3 × 8 **countersunk** screws (DIN 7991 or ISO 10642),
  which reach 5 mm into the tray.
- **Flat:** loose, on its own feet. The 2 mm under a flat keyboard leaves no room
  for a bracket and a screw head. The step in the case's outline keeps the
  rest from sliding sideways.
- **It stands on the desk,** on four feet of its own (the same 2 mm ones), so
  your hands' weight can't tip the keyboard. That's also why there is none for a
  tripod or an arm.
- **Height:** the bare top is 3 mm below an aluminium case's, 5 mm below a printed
  one's. With a 3 mm cover it is 21 mm above the desk when flat, 10 mm below the
  key tops.
- **Print it** desk side down, without supports, at 10–15 % infill (up to 130 ×
  102 mm and 47 mm tall). A tented one's top comes out in steps: the cover
  hides them, or sand it. The front edge is an 8 mm round.
- **Cover:** cut it from `foam-palm-rest-<side>.dxf`, which is the flat part of
  the top, and round its edges a little.
- **Checked** with the case: each is one sound solid, clears the case and its
  wedge, and its screws and feet fit.

### Tenting and desk mounting

Every tenting and mounting option uses the two 1/4"-20 sockets under each
half. It is the camera world's standard thread, shared by tripods, ball heads,
Arca-Swiss quick-release plates, desk clamps and arms.

- **Sockets:** front to back, in a column gap near the half's centre of mass
  (about 5 mm from it on the left half and 15 mm on the right, by estimate; a
  little more with the compact case).
  They are 38.6 mm apart on the left half and 38.2 mm on the right.
- **One socket** takes any single-screw tripod head.
- **Both sockets** take a two-screw Arca-Swiss plate, which stops the half
  twisting on the mount. That needs a slotted plate or rail, or Arca-Swiss's
  adjustable 28–40 mm plate. From then on every mount uses one Arca clamp.
- **Mount zone:** keep feet and labels out of the 40 mm-wide `MOUNT_ZONE` round
  the sockets, so a 38 mm plate seats flat.
- **The back face** stays clear in every setup. Run the VGA cable along the arm
  and clamp it there for strain relief.

Stands, ball heads, arms, trays and what each costs:
[mounting.md](mounting.md). The short version:
- **On the desk:** flat first, then the [printed wedges](#tent-wedges), with or
  without a [palm rest](#palm-rests).
- **More tent than 15°:** a SmallRig BUT2664 or Manfrotto PIXI ball head on one
  socket.
- **Above the desk:** a clamp and arm with an Arca quick release.
- **Under the desk or at the chair:** pole arms on the chair, or a wide
  keyboard-tray board with a clamp per half.
