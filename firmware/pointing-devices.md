# Pointing devices: status and plans

Where the trackpad, the rotary encoder and the mouse-button keys stand in each
firmware, and the plans for what is missing. Nothing under *libhmk* here is
implemented yet. Checked against QMK master `b1aea255`
(September 2026) and libhmk `main` `ad426f0` (July 2026).

| | QMK, STM32F446 module (1 kHz) | libhmk, AT32F405 module (8 kHz) |
|---|---|---|
| Mouse-button keys (42, 43) | works | works (`MS_BTN1`/`MS_BTN2`) |
| Rotary encoder | works | not supported: [plan](#libhmk-rotary-encoder) |
| Trackpad | works, [in its own thread](#qmk-trackpad-in-its-own-thread) | not supported: [plan](#libhmk-trackpad) |
| Trackball module | works, [found by itself](../docs/modules.md#in-the-firmware); tested only on a simulated sensor | not supported |

The hardware is the same for both modules; every gap below is firmware.

## QMK: trackpad in its own thread

Implemented in `trackpad_thread.c` (2026-12-22, the typing rule 2026-12-23);
host-tested, not yet run on a real pad.

**Why.** QMK reads a trackpad from its main loop, which also runs our
hall-effect matrix scan, and waits until the bus is done. For the
`azoteq_iqs5xx` driver that is about 15 bytes, ~0.45 ms at 400 kHz, every 11 ms.
If the pad is addressed outside its communication window it holds the clock
low, and keys wait up to the driver's `AZOTEQ_IQS5XX_TIMEOUT_MS`, 10 ms by default.

**How.** QMK runs on ChibiOS, whose I2C driver moves the bytes by DMA and
suspends only the thread that asked.
- **Any pad:** the thread puts itself in front of QMK's stock driver for the pad
  (`pointing_device_driver`), so `POINTING_DEVICE_DRIVER` in `rules.mk` stays as
  generated and the Cirque works the same way. From the Azoteq the thread
  fetches the readings itself, with QMK's own function for it, because the driver
  doesn't pass on how many fingers are down.
- **Data ready:** the thread sleeps until the pad's RDY line (PB8,
  `TRACKPAD_RDY_PIN`) goes high, then reads, so it addresses the pad inside its
  window. Linux's IQS5xx driver
  documents RDY as active-high ([binding](https://kernel.org/doc/Documentation/devicetree/bindings/input/touchscreen/iqs5xx.txt),
  [driver](https://sources.debian.org/src/linux/6.18.5-1/drivers/input/touchscreen/iqs5xx.c));
  we haven't seen it on our own pad yet.
  The Cirque's FFC has no such line wired, so it is read every 10 ms.
- **If that line fails:** after 20 ms without a sign it reads anyway, as QMK
  would, so the pad still works, only less smoothly. `HE_DBG` counts those reads
  as "without its data-ready line". QMK sets the pad to report every 10 ms, finger
  or not, so that count should stay near 0.
- **Main loop:** it collects the movement added up since last time, every
  millisecond, without touching the bus. What doesn't fit one USB report goes
  into the next.
- **Priority:** one above the main loop, which never sleeps for long. The
  thread rests 5 ms after each read, so not even a stuck RDY line can starve the
  keys.
- **Start-up:** the thread also does the pad's init, once a second until one
  answers, so booting doesn't wait for it and a pad may come later. QMK's init begins with a one-byte
  read that gives up after 1 ms, which only works while the pad is listening, so
  each try first waits up to 300 ms for the data-ready line. If no pad answers, it looks for the
  [trackball module](../docs/modules.md#in-the-firmware).
- **Time limits:** a transfer may take 300 ms (`AZOTEQ_IQS5XX_TIMEOUT_MS`; QMK's
  default is 10). The pad may hold the clock for longer than 10 ms while it starts
  up, and a transfer cut off half way leaves the bus stuck. Only this thread
  waits, asleep. What does hold up the keys is a bus that something keeps low:
  ChibiOS checks for that in a busy loop, which `mcuconf.h` cuts from 50 to 10 ms.
- **A pad that stops answering:** after ten refused reads in a row it counts as gone, and
  the thread looks again once a second, starting from the init. `HE_DBG` counts the refused reads as "unanswered".
- **Sleep:** the pad is left alone while the computer sleeps. It keeps its power (2–4
  mA), and a touch doesn't wake the computer.
- **Display:** the one [behind the trackpad](../docs/display.md#in-the-firmware) is on the same bus. This thread sends it a piece of
  the picture in the 5 ms rest after a reading, so the pad doesn't wait. If neither pad nor ball is there, the thread also
  looks for the compact case's display on the pad's connector, and draws on that.
- **Shared bus:** nothing outside this thread uses I2C. Another sensor on the expansion pads should be read from here too, in the
  same rests (`rest()` in `trackpad_thread.c`), or it needs locking. It also has to put up with the trackball and the
  nice!view, which use the bus's two wires for protocols of their own.

**Tap bug in QMK, worked around.** From reading the code (not confirmed on
hardware): `azoteq_iqs5xx_get_report()` starts from the previous report's
buttons, sets button 1 on a tap and never clears it, so a tap may leave the
left button held until a mouse-button key is pressed and released. It came in
with PR #26248 (June 2026); PR #26357, which described the risk, was closed
unmerged. The thread hands the driver an empty report each time, so a tap ends
with the next reading. The Cirque driver releases its buttons properly.

**Typing beside it.** The pad is a mouse to the computer, not a touchpad, so the
computer's own "ignore the touchpad while typing" doesn't apply, and it sits right
beside Y/H/N. The thread does it instead:
- **Rule:** a touch that starts within 200 ms (`TRACKPAD_TYPING_MS`) of an
  ordinary key press, before or after it, is ignored until it lifts, however long
  the hand stays there. A touch that began earlier carries on, so typing with one
  hand doesn't stop the other from pointing.
- **Ordinary keys** are letters, digits, symbols (shifted ones too), Enter, arrows
  and so on, and mod-taps or layer-taps when tapped. Modifiers, layer keys, mouse
  buttons, media keys, the knob and anything pressed with Ctrl, Alt or GUI aren't:
  those go with pointing.
- **Lifted** means no finger for 50 ms, because a tap is reported just after the
  finger has gone. The Cirque doesn't say whether it is touched, so there it is
  150 ms without movement: a palm that lies still that long and then moves
  counts as a new touch.
- **Taps:** `TP_TAP` turns them off altogether.

**To test on hardware:** RDY's level and rhythm, tap-to-click pressing and
releasing, two-finger scroll, whether 200 ms suits real typing, and key timing
with the pad busy ([bring-up](../docs/bring-up.md#trackpad-optional-qmk)).

## Alternatives to the TPS65

The Azoteq TPS65-201A-S is at its end of life. In December 2026 it could still be
bought ([Mouser](https://www.mouser.com/en/ProductDetail/Azoteq/TPS65-201A-S?qs=pfd5qewlna5Lh8O0E8DcUQ%3D%3D),
about $6 and a few dozen in stock; [Keycapsss](https://keycapsss.com/Azoteq-ProxSense-I2C-Touch-Sensor-Module-Capacitive-Trackpad/KC10195-65), €12), so
**one plus a spare now is still the simplest choice**. After that:

| Pad | Size | Fingers | To buy | QMK | On this board and case |
|---|---|---|---|---|---|
| **Cirque TM040040** (Gen2) | 40 mm round | one: move, tap, scroll round the rim | an older generation, still restocked: ~$10 at [Mouser](https://www.mouser.com/en/ProductDetail/Cirque/TM040040-2024-302?qs=wd5RIQLrsJgMzmw571gvDw%3D%3D) (67 in stock, more on order) | yes | fits: plates and cable adapter drawn (below) |
| **[GR-Trackpad65](https://github.com/geek-rabb1t/GR-Trackpad65)** | as the TPS65 | up to four | a kit to solder, made in small batches ([BOOTH](https://geek-rabb1t.booth.pm/items/6697559), ¥5,000 in 2025); or have the open design built, its IQS550 chip is [stocked](https://www.digikey.com.au/en/products/detail/azoteq-pty-ltd/IQS550-BL-QNR/7165003) | yes, same driver | drops in: same size and pinout |
| Azoteq TPS43 | 43 × 40 mm | several | ending too: [Mouser](https://www.mouser.fr/en/ProductDetail/Azoteq/TPS43-201A-S?qs=HXFqYaX1Q2z7cbVK%2F1FjpA%3D%3D) marks it end of life | yes | small enough; no plate drawn |
| Procyon | 57 × 80 or 42 × 50 mm | several | open design, build it yourself | only in its author's branch | the small one fits in outline (thickness not checked), the other is too big |
| Azoteq IQS9151 pads | large | several | development kits | no driver | too big |

**Recommendation: the round Cirque, unless Cirque will sell you a TM065049-2** (see *Which
Cirque* below). The round one is the only ready-made pad here that QMK supports
as it stands and that isn't marked end of life. What you give up is the size and two-finger gestures: right
click moves to the mouse column beside T, and scrolling to the rim or the knob.
The GR-Trackpad65 keeps both, but its chip comes blank. It needs settings written
with Azoteq's USB programmer and PC tool, and those for the TPS65 don't fit it.

**Neither has to be decided before ordering.** The case has a standard bay and the
board one connector, so either can go in later ([how the bay
works](../docs/mechanical.md#trackpad-right-half)). For the round Cirque:
- **Wiring:** a small board, `vgacorne-cirque-adapter`, joins J5's 6-pin cable to the
  Cirque's 12-pin one. It lies on the floor of the tray under the pad ([how it goes
  in](../docs/bring-up.md#round-cirque-instead)). It has just two connectors, so you can solder it yourself.
  - Without it: [Keycapsss's FFC adapter](https://keycapsss.com/GlidePoint-Cirque-Trackpad-TM040040-TM035035/KC10079-40-A),
    a 6-pin breakout board and four wires do the same: J5's 3 GND, 4 +3V3, 5 SCL and 6 SDA to the
    Cirque's 11, 12, 9 and 10.
- **Case:** two flat plates hold it flush, `trackpad-cirque40-plate` and `-back`
  in `hardware/mechanical/trackpad-plates/`.
- **Firmware:** set `MODEL = PADS["cirque40"]` in `hardware/vgacorne/trackpad.py`,
  run `generate.py firmware`, and build. Nothing else changes with it.

**Which Cirque.** [Cirque's list](https://www.cirque.com/glidepointspecification) has 33 entries (December
2026), 26 of them rectangular. This board needs I2C. Of those that have it:

| Pad | Size | Fingers | QMK | To buy |
|---|---|---|---|---|
| **TM040040**, Gen2 | 40 mm round | one | yes | Mouser |
| TM035035, TM023023, Gen2 | 35, 23 mm round | one | yes | Mouser, but smaller for no gain |
| **[TM065049-2](https://www.cirque.com/glidepoint-gen4-tm065049-2-trackpad)**, Gen4 | **65 × 49 mm, as the TPS65** | five; two-finger scroll done in the pad | no driver; the protocol is [published](https://static1.squarespace.com/static/53233e4be4b044fa7626c453/t/599de46a46c3c46d332081f5/1503519851619/GP-AN-130823_I2C_Gen4_Interface_DocVer135.pdf) and simple | ask Cirque |
| [TM5957](https://www.cirque.com/glidepoint-tm5957-trackpad), Gen2 and Gen3 | 65.8 × 49.8 mm | one | same chip family as the round Gen2 ones | ask Cirque |
| TM080048, TM5960 | 80 × 48 mm | five / one | as the two above | ask Cirque; needs a wider case |
| TM105065 | 105 × 65 mm | five | no | ask Cirque; too big |
| Gen6s round ones | 16 to 40 mm | not checked | no | ask Cirque |

The other rectangular ones speak only PS/2, USB, or SPI (TM050025), which this board doesn't wire up. That
includes the newer Gen6 TM065049, the same size with PS/2 and USB.

- **The rectangular ones aren't in shops.** Mouser has only the round ones; for the rest
  Cirque says to [contact them](https://www.cirque.com/how-to-buy), and some are built to order. We have no price and
  don't know whether they sell one or two.
- **TM065049-2 is the best match** if they do. To settle first:
  - *I2C version:* its product page and one datasheet title say USB or I2C, but Cirque's list and the
    [datasheet we could read](https://static1.squarespace.com/static/53233e4be4b044fa7626c453/t/5a022264085229249239140d/1510089317822/TM065049-2_Specification_USB_Ver1-1-2.pdf)
    only say USB (or PS/2).
  - *Mounting:* glued under the plain cover, like the TPS65. Its tall connector
    comes over the hollow in the tray, whichever way round it goes in. Order it
    without Cirque's own overlay, and ask whether it needs setting up for a
    1 mm cover: they say the settings depend on what lies on top.
  - *Wiring:* a 10-pin connector, so an adapter from J5. Its data-ready line is low when there is
    data, the opposite of the TPS65's.
  - *Firmware:* a small driver of our own: one 8-byte packet with buttons, movement
    and both scroll directions, at the same I2C address as the round ones.
- **TM5957:** fits the bay, under the plain cover. Its chip comes in two
  versions (Pinnacle 2.2 and AG 1.4) that put the readings in different registers. QMK reads
  the first; the second needs a small change. Which pad has which is a question for Cirque.
- **TM040040 version:** the one Mouser stocks is TM040040-2024-302: flat overlay, SPI until
  its R1 is removed. TM040040-2023-302 is the same pad set to I2C; we found no stock of it.
  A last digit of 3 instead of 2 is the curved overlay, which wouldn't sit flush.
- **How long:** we found no end-of-life notice for the Gen2 round ones, but Cirque files their
  [development kit](https://www.cirque.com/development-kits/) under "Legacy". Buy a spare of these too.

## libhmk: rotary encoder

libhmk only stores ADC samples for mux channels that are keys (`adc_values[key]`
in `src/hardware/<mcu>/analog.c`). The encoder's channel is 0 in the matrix, so
it is scanned and thrown away, and libhmk has no encoder code. Plan, about
60–100 lines:

1. In the ADC interrupt, keep the encoder channel's raw sample next to
   `adc_values`. The encoder's input and channel come from the traced wiring:
   `firmware.Wiring.encoder`, already written to QMK's `he_wiring.h` as
   `HE_ENCODER_INPUT` / `HE_ENCODER_CHANNEL`.
2. Decode the nearest of the four levels (`HE_ENCODER_LEVELS`, from
   `qmk.encoder_levels()`) into the A/B contact states, as `he_matrix.c` does.
3. Count steps with the usual quadrature table (4 transitions per detent).
   Put the count in `mouse_report.wheel`: libhmk's mouse report is TinyUSB's
   `hid_mouse_report_t`, which already has `wheel` and `pan`. Only `buttons`
   is filled today.
4. The encoder settings need a place in libhmk's `keyboard.json` schema and code
   generator for an upstream PR, or `#define`s in the board header for a fork.

It doesn't slow the key scan: the decode is a few comparisons per scan.

## libhmk: trackpad

libhmk is bare-metal, with no threads and no I2C, so the pad read becomes a
state machine: start a transfer, return, and check each main-loop pass whether
it has finished. About 400–600 lines and a few days, mostly I2C debugging on
hardware:

| Piece | Work |
|---|---|
| I2C on the AT32 | Artery's `i2c_application` library (in the AT32F402/405 SDK libhmk builds against; not in libhmk's build yet) has `i2c_memory_read_int/_dma` and `i2c_memory_write_int/_dma` with 16-bit register addresses, which is how the IQS5xx is accessed. Add it to the build, wire the event/error/DMA interrupts, set PB6/PB7 to MUX4, and set up 400 kHz timing. Check `hi2c->status` each pass instead of calling `i2c_wait_end()`. About 100–150 lines. |
| IQS5xx driver | Port QMK's driver: GPL-2.0-or-later, so fine in GPL-3 libhmk. Init can stay blocking at boot. The periodic read becomes: when RDY (PB8) is high, start the 10-byte read, then (when done) start the end-of-comms write, then (when done) decode gestures into X/Y/wheel/buttons. About 200–300 lines. |
| USB report | Fill `x`, `y`, `wheel`, `pan` in the existing mouse report and send it when it changes. About 50 lines. |
| Configuration | I2C pins and pad options: schema and generator for upstream, or board defines for a fork. |
| STM32F446 build | Optional: its I2C hardware differs, and that module has QMK. |

A blocking port would be simpler but costs the 8 kHz key rate: ~0.45 ms per
poll is 3–4 report slots, and a clock stretch up to 80.

Whether libhmk's maintainer wants pointing devices upstream is an open
question; otherwise this lives in a fork. Do the rotary encoder first: it is
small and independent.
