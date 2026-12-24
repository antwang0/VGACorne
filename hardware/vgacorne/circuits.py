"""Electrical design of the VGACorne boards.

* ``main``      -- right half (geometry.MAIN_SIDE): 21 HE sensors, 3 muxes, the
                   MCU module's landing pads, USB-C, the optional trackpad, link port.
* ``satellite`` -- left half: 23 HE sensors (the Corne's 21 and two mouse
                   buttons), a rotary encoder, 3 muxes, cable buffer, LDO,
                   link port.
* ``link``      -- VGA daughterboard (one per half, identical): vertical DE-15
                   socket screwed to the case wall, wired to the half's PCB
                   with a 10-pin JST-SH pigtail.
* ``module_*``  -- the castellated MCU modules, soldered onto the main PCB.
* ``cirque_adapter`` -- only with the round Cirque trackpad: joins the cable from
                   the main PCB's J5 to the pad's own.
* ``bay_*``     -- the clip-in modules (modules.py): the dock on the tray's floor,
                   the contact board in every module, the trackball's sensor.
* ``display``   -- in the compact case instead of a trackpad: J5's cable to a
                   nice!view or a 0.91" OLED (display.py).

Only the main half has a microcontroller. The satellite's three mux outputs
travel to the MCU's ADC over the VGA cable's three 75-ohm coax pairs; the three
mux select lines ride HSYNC, VSYNC and SDA; +5 V rides pin 9. See
docs/architecture.md for the rationale.
"""

from __future__ import annotations

from dataclasses import dataclass

from .corner import CORNER, LEAD, j2_pins
from .display import DISPLAY, MODULES as DISPLAY_MODULES
from .geometry import MAIN_SIDE, MODULE_SIZE, SATELLITE_SIDE, all_keys, frame_keys
from .modules import BALL, BOARD, DOCK, PIN
from .trackpad import BAY, CIRQUE_ADAPTER
from .schematic import Circuit, Part

REV = "0.1"

# ---------------------------------------------------------------------------
# Sensor choice. Everything that depends on it (firmware polarity, the
# "cable unplugged" pull direction) is derived from here.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SensorChoice:
    lib_id: str
    mpn: str
    # libhmk: true if the ADC reading falls as the key is pressed. For
    # sensors on B.Cu this depends on the switch magnet polarity; verify at
    # bring-up with the hmkconf debug view.
    invert_adc: bool
    initial_rest_value: int
    initial_bottom_out_threshold: int
    # Travel curve for the QMK port: distance ~ log(1 + a x). 0.0082 reproduces
    # libhmk's table (fitted to GEON Raw HE + OH49E-S); re-fit for your sensor.
    travel_curve: float = 0.0082
    # QMK's filter weight per scan is 1 / 2**filter_shift. No actuation point or
    # rapid-trigger step may be set shallower than these floors, which sit a few
    # times above the sensor's noise near rest (estimates from the datasheets:
    # check them at bring-up with HE_DBG).
    filter_shift: int = 2
    min_actuation_mm: float = 0.3
    min_rapid_trigger_mm: float = 0.1


# Options, the field the common switches give and why this one: docs/sensors.md.
DRV5055A3 = SensorChoice(
    lib_id="Sensor_Magnetic:DRV5055A3xDBZxQ1",
    mpn="DRV5055A3QDBZR",
    invert_adc=True,
    # In the firmware's flipped scale (pressing raises it): only ever lowered by
    # calibration, and every switch rests below it (strong-rest ones near 1700).
    initial_rest_value=2700,
    # The firmware starts each key's bottom-out this far from rest and extends it
    # the first time the key goes further, so too small is harmless and too big
    # leaves the key short of full travel. HE60 uses 650 counts (~35 mT at
    # 15 mV/mT); the weaker switches (550 Gs Jades, TTC) may swing only ~25 mT
    # here, i.e. ~450 counts.
    initial_bottom_out_threshold=400,
)

# Second source, same SOT-23 pinout (1 VCC, 2 OUT, 3 GND): 16 mV/mT +-7 % at
# 3.3 V, +-85 mT, 6 / 7 mA, up to 10 nF on its output. It reads the other way
# round from the DRV5055 (HE60's tests), so it flips invert_adc: a change to the
# BOM and the firmware only.
# It keeps the DRV5055 symbol, whose pins number the same.
MT9102ET = SensorChoice(
    lib_id=DRV5055A3.lib_id,
    mpn="MT9102ET",
    invert_adc=False,
    initial_rest_value=DRV5055A3.initial_rest_value,
    initial_bottom_out_threshold=DRV5055A3.initial_bottom_out_threshold,
    # About 5x the DRV5055's noise (2.44 mV rms against 3 mV pk-pk): a heavier
    # filter and higher floors.
    filter_shift=3,
    min_actuation_mm=0.5,
    min_rapid_trigger_mm=0.2,
)

SENSOR = DRV5055A3  # MT9102ET if the DRV5055A3 is out of stock: see docs/sensors.md

# ---------------------------------------------------------------------------
# Footprints and common parts
# ---------------------------------------------------------------------------

R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
R0603 = "Resistor_SMD:R_0603_1608Metric"
MUX_FP = "Package_SO:TSSOP-16_4.4x5mm_P0.65mm"
JST10_FP = "Connector_JST:JST_SH_SM10B-SRSS-TB_1x10-1MP_P1.00mm_Horizontal"
SH6_FP = "Connector_JST:JST_SH_SM06B-SRSS-TB_1x06-1MP_P1.00mm_Horizontal"
PTC_FP = "Fuse:Fuse_0805_2012Metric"

# JST-SH link cable pinout -- identical on main, satellite and daughterboard.
# Use a 1:1 ("same side") SH cable. The order follows the DE-15 below the
# daughterboard's pigtail pads, so its routing is nearly planar: the jumpers'
# nets at the left end, the selects above the row-3 pins they reach diagonally,
# the coax lines straight above pins 3/2/1, grounds by pin 6 at the right.
LINK_PINS = {
    "1": "+5V_LINK", "2": "LINK_DET", "3": "LINK_S1", "4": "LINK_S0", "5": "LINK_S2",
    "6": "LINK_C", "7": "LINK_B", "8": "LINK_A", "9": "GND", "10": "GND",
}

# DE-15 (VGA) pin -> signal. Pins keep their VGA roles: analog on the coax
# pairs, logic on the sync/DDC wires, +5 V on the DDC supply pin.
VGA_PINS = {
    "1": "LINK_A", "2": "LINK_B", "3": "LINK_C",  # RED/GREEN/BLUE coax
    "6": "GND", "7": "GND", "8": "GND",  # coax returns
    "5": "GND", "10": "GND",
    "13": "LINK_S0", "14": "LINK_S1",  # HSYNC / VSYNC
    "12": "LINK_S2",  # DDC SDA
    "9": "VGA_P9", "15": "VGA_P15",  # +5V / DDC SCL, routed through JP1/JP2
    "SH": "GND",
}


def R(ref, value, a, b, block, dnp=False, fp=R0402, **kw):
    return Part(ref, "Device:R", value, fp, {"1": a, "2": b}, block, dnp=dnp, **kw)


def C(ref, value, a, b, block, fp=C0402, **kw):
    return Part(ref, "Device:C", value, fp, {"1": a, "2": b}, block, **kw)


# ---------------------------------------------------------------------------
# Sensor array + muxes (identical on both halves)
# ---------------------------------------------------------------------------

# Mux channel assignment, outer to inner. The satellite fills all 24 channels:
# its mouse column (M0, M1 and the rotary encoder) takes mux C's last three; on
# the main half those are tied to ground.
MUX_KEYS = {
    "A": ["C0R0", "C0R1", "C0R2", "C1R0", "C1R1", "C1R2", "C2R0", "C2R1"],
    "B": ["C2R2", "C3R0", "C3R1", "C3R2", "C4R0", "C4R1", "C4R2", "T0"],
    "C": ["C5R0", "C5R1", "C5R2", "T1", "T2", "M0", "M1", "ENC"],
}
MUX_REFS = {"A": "U11", "B": "U12", "C": "U13"}
KEY_ORDER = [k.name for k in all_keys()]  # C0R0..C5R2, T0..T2, M0, M1

# Rotary encoder: its A/B contacts (common to GND) are summed into one voltage
# on the ENC mux channel, each contact pulled up and weighted by its own
# resistor, so each of the four contact states gives its own level (see
# qmk.encoder_levels). 1 nF keeps the node quiet between mux samples.
ENCODER_PULL_UP = 10e3
ENCODER_SUM = {"A": 47e3, "B": 100e3}


def key_index(name: str) -> int:
    """1-based per-half index used for SWn / HEn / C1nn / R3nn / C2nn."""
    return KEY_ORDER.index(name) + 1


