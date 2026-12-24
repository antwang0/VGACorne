# Architecture

## Block diagram

```
 RIGHT HALF (main PCB = carrier)                            LEFT HALF (satellite PCB)
 ──────────────────────────────                             ──────────────────────────
 21 × DRV5055 ─► 3 × SN74LV4051 ─► ADC_L_A..C ┐             23 × DRV5055 ─► 3 × SN74LV4051
                     ▲ MUX_S0..S2             │                               ▲ S0..S2   │ A/B/C
                     │                        ▼                               │          ▼
 USB-C ─► ESD ─► ┌─ J4 ═ MCU module (soldered) ──┐ ◄─ ADC_R ◄─ 100 Ω ◄──┐      │     TLV9064 ×3
   │             │  AT32F405 (libhmk, 8 kHz)  or │                      │      │     (followers)
   │             │  STM32F446 (QMK / libhmk)     │ ─ MUX_S ─► 470 Ω ─┐  │      │          │ 75 Ω
   │             └───────────────────────────────┘                   │  │      │          │
   ├─► TLV75733 ─► +3.3VA* (sensors, muxes)                          ▼  │      │          ▼
   ├─► TLV75733 ─► +3.3VADC (module VDDA)                   J3 (JST-SH 10) ··· J3 ─► TLV75733 ─► +3.3VA
   ├─► TLV75733 ─► +3V3   (module, trackpad)                            │                 ▲
   └─► TPS2051C* ─► Schottky ─► +5V_LINK ─────────────────────────►  │                    │
                                    pigtail ─► VGA daughterboard ═══ VGA cable ═══ VGA daughterboard

 I2C1 (PB6/PB7) ─► 4.7 kΩ pull-ups ─► J5 ─ FFC ─► trackpad          rotary encoder ─► R ladder ─► mux C ch 7
                                                      (optional: Azoteq TPS65 or Cirque)
```

