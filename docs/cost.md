# Cost

What one VGACorne costs to build, from quotes taken on 2026-11-03 and
current distributor prices. The JLC quotes are real; the rest are estimates,
marked as such. Prices in USD before shipping and tax.

## Quotes (2026-11-03)

**JLCPCB, main board:** 5 PCBs (2-layer, 1.6 mm), 5 assembled, two-sided
Standard assembly (J5 is on top).

| Line | | |
|---|---|---|
| PCB, 5 pcs | 12.70 | engineering 4.00, boards 8.70 |
| Assembly setup | 51.50 | Standard assembly; Economic would be about 8 |
| Stencils | 16.54 | two sides |
| Feeder loading | 37.20 | about 12 extended part types |
| Components, 24 lines | 52.95 | 105 × DRV5055A3 at 0.30 (the 100+ price break) is 31.35 of it |
| SMT | 3.81 | |
| **Total** | **175.22** | **35 per assembled board** |

The fixed fees (setup, stencils, feeders: about 105) are the same for 2 or
5 boards, so the per-board price drops steeply with the second to fifth.
Hand-soldering J5 and ENC1 and choosing Economic assembly would save roughly
55-60 per board type (about 12 per board at quantity 5); the fab step places
them by default ([hardware/README.md](../hardware/README.md#ordering-from-jlc)).

**JLCCNC, case-left-tray, quantity 1:** 6061, bead blasted and anodised
natural matte, threads included.

| Line | |
|---|---|
| Material | 8.95 |
| Engineering fee | 9.07 |
| Machining | 41.25 |
| Surface finish | 2.12 |
| **Total** | **61.39** |

The instant quote doesn't read the `BARE` masking from the drawing: note it in
the order remarks, or scrape the few bare spots after anodising
([grounding.md](grounding.md)).

## One keyboard (aluminium)

| Group | Estimate | Basis |
|---|---|---|
| Main board, 5 assembled | 175 | quote |
| Satellite board, 5 assembled | ~150 | estimate from the main quote: 23 sensors, fewer extended parts |
| MCU modules, a 2 × 2 panel assembled, maybe two (4-layer, castellated) | ~150-250 | estimate made for a 3 × 3 panel, so high: Standard assembly (setup ~50, stencil, feeders), 4 or 8 modules' parts (the AT32F405RCT7 is ~4 each and low-stock), 5 panels of 4-layer ENIG. Check JLC's minimum assembly quantity for panels |
| VGA daughterboards, 5 bare | ~5 | estimate |
| **Electronics** | **~480-580** | buys five main and satellite boards and four or more modules |
| Case: 2 trays | ~125 | quote × 2 |
| Case: 2 frames | ~180-250 | estimate: bezel, pockets and the trackpad well, 1.5-2× a tray |
| **Case** | **~300-380** | with either right case; the [compact one](mechanical.md#compact-right-case-no-trackpad)'s frame has no trackpad well, so ask for both quotes |
| Hand-fit parts: 4 × DE-15 (two spare), jackscrews, pigtails, encoder, knob, 5 spring fingers | 35-55 | distributor prices |
| 44 HE switches | 25-40 | |
| Keycaps (Corne set with 1.5u thumbs, and two extra 1u) | 30-80 | |
| Trackpad TPS65, cover, FFC (optional) | 45-60 | Keycapsss or Mouser; at its end of life ([alternatives](../firmware/pointing-devices.md#alternatives-to-the-tps65)). A spare module, worth having for that reason, isn't in the total. A round Cirque instead: ~10 for the pad, plus five bare adapter boards (~5, estimate), two connectors under 1 and two cables |
| Clip-in trackball module (optional, not in the total) | ~50-90 | estimate: five of each of the three small boards, bare (~15-20, the contact board in ENIG), their parts (~10), sensor and lens (~5), ball and bearings (~10-20), cables, filament, and shipping for all of it ([modules.md](modules.md#what-to-order)) |
| Display in the compact case (optional, not in the total) | ~30-45 | estimate: five bare boards (~5), their parts (~2), a nice!view (~20; an OLED is ~2), cable, screws and pane (~5-10). An aluminium frame with the window costs more than one without: ask for both ([display.md](display.md#what-to-order-compact)) |
| Display behind the trackpad (optional, not in the total) | ~40-60 | estimate: five boards with their parts fitted (~25-35), the bare OLED (look-alikes are ~2, but this one is by enquiry: count on a minimum order or a sample's shipping), lead, foam tape, screws and pane (~5-10). The same goes for an aluminium frame ([display.md](display.md#what-to-order-trackpad)) |
| Plate, 2 × 1.5 mm aluminium, laser or waterjet | 30-60 | FR4 from JLC would be cheaper, but only comes 1.6 mm thick |
| Standoffs, screws, feet, VGA cable | 35-50 | includes 2 bags of NBK SNSS-M2-3-SD small-head plate screws (about ¥1,780 a bag) |
| PORON gaskets and foams | 15-25 | or CustomKBD 3 mm PORON cut from the DXFs, ~6 a side |
| **Everything else** | **~170-260** | |
| **Total, one unit** | **~950-1,220** | with four spare board sets |

A printed case (`mechanical/case-printed/`, ASA or PA12 with 25 heat-set
inserts) replaces the case line with 40-60 of filament and inserts, or
100-160 from a print service: about 600-800 all-in.

## Three to five units

| | Per unit at 1 | Per unit at 5 | Why |
|---|---|---|---|
| Electronics | 480-580 (4 spare sets) | ~100-120 | the five board sets are already in the quote |
| Case | 300-380 | ~200-280 | engineering fees and setup dilute; ask JLCCNC for the 5-set price |
| Everything else | 170-260 | 150-230 | small discounts on switches and caps |
| **Total** | **950-1,220** | **~450-630** | |

The five assembled board sets are the natural reason to build more than one:
after the first unit, the PCBs for the next four are paid for.

## Before paying

- **The first build uses the F446 module** (decided 2026-12-22): the knob and
  the trackpad only work in QMK today, and QMK only runs on the F446. The module
  estimate above was made with the AT32; get a fresh quote for the F446 panel.

  | | F446 module + QMK | AT32 module + libhmk |
  |---|---|---|
  | Report rate | 1 kHz | 8 kHz |
  | Rotary encoder | works | not supported yet |
  | Trackpad | works, with short blocking reads | not supported yet |
  | Settings | keycodes (no VIA yet) | hmkconf in the browser |
  | MCU stock at JLC (2026-11-15) | 338 | 195 |

  The main and satellite boards are the same for both, so an AT32 module can
  follow later. The missing libhmk parts are planned in
  [pointing-devices.md](../firmware/pointing-devices.md).
- Sensors: the DRV5055A3QDBZR must show as in stock for 44 per set (JLC had
  2 on 2026-11-15, LCSC 0, TI out of stock with no date).
- Module: the STM32F446RET6 must show as in stock and placed (338 at JLC on
  2026-11-15). ENIG, "Castellated holes: yes", the 3313 1.0 mm stack-up
  ([bring-up](bring-up.md#what-to-order)).
- Satellite: the encoder (LCSC C143785) had no stock in 2025. The footprint
  also takes the switch version (PEC12R-4220F-S0024, C18164805): if JLC has
  that, change ENC1's MPN in `circuits.py`; if neither, drop it from the BOM
  and hand-solder it (Digi-Key, Mouser).
- Case: finish bead blast + anodise, threads ticked (per half: 8 × M2.5 in the
  frame; 2 × 1/4"-20 in the tray, flat-bottomed and thread-milled, as the drawing
  says, and 2 × M3 for a palm rest), `.dxf` drawings attached, `BARE` masking in
  the remarks.
- Check the part rotations in JLC's placement preview
  ([hardware/README.md](../hardware/README.md#ordering-from-jlc)).