def sensor_array(select_nets: tuple[str, str, str], com_nets: dict[str, str], side: str) -> list[Part]:
    parts: list[Part] = []
    keys = frame_keys(side)
    present = {k.name for k in keys} | ({"ENC"} if side == SATELLITE_SIDE else set())
    for key in keys:
        n = key_index(key.name)
        net = f"HE_{key.name}"
        fp = "vgacorne:SW_HE_MX_1u" if key.w == 1 else "vgacorne:SW_HE_MX_1.5u"
        parts += [
            Part(f"SW{n}", "Mechanical:MountingHole", f"{key.name}", fp, {}, "keys", key=key.name,
                 description="Hall-effect switch position (plate-mounted, not soldered)"),
            Part(f"HE{n}", SENSOR.lib_id, SENSOR.mpn, "Package_TO_SOT_SMD:SOT-23",
                 {"1": "+3.3VA", "2": f"{net}_OUT", "3": "GND"}, "keys", key=key.name,
                 fields={"MPN": SENSOR.mpn}),
            C(f"C{100 + n}", "100n", "+3.3VA", "GND", "keys", key=key.name),
            # TI: no capacitor straight on the DRV5055 output, it can oscillate.
            # The 4.7 nF stays on the mux side as the charge reservoir it samples.
            R(f"R{300 + n}", "1k", f"{net}_OUT", net, "keys", key=key.name),
            C(f"C{200 + n}", "4.7n", net, "GND", "keys", key=key.name),
        ]
    for mux, names in MUX_KEYS.items():
        pins = {"VCC": "+3.3VA", "VEE": "GND", "GND": "GND", "~{E}": "GND",
                "S0": select_nets[0], "S1": select_nets[1], "S2": select_nets[2],
                "A": com_nets[mux]}
        for ch in range(8):
            name = names[ch] if ch < len(names) else None
            pins[f"A{ch}"] = ("ENC" if name == "ENC" else f"HE_{name}") if name in present else "GND"
        used = [n for n in names if n in present]
        parts.append(Part(MUX_REFS[mux], "74xx:74HC4051", "SN74LV4051APWR", MUX_FP, pins, "mux",
                          fields={"MPN": "SN74LV4051APWR"},
                          description=f"8:1 analog mux {mux} ({', '.join(used)})"))
    parts.append(C("C31", "100n", "+3.3VA", "GND", "mux"))
    parts.append(C("C32", "100n", "+3.3VA", "GND", "mux"))
    parts.append(C("C33", "100n", "+3.3VA", "GND", "mux"))
    return parts


def standoffs(side: str, block="mech") -> list[Part]:
    """Plated, grounded: the brass standoffs tie an aluminium plate to GND (docs/grounding.md)."""
    from .geometry import standoffs as pts
    return [Part(f"H{i + 1}", "Mechanical:MountingHole_Pad", "M2 standoff", "vgacorne:Standoff_M2",
                 {"1": "GND"}, block, description="PCB-to-plate M2 standoff, plated and grounded")
            for i in range(len(pts(side)))]


FINGER_MPN = "331236362553"  # Wurth WE-SECF, 3.6 x 2.5 x 5.3 mm, working height 3.4-5.0 mm


def fingers(n: int = 2, block="mech") -> list[Part]:
    """Spring fingers on the PCB underside press on bare pads in the case
    floor, 4.0 mm below, and bond an aluminium case to GND (docs/grounding.md).
    Fit them for an aluminium case; leave them off for a printed one. The
    satellite has a third beside the encoder, whose legs take the knob's ESD."""
    return [Part(f"G{i}", "Mechanical:MountingHole_Pad", f"WE-SECF {FINGER_MPN}",
                 "vgacorne:EMI_Finger_WE-SECF_3.6x2.5mm", {"1": "GND"}, block,
                 fields={"MPN": FINGER_MPN}, in_bom=True,
                 description="SMT EMI spring finger to the case floor: grounds an aluminium case")
            for i in range(1, n + 1)]


def link_esd(caps: tuple[str, str], block="link") -> list[Part]:
    """ESD clamps on every cable line, right next to J3 (the daughterboard has no
    room). The analog lines' clamp rail is +3.3VA, not +5V_LINK, so a zap can't
    push them past the ADC's and muxes' supply by more than a diode drop. Each
    VP gets its own 100 nF: the clamp dumps into it."""
    return [
        Part("U6", "Power_Protection:SRV05-4", "SRV05-4", "Package_TO_SOT_SMD:SOT-23-6",
             {"IO1": "LINK_S0", "IO2": "LINK_S1", "IO3": "LINK_S2", "IO4": "LINK_DET",
              "VP": "+5V_LINK", "VN": "GND"}, block, fields={"MPN": "SRV05-4"}),
        Part("U7", "Power_Protection:SRV05-4", "SRV05-4", "Package_TO_SOT_SMD:SOT-23-6",
             {"IO1": "LINK_A", "IO2": "LINK_B", "IO3": "LINK_C",
              "VP": "+3.3VA", "VN": "GND"}, block, fields={"MPN": "SRV05-4"}),
        C(caps[0], "100n", "+5V_LINK", "GND", block, description="At U6 VP"),
        C(caps[1], "100n", "+3.3VA", "GND", block, description="At U7 VP"),
    ]


def link_connector(block="link") -> Part:
    return Part("J3", "Connector_Generic_MountingPin:Conn_01x10_MountingPin", "SM10B-SRSS-TB", JST10_FP,
                {**LINK_PINS, "MP": "GND"}, block, fields={"MPN": "SM10B-SRSS-TB"},
                description="Link cable to the VGA daughterboard (JST-SH 10p, 1:1 cable)")


# ---------------------------------------------------------------------------
# Main half
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# MCU module interface
# ---------------------------------------------------------------------------

_MW, _MH = MODULE_SIZE
LANDING_FP = f"vgacorne:Module_Castellated_Landing_2x12_P1.27mm_{_MW:g}x{_MH:g}mm"
CASTELLATED_FP = f"vgacorne:Module_Castellated_2x12_P1.27mm_{_MW:g}x{_MH:g}mm"

# The module connector: 2 x 12 castellated pads on the module, soldered onto the
# landing pads J4 on the main PCB. Numbered as on J4; net names are the same on
# both boards. Odd pins run along the module's back edge (towards the link
# connector and, on the right half, the USB-C), even pins along its front edge,
# each left to right. Only pads beside each other on the same edge are
# neighbours, and each edge follows the order of the LQFP pins that reach it:
# - back: reset/boot, the trackpad bus, a ground, the module's supply, SWD,
#   then the USB pair between grounds at the corner nearest the USB-C;
# - front: the select lines, a ground, the analog supply (the module's VDDA and
#   ADC reference), the six ADC inputs together, then cable detect.
MODULE_PINS = {
    "1": "NRST", "3": "BOOT",  # BOOT: carrier button pulls it to +3V3; the module decides what that means
    "5": "I2C_SDA", "7": "I2C_SCL",  # trackpad bus; pulled up on the carrier
    "9": "I2C_RDY", "11": "+3V3",  # the trackpad's data-ready line; was GND, and +5V before that
    "13": "SWCLK", "15": "SWDIO",  # SWDIO also switches the sensors' supplies, see R27
    "17": "GND", "19": "USB_DP", "21": "USB_DN", "23": "GND",
    "2": "MUX_S0", "4": "MUX_S1", "6": "MUX_S2",
    "8": "GND", "10": "+3.3VADC",
    "12": "ADC_L_A", "14": "ADC_L_B", "16": "ADC_L_C",
    "18": "ADC_R_A", "20": "ADC_R_B", "22": "ADC_R_C",
    "24": "DET",
}


def mating_pin(n: str) -> str:
    """Main-PCB landing pad that module pad ``n`` is soldered to.

    The module sits face up on the landing pads and both footprints are drawn
    the same way round, so pad n meets pad n. checks.module_connector verifies
    this geometrically on the real PCBs.
    """
    return n


def module_header_pins() -> dict[str, str]:
    return {mating_pin(n): net for n, net in MODULE_PINS.items()}


