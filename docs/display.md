# Displays (QMK)

A small display in the right half that shows the layer, a key's travel and what is wrong. There are two designs, one for each right case:

| | [Behind the trackpad](#behind-the-trackpad) | [In the compact case](#in-the-compact-case) |
|---|---|---|
| Case | the full one, with its trackpad or [clip-in module](modules.md) | the [compact one](mechanical.md#compact-right-case-no-trackpad), without either |
| Display | 1.09" OLED, 128 × 64, lying down | nice!view or 0.91" OLED, upright |
| Joins the main board at | the expansion pads: a cable soldered on | J5, the trackpad's connector |

![The display behind the trackpad, rendered](img/render-display-corner.jpg)

**Nothing here has been built yet.** The boards pass their checks, the firmware draws on simulated displays, and the
parts fit on paper. Try yours in a printed case before you order an aluminium frame for it.

Either way the main board stays as it is, and the tray is the same with and without a display: only the frame differs.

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
and every pad and clip-in module fits as before.

### What to order (trackpad)

| Item | Qty | Notes |
|---|---|---|
| Longtech **LGO64128B-109**, a bare 1.09" OLED, 14 × 32 mm with a 16-pin tail | 1 | [the maker's page](https://longtech-display.com/product/1-09%E2%80%B3-64x128-monochrome-oled-display-lgo64128b-109/). **Buy this first:** see below |
| Display board, `fab/vgacorne-display-corner/` | 1 | 2-layer, **1.6 mm**, all parts on the underside. Have it assembled, or solder it with a fine tip: the finest pitch is 0.5 mm |
| Lead, 4-pin JST-SH plug to bare wires, **100 mm** | 1 | sold for "Qwiic" and "STEMMA QT" sensors |
| Double-sided **foam tape, 1.0 mm** thick | 30 × 12 mm | holds the panel on the board. It has to be 1.0: it sets the height under the window |
| M2.5 × 5 button-head screws (ISO 7380) | 2 | board to tray |
| M2.5 × 4.0 heat-set inserts | 2 | printed case only, the same as the frame's |
| Clear pane, **30.7 × 13.6 × 1.0 mm**, corners r 1.4 | 1 | cast acrylic, laser-cut. Plus clear glue: the rim it sits on is only 0.6 mm wide along the front and back, 1.8 mm at the ends |
| Frame, `case-right-frame-display` | 1 | in place of `case-right-frame` |

**The panel is the uncertain part.** Longtech is the only maker found whose version speaks I2C, the trackpad's two-wire bus, which is all
that is free. It shows no price, and no shop was found that sells single pieces (December 2026): ask for a sample, and for the
data sheet that goes with it. Two things look the same and don't work:

- **[BuyDisplay's ER-OLED1.09-2W](https://www.buydisplay.com/white-1-09-inch-graphic-oled-display-screen-128x64-ssd1312-controller)** and similar
  panels, about $2: SPI only, with another pin order.
- **Ready-made boards with four pins**, about $2.30: these do speak I2C, but they don't state their size, and this corner has 0.4 mm to
  spare round the bare panel.

### Building it (trackpad)

If you think you might want this one day, **solder the lead on when you build the keyboard** (step 3): later you'd have to take the right half
out of its tray for it.

1. **Panel to board.** Lay the board parts up and push the panel's tail into J2, its bare contacts towards the board, then
   close the latch. Turn the board over and fold the panel round onto it, glass up. Stick it down with the foam tape, its back edge and its end
   without the tail flush with the board's edges. The tail makes one loose turn at the other end: don't crease it.
2. **Check with a meter:** no short between `3V3` and `GND` at J1. The names of its four pins are on the board.
3. **Lead to main board.** Solder the bare ends to the four expansion pads on the main board's underside, by their names: `GND` black,
   `3V3` red, `SDA` blue, `SCL` yellow. Check the colours against the plug, pin 1 to 4, because some sellers mix them up.
   Leave the wires flat, pointing to the trackpad's side.
4. **Try it on the bench.** Plug the lead into J1 and connect USB. The display should come up within two seconds.
5. **Into the tray.** Unplug the lead. Lower the right half in with it lying in the trough that runs from the
   pads to the corner, and plug it in again. Lay what is left over in the pocket under the display's board. Then the two screws.
6. **Fit the frame,** and only then the pane: blow the dust out first. It ends flush with the case. Then the trackpad, as always.

The frame comes off again without unplugging anything but the trackpad.

### If it stays dark (trackpad)

| | |
|---|---|
| Nothing at all | 3.3 V between `3V3` and `GND` at J1? `SDA` and `SCL` the right way round? Is the tail in J2 as far as it goes, contacts towards the board? With the console on, `HE_DBG` prints a line for the display once it is found |
| Found, but dark | about 7.5 V across C4? The panel makes it itself, only while it is lit |
| The trackpad stopped working too | something holds the bus down. Unplug the lead: the pad should be back within a second |
| Goes dark after a while | a minute after the last key, or while the computer sleeps: that is meant |
| Mirrored or upside down | which way up it is can't be told from the maker's drawings. Set `CORNER_COLUMNS` and `CORNER_LINES` in `config.h`; `display.c` says which does what |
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

`display.c` drives whichever is there from the trackpad's thread, `screen.c` draws the picture.

**Behind the trackpad,** the OLED shares the I2C bus with whatever is in the bay: the trackpad is at 0x74, the OLED at 0x3D.

- **Taking turns:** the pad has data every 10 ms or so and is read at once. The thread then lets it rest for 5 ms, and sends the display a piece of the
  picture in that time: 16 columns, 3 ms. So the pad doesn't lose a reading, and a new layer still shows within 0.05 s.
- **With the trackball,** which uses the two wires in its own way, the pins go to the I2C driver for each piece and back again.
  The test listens in on the ball's traffic as the OLED would: none of it looks like the OLED's address.
- **Coming and going:** the thread looks for the display once a second until it is there. If it stops answering, the trackpad works on.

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
| `hardware/vgacorne/circuits.py`, `pcb.py` | `display_corner` and `display`: the boards, placed and routed by `generate.py pcbs` |
| `hardware/vgacorne/case3d.py` | the frames with a window, the trays' pockets and threads, and the fit check with each display in place |

Another display in the compact case needs a `Module` in `display.py`, a row of holes on the board and a driver in `display.c`. Behind the trackpad it needs a
`Panel` in `corner.py`, its pins in `NETS`, and I2C: anything else would need more wires than are free.
