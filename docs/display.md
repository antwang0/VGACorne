# Display (compact right case, QMK)

A small upright display beside Y, H and N, in the [compact right case](mechanical.md#compact-right-case-no-trackpad).
It hangs on the connector that case leaves free, the trackpad's J5, so the main board
stays as it is. You can add it later: only the frame differs.

![The display in the compact right case, rendered](img/render-display.jpg)

**Nothing here has been built yet.** The boards pass their checks, the firmware draws on simulated displays, and the
parts fit on paper. Try it in a printed case before you order an aluminium frame for it.

## What it shows

![What the firmware draws, on the nice!view (top) and on the OLED (bottom)](img/display-screens.png)

- **Layer and profile**, always, and `CAPS` while Caps Lock is on.
- **A key's travel:** the bar is 4 mm deep, the line is where that key presses, and the numbers say
  that depth and rapid trigger's step (`RT`), in mm. It is the last key you pressed, or the one picked with
  [`HE_KEY`](../firmware/README.md#profiles-and-per-key-settings). While you tune, the bar fills
  as you press.
- **What is wrong, in words**, in place of the bar: the left half and why it is missing, a key with a problem, or
  hands off while it calibrates. It says what the [status LED](../firmware/README.md#status-led) blinks, and that one
  has no window.

It is blank while the computer sleeps.

## Which display

| | [nice!view](https://nicekeyboards.com/nice-view/) | 0.91" OLED module |
|---|---|---|
| Looks | dark on silver, like paper: it needs light on it | lit, white on black |
| Dots | 160 × 68, 25 × 11 mm | 128 × 32, 22 × 6 mm |
| On for | always | a minute after the last key: its dots fade with use |
| Current | about 10 µA | up to 29 mA |
| Price, December 2026 | about $20 | about $2.30 |

**The nice!view** is the one to get: it has two and a half times the dots, is always on, and doesn't wear out. The OLED is the cheap
way to try the idea, or the one for a dark room. The board takes either, in its own row of
holes, and the firmware finds out which. It can't have both, and there is no room for a trackpad besides.

## What to order

| Item | Qty | Notes |
|---|---|---|
| Display board, `fab/vgacorne-display/` | 1 | 2-layer, **1.6 mm**, parts on one side |
| nice!view, **or** a 0.91" 128 × 32 OLED module with an SSD1306 | 1 | The OLED: 38 × 12 mm, four pins in the order **GND VCC SCL SDA**, address 0x3C. The case is drawn for HS91L02W2C01, [LCSC C5248081](https://www.lcsc.com/product-detail/C5248081.html). Others look the same, but check the order |
| Pin header, 2.54 mm, 5 pins (4 for the OLED) | 1 | usually comes with the display |
| FFC, 6 pins, 0.5 mm, **30 mm**, contacts on **opposite sides** (type B) | 1 | J5 to J1. With the other type nothing connects, and nothing breaks |
| M2.5 × 5 button-head screws (ISO 7380) | 2 | board to tray |
| M2.5 × 4.0 heat-set inserts | 2 | printed case only, the same as the frame's |
| Clear pane, **15.3 × 30.3 × 1.0 mm**, corners r 1.4 | 1 | cast acrylic, laser-cut. Plus clear glue, or clear double-sided tape 0.1 mm thick and 1.5 mm wide |
| Frame, `case-right-compact-frame-display` | 1 | in place of `case-right-compact-frame`. The tray, `case-right-compact-tray`, is the same with and without a display |

## Building it

1. **Before you solder,** lay the display on the board, glass up and pins to the front. The names beside its pins must match
   the board's: `MOSI` at the left for the nice!view (back row), `SDA` at the left for the OLED (front
   row). Whatever is on its back must fall into the board's opening, 11.2 mm wide. The nice!view's drawing doesn't show how
   far its parts spread, so look.
2. **Solder it on:** push the header's short ends through from below, so that its plastic is under the board and the display lies
   flat on top. Solder every pin to the board and to the display, then cut them off, above and below.
3. **Check with a meter,** before you plug it in: no short between `VCC` and `GND`, and about 4.7 kΩ between
   `CS` (the right-hand hole of the back row) and `GND`.
4. **Screw it in** once the right half is in its tray, before the frame goes on. Push the cable into J5, bare side
   down, and close the latch. Lay the board over it, bend the cable up and back and push the
   other end into J1, bare side down again. Its turn sits in the tray's pocket. Then the two screws.
5. **Plug in USB.** The display should come up in about three seconds.
6. **Fit the frame,** and only then the pane: blow the dust out first. It ends flush with the case.

The frame comes off again without unplugging anything.

**Printed frame:** the top lies on the print bed, so the ledge under the pane needs supports, 1.1 mm high. The pane hides
what they leave behind, but not on the bevel round the picture: clean that up.

**Aluminium frame:** the drawing has the recess, the window and its bevel on the layer `DISPLAY`. Ask for a
quote with and without: it adds a hollow from below, and a recess and the window from above.

## If it stays dark

| | |
|---|---|
| Nothing at all | is the cable type B, bare side down at both ends, and both latches closed? 3.3 V at `VCC`? |
| Works on the bench, then goes blank | the OLED goes dark a minute after the last key, and either one does while the computer sleeps |
| OLED not found | its address must be 0x3C. Some modules are 0x3D: `OLED_ADDRESS` in `display.c` |
| Mirrored or upside down | the dots' order is from the makers' data sheets and hasn't been seen on glass. In `display.c`: for the OLED, `0xA0` and `0xC8` in `oled_start()` (`0xA1` and `0xC0` turn the picture round); for the nice!view, `sharp_piece()` |

## In the firmware

`display.c` drives either one from the trackpad's thread, `screen.c` draws the picture. The
trackpad's three wires do another job for each display:

| Wire | OLED | nice!view |
|---|---|---|
| SCL (PB6) | I2C clock | clock |
| SDA (PB7) | I2C data | data |
| RDY (PB8) | held low | select, high while it is being written to |

- **Telling them apart:** a resistor on the board holds RDY low, which says that a display is there. If nothing answers at the
  OLED's address for two looks, a second apart, it is the nice!view, which can't answer.
- **Cost to the keys:** the OLED is written by DMA, beside the key scan. No SPI unit reaches the pins, so the nice!view's
  bits are moved by hand: one line takes 0.2 ms, during which the scan waits. Only lines that changed are sent. A new layer is
  on the display in about 0.15 s, and an unchanging picture costs 25 µs every 16 ms.
- **Burn-in:** Sharp wants the nice!view's polarity switched about 60 times a second, or the picture
  stays in the glass. The firmware does so for as long as the board has power, asleep or not.
- **libhmk** doesn't drive it.

To change it:

| Setting | Where | |
|---|---|---|
| `DISPLAY_OFF_MS` | `config.h` | 60000: when the OLED goes dark after the last key |
| `display_layer_name_user()` | `keymap.c` | the layers' names, up to six letters (the OLED has room for five). Without one it says `L4` |
| the picture | `screen.c` | `./run.sh screens <file.png>` in `firmware/qmk/tests` draws it without a keyboard |

## Changing the design

| | |
|---|---|
| `hardware/vgacorne/display.py` | both displays' dimensions, the board's outline, the window and the cable, and `problems()`, which checks them against each other |
| `hardware/vgacorne/circuits.py`, `pcb.py` | `display`, `build_display`: the board, placed and routed by `generate.py pcbs` |
| `hardware/vgacorne/case3d.py` | the frame with the window, the tray's pocket and threads, and the fit check with either display in place |

Another display needs a `Module` in `display.py`, a row of holes on the board and a driver in `display.c`.