# LQFP-64 pins used for keyboard signals. The AT32F405RCT7 and STM32F446RET6 share
# these pin numbers, so both modules (and their firmware configs) use the same map.
MCU_SIGNAL_PINS = {
    "14": "ADC_L_A", "15": "ADC_L_B", "16": "ADC_L_C",  # PA0..PA2: local muxes
    "17": "ADC_R_A", "20": "ADC_R_B", "21": "ADC_R_C",  # PA3..PA5: satellite muxes
    "9": "MUX_S0", "10": "MUX_S1", "11": "MUX_S2",  # PC1..PC3
    "24": "DET",  # PC4
    "7": "NRST", "60": "BOOT", "46": "SWDIO", "49": "SWCLK",  # NRST, BOOT0, PA13, PA14
    "58": "I2C_SCL", "59": "I2C_SDA",  # PB6/PB7: I2C1 (AF4 on the STM32, MUX4 on the AT32)
    # PB8. Not PB5, nearer: the F446's ROM bootloader listens there (CAN2 RX), and
    # a pad that pulses RDY could win its interface detection over USB DFU.
    "61": "I2C_RDY",
    "37": "LED",  # PC6 (TIM3_CH1 / TMR3_CH1): the module's status LED, lit when high
}
# firmware.py derives libhmk's select/input pin names from these by tracing the netlists.

# On the F446 module only: a free SPI port (SPI2: PB13 and PB15, AF5) for the display behind
# the trackpad, on six pads for wires (corner.LEAD). PB12 selects it and PB14 is its D/C; that
# one's pull-down on the display's board also tells the firmware that it is there. The AT32
# has its USB PHY on these pins, and no firmware for a display.
DISPLAY_PINS = {"36": "OLED_SDI", "35": "OLED_DC", "34": "OLED_SCK", "33": "OLED_CS"}


# Bare pads on the main PCB's underside, the side you see with the tray off.
# 1.0 mm pads to probe: the rails, the three select lines, all six mux outputs
# as the ADC sees them, and cable detect.
TEST_POINTS = ["+5V", "+3V3", "+3.3VA", "+5V_LINK", "GND", "MUX_S0", "MUX_S1", "MUX_S2",
               "ADC_L_A", "ADC_L_B", "ADC_L_C", "ADC_R_A", "ADC_R_B", "ADC_R_C", "DET"]
# 1.5 mm pads to solder to, in a row 2.54 mm apart and in Qwiic order: the
# trackpad's I2C bus (MCU side of R24/R25, pulled up by R19/R20) for a display
# or another sensor.
EXPANSION = ["GND", "+3V3", "I2C_SDA", "I2C_SCL"]


def test_points(block="test") -> list[Part]:
    def tp(i: int, net: str, d: str, what: str) -> Part:
        return Part(f"TP{i}", "Connector:TestPoint", net, f"TestPoint:TestPoint_Pad_D{d}mm", {"1": net}, block,
                    in_bom=False, description=what)
    n = len(TEST_POINTS)
    return [tp(i + 1, net, "1.0", "Test pad, underside") for i, net in enumerate(TEST_POINTS)] + \
           [tp(n + i + 1, net, "1.5", "Expansion pad (I2C, Qwiic order), underside: one of four in a row, 2.54 mm apart")
            for i, net in enumerate(EXPANSION)]


def status_led(block="mcu") -> list[Part]:
    """On each MCU module: a red LED on PC6 for the firmware (QMK: caps lock and faults).
    It is under the trackpad once that is fitted, so it is a bring-up aid."""
    return [
        R("R4", "1k", "LED", "LED_A", block, description="Status LED: 1.3 mA"),
        Part("D1", "Device:LED", "red", "LED_SMD:LED_0603_1608Metric", {"A": "LED_A", "K": "GND"}, block,
             fields={"MPN": "KT-0603R"}, description="Status LED on PC6, lit when the pin is high"),
    ]


