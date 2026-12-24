# Hardware generator

`generate.py` builds the KiCad projects, firmware config and mechanical files
from one Python description of the keyboard.

```sh
# once: a venv that can see KiCad's pcbnew module
uv venv --system-site-packages --python /usr/bin/python3 ../.venv
uv pip install --python ../.venv/bin/python shapely ezdxf pydantic build123d==0.14.0

../.venv/bin/python generate.py              # every step
../.venv/bin/python generate.py check        # verify only
```

Needs KiCad 10.0.9 (`kicad-cli` and the `pcbnew` Python module) and its stock
symbol/footprint libraries; an older 10.0 reports satellite U5 as a mismatch (override the paths with `KICAD10_SYMBOL_DIR` /
`KICAD10_FOOTPRINT_DIR`).

## Steps

| Step | Writes | Overwrites your edits? |
|---|---|---|
| `lib` | `lib/vgacorne.kicad_sym`, `lib/vgacorne.pretty/` | yes (generated library) |
| `schematics` | `kicad/*/…kicad_sch`, project files | **only with `--force`** |
| `pcbs` | `kicad/*/…kicad_pcb` | **only with `--force`**, and never a routed board: on those it only copies values, fields and DNP flags from `circuits.py`, and refuses while the schematic is out of date with it |
| `firmware` | libhmk `keyboard.json` per module; QMK `keyboard.json`, `he_wiring.h`, `rules.mk` | yes: traced from the schematics |
| `mechanical` | `mechanical/*.dxf` (+ `.svg` previews), FR4 plate boards | yes |
| `case` | `mechanical/case-machined/` (STEP + `.dxf` hole drawing per part) and `mechanical/case-printed/` (STEP + `.stl` per part), `mechanical/tent-wedges/` and `mechanical/palm-rests/` (STEP + `.stl` per half and angle), `mechanical/trackpad-plates/`, `mechanical/modules/` (the clip-in modules' printed parts), plus `mechanical/case-*.svg` previews, after a fit check | yes |
| `bom` | `bom/*.csv` from the schematics | yes |
| `fab` | `fab/<board>/`: JLC Gerber/drill zip, BOM and CPL (git-ignored), after DRC with schematic parity passes on every board | yes |
| `check` | nothing | — |

**Workflow:** the schematics and PCBs start as generated scaffolding. Once you
edit them in KiCad (routing, moving parts, swapping mux channels), KiCad is the
source of truth. Use KiCad's *Update PCB from Schematic*, since footprints are
linked to symbols by UUID. Firmware and BOM outputs keep following your edits
because they're read back from the schematics.

`check` runs:
- ERC on each schematic
- DRC with schematic parity on each PCB, on freshly filled zones (silkscreen
  warnings are tolerated, and unrouted nets until a board has tracks)
- a comparison of each netlist against `circuits.py` (informational once you've
  edited)
- that the schematics' sensors match `circuits.SENSOR`, which sets the
  firmware's `invert_adc`, and that the cable-unplugged pulls are R11-R13 only
- a check that each MCU module's castellated pads land on the main board's J4 pads pin-for-pin, both ways
- which conductor of the round Cirque's two cables meets which pin, from where the connectors
  lie on the main board, the adapter and Cirque's drawing
- the clip-in modules' boards: every signal from J5 through the dock's pins and the module's
  pads to the TPS65 or the ball's sensor, and holes and outlines where the printed parts have them
- the two display boards: every signal from J5 round the cable's turn to the pins of either display in the compact case, and
  from the F446 through the module's pads, the lead and the tail's turn to the panel behind the trackpad; their
  outlines and screws against the case, and no signal under them where they lie on the tray's bare metal
- a check that each generated firmware file is current, and the QMK matrix host
  test (needs a host C compiler)
- the 3D case's fit check, the tent wedges' and palm rests' screws and feet,
  that every trackpad and the Cirque's cable adapter fit the bay, that each clip-in
  module goes in, holds and comes out, that
  the CAD kernel built each part soundly, and that the STEP files are current
  (needs build123d 0.14.0: 0.15.0 fails on the left frame's 1.5 mm round)

A check that can't run here is listed as skipped in the final line, not
counted as a pass. `generate.py firmware` also stops if a mux channel's net
name (`HE_<key>`) disagrees with the sensor wired to it, or if tracing loses
the cable detect, trackpad bus, status LED or encoder.

Set `LIBHMK=/path/to/libhmk` to also validate against libhmk's schema and run
the libhmk hot-plug host test (`firmware/libhmk/tests`).

## Routing

`route.py` autoroutes a board with [Freerouting](https://github.com/freerouting/freerouting).
It needs Java 25 or newer and the Freerouting 2.4 jar (`FREEROUTING_JAR`, default
`~/.kicad-mcp/freerouting.jar`).

```sh
cp -r kicad/link /tmp/link && ../.venv/bin/python route.py /tmp/link/vgacorne-link.kicad_pcb /tmp/link/vgacorne-link.kicad_pcb
```

**2-layer boards:**
1. It routes the signals first, with the ground pours standing in as planes.
2. It locks those tracks, takes the pours off and routes GND as tracks, so no
   ground pad depends on a pour the signals have cut up.
3. If that leaves anything unconnected, it also tries every net in one run and
   keeps whichever connects more.

**Boards with inner planes (the 4-layer MCU modules):**
1. Every outer-layer SMD pad on a plane net gets its own via on a short track,
   placed clear of other nets' copper, or else a track to the nearest via of
   its net. Freerouting doesn't reliably connect pads to inner planes itself.
2. One run then routes the signals, with no tracks on the planes.

The modules as committed were since re-laid by hand (B.Cu is ground only, since
it faces the main board's tracks), so don't re-route them with this.

**Either way:** it puts the pours back and adds ground stitching vias
wherever both outer layers are poured, and into every pour island.

**Castellated edge pads:** the routing area grows past the board edge so
their outer halves count, and keepouts stop any track leaving the board.

**Speed:**
- The two 2-layer strategies run at once, in separate processes, and the
  first to connect everything wins.
- `--attempts N` runs N Freerouting passes per stage in parallel, each with a
  different pass limit. The default is 1, since more rarely routed anything
  extra.
- Freerouting's logs stream to `route-logs/` next to the output; watch the pass
  count there. A keyboard half takes 15–30 minutes.

**Finishing pass:** if the best result still leaves connections open, Freerouting
runs once more over it. That is about as long as a full run on a big board.

**Starved pads:** last, any pad DRC finds joined to its ground pour by too few
thermal spokes (tracks fence off its patch of pour) gets a solid connection and
a via of its own.

Route on a copy, then copy the board back and run `generate.py check`. Every
board is routed this way, except the Cirque adapter, whose few tracks `vgacorne/pcb.py` draws itself, and
the clip-in modules' three boards: `vgacorne/maze.py` routes those while they are built, the same way every time. The main board only routed completely once the parts
beside the module were spread out (`LINK_GAP` in `vgacorne/pcb.py`, 1.0 mm
between courtyards instead of 0.15 mm): packed tight, every router tried left
1–11 connections open in that cluster, Freerouting 2.4.1 and 2.5.0 alike, and
Quilter, which also squeezed below our track and clearance rules and shorted
nets when asked to finish the old board. If a board leaves connections in one
crowded spot, space its parts out there before re-running. Freerouting has no
differential pairs: the main board's USB pair was laid by hand afterwards with
pcbnew (`USB` class, 0.4 mm tracks 0.15 mm apart, a trombone on `USB_DN` to
match the lengths).

Once a board has tracks, `generate.py --force pcbs` never rebuilds it. It
does bring each footprint's value, fields (MPN) and DNP flag in line with
`circuits.py`, which is all a sensor swap needs, and stops with an error if a
part's footprint differs or a part is missing. Take other circuit changes into
KiCad with *Update PCB from Schematic*, or delete the board file to regenerate
it unrouted.

## Ordering from JLC

`generate.py fab` writes JLCPCB's files for each board into `fab/<board>/`:
- `-gerbers.zip`: Gerbers with JLC's KiCad settings (Protel extensions, no
  X2, silkscreen clipped to the mask) and Excellon drill files in mm, plated
  and non-plated holes separate;
- `-bom.csv` and `-cpl.csv`: the parts JLC places, with positions.

It also writes Gerbers for the two FR4 plates (`fab/vgacorne-plate-<side>/`):
bare outlines, ordered 1.6 mm thick, and not needed with aluminium plates.

The castellated MCU modules (`fab.PANELS`) go as a 2 × 2 panel instead:
`-panel-gerbers.zip`, `-panel-bom.csv` and `-panel-cpl.csv` (each part once per
copy, `R1_1` to `R1_4`), and the panel's `.kicad_pcb` to look at. JLC
assembles castellated boards only on its Standard line, which wants at least
70 × 70 mm with rails, fiducials and tooling holes; a module is 19.4 × 25 mm.
`vgacorne/panel.py` builds it: rails of at least 5 mm, widened to make the
panel 71 × 71 mm, 2 mm routed gaps, each copy on 2 mm mouse-bite tabs at the
spots its board marks with "panel tab" rule areas.

A part is placed if it has an LCSC number: its symbol's `LCSC` field, or the
`LCSC` table in `vgacorne/fab.py` (by MPN, or by value and footprint for
passives). The step lists the parts without one; they are the parts fitted by
hand: the MCU module on J4, the spring fingers (G1/G2, and the satellite's G3), and the daughterboard's
socket and pigtail (its 0402 cap is in its BOM, if you have JLC fit it). J5
and ENC1 sit on top, so the main and satellite boards are two-sided assembly.

JLC places each part by the EasyEDA footprint of its LCSC number, which need
not share KiCad's zero angle or origin, so the CPL step corrects both:
`CORRECTION` in `vgacorne/fab.py` gives a turn and an origin offset per LCSC
number, each found by fitting the EasyEDA footprint onto the KiCad pads, and
parts not listed fall back to a turn by package (SOT-23 180, SOIC/TSSOP/QFP
270, anything else 0). Bottom parts get JLC's bottom-side angle, 180 minus
KiCad's, before the correction. Still look over the hall sensors, the LQFP,
the USB-C socket J1, the FFC connector J5 (and J1/J2 on the Cirque adapter: J2's correction is
taken over from J5's), J1 and J2 on the clip-in modules' boards, J1 on the compact case's display board, their JST-SH sockets (`C160405`, also taken over), J1 and J2 on the board behind the trackpad (J2, `C324724`, has no correction yet: its mouth faces J1), the encoder ENC1 and the modules'
LED D1 (anode towards the pin-1 edge) in JLC's placement preview
before paying.

## Renders

`render.py` builds the assembled keyboard in Blender (the `bpy` module) and
renders `docs/img/render-{hero,top,port}.jpg`, `render-bay.jpg` for `bay --module trackball`, `render-bay-19.jpg` for `bay --module trackball19` and `render-top-compact.jpg` for
`top --compact` (the right half's compact case), `render-display-corner.jpg` for `display --display` and `render-display.jpg` for `display --display --compact`, with Cycles, on the GPU if one is available (`--cpu` otherwise). The case is the CAD itself: it runs
`case3d.write_meshes` in the KiCad venv for the aluminium build's tray and
frame (or reads STLs from `--case DIR`); the rest comes from `geometry.py` and
`mechanical.py`. bpy needs Python 3.13, so it gets its own venv:

```sh
uv venv --python 3.13 ../.venv-render
uv pip install --python ../.venv-render/bin/python bpy shapely ezdxf

../.venv-render/bin/python render.py                             # all views, 256 samples
../.venv-render/bin/python render.py hero --samples 32 --scale 0.5   # quick look
../.venv-render/bin/python render.py --blend /tmp/vgacorne.blend     # also save the scene
```

Colours, keycap sculpt, the gap between the halves and the splay angle are
constants at the top of the script.

## Where things live

| Module | Contents |
|---|---|
| `vgacorne/geometry.py` | Corne v4 key positions, `MAIN_SIDE`, the left half's mouse column and rotary encoder, PCB outline, VGA bay, USB ear, MCU module and pad tongue, standoffs, anchors |
| `vgacorne/trackpad.py` | the optional trackpad: `BAY` (the opening in the case and J5, the same for every pad), `PADS` (Azoteq TPS65, Cirque TM040040), `MODEL` and `CIRQUE_ADAPTER` (where the cable adapter and its connectors lie) |
| `vgacorne/circuits.py` | the six circuits (main + optional trackpad, satellite + rotary encoder, link, two MCU modules, cable adapter for the round Cirque), the clip-in modules' three and the displays' two, `SENSOR`, mux channels, the VGA, link and module pinouts |
| `vgacorne/schematic.py` | label-based `.kicad_sch` writer (library symbols embedded and flattened) |
| `vgacorne/pcb.py` | pcbnew placement: per-key clusters, muxes, MCU, connectors, collision-aware auto-placer |
| `vgacorne/firmware.py` | netlist tracer → libhmk `keyboard.json`, default keymap |
| `vgacorne/qmk.py` | QMK `keyboard.json` layout, `he_wiring.h` (incl. the rotary encoder's levels) and `rules.mk` from the same trace |
| `vgacorne/mechanical.py` | stack-up, plate, gasket tabs, foams, case plan |
| `vgacorne/case3d.py` | the 3D case: tray + frame per half, and for the compact right case, in two builds (tapped aluminium, printed with inserts), hole drawings, fit check |
| `vgacorne/tent.py` | the printable tent wedges, 5, 10 and 15° per half |
| `vgacorne/palm.py` | the printable palm rests, flat and for each wedge |
| `vgacorne/padplate.py` | the flat plates that hold a trackpad in its bay |
| `vgacorne/modules.py`, `module3d.py` | the clip-in modules ([guide](../docs/modules.md)): dimensions, and the printed parts with their fit check |
| `vgacorne/corner.py` | the display behind the trackpad ([guide](../docs/display.md)): the panel, its board's outline, the window, the lead and the case's corner |
| `vgacorne/display.py` | the compact case's display: both displays' dimensions, its board's outline, the window and the cable's turn |
| `vgacorne/maze.py` | the router for the clip-in modules' and the displays' boards |
| `vgacorne/customlib.py` | AT32F405RCT7 symbol; HE switch, M2 standoff, pigtail-pad, display-pin, lead-pad and 14-pin FPC footprints |
| `vgacorne/checks.py` | the `check` step |
| `vgacorne/fab.py` | the `fab` step and its LCSC part numbers |
| `vgacorne/panel.py` | the modules' assembly panel |
| `route.py` | Freerouting autorouting: plane fan-out, signals, ground, stitching vias |

Common changes:
- **Different trackpad:** set `MODEL` in `trackpad.py` and regenerate the firmware only.
  Boards and case stay as they are.
- **Different sensor:** edit `SENSOR` in `circuits.py`, then regenerate
  schematics/PCBs (`--force`) and firmware. Options: `docs/sensors.md`.
- **Move a key or standoff:** edit `geometry.py`, then regenerate the PCBs and
  mechanical files.