\* off while the computer sleeps ([asleep](#asleep)).

The satellite has no firmware at all, and the main PCB is only a carrier: the
microcontroller lives on a small module soldered onto it (see [below](#mcu-modules)).
Each scan step, the MCU sets the three
select lines. All six muxes, local and remote, switch to the same channel.
After a settling delay the ADC converts six inputs, so 8 steps read all 48 mux
channels: 44 keys and a rotary encoder. The satellite's 23 sensors are the
Corne's 21 plus two mouse-button keys, and with the encoder they fill all 24 of
its channels (see [mouse column](#mouse-column-left-half)).

## Why an analog link

A split HE board has to move one half's analog readings (here 23 keys and the
rotary encoder), or their digital results, across the cable. The options:

| Approach | Cable | Cost |
|---|---|---|
| Two MCUs, serial link (Lucca 58HE: 2 × RP2040, UART/SPI) | 3–4 wires | second MCU, split firmware, extra latency on the slave half (the Lucca README reports it) |
| Remote ADC chip over SPI/I²C | 4–6 wires | new driver in libhmk |
| **Remote muxes, analog out** | 3 selects + N analog + power | nothing new in firmware |

libhmk already scans "select lines + a list of ADC inputs", so the satellite
half just becomes three more mux inputs. The firmware can't tell the difference
between a local and a remote mux.

**Why VGA?** Three 8:1 muxes cover up to 24 channels, which means three analog outputs.
A VGA cable has exactly three 75 Ω coax pairs (R, G, B), made to carry analog
signals over metres, plus enough plain wires for three logic lines, +5 V and
ground. It also has screw locks. RJ45 would fit the 8 conductors but has no
shielding and nothing spare.

## VGA link pinout

The two halves use identical daughterboards and a standard **male–male VGA
cable**. Both halves have female DE-15 ports, like a PC or a monitor.

| DE-15 pin | VGA name | VGACorne signal | Notes |
|---|---|---|---|
| 1 | Red (coax) | `LINK_A` | satellite mux A (col 0–1, top of col 2) via buffer + 75 Ω |
| 2 | Green (coax) | `LINK_B` | satellite mux B (rest of col 2, col 3–4, T0) |
| 3 | Blue (coax) | `LINK_C` | satellite mux C (col 5, T1, T2, mouse column) |
| 6 / 7 / 8 | R/G/B return | GND | coax shields |
| 5, 10 | GND | GND | |
| 13 | HSYNC | `LINK_S0` | mux select bit 0 |
| 14 | VSYNC | `LINK_S1` | mux select bit 1 |
| 12 | DDC SDA | `LINK_S2` | mux select bit 2 |
| 9 | +5 V (DDC power) | `+5V_LINK` | via JP1 (default) |
| 15 | DDC SCL | `LINK_DET` | cable detect, via JP2 (default) |
| 4, 11 | ID | — | unused (often not wired in cables) |
| shell | | GND | through the socket's board locks; the case is grounded through the jackscrews |

### Which cable

| | |
|---|---|
| **Type** | passive male–male VGA (HD-15) cable. No splitter, KVM or extender box |
| **Pins wired straight through** | 1, 2, 3, 9, 12, 13, 14 and 15; the coax returns 6–8; and 5 or 10. Pins 4 and 11 don't matter |
| **Length** | up to 3 m with any cable, up to 5 m if its wires are copper rather than copper-clad aluminium (CCA) |
| **Sold as** | "fully wired" or "all 15 pins". "3+6" (three coaxes and six wires) usually has pin 9. "3+4" doesn't, and needs the jumpers below. "3+2" can't work |

The length limit comes from the +5 V wire. The satellite draws up to 235 mA and
its regulator needs about 3.45 V. At a weak USB port that leaves roughly 0.5 V
to lose in the cable, and 5 m of 28 AWG copper loses about 0.3 V there and back.

**Check it with a meter before first use.** Each pin in the table must connect to
the same pin at the other end. Pin 9 must not connect to ground (5–8, 10 and
the shell, which may all be joined). In a finished build, `5VL` on the satellite
should read at least 3.5 V.

**No pin 9?** Re-jumper **both** daughterboards: cut JP1/JP2 and bridge
the other side. JP1 then puts +5 V on pin 15, and JP2 ties `LINK_DET` to GND,
so the main half always sees a satellite attached. Cable detect is lost, and
the firmware falls back on the readings: with the cable out the three lines
sit flat on their pull resistors, which it treats as unplugged (see
[signal chain](#signal-chain-details)). Never bridge JP1 to pin 15 while JP2 still selects
pin 15.

**Plugged into a PC or monitor by mistake:** the analog lines see 75 Ω
terminations, the logic lines meet sync/DDC pins, and +5 V meets +5 V. The
Schottky D1 stops back-feeding and the power switch U8 limits current. Nothing
is at risk.

## Signal chain details

**Sensors.** DRV5055A3 (ratiometric, SOT-23) at 3.3 V: 15 mV/mT, 20 kHz bandwidth.
Each sensor sits on B.Cu directly under its switch centre, with a 100 nF
supply cap. Its output goes through 1 kΩ (R3nn) to a 4.7 nF cap (C2nn): TI says
not to put a capacitor straight on the output, since it can make it unstable.
The cap is the charge reservoir the mux samples from, and the 34 kHz RC corner
sits above the sensor's bandwidth.

The supply current depends on which silicon you get.
- **LBC9:** TI moved the DRV5055 from its LBC8 process to LBC9. LBC9 parts
  draw 2 mA typ / 4 mA max, the figures in the current datasheet (SBAS640C).
  TI says (E2E, 2026) that they come in packaging labelled "Rev: C" with
  "CSO: RFAB".
- **LBC8:** older stock still draws the original 6 / 10 mA. Rev C's
  supply-current graph still shows that part.
- **Distributors:** they can ship either. The power budget below allows for
  both; measure your sensors at bring-up.

Other sensors, including TMR, and the field the common switches give at the
sensor are compared in [sensors.md](sensors.md).

**Local ADC path.** Mux outputs go straight to PA0–PA2, as on the HE60. The
ADC reference (the module's VDDA, +3.3VADC) has a regulator of its own, U10,
because the sensors' one (U2) is off while the computer sleeps. So the two no
longer drift together, and the right half is now in the same position as the
left, whose sensors always had their own regulator. Each is within about 1 %:
the fixed difference goes into the calibrated rest values, and a drift of 0.3 %
(5 mV at mid-supply, out of about 700 mV of travel) is six counts, which QMK's
rest tracking follows.

**Remote ADC path.** A TLV9064 follower (10 MHz, rail-to-rail) buffers each
satellite mux output and drives the coax through a 75 Ω back-termination. On
the main half the signal passes the ESD array and a 100 Ω series resistor
before PA3–PA5, where 1 nF (C21–C23) absorbs the kick of the ADC's sampling
capacitor at the pin, so a reading doesn't hang on how the cable and the
buffer recover from it. The three analog
lines' clamp (U7, on both halves) has its VP on +3.3VA rather than +5V_LINK,
so a zap can't push them more than a diode drop past the ADC's and the muxes'
supply. Without the buffer, ~100 pF of cable would charge-share with
each sensor's 4.7 nF on every channel switch, an error of about 2 % of the
step between neighbouring keys. The satellite's own LDO and the cable's IR
drop cause a static gain/offset error of a few percent. libhmk's per-key
calibration absorbs that, because hall sensors draw constant current and the
drop doesn't move with key state.

**Select lines.** PC1–PC3 drive the local muxes directly and the cable
through 470 Ω. That slows the edges (≈50 ns into the cable), damps ringing,
and limits current into an unpowered satellite. On the satellite, each select
line passes its ESD clamp and then 1 kΩ (R5–R7) before it fans out to the
three muxes: the SRV05-4 still lets 12–17 V through during a hit, and the
resistor keeps that from reaching all three muxes' inputs at once. On the
main board, 100 kΩ pull-downs (R21–R23) hold the selects low while the MCU is
in reset or DFU, when PC1–PC3 float; on the satellite, R8–R10 hold them low
after R5–R7 when the cable is out.

**Cable unplugged.** R11–R13 pull the three remote ADC inputs to +3.3VADC, so
an input that has lost its wire sits at the rail instead of floating. They are
the same for every sensor: the firmware decides from `DET` and the readings
whether the left half is there, so it doesn't matter which end of the range a
lost line rests at. R14–R16 are spare pull-down positions, not fitted. The
satellite pulls `LINK_DET` low through 1 kΩ (R17) and a 2N7002 (Q1), and the
main half pulls it up, so PC4 reads low when a powered satellite is attached.
Q1 conducts only while U3, a MAX809S supervisor, sees the satellite's +3.3VA
above 2.93 V, and from 140 ms after it gets there. A plug lets go of its pins
in any order, so +5 V on pin 9 can go before DET on pin 15: the left rail
then sags, and every left key reads pressed while DET still says attached.
With U3, DET lets go once the rail is 11 % down, which moves a resting sensor
by far less than an actuation, and the one-in-four filter on each reading
spreads that over several scans. On the main half, C20 (100 nF behind R18's
1 kΩ) filters DET against a zap or a bouncing plug. Both firmwares watch it,
debounced over 3 ms (a shorter glitch only freezes the left half's keys as
they are): while it's high they hold the left half's keys released, and when it
goes low they relearn those keys' rest values once the keys have been still
for 500 ms. libhmk needs
`firmware/libhmk/detachable.patch` for this
([firmware](../firmware/README.md#libhmk)).

**Cable in, but something is wrong with it.** `LINK_DET` only says that a
powered satellite is there. Both firmwares also check every scan's readings
before they judge a left key, and treat the left half as unplugged while one
of these holds for 3 ms:

| Fault | What the readings show |
|---|---|
| Satellite without power (U8 in current limit, a broken +5 V wire) | all eight channels within 24 counts of each other, on every line |
| One analog line lost (`LINK_A`/`B`/`C`: a wire, a joint) | that line's eight channels within 8 counts of each other, or all within 150 counts of a rail |
| One select line stuck (`LINK_S0`–`S2`) | channels that differ only in that select bit read the same, within 8 counts, in at least 10 of the 12 pairs |
| The satellite's supply sagging | more than half the keys of every line 40–300 counts deeper than rest, all at once |

A left half dropped this way has its keys released, the right half carries on,
and its rest values are learned afresh when the readings make sense again. A
sensor at rest is off its neighbours by its own offset and magnet, tens of
counts, which is what the first three rely on. That spread is an estimate
until it is measured on a real board
([bring-up](bring-up.md#sensor-polarity-and-calibration)). A short of one
select line to another isn't covered.

**Timing.** libhmk waits `ADC_SAMPLE_DELAY` after each select change. Its
default of 20 µs makes a full 8-step scan about 0.2 ms, 5 kHz of fresh
readings under the AT32's 8 kHz polling, so `keyboard.json` sets 8 µs. The
buffered cable settles in about 1 µs. The local path is the slow one: a
mux's output node carries the last channel's level into the next sensor's
4.7 nF, a step of about 1 % that decays through the sensor's 1 kΩ in 4.7 µs.
After 8 µs under 0.2 % of the difference between two neighbouring keys is
left. Check with a scope on the `LA`–`LC` test pads, and raise it if a hard
press moves the key on the next channel.

## Power budget (USB 500 mA)

Two figures where the DRV5055's process matters (LBC9 / older LBC8 parts):

| Load | Typical | Worst case |
|---|---|---|
| 44 × DRV5055 at 3.3 V | 88 / 264 mA | 176 / 440 mA |
| (44 × MT9102ET instead, the second source) | (264 mA) | (308 mA) |
| AT32F405 at 216 MHz, USB HS PHY on (57 mA + ~30 mA for the PHY) | ~65–87 mA | ~100 mA |
| 6 × SN74LV4051A, TLV9064 | ~3 mA | ~5 mA |
| Trackpad (optional) | 2–4 mA | 5 mA |
| **Total** | **≈ 180 / 360 mA** | **≈ 290 / 550 mA** |

- **USB:** only a board of LBC8 parts with every part at its maximum goes past
  the 500 mA a USB 2.0 port must supply. MT9102ETs come to about 360 mA
  typical and 420 mA worst case in total, like LBC8 parts at typical. F1 is a 750 mA-hold PTC so it
  doesn't trip at the LBC8 typical figure in a warm case.
- **Satellite:** it takes 50–140 mA typ, 95–235 mA max through VGA pin 9. U8, a
  TPS2051C power switch, feeds it: it soft-starts in 0.55 ms and limits at
  0.65–1.05 A, so plugging the cable in with USB live can't pull +5V down far
  enough to brown out the MCU. It also keeps the satellite's capacitance off
  VBUS when USB is plugged in.
- **VBUS:** 2 × 4.7 µF (C1/C2, ~9.5 µF nominal, under USB's 10 µF). Against
  the cable's inductance, with F1's resistance, that damps the hot-plug ring to
  about 5.5 V, under the 6 V absolute maximum of the TLV757 and TPS2051C.
  D2, an SMF-size TVS footprint on VBUS, is left unfitted: fit an SMF5.0CA
  there if the scope at bring-up shows more than that.
- **Regulators:** all three 3.3 V rails use a TLV75733 (1 A, SOT-23-5). U10, for
  the ADC reference, carries only a few mA and shares C1 with U2. With the old
  LBC8 sensors the main half's analog one drops 1.7 V at ~0.2 A, about 0.36 W:
  that is ~125 °C at the junction at 40 °C ambient with minimal copper (JEDEC,
  231 °C/W), but about 75 °C with a generous copper pour (TI's EVM, 101 °C/W).
  U2 and U3 sit in ground pour with GND vias under their bodies, and their
  input and output caps within 2 mm of the pins.
- No RGB.

### Asleep

USB allows a device 2.5 mA while the computer sleeps. The sensors draw their full
current whether anyone types or not, so the firmware switches both halves' off
and only looks at the keys now and then:

| Load, computer asleep | QMK | libhmk |
|---|---|---|
| 44 × DRV5055 (LBC9 / older LBC8) | 7 / 21 mA: on for 8 % of the time | 88 / 264 mA |
| MCU, waiting between interrupts with its clocks running | ~15–30 mA | ~65–87 mA (AT32) |
| Trackpad, regulators, pull-ups | 3–5 mA | 1–2 mA |
| **Total, estimated** | **≈ 25–55 mA (0.1–0.3 W)** | **≈ 155–355 mA (0.8–1.8 W)** |

- **How:** one line, `SENSOR_ON`, drives the enables of U2 (the right half's
  sensors and muxes) and U8 (the satellite's +5 V). It comes from the MCU's PA13
  through R27 and C27 (100 kΩ, 4.7 nF).
- **On by default:** R28 (100 kΩ) and the MCU's own pull-up keep the line high in
  reset, in the ROM bootloader and in firmware that doesn't use it. Only a firmware
  that drives it low turns the sensors off.
- **It shares SWDIO** (J4 pad 15), so the modules needed no extra pad. R27 and C27
  keep normal SWD traffic from reaching the enables. A debugger that holds SWDIO
  low for more than about half a millisecond does turn the sensors off, and the
  firmware leaves the pin alone while a debugger is attached.
- **Waking:** QMK switches the sensors on for about 4 ms every 55 ms and wakes the
  computer when a key is 1.5 mm down
  ([firmware](../firmware/README.md#sleep)).
- **Still over 2.5 mA.** What is left is mostly the MCU. Getting under the limit
  takes its STOP mode, with a timer to wake it for each look at the keys, and that
  can't be tried without a board.
- **libhmk** doesn't use the switch: its sensors stay on, as before.

These are estimates: [measure it](bring-up.md#sleep-qmk) on the first board.

## Trackpad (optional)

The trackpad sits flush in the main (right) half's case top, right beside
Y/H/N over the inner column, with the MCU module under it (see
[mechanical.md](mechanical.md#trackpad-right-half)). It is an ordinary
on-board I2C device, which is why the MCU lives on this half. The VGA cable
carries only the keyboard link.

The pad is a separate part that you can swap later. The case has one standard bay for
it ([mechanical.md](mechanical.md#trackpad-right-half)) and the board one connector,
J5; neither depends on the pad. [Clip-in modules](modules.md) use the same two, among them
a trackball on the same three wires. Only the firmware depends on the pad: `MODEL` in
`hardware/vgacorne/trackpad.py` picks one of `PADS`, `generate.py firmware` writes
its QMK driver settings into `he_wiring.h` and `rules.mk`, and you rebuild. Any
3.3 V I2C pad that fits the bay will do, given a QMK driver. One that speaks only
USB, PS/2 or SPI won't.

Both pads share the same bus: I2C1 on PB6/PB7 (module pins 7/5) at 400 kHz,
4.7 kΩ pull-ups (R19/R20) and the digital +3V3 with 1 µF (C16). 100 Ω in
series at the connector (R24–R26) limits what a discharge through the cover
can push into the MCU's I2C pins, after U9 (SRV05-4) at J5 has clamped the
bus and the TPS65's reset line to +3V3 and ground. The FFC must go in the right way up: flipped,
some pads get GND and +3V3 swapped, so check with a meter before first use. Both are
**QMK only**, since libhmk has no pointing-device support. Without a pad
fitted, QMK looks for one, or for a trackball module, once a second.

**Azoteq TPS65 (default):** 65 × 49 mm, IQS550, multi-touch.
- **Gestures** (QMK `azoteq_iqs5xx`): tap for left click, two-finger tap for
  right click, two-finger scroll. Swipe and zoom can be turned on.
- **Connector:** a 6-pin 0.5 mm ZIF (J1) on the module's back.
  - Pinout: 1 RDY, 2 NRST, 3 GND, 4 VDDHI, 5 SCL, 6 SDA (Azoteq's trackpad
    module datasheet, table 3.1).
  - RDY goes high while the pad has data to read. It runs through U9's
    fourth line and R26 (100 Ω) to J4 pad 9 and PB8. QMK waits for it
    before each read; libhmk has no trackpad support
    ([pointing-devices.md](../firmware/pointing-devices.md)).
  - NRST has an internal pull-up and gets the recommended 100 nF (C17).
  - On the main PCB it goes to J5, a bottom-contact Jushuo AFC07-S06FCA-00
    (LCSC C262553), on a PCB tongue right under the pad's own connector.
    Azoteq doesn't say which side the pad's connector contacts are on, so
    whether the FFC needs same-side or opposite-side contacts comes from a
    paper mock-up ([bring-up](bring-up.md#trackpad-optional-qmk)).
- **I2C:** address 0x74. Azoteq doesn't document pull-ups on the module (the
  GR-Trackpad65 clone has 4.7 kΩ); if it has them, together with R19/R20 that
  makes about 2.35 kΩ, which is fine.
- **Cover:** the `-201A` module has no overlay of its own, only adhesive. It
  is bonded under the 1 mm cover plate (glass or acrylic), 3 mm bigger all
  round. Azoteq warns that grounded metal within 5 mm of the electrodes costs
  sensitivity at the edges. At the surface the aluminium is 3.2 mm from the
  module, but the ledge under the cover comes to 0.7 mm from its edge: something to
  feel for on the first one. The case is grounded through the DE-15 shell, as
  Azoteq also asks.
- **Availability:** it is at its end of life (Azoteq's notice of May 2024) but
  still sold in December 2026, for about $6 at Mouser. What to use once it is gone:
  [alternatives](../firmware/pointing-devices.md#alternatives-to-the-tps65).

**Cirque TM040040:** 40 mm round, one finger (move, tap, circular scroll), QMK
`cirque_pinnacle_i2c`.
- It must be a Gen2 Pinnacle module:
  - TM040040-2023-xx2: I2C.
  - TM040040-2024-xx2: the SPI version. Remove R1 to put it in I2C mode.
- Its 12-pin 0.5 mm FFC carries DR on 4, SCL on 9, SDA on 10, GND on 11 and VDD on 12.
  `vgacorne-cirque-adapter` joins it to J5's cable: two connectors and four test pads.
  - The pad's connector (Molex 78127-1128) is upright: the cable comes straight down out
    of the pad and needs about 10 mm to bend. Right way up, the pad has it on the side away from the keys, over
    the tray's hollow, and the adapter lies on the hollow's floor.
  - Neither cable is twisted, so which conductor meets which pin follows from where the
    connectors lie. `generate.py check` works that out from both boards and from Cirque's drawing.
  - Cirque's DR goes to J5's RDY. Both are high while there is data; the firmware
    doesn't use it with the Cirque yet.
- Cirque's current "Gen6s" modules aren't supported by QMK.
- It sits flush in a plate of its own at the keys' end of the bay, level with H.
  Cirque asks for no metal bezel; the plate keeps the aluminium 4 mm away.

## Mouse column (left half)

The satellite's inner column, beside T/G/B, holds two extra hall-effect keys
and a rotary encoder with a knob, for the hand that isn't on the trackpad:
right click beside T, left click beside G, and the knob beside B. The keys are
ordinary matrix keys (42 = left click, 43 = right click in the key order).

The encoder is a Bourns PEC12R-4220F-N0024 (24 detents, no push switch). It
needs no extra pins or cable conductors: it takes the satellite's last spare
mux channel (mux C, channel 7). Its A and B contacts switch to ground; each
has a 10 kΩ pull-up (R21/R22) and feeds the `ENC` node through its own
resistor, 47 kΩ for A and 100 kΩ for B (R23/R24, 1 %), with 100 pF (C5) to
ground: τ ≈ 4 µs, so the node settles within one channel's settling delay. The four contact states give four levels:

| A | B | `ENC` | ADC counts |
|---|---|---|---|
| closed | closed | 0 V | 0 |
| open | closed | 2.10 V | 2608 |
| closed | open | 0.99 V | 1226 |
| open | open | 3.30 V | 4095 |

`generate.py firmware` works the levels out from the resistor values and writes
them to `he_wiring.h`. QMK's matrix scan keeps the reading, picks the nearest
level, and hands the two contact states to QMK's own quadrature encoder driver.
A new state only counts once two scans in a row agree: on the way between two
levels the node passes through a third one's band, and a scan landing there
would otherwise read as a step backwards.
The levels are at least 1 V apart, so a few percent of supply difference
between the halves doesn't matter. With the cable out, the encoder reads as
resting. libhmk has no encoder support: under libhmk the two keys still work,
the knob doesn't.

## MCU modules

The MCU is on a 19.4 × 25 mm castellated module, so the firmware family is
chosen by which module you solder in:

| Module | MCU | USB | Firmware | Crystal |
|---|---|---|---|---|
| `module_at32` | AT32F405RCT7 | high speed (internal PHY) | libhmk, 8 kHz polling | 12 MHz |
| `module_f446` | STM32F446RET6 | full speed (PA11/PA12) | QMK (generic F446 board) or libhmk, 1 kHz | 8 MHz |

The F446 module also has six pads for the [display behind the trackpad](display.md#behind-the-trackpad).

![AT32 module, top and underside](img/module_at32-top.png) ![](img/module_at32-bottom.png)

QMK doesn't support the AT32F405: only the AT32F415 is in QMK `master` and
`develop`, and the AT32F405 PR was closed unmerged. That's why there are two
modules.

**Mechanics.** The module is a "stamp": 2 × 12 castellated half-holes (1.27 mm
pitch) along its top and bottom edges, every part on its top side and a flat
underside. It is a 1.0 mm **4-layer** board:
- **Planes:** In1 is solid ground and In2 is +3V3. Every cap and supply pin
  drops a via, and the signals, USB included, run on F.Cu over unbroken ground.
- **Underside:** B.Cu is a solid, stitched ground pour with no tracks. Once
  soldered it sits about 0.1 mm above the main board's top-layer tracks, with
  only two solder masks between them, so nothing on the module may run there.
  The few slow signals that can't stay on F.Cu (the trackpad's RDY on both,
  NRST, MUX_S0–S2, DET on the F446, and the LED's net on the AT32, whose pin sits inside the USB pair's
  loop) take short tracks on In2 inside the +3V3 pour.
- **Marking:** a pin-1 triangle and a "USB-C edge" arrow on top: the 2 × 12
  pattern also fits J4 turned round, which would put 3.3 V on an ADC pin and on SWDIO.
- **Status LED:** a red 0603 on PC6 through 1 kΩ (1.3 mA), lit when the pin
  is high. It ends up under the trackpad, so it is for bring-up: QMK shows Caps
  Lock, calibration, faults and profile switches on it, each with [its own
  rhythm](../firmware/README.md#status-led); libhmk leaves it off.
- **Placement:** each decoupling cap sits beside its supply pin, and the
  crystal at the oscillator pins. It is soldered flat onto the landing pads J4 on top of the main
PCB's tab, under the trackpad and beside Y/H/N. Solder, a 1.0 mm board and the
1.6 mm LQFP make it ~2.7 mm tall, which leaves 1.6 mm under the trackpad's
well, so it needs no space of its own in the case. It is larger than the old
plug-in module because nothing can go on its underside. Everything else stays
on the carrier: USB-C and its ESD, both regulators, the BOOT/RESET buttons
(pressed through holes in the case floor) and the SWD pads (bottom tray off).

**Test and expansion pads.** The main PCB's underside has 15 labelled probe
pads (rails, select lines, all six mux outputs at the ADC, cable detect) and
a row of four solder pads carrying the trackpad's I2C bus, 3.3 V and ground
for another sensor. What each should read is in
[bring-up](bring-up.md#test-and-expansion-pads).

Changing module later means desoldering it with hot air. The main PCB is the
same for both, so the choice is made per build.

**Connector pinout.** Numbered as on the landing pads J4; module pad *n* is
soldered to J4 pad *n*, and `generate.py check` verifies it pad by pad. Odd
pads run along the module's back edge and even pads along its front edge, both
left to right seen from above on the right half. Only pads beside each other
on one edge are neighbours, and each edge follows the order of the LQFP pins
that reach it:
- The USB pair sits together between grounds at the corner nearest the USB-C.
- The six ADC inputs run together beside the analog supply, with a ground
  between them and the select lines.

| Pad | Back edge | Pad | Front edge |
|---|---|---|---|
| 1 | NRST | 2 | MUX_S0 |
| 3 | BOOT (carrier button pulls to +3V3) | 4 | MUX_S1 |
| 5 | I2C_SDA (trackpad; pulled up on the carrier) | 6 | MUX_S2 |
| 7 | I2C_SCL | 8 | GND |
| 9 | I2C_RDY (trackpad: data ready) | 10 | +3.3VADC (module VDDA = ADC reference) |
| 11 | +3V3 (MCU supply) | 12 | ADC_L_A |
| 13 | SWCLK | 14 | ADC_L_B |
| 15 | SWDIO; held low: sensors off | 16 | ADC_L_C |
| 17 | GND | 18 | ADC_R_A |
| 19 | USB D+ | 20 | ADC_R_B |
| 21 | USB D− | 22 | ADC_R_C |
| 23 | GND | 24 | DET (low = satellite connected) |

A new module only has to supply 6 ADC inputs, 3 GPIO outputs and 1 GPIO input,
USB device, and some boot-mode entry driven by `BOOT`, plus an optional I2C
master and one input for the trackpad. The RP2350B (8 ADC
inputs) would qualify once QMK supports it. The RP2040 and Pro Micro-style
boards don't, with only 4 ADC inputs.

**Pin map.** The AT32F405RCT7 and STM32F446RET6 use the same LQFP-64 pin
numbers for every keyboard signal, so both modules share one map:

| LQFP pin | Port | Net | libhmk |
|---|---|---|---|
| 14, 15, 16 | PA0–PA2 | `ADC_L_A/B/C` (local muxes) | `input` A0–A2 |
| 17, 20, 21 | PA3–PA5 | `ADC_R_A/B/C` (satellite, via cable) | `input` A3–A5 |
| 9, 10, 11 | PC1–PC3 | `MUX_S0..S2` | `select` C1–C3 |
| 24 | PC4 | `DET` | — |
| 58, 59 | PB6, PB7 | `I2C_SCL/SDA` (trackpad; AF4 on the STM32, MUX4 on the AT32) | — |
| 61 | PB8 | `I2C_RDY` (trackpad data ready, high = data to read) | — |
| 7, 60 | NRST, BOOT0 | reset / boot (buttons on the carrier) | factory DFU |
| 46, 49 | PA13, PA14 | SWD; PA13 also switches the sensors' supplies ([asleep](#asleep)) | — |

They differ in supplies, USB and boot:
- **AT32:** 12 kΩ 1% on OTGHS1_R and USB on OTGHS1_D−/D+ (pins 34/35).
  - BOOT0 high enters the ROM bootloader, which does DFU on this port, as long
    as the nBOOT1 user option bit stays erased.
  - Firmware must never clear nBOOT1 or set the boot memory to "flash
    extension" mode: that disables BOOT0 DFU for good.
  - The ROM bootloader also listens on USART1 and others, so PA10 (USART1 RX)
    has a 10 kΩ pull-up (R3), as on the F446.
- **F446:** VBAT, a 4.7 µF VCAP capacitor on pin 30, and USB on PA11/PA12
  (pins 44/45).
  - Its bootloader needs BOOT1 (PB2) low as well as BOOT0 high, so PB2 has a
    10 kΩ pull-down.
  - The bootloader's unused USART1 RX (PA10) is pulled up, so noise can't
    select it instead of DFU.

Both pin maps were checked pin by pin against the datasheets: Artery
DS_AT32F405_402 table 9 and ST DS10693 table 10. The AT32 module's MCU wiring
also matches the fabricated HE60's.

## Firmware

There is one libhmk keyboard per module, `firmware/libhmk/keyboards/vgacorne_at32`
and `vgacorne_f446`, and both are **generated from the schematics**.
`hardware/vgacorne/firmware.py` exports the netlists with `kicad-cli` and
treats the boards as one graph. It joins them through series resistors, the
satellite's buffers, the module connector and the 1:1 link cable. From every
MCU ADC pin it finds a mux, then maps each mux channel to its switch. You can
swap mux channels in KiCad to make routing easier, then run
`generate.py firmware`. The check step fails if any key is unreachable or the
select wiring disagrees between halves.

Key indices follow QMK's `LAYOUT_split_3x6_3` order: three rows of 12, left to
right, then the six thumbs, then the left half's two mouse-column keys (42,
43). The default keymap is a plain Corne layout (base / lower / raise /
adjust, with `SP_BOOT` on adjust) plus the two mouse buttons. Tap-hold, rapid trigger and
actuation depths are configured at runtime in hmkconf.

Both definitions build against libhmk with PlatformIO. See
[firmware/README.md](../firmware/README.md).

**QMK** (F446 module only) runs with a keyboard-level analog matrix
(`firmware/qmk/keyboards/vgacorne`), since QMK mainline has no hall-effect
feature. Its `keyboard.json` layout and `he_wiring.h` are generated from the
same trace as the libhmk configs. It supports fixed actuation and rapid
trigger, adjustable with keycodes and saved to flash. It uses the cable-detect
line to pause and recalibrate the satellite half when the VGA cable is
unplugged and replugged. It also drives the optional trackpad (see [above](#trackpad-optional))
and the rotary encoder (see [mouse column](#mouse-column-left-half)).
A host test runs the real matrix code against simulated sensors. VIA support and per-key features are still to do. See
[firmware/README.md](../firmware/README.md#qmk-stm32f446-module).

## Alternatives considered

- **Unbuffered remote muxes.** Simpler, but loses accuracy to cable charge
  sharing (see above). The buffer is one TSSOP-14.
- **16:1 muxes (CD74HC4067).** Only two analog lines, but four selects and a
  16-step scan. The 3 coax / 3 × 8:1 split maps onto VGA naturally.
- **Connector on the PCB.** A DE-15 is 12.5 mm tall with its flange and the
  cable is stiff. On a gasket-mounted PCB it would load the gaskets and need a
  taller case. See [mechanical.md](mechanical.md#vga-daughterboard).
- **RGB.** Left out: it would use pins and power budget, and libhmk doesn't
  drive it.
- **A display on the main board.** Left out for the same reasons. Either right case can
  have [one on a board of its own](display.md) instead, with QMK: behind the trackpad on six pads of the F446 module,
  or in the compact case on J5.

## Open items

1. **Main PCB routing: done.** The 2-layer boards are autorouted
   (`hardware/route.py`) with hand-laid changes since; the main board's USB pair
   was laid by hand as a differential pair, since Freerouting has none. Both
   modules are routed by hand, to keep their underside free of tracks.
   - The USB-C sits on an ear behind column 4 so it can share the back face
     with the DE-15, and the module sits on the tab beyond column 5. D+/D−
     therefore run about 41 mm to the module's back-corner pads, along the
     notch between the two, over the top of column 5.
   - This matters for the AT32's high-speed USB. D+/D− run as a pair in the
     `USB` net class, 0.4 mm tracks 0.15 mm apart, from the module pads to the
     two vias beside the ESD array U4, with ground pour beside them and the
     ground pour of the other layer beneath. A trombone on D− after the module
     breakout matches the lengths to 0.01 mm (41.46 vs 41.45 mm). The last
     1–6 mm into U4 are single-ended: the connector cluster leaves no room to
     move the vias, and the connector-to-U4 stubs are single-ended anyway.
   - On the 1.6 mm 2-layer main board that comes to about 97 Ω differential as
     bare copper, a few ohms less under solder mask (2D field-solver estimate).
     That is inside USB's 90 Ω ±15%.
   - On the AT32 module (high speed) the pair is 0.15 mm tracks 0.15 mm apart
     on F.Cu over In1, no vias, matched to 0.1 mm: about 100 Ω bare and 91 Ω
     under mask on the 3313 stack (2D field solve). The F446 module (full
     speed) uses 0.2/0.15 mm, matched to 0.3 mm.

   Route analog nets (`HE_*`, `ADC_*`, `LINK_A/B/C`, `ENC`) away from the
   select lines.
2. **Hot-plugging** is handled in both firmwares through `DET` (PC4), and a
   satellite without power or with a broken line through its readings; libhmk
   needs `firmware/libhmk/detachable.patch`. It's tested against simulated
   sensors only: unplug and re-plug the cable at bring-up, and pull the
   pigtail's +5 V wire once to see the left half go quiet
   ([bring-up.md](bring-up.md#sensor-polarity-and-calibration)).
3. **Sensor polarity and calibration.** `invert_adc` and the initial rest
   value are copied from HE60 practice. The initial bottom-out threshold is 400
   counts rather than HE60's 650, because the weaker switches may swing less
   than 650 ([sensors.md](sensors.md#field-at-the-sensor)). Confirm them in
   hmkconf's debug view at bring-up ([bring-up.md](bring-up.md)).
4. **Parts to confirm at ordering:**
   - The VGA socket's board-to-flange height on the first part (Amphenol FCI
     10090929-S154XLF, [mechanical.md](mechanical.md#vga-daughterboard)).
   - JLC stock. On 2026-11-15 every part in `hardware/vgacorne/fab.py` was in
     stock except the **DRV5055A3QDBZR: 2 at JLC, 0 at LCSC, out of stock at
     TI** with no restock date. Order once it's back (or via JLC's global
     sourcing). Low but enough: AT32F405RCT7 195, STM32F446RET6 338, PEC12R 76.
   - Which DRV5055 process you'll get (see [signal chain](#signal-chain-details)).
   - Second-source sensor: MT9102ET (LCSC C5447698, in JLC's library as an
     Extended part; ~7,500-8,900 at LCSC in cached listings on 2026-11-23).
     It is set up in `circuits.py` and the swap was built and checked on
     2026-11-23 ([sensors.md](sensors.md#changing-the-sensor)).
5. **USB IDs.** `0x1209:0x0001` (AT32, libhmk), `:0x0002` (F446, libhmk) and
   `:0x0003` (F446, QMK) are pid.codes test IDs. Request real PIDs before sharing boards.
6. **QMK:** add VIA, per-key actuation and DKS/SOCD, and fit the travel curve to real
   sensor data (see [firmware/README.md](../firmware/README.md#qmk-stm32f446-module)).
   Move the trackpad reads to their own thread, and give libhmk the rotary encoder
   and trackpad: see [firmware/pointing-devices.md](../firmware/pointing-devices.md).