def main() -> Circuit:
    p: list[Part] = []
    # USB-C, protection, regulators
    usb = {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND",
           "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS",
           "A5": "CC1", "B5": "CC2", "A6": "USB_CONN_DP", "B6": "USB_CONN_DP",
           "A7": "USB_CONN_DN", "B7": "USB_CONN_DN"}
    p += [
        Part("J1", "Connector:USB_C_Receptacle_USB2.0_16P", "TYPE-C-31-M-12",
             "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", usb, "power",
             fields={"MPN": "HRO TYPE-C-31-M-12"}),
        R("R1", "5.1k", "CC1", "GND", "power"),
        R("R2", "5.1k", "CC2", "GND", "power"),
        # 750 mA hold: 44 sensors at the older (LBC8) DRV5055's 6 mA typical already draw
        # ~0.36 A with the MCU, and a 500 mA part derates to ~0.4 A in a warm case.
        Part("F1", "Device:Polyfuse", "750mA", PTC_FP, {"1": "VBUS", "2": "+5V"}, "power",
             fields={"MPN": "SMD0805-075"}),
        Part("U4", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
             {"1": "USB_CONN_DN", "6": "USB_DN", "3": "USB_CONN_DP", "4": "USB_DP", "2": "GND",
              "5": "+5V"}, "power", fields={"MPN": "USBLC6-2SC6"}),
        Part("U2", "Regulator_Linear:TLV75733PDBV", "TLV75733PDBVR", "Package_TO_SOT_SMD:SOT-23-5",
             {"IN": "+5V", "EN": "SENSOR_ON", "GND": "GND", "OUT": "+3.3VA"}, "power",
             fields={"MPN": "TLV75733PDBVR"},
             description="Sensors' and muxes' 3.3 V; the firmware switches it off while the computer sleeps"),
        Part("U3", "Regulator_Linear:TLV75733PDBV", "TLV75733PDBVR", "Package_TO_SOT_SMD:SOT-23-5",
             {"IN": "+5V", "EN": "+5V", "GND": "GND", "OUT": "+3V3"}, "power",
             fields={"MPN": "TLV75733PDBVR"},
             description="Digital 3.3 V: MCU module and trackpad (the AT32 with its USB HS PHY draws up to ~0.1 A)"),
        # The ADC reference is also the MCU's VDDA, which has to stay up while the sensors
        # are off. A few mA; C1, beside it, is its input capacitor too.
        Part("U10", "Regulator_Linear:TLV75733PDBV", "TLV75733PDBVR", "Package_TO_SOT_SMD:SOT-23-5",
             {"IN": "+5V", "EN": "+5V", "GND": "GND", "OUT": "+3.3VADC"}, "power",
             fields={"MPN": "TLV75733PDBVR"}, description="Module VDDA (ADC reference), always on"),
        C("C28", "2.2u", "+3.3VADC", "GND", "power", fp=C0603, description="At U10 OUT"),
        # The sensors draw 2 to 6 mA each, awake or not, and USB allows a sleeping keyboard
        # 2.5 mA in all, so the MCU can switch both halves' off (U2, and U8 for the
        # satellite). It does so by driving SWDIO low, which needs no module pad of its
        # own. The line is otherwise high, by R28 and by the MCU's own pull-up in reset, in
        # the ROM bootloader and in firmware that leaves the pin alone: the sensors are on
        # unless something asks for off. R27 and C27 (0.5 ms) hide SWD traffic from the two
        # enable pins, and R27 keeps the line to them off the debug bus.
        R("R28", "100k", "SWDIO", "+3V3", "power", description="Sensors on unless the MCU says otherwise"),
        R("R27", "100k", "SWDIO", "SENSOR_ON", "power"),
        C("C27", "4.7n", "SENSOR_ON", "GND", "power", description="With R27: keeps SWD traffic out of the enables"),
        # 2 x 4.7u nominal keeps VBUS under USB's 10 uF and damps the hot-plug ring
        # (cable L against these caps, with F1's resistance) to ~5.5 V, under the
        # TLV757's and TPS2051C's 6 V absolute maximum.
        C("C1", "4.7u", "+5V", "GND", "power", fp=C0603),
        C("C2", "4.7u", "+5V", "GND", "power", fp=C0603),
        C("C3", "2.2u", "+3.3VA", "GND", "power", fp=C0603),
        C("C4", "10u", "+3.3VA", "GND", "power", fp=C0805),
        C("C5", "2.2u", "+3V3", "GND", "power", fp=C0603),
        C("C24", "100n", "+5V", "GND", "power", description="At U4 pin 5"),
        # Not fitted: a place for a clamp if the scope shows VBUS ringing past
        # ~5.5 V on hot-plug (bring-up.md). Bidirectional, so either way round.
        Part("D2", "Device:D_TVS", "SMF5.0CA", "Diode_SMD:D_SMF", {"1": "VBUS", "2": "GND"}, "power",
             dnp=True, fields={"MPN": "SMF5.0CA"}, description="VBUS clamp, fit if hot-plug rings"),
    ]
    # MCU module landing pads. Boot/reset buttons and SWD stay on the carrier (the
    # buttons through the case floor); everything MCU-specific lives on the module.
    p += [
        Part("J4", "Connector_Generic:Conn_02x12_Odd_Even", "MCU module", LANDING_FP, dict(MODULE_PINS), "mcu",
             description="Landing pads for the castellated MCU module (2x12, 1.27 mm), top side under "
                         "the trackpad; the module is soldered on"),
        C("C9", "10u", "+3V3", "GND", "mcu", fp=C0805),
        C("C10", "1u", "+3.3VADC", "GND", "mcu", fp=C0603),
        Part("SW22", "Switch:SW_Push", "BOOT", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A",
             {"1": "+3V3", "2": "BOOT"}, "mcu", fields={"MPN": "TS-1187A-B-A-B"}),
        Part("SW23", "Switch:SW_Push", "RESET", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A",
             {"1": "NRST", "2": "GND"}, "mcu", fields={"MPN": "TS-1187A-B-A-B"}),
        Part("J2", "Connector:Conn_ARM_SWD_TagConnect_TC2030-NL", "SWD",
             "Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical",
             {"1": "+3V3", "2": "SWDIO", "3": "NRST", "4": "SWCLK", "5": "GND"}, "mcu"),
    ]
    TP_BUS = {"I2C_SCL": "TP_SCL", "I2C_SDA": "TP_SDA", "I2C_RDY": "TP_RDY"}  # connector side of R24-R26
    # Optional trackpad (trackpad.BAY) on the module's I2C1: an FFC to the pad,
    # which runs from the digital +3V3. Pads carry no I2C pull-ups of their own.
    n = max(int(k) for k in BAY.j5_pins if k.isdigit())
    p += [
        Part("J5", f"Connector_Generic_MountingPin:Conn_01x{n:02d}_MountingPin", "Trackpad", BAY.j5_fp,
             {k: TP_BUS.get(v, v) for k, v in BAY.j5_pins.items()}, "trackpad",
             fields={"MPN": BAY.j5_mpn}, description=BAY.j5_note),
        R("R19", "4.7k", "I2C_SCL", "+3V3", "trackpad"),
        R("R20", "4.7k", "I2C_SDA", "+3V3", "trackpad"),
        # Series resistors at the connector: the pad sits under a hand, behind a thin overlay
        R("R24", "100", "I2C_SCL", "TP_SCL", "trackpad", description="ESD: limits current into the MCU's I2C pins"),
        R("R25", "100", "I2C_SDA", "TP_SDA", "trackpad"),
        C("C16", "1u", "+3V3", "GND", "trackpad", fp=C0603),
        R("R26", "100", "I2C_RDY", "TP_RDY", "trackpad",
          description="The pad's data-ready output, so the firmware can read it without clock stretching"),
        C("C17", "100n", "TP_NRST", "GND", "trackpad"),  # the TPS65 pulls it up; Azoteq recommends 100 nF
    ]
    # Clamps at the FFC: the trackpad sits under the palm, behind a thin overlay.
    tp_lines = ("TP_SCL", "TP_SDA", "TP_NRST", "TP_RDY")
    p.append(Part("U9", "Power_Protection:SRV05-4", "SRV05-4", "Package_TO_SOT_SMD:SOT-23-6",
                  {**{f"IO{i + 1}": n for i, n in enumerate(tp_lines)}, "VP": "+3V3", "VN": "GND"}, "trackpad",
                  fields={"MPN": "SRV05-4"}, description="ESD clamps on the trackpad lines, at J5"))
    # Link to the satellite (via the VGA daughterboard)
    p += [
        link_connector(),
        Part("U8", "Power_Management:TPS2051CDBV", "TPS2051CDBVR", "Package_TO_SOT_SMD:SOT-23-5",
             {"IN": "+5V", "EN": "SENSOR_ON", "GND": "GND", "OUT": "LINK_5V_F"}, "link",
             fields={"MPN": "TPS2051CDBVR"},
             description="Satellite supply switch: 0.55 ms soft start and a 0.65-1.05 A limit, so plugging "
                         "in the VGA cable can't drag +5V down (and brown out the MCU); off in sleep, like U2"),
        C("C18", "100n", "+5V", "GND", "link"),
        C("C19", "100n", "LINK_5V_F", "GND", "link", description="At U8 OUT"),
        Part("D1", "Device:D_Schottky", "B5819W", "Diode_SMD:D_SOD-123",
             {"A": "LINK_5V_F", "K": "+5V_LINK"}, "link", fields={"MPN": "B5819W"},
             description="Blocks back-feed if the port meets a PC's VGA +5 V"),
        R("R5", "470", "MUX_S0", "LINK_S0", "link"),
        R("R6", "470", "MUX_S1", "LINK_S1", "link"),
        R("R7", "470", "MUX_S2", "LINK_S2", "link"),
        R("R8", "100", "LINK_A", "ADC_R_A", "link"),
        R("R9", "100", "LINK_B", "ADC_R_B", "link"),
        R("R10", "100", "LINK_C", "ADC_R_C", "link"),
        # With no cable or a broken wire these hold the ADC inputs at a rail, where no
        # sensor's output gets, so either firmware sees that the line is dead. Which rail
        # doesn't matter, nor which way the sensors read. R14-R16 are spare places.
        R("R11", "100k", "ADC_R_A", "+3.3VADC", "link"),
        R("R12", "100k", "ADC_R_B", "+3.3VADC", "link"),
        R("R13", "100k", "ADC_R_C", "+3.3VADC", "link"),
        R("R14", "100k", "ADC_R_A", "GND", "link", dnp=True),
        R("R15", "100k", "ADC_R_B", "GND", "link", dnp=True),
        R("R16", "100k", "ADC_R_C", "GND", "link", dnp=True),
        R("R17", "10k", "LINK_DET", "+3V3", "link"),
        R("R18", "1k", "LINK_DET", "DET", "link"),
        # 0.1 ms against a zap or a bouncing plug; the pull-up's 1.1 ms rise is still within a scan or four
        C("C20", "100n", "DET", "GND", "link", description="DET filter, at the module side of R18"),
        # A reservoir for the ADC's sampling capacitor, which the 100 ohm and the cable can't refill fast
        *[C(f"C{21 + i}", "1n", f"ADC_R_{x}", "GND", "link") for i, x in enumerate("ABC")],
        # The MCU leaves PC1-PC3 floating through reset and DFU; hold the six muxes' selects low
        *[R(f"R{21 + i}", "100k", f"MUX_S{i}", "GND", "link",
            description="Select line idles low while the MCU is in reset or DFU" if i == 0 else None) for i in range(3)],
        # TPS2051C (SLVSAU6I 8.2.2.1): >= 10 uF ceramic where the output drives a cable
        C("C15", "10u", "+5V_LINK", "GND", "link", fp=C0805),
        *link_esd(("C25", "C26")),
    ]
    p += sensor_array(("MUX_S0", "MUX_S1", "MUX_S2"),
                      {"A": "ADC_L_A", "B": "ADC_L_B", "C": "ADC_L_C"}, MAIN_SIDE)
    p += standoffs(MAIN_SIDE)
    p += fingers()
    p += test_points()
    blocks = [
        ("power", "USB-C, protection, regulators", (20.32, 38.1), 260),
        ("test", "Test and expansion pads (bare, underside)", (20.32, 140.0), 260),
        ("mcu", "MCU module landing pads, boot/reset, SWD", (292.1, 38.1), 290),
        ("link", "Link to the satellite half (VGA daughterboard)", (596.9, 38.1), 225),
        ("trackpad", "Trackpad (optional)", (292.1, 130.0), 290),
        ("mux", "Analog muxes (select lines shared with the right half)", (20.32, 205.74), 560),
        ("mech", "Mechanical", (596.9, 205.74), 225),
        ("keys", "Hall-effect sensors (on B.Cu, centred under each switch)", (20.32, 292.1), 800),
    ]
    notes = [
        ("Cable unplugged: R11-R13 hold the remote ADC inputs at +3.3VADC, out of the sensors' range,\n"
         "whichever way they read. R14-R16 stay empty.", (596.9, 250.0)),
    ]
    return Circuit("vgacorne-main", f"VGACorne - main ({MAIN_SIDE}) half", REV, p, blocks, notes)


# ---------------------------------------------------------------------------
# Satellite half
# ---------------------------------------------------------------------------

# The satellite's: the rails, the three coax drivers' outputs and the selects.
SATELLITE_TEST_POINTS = ["+5V_LINK", "+3.3VA", "GND", "OPA_A", "OPA_B", "OPA_C", "MUX_S0", "MUX_S1", "MUX_S2"]


