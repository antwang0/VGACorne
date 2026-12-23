# VGACorne

![VGACorne](../../../../docs/img/main-top.png)

A hall-effect split Corne (3×6 + 3) with a single MCU, on the right half. The
left half's analog multiplexers are read over a VGA cable. This QMK keyboard is for the
**STM32F446RET6 MCU module**; the AT32F405 module runs libhmk instead.

* Keyboard maintainer: [antwang0](https://github.com/antwang0)
* Hardware supported: VGACorne rev 0.1 with the STM32F446 module
* Hardware availability: open source, see the VGACorne repository

Make example for this keyboard (after setting up your build environment):

    make vgacorne:default

Flashing example for this keyboard:

    make vgacorne:default:flash

See the [build environment setup](https://docs.qmk.fm/#/getting_started_build_tools) and the [make instructions](https://docs.qmk.fm/#/getting_started_make_guide) for more information. Brand new to QMK? Start with our [Complete Newbs Guide](https://docs.qmk.fm/#/newbs).

## Bootloader

Enter the bootloader in 3 ways:

* **Physical button**: hold BOOT (reachable through the case floor) while plugging in
* **Keycode in layout**: press `QK_BOOT` (adjust layer: hold both layer keys, or raise and the key beside it, which works with the right half alone; then the top-left or bottom-right key)
* **Reset button**: hold BOOT, then press RESET

## Hall-effect keys

The matrix is analog (`he_matrix.c`); `he_wiring.h` and `keyboard.json` are
generated from the schematics by `hardware/generate.py firmware` in the
VGACorne repository. Rest values are learned at power-up, and again for the
left half whenever the VGA cable is plugged in, once the keys have been still
for 500 ms; after that they follow slow drift, except while keys on that half
are held. A key's bottom-out depth is learned once three presses agree on it, and
saved. `HE_CALB` (on release) recalibrates every key and forgets those depths.

After changing switches, magnets, the plate or O-rings, press `HE_CALB`, then
press every key to the bottom three times.

| Keycode | Action |
|---|---|
| `HE_PROF` | switch between the typing and gaming profiles |
| `HE_ACTU` / `HE_ACTD` | actuation point 0.1 mm deeper / shallower (0.3 to 3.8 mm) |
| `HE_RTTG` | rapid trigger on/off |
| `HE_RTSU` / `HE_RTSD` | rapid trigger less / more sensitive (default 0.3 mm, at least 0.1 mm) |
| `HE_KEY` | hold and tap keys: the tuning keys then change only those. Tap alone: every key again |
| `HE_DFLT` | picked keys back to the profile's defaults; none picked: hold a second to reset every key |
| `HE_CALB` | recalibrate every key, forget learned bottom-out depths |
| `TP_TAP` | trackpad: a tap clicks, or doesn't |
| `HE_DBG` | with `CONSOLE_ENABLE = yes`: print raw values for `qmk console` |

Settings are per key and per profile, and saved to flash. Typing starts with a
fixed 1.5 mm; gaming with 1.0 mm and rapid trigger, except on modifiers and
layer keys.

## Trackpad

A touch that starts within 200 ms of an ordinary key press is taken for a hand
brushing the pad and ignored until it lifts. `TRACKPAD_TYPING_MS` in `config.h`
changes the time; 0 turns this off. `TP_TAP` turns clicking by tapping off and on.

## Status LED

| Light | Meaning |
|---|---|
| steady | Caps Lock |
| fast flicker | calibrating: hands off the keys |
| 1-5 short blinks, then a pause | the left half is missing. 1: no cable or supply, 2: silent, 3: analog line, 4: select line, 5: supply sag |
| slow, even | a key has a problem: see `HE_DBG` |
| one or two long flashes, once | switched to typing or gaming |

With Caps Lock on, a rhythm shows as gaps in the light.
