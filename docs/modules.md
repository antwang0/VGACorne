# Clip-in modules (right half, QMK)

The trackpad's bay can take a module instead of a taped-in pad: one of two trackballs, a
trackpad or a blank cover. It clips in and out by hand, also while the keyboard
runs. The case and the main board stay as they are, so you can add
this later, or never. The [compact right case](mechanical.md#compact-right-case-no-trackpad) has no bay
and takes none of this.

![The 19 mm trackball module in the right half, rendered](img/render-bay-19.jpg)

**Nothing here has been built yet.** Print the case and a blank module, and try
the clip before you order an aluminium case for it.

| Module | Parts | In the firmware |
|---|---|---|
| **Trackball**, 19 mm: the low one | body, deck and ring to print; contact board; sensor board | found by itself |
| **Trackball**, 25 mm ([picture](img/render-bay.jpg)) | the same boards, other printed parts | found by itself |
| **Trackpad**, Azoteq TPS65 | body and deck to print; contact board | found by itself |
| **Blank cover** | body and deck to print | nothing to find |

One keyboard needs one **dock board**, which stays in the case. Other
things can go in too, if they are 3.3 V, talk over I2C and fit: the contact board has a
6-pin socket with power, I2C and one more line. They need firmware of their own.

## 19 or 25 mm?

| | 19 mm | 25 mm |
|---|---|---|
| Ball's top over the deck | **11 mm** | 17 mm |
| over the keycaps | 2 mm | 8 mm |
| What the finger gets | a cap 17 mm wide, 5 mm high | 23 mm wide, 7.5 mm high |
| Pointer for one stroke right across it, at 800 CPI | about 670 pixels | about 910 |
| Ball | sold for keyboards in Japan; elsewhere a plain 3/4" plastic ball | sold as a trackball |

Take the 19 mm one if the hand should stay near the keys, and the 25 mm one for longer, finer
strokes. Both use the same boards, sensor and bearings: to change over later,
print the other body, deck and ring.

## How it holds

- **Hinge:** two hooks on the module's outer side go under the frame's edge.
- **Latch:** a springy tongue at the front, near the keys, snaps under the same
  edge. To open it, put a fingernail in the deck's notch and lift. It should take about
  10 N, the weight of a litre bottle; how stiff your print is decides.
- **Contacts:** six spring pins on the dock press on gold pads under the
  module. It swings down on its outer side, so ground touches first and the supply last.
  They are light ones, 20 g each: together they push up with about 1.6 N at the latch, which holds
  2.7 N even if its slope is slippery. The common 100 g pins would lift the module, so don't swap them in.
- **Nothing covers the pins** while no module is in. A 0.1 A resettable fuse on
  the dock keeps a paper clip from pulling the keyboard's 3.3 V down. Keep
  the blank cover in when you use neither pad nor ball.

The deck lies 0.15 mm below the case's top, on the ledge that a
taped cover would use.

## What to order

| Item | Qty | Notes |
|---|---|---|
| Dock board, `fab/vgacorne-bay-dock/` | 1 | 2-layer, **1.2 mm**, parts on one side. The spring pins are [LCSC C5157363](https://www.lcsc.com/product-detail/C5157363.html), Xinyangze YZP0315-20073-02: 919 in stock on 2026-12-23 |
| Contact board, `fab/vgacorne-bay-contacts/` | 1 per module, none for the blank | 2-layer, 1.6 mm, **ENIG**: the pins press on its bare pads. Fit J2 for a trackpad, J3 for a trackball, or both |
| Sensor board, `fab/vgacorne-bay-ball/` | 1 per trackball | 2-layer, **1.6 mm**: the lens's distance depends on it |
| Sensor PixArt PMW3610DM-SUDU **with its LM18-LSI lens** | 1 | [LCSC C42442560](https://www.lcsc.com/product-detail/C42442560.html), about $1.70 but none in stock on 2026-12-23, and without the lens. Other shops sell the two together |
| Ball, 19 or 19.05 mm (3/4"), **or** 25.0 mm | 1 | opaque, and matt or speckled: the sensor has to see its surface. For 19 mm: [dyed ones made for trackballs](https://booth.pm/ja/items/7667439) (¥1,200–1,500), [beekeeb](https://shop.beekeeb.jp/products/19mm-trackball) (¥1,480), or white POM bearing balls such as [McMaster 9614K25](https://www.mcmaster.com/acetal-balls) (ten, ±0.025 mm). [Another keyboard](https://github.com/konstantindenerz/k0d3ball35) runs a POM ball on this sensor; a plain white one may need dulling with fine sandpaper |
| Zirconia (ZrO₂) balls, 2.5 mm | 3 | the ball rolls on them |
| FFC, 6 pins, 0.5 mm, **40 mm**, contacts on the **same side** (type A) | 1 | J5 to the dock |
| FFC, 6 pins, 0.5 mm, **40 mm**, contacts on **opposite sides** (type B) | 1 per trackpad module | contact board to the TPS65 |
| JST-SH cable, 6 pins, 100 mm, wired 1:1, a plug at both ends | 1 per trackball | contact board to sensor board |
| M2 screws, head up to Ø3.8 × 1.4 mm (ISO 7380) | 2 × 5 mm per contact board, 2 × 6 mm per sensor board | they cut their own thread in the print |
| Double-sided tape, 0.5 mm foam and 0.2 mm | | dock to case; deck to body |

`hardware/mechanical/modules/` has the printed parts as STL and STEP. Print the bodies
the way up they are drawn and the decks and the ring face down, all without
supports, in PETG or ABS: PLA lets the latch go slack in a warm place.

## Building it

**Dock**
1. Take the frame off and the trackpad foam out. Try the board in the tray's hollow first: its place
   is the corner nearest the keys, against the walls.
2. Push the 40 mm type A cable into J1 with its bare side down, and the other end into J5, also bare
   side down. It runs straight through the slot in the tray's wall.
3. With USB unplugged, check with a meter: GND on the dock to the case's ground, +3V3 to J5's
   pin 4, and no short between the two.
4. Stick it down with the foam tape and put the frame back. Plug in USB: 3.3 V between
   the first and the last pin.

**Trackball**
1. Clean the three holes in the cup with a 2.5 mm drill, by hand, and press the
   zirconia balls in. Drop the ball in: it should turn freely and rest on all three.
2. Solder the sensor on the board's side with the connector, and put the lens in from the
   other. Peel off the sensor's film.
3. Screw the sensor board to its two seats, lens towards the ball. The lens should sit
   **2.4 ± 0.2 mm** from the ball. The seats are 0.3 mm short, for paper: start with three
   sheets of ordinary paper under each screw.
4. Screw the contact board on its shelf and join the two boards with the
   JST-SH cable, along the front wall.
5. Tape the deck on: it goes over the cup's lugs. With the ball in, put the ring over the cup with its lugs
   in the gaps, push it down and turn it.
6. Clip it in. The pointer should follow the ball within two seconds. With `HE_DBG` on, the console
   shows `surface quality` and `shutter`. Try one sheet of paper more or less and keep what
   gives the highest quality.
7. If the pointer goes the wrong way, set `TRACKBALL_SWAP_XY`, `TRACKBALL_INVERT_X` or
   `TRACKBALL_INVERT_Y` in `config.h`: PixArt's public sheet doesn't say which way the sensor counts.

**Trackpad**
1. Test the bare TPS65 on its cable first ([how](bring-up.md#trackpad-optional-qmk)).
2. Glue it under the deck, centred, as under the taped cover.
3. Look at the back of the module: the body holds it by a rim 3 mm wide, which has to be free of parts.
4. Tape the body to that rim, contact board already in it and the type B cable in both connectors.

## The trackball's sensor

- **It looks up at the ball at 45°** (40° at the 19 mm one), from the side away from the keys. A sensor doesn't
  see a ball turn about its own line of sight. From the side, it would hardly notice a push
  forwards. Right underneath is best but takes 10 mm more than there is.
- **So the ball is high:** the sensor's lowest corner is 0.3 mm above the tray's floor. A 25 mm ball's top
  ends up 36 mm above the case's underside, a 19 mm one's 30 mm. The flatter angle of the small one saves
  1 mm of that. Flatter still would be lower, but then the pointer drifts more when the finger is off centre.
- **Forwards is scaled up** by 15 % in the firmware, to match sideways
  (`TRACKBALL_FORWARD`). The figure assumes the finger rests 15° off the top, towards the keys.
  The firmware can't tell the two balls apart. The 19 mm one would want 22 %: left as it is, forwards is
  6 % slow, which you can set right in `config.h`.
- **No scroll and no buttons:** buttons are on the left half's mouse column, scrolling on its knob.

## In the firmware

`trackpad_thread.c` looks once a second while nothing is there, first for the trackpad on
I2C, then for the ball. `pmw3610.c` talks to the sensor over the same three wires:

| Wire | Trackpad | Trackball |
|---|---|---|
| SCL (PB6) | I2C clock | SPI clock |
| SDA (PB7) | I2C data | SPI data, both ways |
| RDY (PB8) | the pad raises it when it has data | the sensor's select line, low while the MCU talks to it |

- **Telling them apart:** a trackpad always drives RDY, high or low. The trackball's board only
  pulls it up, weakly, and the firmware tests for that before it sends the sensor anything.
  It never drives RDY high, so a trackpad and the MCU can't work against each other.
- **Swapping while it runs:** a trackball is missed at the next reading, a trackpad after ten
  failed ones. The next module is found within about two seconds.
- **Which trackpad** is still decided when you build the firmware (`MODEL` in `trackpad.py`).
  With the TPS65's, either module works. Without a reply the Cirque driver can't always tell that
  its pad is missing, so plug USB in again after a swap there.
- **Speed:** a reading takes about 0.15 ms every 4 ms, during which the key scan waits.
- **Typing:** the rule for the trackpad holds for the ball too. Movement that starts within 200 ms of
  an ordinary key press is ignored until the ball has rested for 150 ms.

Settings, all in `config.h`:

| Setting | Default | |
|---|---|---|
| `TRACKBALL_CPI` | 800 | 200 to 3200, in steps of 200. The pointer moves as far per mm of finger with either ball; try 1000 if the small one needs too many strokes |
| `TRACKBALL_FORWARD` | 115 | percent, forwards and back; 122 for the 19 mm ball |
| `TRACKBALL_SWAP_XY`, `_INVERT_X`, `_INVERT_Y` | off | which way it counts |
| `TRACKBALL_REST_MS` | 4 | between two readings |

## Changing the design

| | |
|---|---|
| `hardware/vgacorne/modules.py` | every dimension (`BALL` and `BALL_19` are the trackballs), and `problems()`, which checks them against each other |
| `hardware/vgacorne/module3d.py` | the printed parts, and the fit check: each module in the case and swung out on its hooks, and a trackball's parts put together from above |
| `hardware/vgacorne/circuits.py` | `bay_dock`, `bay_contacts`, `bay_ball` |
| `hardware/vgacorne/pcb.py`, `maze.py` | the three boards, placed and routed by `generate.py pcbs` |

A new module needs an entry in `MODULES`; one with something else inside
needs a body of its own in `module3d.py`.

**Not settled:** the lens's height over its board. The sensor's data sheet gives the cut-out, the pins and
the lens's distance to the ball, and those match; the height would be on a drawing of the lens, which isn't published anywhere we looked.
The ball seats are 0.3 mm short so that paper shims can set it. Measure the lens before you print the body.