def satellite() -> Circuit:
    p: list[Part] = [
        link_connector(),
        # Cable detect says "here" only while this half's analog rail is good. A
        # plug lets go of its pins in any order: had DET stayed low after pin 9's
        # +5 V let go, the rail would sag and every key here read pressed before
        # the main half noticed. U3 lets go of Q1 below 2.93 V (sensors ~11 % down,
        # far short of an actuation), and holds it off for 140 ms after power-up
        # while the sensors settle.
        Part("U3", "Power_Supervisor:LM809", "MAX809STRG", "Package_TO_SOT_SMD:SOT-23",
             {"1": "GND", "2": "RAIL_OK", "3": "+3.3VA"}, "link", fields={"MPN": "MAX809STRG"},
             description="2.93 V supervisor, push-pull, low while +3.3VA is under threshold"),
        Part("Q1", "Transistor_FET:2N7002", "2N7002", "Package_TO_SOT_SMD:SOT-23",
             {"1": "RAIL_OK", "2": "GND", "3": "DET_PULL"}, "link", fields={"MPN": "2N7002"},
             description="Pulls cable detect low while the rail is good; off (released) when unpowered"),
        R("R17", "1k", "LINK_DET", "DET_PULL", "link", description="Tells the main half the cable is present"),
        *link_esd(("C6", "C7")),
        Part("U2", "Regulator_Linear:TLV75733PDBV", "TLV75733PDBVR", "Package_TO_SOT_SMD:SOT-23-5",
             {"IN": "+5V_LINK", "EN": "+5V_LINK", "GND": "GND", "OUT": "+3.3VA"}, "power",
             fields={"MPN": "TLV75733PDBVR"}),
        C("C1", "10u", "+5V_LINK", "GND", "power", fp=C0805),
        C("C2", "2.2u", "+3.3VA", "GND", "power", fp=C0603),
        C("C3", "10u", "+3.3VA", "GND", "power", fp=C0805),
        Part("U5", "Amplifier_Operational:TLV9064", "TLV9064IPWR", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
             {"3": "MUX_A", "2": "OPA_A", "1": "OPA_A",
              "5": "MUX_B", "6": "OPA_B", "7": "OPA_B",
              "10": "MUX_C", "9": "OPA_C", "8": "OPA_C",
              "12": "GND", "13": "OPA_D", "14": "OPA_D",
              "4": "+3.3VA", "11": "GND"}, "buffer", fields={"MPN": "TLV9064IPWR"},
             description="Unity-gain buffers driving the VGA coax (10 MHz RRIO)"),
        C("C4", "100n", "+3.3VA", "GND", "buffer"),
        R("R1", "75", "OPA_A", "LINK_A", "buffer", description="75 ohm back-termination"),
        R("R2", "75", "OPA_B", "LINK_B", "buffer"),
        R("R3", "75", "OPA_C", "LINK_C", "buffer"),
    ]
    # The SRV05-4 still lets 12-17 V through; 1k limits what reaches the three muxes' select inputs.
    p += [R(f"R{5 + i}", "1k", f"LINK_S{i}", f"MUX_S{i}", "link",
            description="ESD: limits the clamp's let-through into the mux select inputs" if i == 0 else None)
          for i in range(3)]
    # Cable out: the selects would float; hold them at channel 0.
    p += [R(f"R{8 + i}", "100k", f"MUX_S{i}", "GND", "link") for i in range(3)]
    p += sensor_array(("MUX_S0", "MUX_S1", "MUX_S2"), {"A": "MUX_A", "B": "MUX_B", "C": "MUX_C"},
                      SATELLITE_SIDE)
    p += standoffs(SATELLITE_SIDE)
    p += fingers(3)
    p += [Part(f"TP{i + 1}", "Connector:TestPoint", net, "TestPoint:TestPoint_Pad_D1.0mm", {"1": net}, "test",
               in_bom=False, description="Test pad, underside")
          for i, net in enumerate(SATELLITE_TEST_POINTS)]
    # Rotary encoder (mouse column): read through mux C's last channel, see ENCODER_SUM.
    p += [
        # The S (switch) footprint: the N part fits it too (its switch holes stay
        # empty), so either is a drop-in when one is out of stock.
        Part("ENC1", "vgacorne:RotaryEncoder_SH", "PEC12R-4220F-N0024",
             "Rotary_Encoder:RotaryEncoder_Bourns_Vertical_PEC12R-3x17F-Sxxxx",
             {"A": "ENC_A", "B": "ENC_B", "C": "GND", "SH": "GND"}, "encoder", fields={"MPN": "PEC12R-4220F-N0024"},
             description="Rotary encoder with a knob: 24 detents, 20 mm shaft, no bushing, no switch "
                         "(same PCB layout as the -3 bushing version); mounting legs grounded for the knob"),
        R("R21", f"{ENCODER_PULL_UP / 1e3:g}k", "ENC_A", "+3.3VA", "encoder"),
        R("R22", f"{ENCODER_PULL_UP / 1e3:g}k", "ENC_B", "+3.3VA", "encoder"),
        R("R23", f"{ENCODER_SUM['A'] / 1e3:g}k", "ENC_A", "ENC", "encoder", fields={"Tolerance": "1%"}),
        R("R24", f"{ENCODER_SUM['B'] / 1e3:g}k", "ENC_B", "ENC", "encoder", fields={"Tolerance": "1%"}),
        C("C5", "100p", "ENC", "GND", "encoder"),  # tau ~4 us: settled within the mux settle time
    ]
    blocks = [
        ("link", "Link to main half (VGA daughterboard)", (20.32, 38.1), 250),
        ("power", "Local analog regulator (from VGA pin 9 +5 V)", (292.1, 38.1), 250),
        ("buffer", "Coax drivers", (563.88, 38.1), 260),
        ("mux", "Analog muxes (selects driven by the main MCU over the cable)", (20.32, 205.74), 560),
        ("mech", "Mechanical", (596.9, 205.74), 225),
        ("keys", "Hall-effect sensors (on B.Cu, centred under each switch)", (20.32, 292.1), 800),
        ("encoder", "Rotary encoder: A/B summed into one level on mux C channel 7", (292.1, 130.0), 250),
        ("test", "Test pads (bare, underside)", (563.88, 130.0), 260),
    ]
    return Circuit("vgacorne-satellite", f"VGACorne - satellite ({SATELLITE_SIDE}) half", REV, p, blocks)


# ---------------------------------------------------------------------------
# VGA daughterboard
# ---------------------------------------------------------------------------

def link() -> Circuit:
    """Vertical daughterboard: DE-15 on the front, pigtail pads on the back.

    It stands against the case's back wall and is held there by the DE-15's
    4-40 screwlocks, so cable forces go straight into the aluminium.
    """
    p: list[Part] = [
        Part("J1", "Connector:DE15_Socket_HighDensity_MountingHoles", "10090929-S154XLF",
             "vgacorne:DSUB-15-HD_Socket_Vertical_P2.29x1.98mm_Amphenol_10090929",
             dict(VGA_PINS), "conn", fields={"MPN": "Amphenol FCI 10090929-S154XLF"},
             description="HD-15 female, vertical PCB mount, 4-40 clinch nuts with board locks: solder the "
                         "locks, they ground the shell and, through the jackscrews, the case"),
        Part("J2", "Connector_Generic:Conn_01x10", "JST-SH pigtail", "vgacorne:WirePads_1x10_P1.6mm",
             dict(LINK_PINS), "conn",
             description="Solder a 10-pin JST-SH pigtail here; its plug goes to J3 on the half's PCB"),
        Part("JP1", "Jumper:SolderJumper_3_Bridged12", "5V pin", "Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm",
             {"1": "VGA_P9", "2": "+5V_LINK", "3": "VGA_P15"}, "jumpers",
             description="+5 V on VGA pin 9 (default) or pin 15 (for 3+4 cables without pin 9)"),
        Part("JP2", "Jumper:SolderJumper_3_Bridged12", "DET pin", "Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm",
             {"1": "VGA_P15", "2": "LINK_DET", "3": "GND"}, "jumpers",
             description="Cable-detect on VGA pin 15 (default), or tied to GND (always connected) when "
                         "JP1 moves +5 V to pin 15"),
        C("C1", "100n", "+5V_LINK", "GND", "jumpers"),
    ]
    blocks = [
        ("conn", "Connectors", (20.32, 38.1), 250),
        ("jumpers", "Cable variant jumpers (set both boards the same way)", (20.32, 150.0), 250),
    ]
    notes = [
        ("VGA pinout: 1/2/3 (R/G/B coax) = LINK_A/B/C, 6/7/8 = their returns (GND), 13 HSYNC = S0,\n"
         "14 VSYNC = S1, 12 SDA = S2, 9 = +5V, 15 SCL = cable detect, 5/10 = GND, 4/11 unused.\n"
         "ESD protection for these lines sits next to J3 on the main and satellite PCBs.", (20.32, 230.0)),
    ]
    return Circuit("vgacorne-link", "VGACorne - VGA link daughterboard", REV, p, blocks, notes, paper="A3")


