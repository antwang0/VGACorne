# Displays (QMK)

A small display in the right half that shows the layer, a key's travel and what is wrong. There are two designs, one for each right case:

| | [Behind the trackpad](#behind-the-trackpad) | [In the compact case](#in-the-compact-case) |
|---|---|---|
| Case | the full one, with its trackpad or [clip-in module](modules.md) | the [compact one](mechanical.md#compact-right-case-no-trackpad), without either |
| Display | 1.09" OLED, 128 × 64, lying down | nice!view or 0.91" OLED, upright |
| Joins the keyboard at | six pads on the processor module: a lead soldered on | J5, the trackpad's connector |

![The display behind the trackpad, rendered](img/render-display-corner.jpg)

**Nothing here has been built yet.** The boards pass their checks, the firmware draws on simulated displays, and the
parts fit on paper. Try yours in a printed case before you order an aluminium frame for it.

Either way the main board stays as it is, and the tray is the same with and without a display: only the frame differs. Both need QMK,
so the [STM32F446 module](architecture.md#mcu-modules): the AT32 one has no pads for a display.

## What it shows

![What the firmware draws behind the trackpad](img/display-corner-screens.png)

![What it draws in the compact case, on the nice!view (top) and on the 0.91" OLED (bottom)](img/display-screens.png)

- **Layer and profile**, always, and `CAPS` while Caps Lock is on.
- **A key's travel:** the bar is 4 mm of travel, the line is where that key presses, and the numbers say
  that depth and rapid trigger's step (`RT`, or white on the lying display), in mm. It is the last key you pressed, or the one picked with
  [`HE_KEY`](../firmware/README.md#profiles-and-per-key-settings). While you tune, the bar fills
  as you press.
- **What is wrong, in words**, in place of the bar: the left half and why it is missing, a key with a problem, or
  hands off while it calibrates. It says what the [status LED](../firmware/README.md#status-led) blinks, and that one
  has no window.

It is blank while the computer sleeps. The OLEDs also go dark a minute after the last key, because their dots fade with use.

## Behind the trackpad

The display lies across the corner behind the trackpad, centred on it, 26 × 11 mm. The trackpad keeps its own connector and cable,
and every pad and clip-in module fits as before. You can add the display later: only the trackpad and the frame have to come off.

### What to order (trackpad)

| Item | Qty | Notes |
|---|---|---|
| BuyDisplay **ER-OLED1.09-2W**, a bare 1.09" OLED, 14 × 32 mm with a 14-pin tail | 1 | [its page](https://www.buydisplay.com/white-1-09-inch-graphic-oled-display-screen-128x64-ssd1312-controller): $2.18, in stock (December 2026). A spare costs little |
| Display board, `fab/vgacorne-display-corner/` | 1 | 2-layer, **1.6 mm**, all parts on the underside. Have it assembled, or solder it with a fine tip: the finest pitch is 0.5 mm |
| Processor module, `fab/vgacorne-module-f446/` | – | the keyboard's own, **from files of 24 December 2026 or later**: it has six pads in a column, marked `OLED` |
| Lead, **6-pin JST-SH** plug (1.0 mm) to bare wires, **100 mm** | 1 | 28 AWG or thinner, on one end only. The way is 67 mm, so don't shorten it before it is laid |
| Double-sided **foam tape, 1.0 mm** thick | 30 × 12 mm | holds the panel on the board. It has to be 1.0: it sets the height under the window |
| M2.5 × 5 button-head screws (ISO 7380) | 2 | board to tray |
| M2.5 × 4.0 heat-set inserts | 2 | printed case only, the same as the frame's |
| Clear pane, **30.7 × 13.6 × 1.0 mm**, corners r 1.4 | 1 | cast acrylic, laser-cut. Plus clear glue: the rim it sits on is only 0.6 mm wide along the front and back, 1.8 mm at the ends |
| Frame, `case-right-frame-display` | 1 | in place of `case-right-frame` |

**Look-alikes.** The panel is sold under other names too, but the case leaves only 0.4 mm round this one, and its pin order is the board's:

- Others have 15 or 16 pins, or another order.
- Ready-made boards with four or seven pins are too big.
- The same shop's ER-OLED1.09-1 has another chip (CH1115), which this firmware doesn't drive.

### Building it (trackpad)

The names of the lead's wires are printed on the display board, beside J1. Its other end goes to the processor module in the same order:

| J1, and pad on the module | Name | Pin of the F446 |
|---|---|---|
| 1, at the back | `SDI` | PB15 |
| 2 | `DC` | PB14 |
| 3 | `SCK` | PB13 |
| 4 | `CS` | PB12 |
| 5 | `3V3` | |
| 6, at the front | `GND` | |

![The bare processor module from above: the six pads are at its front right corner, 1 at the back](img/module_f446-display-pads.png)

1. **Panel to board.** Lay the board parts up and push the panel's tail into J2, its bare contacts towards the board, then
   close the latch. Turn the board over and fold the panel round onto it, glass up. Stick it down with the foam tape, its back edge and its end
   without the tail flush with the board's edges. The tail makes one loose turn at the other end: don't crease it.
2. **Check with a meter:** no short between `3V3` and `GND` at J1.
3. **Lead to module.** The pads are on top of the module, at its front right corner, `1` at the back. With the trackpad and the frame off you can reach them
   from above. Go by the plug's pins, not by the colours: sellers don't agree on those. Plug the lead into J1 and measure from
   each bare end to the board. Tin the wires, cut the bare part to 1.5 mm, and lay each on its pad from the processor's side.
4. **Try it on the bench.** Measure once more between `3V3` and `GND` before you connect USB. The display should come up within two seconds.
5. **Lay the lead.** Unplug it at J1. From the pads it goes to the back at the right of the processor, along the module's back edge to the left,
   down past the main board's edge and through the tray's trough into the corner. Tape it down on the module, no more than two wires on
   top of each other: the frame and the trackpad sit close above it. Plug it in again, and fold what is left over into the pocket under the display's board. Then the two screws.
6. **Fit the frame,** and only then the pane: blow the dust out first. It ends flush with the case. Then the trackpad, as always.

The frame comes off again without unplugging anything but the trackpad.

### If it stays dark (trackpad)

| | |
|---|---|
| Nothing at all | 3.3 V between `3V3` and `GND` at J1? Are the wires in the right order at both ends? About 4.7 kΩ between `DC` and `GND` with the keyboard off? That resistor tells the firmware that a display is there; with the console on, `HE_DBG` prints a line once it is found |
| Found, but dark | Is the tail in J2 as far as it goes, contacts towards the board? About 7.5 V across C4? The panel makes it itself, only while it is lit. The firmware can't tell: the panel never answers |
| Snow, or a shifted picture | a bad joint at `SCK` or `SDI`. It is put right within four seconds if it was only a disturbance |
| Goes dark after a while | a minute after the last key, or while the computer sleeps: that is meant |
| Mirrored or upside down | the shop's example and its drawing disagree about the lines; the firmware goes by the example. Set `CORNER_LINES` to 0xC8 in `config.h`, or `CORNER_COLUMNS` to 0xA0: `corner.c` says which does what |
| Too bright or too dim | `CORNER_CONTRAST`, 0x60 of 0xFF. Dimmer lasts longer |

## In the compact case

A small upright display beside Y, H and N, in the [compact right case](mechanical.md#compact-right-case-no-trackpad).
It hangs on the connector that case leaves free, the trackpad's J5. You can add it later.

![The display in the compact right case, rendered](img/render-display.jpg)

### Which display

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

### What to order (compact)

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

### Building it (compact)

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

### If it stays dark (compact)

| | |
|---|---|
| Nothing at all | is the cable type B, bare side down at both ends, and both latches closed? 3.3 V at `VCC`? |
| Works on the bench, then goes blank | the OLED goes dark a minute after the last key, and either one does while the computer sleeps |
| OLED not found | its address must be 0x3C. Some modules are 0x3D: `OLED_ADDRESS` in `display.c` |
| Mirrored or upside down | the dots' order is from the makers' data sheets and hasn't been seen on glass. In `display.c`: for the OLED, `0xA0` and `0xC8` in `oled_start()` (`0xA1` and `0xC0` turn the picture round); for the nice!view, `sharp_piece()` |

## The frame with a window

**Printed frame:** the top lies on the print bed, so the ledge under the pane needs supports, 1.1 mm high. The pane hides
what they leave behind, but not on the bevel round the picture: clean that up. Behind the trackpad the rim along the front and
back is thin, 1.2 mm with the bevel, so go gently.

**Aluminium frame:** the drawing has the recess, the window and its bevel on the layer `DISPLAY`. Ask for a
quote with and without: it adds a hollow from below, and a recess and the window from above.

## In the firmware

`screen.c` draws the picture. `corner.c` sends it to the display behind the trackpad, `display.c` to the one in the compact case, from the trackpad's thread.

**Behind the trackpad,** the OLED has a port of its own, SPI2 at 5.6 MHz, and a thread of its own. The trackpad doesn't notice it.

- **Finding it:** the panel can't answer, so its board has a resistor from D/C to ground, stronger than the processor's pull-up. The
  thread looks once a second. Without a display that is all it does.
- **In small pieces:** 16 columns at a time by DMA, beside the key scan, 0.2 ms each with 2 ms of rest. A new layer shows within
  about 20 ms.
- **Putting itself right:** the settings and the whole picture are sent again every four seconds or so, even if nothing changes, because
  a disturbance on the wires would otherwise stay in the picture.

**In the compact case,** the trackpad's three wires do another job for each display:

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
- **libhmk** doesn't drive any of them.

To change it:

| Setting | Where | |
|---|---|---|
| `DISPLAY_OFF_MS` | `config.h` | 60000: when an OLED goes dark after the last key |
| `display_layer_name_user()` | `keymap.c` | the layers' names, up to six letters (the 0.91" OLED has room for five). Without one it says `L4` |
| the picture | `screen.c` | `./run.sh screens <file.png>` in `firmware/qmk/tests` draws it without a keyboard, and with `lying` after the file's name the one behind the trackpad |

## Changing the design

| | |
|---|---|
| `hardware/vgacorne/corner.py` | behind the trackpad: the panel's dimensions and pins, the board's outline, the window, the case's corner, and `problems()`, which checks them against each other |
| `hardware/vgacorne/display.py` | the same for the compact case's two displays |
| `hardware/vgacorne/circuits.py`, `pcb.py` | `display_corner` and `display`: the boards, placed and routed by `generate.py pcbs`. `module_f446` has the six pads |
| `hardware/vgacorne/case3d.py` | the frames with a window, the trays' pockets and threads, and the fit check with each display in place |

Another display in the compact case needs a `Module` in `display.py`, a row of holes on the board and a driver in `display.c`. Behind the trackpad it needs a
`Panel` in `corner.py`, its pins in `NETS`, and SPI with a clock, data, select and D/C: those are the wires there are.