# ---------------------------------------------------------------------------
# MCU modules
# ---------------------------------------------------------------------------

def _module(name: str, title: str, mcu: Part, parts: list[Part], notes: list[str]) -> Circuit:
    p = [
        Part("J1", "Connector_Generic:Conn_02x12_Odd_Even", "to main PCB J4", CASTELLATED_FP,
             module_header_pins(), "conn",
             description="2x12 castellated edge pads, 1.27 mm; soldered onto J4 on the main PCB (not a part)",
             in_bom=False),
        mcu, *parts,
    ]
    blocks = [("conn", "Module edge pads (castellated; pad n is soldered to J4 pad n)", (20.32, 38.1), 120),
              ("mcu", mcu.value, (150.0, 38.1), 250)]
    return Circuit(name, title, REV, p, blocks, [("\n".join(notes), (20.32, 250.0))], paper="A3")


# HSE crystals: YXC 3225, 12 pF load, so 15 pF caps (plus ~5 pF stray).
# AN2867's gm_crit = 4 ESR (2 pi f)^2 (C0 + CL)^2 then comes to ~0.44 mA/V
# for both crystals (8 MHz at 180 ohm, 12 MHz at 80 ohm, C0 3 pF), against the
# F446's Gm_crit_max of 1 mA/V. The 20 pF-load versions with 30 pF caps sat at
# 0.96. The AT32F405 datasheet gives no limit; the same margin covers it.
XTAL_CAP = "15p"


# The other receive pins the ROM bootloaders listen on, unused here: held idle so
# noise on a floating pin can't win the interface detection over USB DFU while
# BOOT is held (the AT32 list is the 2026-11 review's, the F446's AN2606's).
AT32_BOOT_RX = [("52", "BOOT_PC11", "receive pins (PC11, PB10, PB3, PA8, PB4)"), ("29", "BOOT_PB10", ""),
                ("55", "BOOT_PB3", ""), ("41", "BOOT_PA8", ""), ("56", "BOOT_PB4", "")]


def module_at32() -> Circuit:
    """AT32F405RCT7: libhmk with USB high-speed (8 kHz)."""
    pins = {**MCU_SIGNAL_PINS,
            "1": "+3V3", "36": "+3V3", "64": "+3V3", "13": "+3.3VADC",
            "31": "GND", "63": "GND", "12": "GND",
            "5": "HSE_IN", "6": "HSE_OUT", "33": "OTGHS_R", "34": "USB_DN", "35": "USB_DP",
            "43": "USART1_RX", **{n: net for n, net, _ in AT32_BOOT_RX}}
    mcu = Part("U1", "vgacorne:AT32F405RCT7", "AT32F405RCT7", "Package_QFP:LQFP-64_10x10mm_P0.5mm",
               pins, "mcu", fields={"MPN": "AT32F405RCT7"})
    parts = [
        C("C1", "100n", "+3V3", "GND", "mcu"), C("C2", "100n", "+3V3", "GND", "mcu"),
        C("C3", "100n", "+3V3", "GND", "mcu"), C("C4", "4.7u", "+3V3", "GND", "mcu", fp=C0603),
        C("C5", "100n", "+3.3VADC", "GND", "mcu"), C("C6", "1u", "+3.3VADC", "GND", "mcu", fp=C0603),
        Part("Y1", "Device:Crystal_GND24", "12MHz", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
             {"1": "HSE_IN", "3": "HSE_OUT", "2": "GND", "4": "GND"}, "mcu",
             fields={"MPN": "X322512MOB4SI"}, description="12 MHz, CL 12 pF (libhmk's AT32 port requires 12 MHz)"),
        C("C7", XTAL_CAP, "HSE_IN", "GND", "mcu"), C("C8", XTAL_CAP, "HSE_OUT", "GND", "mcu"),
        R("R1", "12k", "OTGHS_R", "GND", "mcu", description="USB HS PHY reference resistor",
          fields={"Tolerance": "1%"}),
        R("R2", "1k", "BOOT", "GND", "mcu", description="BOOT0 pull-down (DS v2.02 Table 9 note 7: 3.3k or less)"),
        R("R3", "10k", "USART1_RX", "+3V3", "mcu",
          description="Holds the ROM bootloader's USART1 RX (PA10) idle so noise can't select it over USB"),
        C("C9", "100n", "NRST", "GND", "mcu"),
        *status_led(),
        *[R(f"R{5 + i}", "10k", net, "+3V3", "mcu", description=f"Holds the ROM bootloader's {what} idle"
            if i == 0 else None) for i, (_, net, what) in enumerate(AT32_BOOT_RX)],
    ]
    return _module("vgacorne-module-at32", "VGACorne MCU module - AT32F405RCT7 (libhmk, USB HS)", mcu, parts,
                   ["libhmk driver at32f405xx, USB high-speed on OTGHS1 (8 kHz polling).",
                    "Not supported by QMK (only the AT32F415 is)."])


def module_f446() -> Circuit:
    """STM32F446RET6: QMK, or libhmk at USB full speed."""
    pins = {**MCU_SIGNAL_PINS, **DISPLAY_PINS,
            "1": "+3V3", "19": "+3V3", "32": "+3V3", "48": "+3V3", "64": "+3V3", "13": "+3.3VADC",
            "18": "GND", "31": "GND", "47": "GND", "63": "GND", "12": "GND",
            "30": "VCAP", "5": "HSE_IN", "6": "HSE_OUT", "44": "USB_DN", "45": "USB_DP",
            "28": "BOOT1", "43": "USART1_RX", "52": "USART3_RX"}
    mcu = Part("U1", "MCU_ST_STM32F4:STM32F446RETx", "STM32F446RET6", "Package_QFP:LQFP-64_10x10mm_P0.5mm",
               pins, "mcu", fields={"MPN": "STM32F446RET6"})
    parts = [
        C("C1", "100n", "+3V3", "GND", "mcu"), C("C2", "100n", "+3V3", "GND", "mcu"),
        C("C3", "100n", "+3V3", "GND", "mcu"), C("C4", "100n", "+3V3", "GND", "mcu"),
        C("C5", "4.7u", "+3V3", "GND", "mcu", fp=C0603),
        C("C6", "100n", "+3.3VADC", "GND", "mcu"), C("C7", "1u", "+3.3VADC", "GND", "mcu", fp=C0603),
        C("C8", "4.7u", "VCAP", "GND", "mcu", fp=C0603,
          description="VCAP_1: low-ESR ceramic, value per ST datasheet for single-VCAP packages"),
        Part("Y1", "Device:Crystal_GND24", "8MHz", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
             {"1": "HSE_IN", "3": "HSE_OUT", "2": "GND", "4": "GND"}, "mcu",
             fields={"MPN": "X32258MOB4SI"},
             description="8 MHz, CL 12 pF: matches QMK's generic STM32F446 clock tree; libhmk takes any whole MHz"),
        C("C9", XTAL_CAP, "HSE_IN", "GND", "mcu"), C("C10", XTAL_CAP, "HSE_OUT", "GND", "mcu"),
        R("R1", "10k", "BOOT", "GND", "mcu", description="BOOT0 pull-down"),
        R("R2", "10k", "BOOT1", "GND", "mcu",
          description="PB2/BOOT1 pull-down: BOOT0 = 1 only reaches the DFU bootloader with BOOT1 = 0 (RM0390)"),
        R("R3", "10k", "USART1_RX", "+3V3", "mcu",
          description="Holds the bootloader's unused USART1 RX (PA10) idle so noise can't select it (AN2606)"),
        C("C11", "100n", "NRST", "GND", "mcu"),
        *status_led(),
        R("R5", "10k", "USART3_RX", "+3V3", "mcu", description="The same for USART3 RX (PC11)"),
        Part("J2", "Connector_Generic:Conn_01x06", "Display", "vgacorne:WirePads_6x01_P1.2mm",
             {str(i + 1): net for i, net in enumerate(LEAD)}, "conn", in_bom=False,
             description="Pads for the lead to the display behind the trackpad (optional), pin for pin to J1 on its board"),
    ]
    return _module("vgacorne-module-f446", "VGACorne MCU module - STM32F446RET6 (QMK / libhmk, USB FS)", mcu, parts,
                   ["USB full-speed on PA11/PA12 (1 kHz polling).",
                    "QMK: GENERIC_STM32_F446XE board, 8 MHz HSE. libhmk: driver stm32f446xx, hse_value 8000000."])


# ---------------------------------------------------------------------------
# Adapter for the round Cirque trackpad (optional)
# ---------------------------------------------------------------------------

def cirque_adapter() -> Circuit:
    """J5's 6-pin cable to the 12-pin one of Cirque's TM040040 (trackpad.CirqueAdapter)."""
    a = CIRQUE_ADAPTER
    known = set(a.nets.values())
    # The cable from J5 comes across pin for pin, and J1 faces the other way.
    n5 = max(int(k) for k in BAY.j5_pins if k.isdigit())
    j1 = {str(n5 + 1 - int(k)): net for k, net in BAY.j5_pins.items() if net in known and k.isdigit()}
    j2 = {k: a.nets[f] for k, f in a.pad_j_pins.items() if f in a.nets}
    p = [
        Part("J1", f"Connector_Generic_MountingPin:Conn_01x{n5:02d}_MountingPin", "To J5", BAY.j5_fp,
             {**j1, "MP": "GND"}, "conn", fields={"MPN": BAY.j5_mpn},
             description=f"{a.j1_cable[0]} mm 6-pin 0.5 mm FFC, bare on the {a.j1_cable[1]} (type A), to J5 on the main "
                         "PCB. Numbered the other way round from J5: 1 here is 6 there"),
        Part("J2", f"Connector_Generic_MountingPin:Conn_01x{len(a.pad_j_pins)}_MountingPin", "To the Cirque", a.j2_fp,
             {**j2, "MP": "GND"}, "conn", fields={"MPN": a.j2_mpn},
             description=f"{a.j2_cable[0]} mm 12-pin 0.5 mm FFC, bare on {a.j2_cable[1]} (type B), to J1 on Cirque's "
                         "TM040040: same pin numbers as the pad's. 1 SCK, 2 MISO, 3 SS and 5 MOSI are SPI, "
                         "6-8 buttons: not used"),
        *[Part(f"TP{i + 1}", "Connector:TestPoint", net, "TestPoint:TestPoint_Pad_D1.5mm", {"1": net}, "test",
               in_bom=False, description="Test pad, or for a wire") for i, net in enumerate(EXPANSION)],
    ]
    blocks = [
        ("conn", "Cable connectors, both bottom contact", (20.32, 38.1), 190),
        ("test", "Test pads", (20.32, 120.0), 190),
    ]
    notes = [
        ("Lies on the floor of the right tray's hollow, under the pad. The pad must be in I2C mode (its R1 not\n"
         "fitted). The bus's pull-ups, series resistors and ESD clamps are at J5 on the main PCB.", (20.32, 170.0)),
    ]
    return Circuit("vgacorne-cirque-adapter", "VGACorne - cable adapter for the round Cirque trackpad", REV, p, blocks,
                   notes, paper="A4")


# ---------------------------------------------------------------------------
# Clip-in modules for the trackpad's bay (modules.py)
# ---------------------------------------------------------------------------

def _from_j5() -> dict[str, str]:
    """The pins of a connector that faces J5 or a TPS65 straight across a cable: numbered the other way round."""
    n = max(int(k) for k in BAY.j5_pins if k.isdigit())
    return {**{str(n + 1 - int(k)): net for k, net in BAY.j5_pins.items() if k.isdigit()}, "MP": "GND"}


def bay_dock() -> Circuit:
    """On the tray's floor: J5's cable to the spring pins a module presses on."""
    d, supply = DOCK, "+3V3_MOD"
    p = [
        Part("J1", "Connector_Generic_MountingPin:Conn_01x06_MountingPin", "To J5", BAY.j5_fp, _from_j5(), "conn",
             fields={"MPN": BAY.j5_mpn},
             description=f"{d.j1_cable[0]} mm 6-pin 0.5 mm FFC, bare on the {d.j1_cable[1]} (type A), to J5 on the main PCB. "
                         "Numbered the other way round from J5: 1 here is 6 there"),
        Part("F1", "Device:Polyfuse_Small", "0.1A PTC", PTC_FP, {"1": "+3V3", "2": supply}, "conn",
             fields={"MPN": "SMD0805-010"},
             description="0.1 A hold, 0.3 A trip: whatever touches the pins while no module covers them can't pull the supply down"),
        C("C1", "100n", supply, "GND", "conn"),
        *[Part(f"P{i + 1}", "Connector_Generic:Conn_01x01", supply if net == "+3V3" else net, f"vgacorne:SpringPin_{PIN.mpn}",
               {"1": supply if net == "+3V3" else net}, "pins", fields={"MPN": PIN.mpn}, in_bom=True,
               description="Spring-loaded pin") for i, net in enumerate(d.pins)],
    ]
    blocks = [("conn", "Cable from the main PCB's J5, bottom contact", (20.32, 38.1), 190),
              ("pins", "Spring pins, in the order a module meets them", (20.32, 110.0), 190)]
    notes = [("Lies on the floor of the right tray's hollow. A module swings down on its outer edge, so ground\n"
              "touches first and the supply last. The bus's pull-ups, series resistors and ESD clamps are at J5.",
              (20.32, 165.0))]
    return Circuit("vgacorne-bay-dock", "VGACorne - dock for the clip-in modules", REV, p, blocks, notes, paper="A4")


def bay_contacts() -> Circuit:
    """In every module: the pads the spring pins press on, and a connector for what the module carries."""
    m = BOARD
    p = [
        Part("P1", "Connector_Generic:Conn_01x06", "Spring pins",
             f"vgacorne:ContactPads_1x{len(DOCK.pins):02d}_P{DOCK.pitch:g}mm",
             {str(i + 1): net for i, net in enumerate(DOCK.pins)}, "pins", in_bom=False,
             description="Bare gold pads underneath, for the dock's spring pins"),
        Part("J2", "Connector_Generic_MountingPin:Conn_01x06_MountingPin", "To a TPS65", BAY.j5_fp, _from_j5(), "conn",
             fields={"MPN": BAY.j5_mpn},
             description=f"{m.pad_cable[0]} mm 6-pin 0.5 mm FFC, bare on {m.pad_cable[1]} (type B), to the TPS65's J1. "
                         "Numbered the other way round from the pad: 1 here is 6 there"),
        Part("J3", "Connector_Generic_MountingPin:Conn_01x06_MountingPin", "To a sensor board", SH6_FP,
             {**{str(i + 1): net for i, net in enumerate(m.j3_pins)}, "MP": "GND"}, "conn", fields={"MPN": "SM06B-SRSS-TB"},
             description="100 mm 6-pin JST-SH cable wired 1:1, to the trackball's sensor board or anything else with I2C"),
        C("C1", "1u", "+3V3", "GND", "conn", fp=C0603),
        *[Part(ref, "Mechanical:MountingHole", "M2", "MountingHole:MountingHole_2.2mm_M2", {}, "conn", in_bom=False)
          for ref in ("H1", "H2")],
    ]
    blocks = [("pins", "Contacts underneath", (20.32, 38.1), 190), ("conn", "Connectors on top: fit the one the module needs",
                                                                    (20.32, 95.0), 190)]
    notes = [("The same board in every module. Order it with gold (ENIG): the pins press on its bare pads.", (20.32, 165.0))]
    return Circuit("vgacorne-bay-contacts", "VGACorne - contact board of a clip-in module", REV, p, blocks, notes, paper="A4")


def bay_ball() -> Circuit:
    """The trackball's sensor board. PMW3610 datasheet, Fig. 6, with its supplies made from 3.3 V."""
    cable = {str(i + 1): net for i, net in enumerate(BOARD.j3_pins)}
    p = [
        Part("J1", "Connector_Generic_MountingPin:Conn_01x06_MountingPin", "To the contact board", SH6_FP,
             {**cable, "MP": "GND"}, "conn", fields={"MPN": "SM06B-SRSS-TB"},
             description="100 mm 6-pin JST-SH cable wired 1:1, to J3 on the contact board"),
        Part("U1", "vgacorne:PMW3610DM-SUDU", "PMW3610DM-SUDU", "vgacorne:PMW3610DM-SUDU",
             {"1": "VCSEL_P", "10": "VCSEL_P", "15": "VCSEL_N", "16": "VCSEL_N", "2": "I2C_SDA", "3": "I2C_SCL", "5": "I2C_RDY",
              "6": "+3V0", "7": "NRESET", "9": "VCP", "11": "GND", "12": "CP", "13": "CN", "14": "+1V8"}, "sensor",
             fields={"MPN": "PMW3610DM-SUDU"},
             description=f"With its LM18-LSI lens from the other side, {BALL.lens_gap:g} mm from the ball. Its 3-wire SPI uses the "
                         "trackpad's lines: SCL is SCLK, SDA is SDIO, RDY is NCS"),
        R("R1", "220k", "I2C_RDY", "+3V0", "sensor",
          description="Not selected unless the MCU pulls NCS low. Weaker than the MCU's own pull-down, which tells the "
                      "firmware that nothing drives the line"),
        R("R2", "100k", "NRESET", "+3V0", "sensor", description="With C1: lets go of the reset ~10 ms after the supplies are up"),
        C("C1", "100n", "NRESET", "GND", "sensor"),
        C("C2", "100n", "CP", "CN", "sensor", description="Charge pump: X7R, within 5 mm of the pins"),
        C("C3", "10u", "VCP", "GND", "sensor", fp=C0805, fields={"MPN": "GRM21BR71A106KA73L"},
          description="Charge pump's output: X7R, within 5 mm of the pin"),
        C("C4", "10n", "VCP", "GND", "sensor"),
        C("C5", "10n", "VCSEL_P", "GND", "sensor"),
        C("C6", "100n", "+1V8", "GND", "sensor"), C("C7", "4.7u", "+1V8", "GND", "sensor", fp=C0603),
        C("C8", "100n", "+3V0", "GND", "sensor"),
        Part("U2", "Regulator_Linear:XC6206PxxxMR", "XC6206P302MR", "Package_TO_SOT_SMD:SOT-23",
             {"3": "+3V3", "2": "+3V0", "1": "GND"}, "supply", fields={"MPN": "XC6206P302MR"},
             description="3.0 V for the sensor's I/O, which is only good for 3.3 V: the keyboard's 3.3 V may be a little more"),
        C("C9", "1u", "+3V3", "GND", "supply", fp=C0603), C("C10", "1u", "+3V0", "GND", "supply", fp=C0603),
        R("R3", "100", "+3V0", "V_RAMP", "supply",
          description="With C11: brings the 1.8 V up in about 2 ms. The sensor wants at least 1 ms"),
        C("C11", "22u", "V_RAMP", "GND", "supply", fp=C0805),
        Part("U3", "Regulator_Linear:XC6206PxxxMR", "XC6206P182MR", "Package_TO_SOT_SMD:SOT-23",
             {"3": "V_RAMP", "2": "+1V8", "1": "GND"}, "supply", fields={"MPN": "XC6206P182MR"}, description="1.8 V for the sensor"),
        *[Part(ref, "Mechanical:MountingHole", "M2", "MountingHole:MountingHole_2.2mm_M2", {}, "conn", in_bom=False)
          for ref in ("H1", "H2")],
    ]
    blocks = [("conn", "Cable", (20.32, 38.1), 90), ("sensor", "Sensor", (120.0, 38.1), 160),
              ("supply", "Supplies", (20.32, 110.0), 90)]
    notes = [("Screwed to the side of the ball's cup, sensor away from the ball. Paper under it sets the lens 2.4 mm from the ball.",
              (20.32, 180.0))]
    return Circuit("vgacorne-bay-ball", "VGACorne - trackball sensor board", REV, p, blocks, notes, paper="A4")


# ---------------------------------------------------------------------------
# Display in the compact case (display.py)
# ---------------------------------------------------------------------------

def display() -> Circuit:
    """J5's cable to the pins of a nice!view or a 0.91" OLED."""
    d = DISPLAY
    j1 = {k: net for k, net in BAY.j5_pins.items() if net != "TP_NRST"}
    pins = [net for m in DISPLAY_MODULES for net in m.pins]
    p = [
        Part("J1", "Connector_Generic_MountingPin:Conn_01x06_MountingPin", "To J5", BAY.j5_fp, j1, "conn",
             fields={"MPN": BAY.j5_mpn},
             description=f"{d.cable[0]} mm 6-pin 0.5 mm FFC, bare on {d.cable[1]} (type B), to J5 right underneath on the main "
                         "PCB. The cable makes a U-turn: same pin numbers as J5"),
        R("R1", "4.7k", "I2C_RDY", "GND", "conn",
          description="Tells the firmware that a display's board is here, against the MCU's pull-up of 25k at least, and "
                      "keeps the nice!view unselected"),
        C("C1", "1u", "+3V3", "GND", "conn", fp=C0603),
        Part("J2", "Connector_Generic:Conn_01x09", "Display", "vgacorne:DisplayPins_1x05_1x04",
             {str(i + 1): net for i, net in enumerate(pins)}, "pins", in_bom=False,
             description="One display, its pins to the front. 1-5 nice!view: MOSI, SCK, VCC, GND, CS. "
                         '6-9 0.91" OLED: SDA, SCL, VCC, GND'),
        *[Part(ref, "Mechanical:MountingHole", "M2.5", "MountingHole:MountingHole_2.7mm_M2.5", {}, "conn", in_bom=False)
          for ref in ("H1", "H2")],
    ]
    blocks = [("conn", "Cable from the main PCB's J5, bottom contact", (20.32, 38.1), 190),
              ("pins", "Holes for either display", (20.32, 110.0), 190)]
    notes = [("Screwed to the compact tray's corner, over J5 and the MCU module. The bus's pull-ups, series resistors and\n"
              "ESD clamps are at J5. The nice!view takes the bus's lines as SCK and MOSI, and RDY as its active-high CS.",
              (20.32, 165.0))]
    return Circuit("vgacorne-display", "VGACorne - display board for the compact case", REV, p, blocks, notes, paper="A4")


# ---------------------------------------------------------------------------
# Display behind the trackpad (corner.py)
# ---------------------------------------------------------------------------

def display_corner() -> Circuit:
    """A lead from the F446 module's display pads to a bare 1.09" OLED: its tail's connector, and
    what the SSD1312's data sheet asks for round the chip. It makes its own 7.5 V."""
    d, chip = CORNER, CORNER.panel
    n = len(chip.pins)
    p = [
        Part("J1", "Connector_Generic_MountingPin:Conn_01x06_MountingPin", "To the F446 module's J2", d.j1_fp,
             {**{str(i + 1): net for i, net in enumerate(LEAD)}, "MP": "GND"}, "conn", fields={"MPN": d.j1_mpn},
             description=f"{d.lead[0]} mm 6-wire JST SH lead with one open end, soldered to the display pads on the F446 module: "
                         "wire 1 to pad 1, and so on"),
        C("C1", "10u", "+3V3", "GND", "conn", fp=C0805, description="The booster's supply"),
        # Read against the MCU's own pull-up (30-50k) it is low, and nothing flows while the firmware drives it low
        R("R3", "4.7k", "OLED_DC", "GND", "conn", description="Tells the firmware that the display is there"),
        R("R4", "47k", "OLED_CS", "+3V3", "conn", description="Not selected while nothing drives the line: at power-on and in the bootloader"),
        Part("J2", f"Connector_Generic_MountingPin:Conn_01x{n}_MountingPin", chip.mpn, d.j2.fp, {**j2_pins(), "MP": "GND"}, "oled",
             fields={"MPN": d.j2.mpn},
             description=f"The tail of a {chip.name} {chip.mpn} (SSD1312), turned under the board. Same pin numbers as the panel's"),
        C("C2", "1u", "C2P", "C2N", "oled", fp=C0603, description="Charge pump"),
        C("C3", "1u", "C1P", "C1N", "oled", fp=C0603, description="Charge pump"),
        C("C4", "4.7u", "VCC", "GND", "oled", fp=C0805, description="The pump's 7.5 V: 50 V part, so that it keeps its value there"),
        C("C5", "4.7u", "VCOMH", "GND", "oled", fp=C0603),
        C("C6", "1u", "+3V3", "GND", "oled", fp=C0603, description="The chip's supply"),
        R("R1", "560k", "IREF", "GND", "oled", fp=R0603, description="Sets the dots' current: about 10 uA into IREF"),
        R("R2", "47k", "+3V3", "RES", "oled", description="Reset: holds RES low for some 50 ms after power-on"),
        C("C7", "1u", "RES", "GND", "oled", fp=C0603),
        *[Part(ref, "Mechanical:MountingHole", "M2.5", "MountingHole:MountingHole_2.7mm_M2.5", {}, "conn", in_bom=False)
          for ref in ("H1", "H2")],
    ]
    blocks = [("conn", "Lead from the F446 module's display pads", (20.32, 38.1), 190),
              ("oled", "The panel's tail, and the SSD1312's parts", (20.32, 100.0), 190)]
    notes = [("Screwed to the right tray's back corner, behind the trackpad, with the panel taped on top and every part\n"
              "underneath. SPI, mode 0, one way only: up to 20 MHz by the chip's data sheet.",
              (20.32, 215.0))]
    return Circuit("vgacorne-display-corner", "VGACorne - display board behind the trackpad", REV, p, blocks, notes, paper="A4")


BOARDS = {"main": main, "satellite": satellite, "link": link,
          "module_at32": module_at32, "module_f446": module_f446, "cirque_adapter": cirque_adapter,
          "bay_dock": bay_dock, "bay_contacts": bay_contacts, "bay_ball": bay_ball,
          "display": display, "display_corner": display_corner}
