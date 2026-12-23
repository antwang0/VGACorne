"""The optional trackpad on the main half: the bay it drops into, and the pads that fit.

BAY is fixed: the opening in the case and the FFC connector J5 on the main PCB.
The case and the boards are made from it alone, so they never depend on the pad.

MODEL picks one of PADS: its QMK driver and settings (qmk.py), and what the
render shows. To swap pads, change MODEL and run ``generate.py firmware``.

Every pad comes on a plate of the same outline and thickness, taped down flush
in the bay: glued under a plain cover, or flush in a hole in the plate with a
second plate behind. mechanical.py draws the plates, padplate.py models them.

Positions are in the left-half Corne frame, like geometry.py, and are mirrored
onto the main half.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import geometry as geo


def _rect(centre: tuple[float, float], size: tuple[float, float], r: float, side: str, grow: float = 0.0) -> Polygon:
    (cx, cy), (w, h) = geo.corne(*centre), size
    p = box(cx - w / 2 + r, cy - h / 2 + r, cx + w / 2 - r, cy + h / 2 - r).buffer(r + grow, 16)
    return geo.mirror(p) if side == "right" else p


@dataclass(frozen=True)
class Bay:
    """A counterbore for the plate, flush with the case top, over a well right
    through the frame for what hangs under it. mm."""
    # Landscape, right beside Y/H/N (3.9 mm of aluminium to the keys' opening) over
    # the tab, spanning the three rows: the index finger slides straight onto it.
    # geometry.BAY_BACKSET makes room behind it; the tilted thumb key sets how low
    # it can go.
    centre: tuple[float, float] = (16.14, 6.2)
    plate: tuple[float, float] = (71.0, 55.0)
    plate_r: float = 6.8
    plate_t: float = 1.0
    bond: float = 0.15              # tape under the plate's rim, and between the plates
    gap: float = 0.2                # round the plate
    # The well takes modules up to 65.8 x 49.8 mm (Cirque's TM5957, the largest of
    # the "65 x 49" ones) with 0.3 mm to spare all round, and leaves the plate a
    # 2.5 mm ledge. Its corners are as tight as a 3 mm cutter goes, for square modules.
    well: tuple[float, float] = (66.4, 50.4)
    well_r: float = 1.6
    # Lowest a pad may hang below the case top: the tray's wall is at 6.5 mm, the
    # MCU module at 7.3 and J5 at 8.
    depth: float = 6.4
    # J5, on the PCB tongue under the pad. Its place and pin order suit the TPS65,
    # whose own connector sits right over it; the round Cirque takes CirqueAdapter.
    j5: tuple[float, float] = (8.9, -12.8)
    j5_mouth: tuple[float, float] = (0, 1)
    j5_fp: str = "Connector_FFC-FPC:Jushuo_AFC07-S06FCA-00_1x6-1MP_P0.50_Horizontal"
    j5_mpn: str = "AFC07-S06FCA-00"  # LCSC C262553 (fab.py)
    j5_pins: dict[str, str] = field(default_factory=lambda: {
        "1": "I2C_RDY", "2": "TP_NRST", "3": "GND", "4": "+3V3", "5": "I2C_SCL", "6": "I2C_SDA", "MP": "GND"})
    # The tray's wall stands 1.9 mm in front of J5 and 2.5 mm above its cable, whose
    # end is stiff: a slot this wide lets it straight out into the tray's hollow.
    j5_slot: float = 10.0
    j5_note: str = ("6-pin 0.5 mm FFC to the TPS65's J1: 1 RDY, 2 NRST, 3 GND, 4 VDDHI, 5 SCL, 6 SDA. "
                    "Same-side (type A) cable folded back under the module; check the pin order on a paper mock-up. "
                    "The round Cirque's goes to J1 of vgacorne-cirque-adapter")

    @property
    def recess(self) -> float:
        """Depth of the counterbore."""
        return self.plate_t + self.bond

    def outline(self, side: str = geo.MAIN_SIDE, grow: float = 0.0) -> Polygon:
        """The plate."""
        return _rect(self.centre, self.plate, self.plate_r, side, grow)

    def counterbore(self, side: str = geo.MAIN_SIDE) -> Polygon:
        return self.outline(side, self.gap)

    def hollow(self, side: str = geo.MAIN_SIDE, grow: float = 0.0) -> Polygon:
        """The well."""
        return _rect(self.centre, self.well, self.well_r, side, grow)


BAY = Bay()

# The FFC connectors' KiCad footprints, mouth down at 0 degrees: origin to the mouth, and to the pads' far ends.
FFC_MOUTH, FFC_TAIL = 3.65, 2.25
FFC_H = 2.0                         # height above the board
FFC_SLOT = 1.0                      # the cable's


@dataclass(frozen=True)
class CirqueAdapter:
    """The board between J5's cable and the round Cirque's own: tape it to the
    floor of the tray's hollow, under the pad.

    Both cables run straight, without a twist, so the order of the pins follows
    from the places alone (checks.cirque_adapter works it out on the boards):
    - J1 faces J5 across the tray's wall, same x. Both take the cable's bare side
      down: a same-side (type A) cable, 30 mm. It crosses pin for pin in place, so
      J1's numbers run the other way round.
    - J2 is level with the pad's connector, 22 mm to the side away from the keys.
      That connector is upright (Molex 78127-1128): the cable comes straight down
      out of the pad with its bare side to the pad's rim, and turns away from the
      keys, which leaves the bare side up. J2 wants it down: an opposite-side
      (type B) cable. 50 mm leaves room to plug it in with the pad lifted; 40 also
      does, 60 would run into J5's. J2 has the pad's own pin numbers.
    With the wrong type of cable nothing touches, so nothing can burn.
    """
    j1: tuple[float, float] = (8.9, 16.4)
    j1_mouth: tuple[float, float] = (0, -1)
    j2: tuple[float, float] = (46.65, 9.5)
    j2_mouth: tuple[float, float] = (-1, 0)
    j2_fp: str = "vgacorne:Jushuo_AFC07-S12FCA-00_1x12-1MP_P0.50_Horizontal"
    j2_mpn: str = "AFC07-S12FCA-00"  # LCSC C262559 (fab.py)
    j1_cable: tuple[int, str] = (30, "same side")       # length in mm, and which sides its two ends are bare on
    j2_cable: tuple[int, str] = (50, "opposite sides")
    pcb: float = 1.6
    tape: float = 0.5               # under it: thin foam tape
    # The pad's own connector, from the pad's centre: 15.1 and 15.9 mm on the two
    # drawings in Cirque's TM040040 specification 1.1, right way up. Pin 1 is at the front.
    pad_j: tuple[float, float] = (15.5, 0.0)
    pad_j_pins: dict[str, str] = field(default_factory=lambda: {
        "1": "SCK", "2": "MISO", "3": "SS", "4": "DR", "5": "MOSI", "6": "BTN2", "7": "BTN3", "8": "BTN1",
        "9": "SCL", "10": "SDA", "11": "GND", "12": "VDD"})
    # What J5 calls the ones this board uses. DR is high while there is data, as the TPS65's RDY.
    nets: dict[str, str] = field(default_factory=lambda: {
        "DR": "I2C_RDY", "SCL": "I2C_SCL", "SDA": "I2C_SDA", "GND": "GND", "VDD": "+3V3"})

    def outline(self, side: str = geo.MAIN_SIDE) -> Polygon:
        """A bar with a connector at each end: the pad's cable bends down to the tray's floor beside it."""
        (ax, ay), (bx, by) = geo.corne(*self.j1), geo.corne(*self.j2)
        front = ay + 8.2
        back, end = ay - FFC_MOUTH - 0.5, ax + 4.8
        j1 = box(ax - 5.2, back, end, front)
        j1 = j1.difference(Polygon([(end - 1.5, back), (end, back), (end, back + 1.5)]))  # clear of the pad's cable
        p = unary_union([j1,
                         box(bx - FFC_MOUTH - 2.0, by - 6.6, bx + FFC_TAIL + 0.4, front),  # J2
                         box(ax - 5.2, by + 6.0, bx + FFC_TAIL + 0.4, front)])    # the bar
        p = p.buffer(-1.0).buffer(2.0).buffer(-1.0)  # corners r 1, for a 2 mm router
        return geo.mirror(p) if side == "right" else p

    def connectors(self, side: str = geo.MAIN_SIDE) -> Polygon:
        (ax, ay), (bx, by) = geo.corne(*self.j1), geo.corne(*self.j2)
        p = unary_union([box(ax - 4.3, ay - FFC_MOUTH, ax + 4.3, ay + 0.75),
                         box(bx - FFC_MOUTH, by - 5.8, bx + 0.75, by + 5.8)])
        return geo.mirror(p) if side == "right" else p

    def j5_cable(self, side: str = geo.MAIN_SIDE) -> Polygon:
        """Room for the cable between J5 and J1: 3.5 mm wide."""
        (ax, ay), (_, y) = geo.corne(*self.j1), geo.corne(*BAY.j5)
        p = box(ax - 2.25, y + FFC_MOUTH, ax + 2.25, ay - FFC_MOUTH)
        return geo.mirror(p) if side == "right" else p

    def pad_cable(self, side: str = geo.MAIN_SIDE, beyond: float = 0.0) -> Polygon:
        """Room for the one between J2 and the pad: 6.5 mm wide. A 50 mm cable with 3 mm
        of stiff end bulges 7.2 mm past the pad's connector, or not at all with more (worked
        out as a springy strip, bending no tighter than r 2). ``beyond`` leaves out that much at J2."""
        (x, y), (bx, by) = PADS["cirque40"].centre(), geo.corne(*self.j2)
        p = box(x + self.pad_j[0] - 7.2, min(y, by) - 3.75, bx - FFC_MOUTH - beyond, max(y, by) + 3.75)
        return geo.mirror(p) if side == "right" else p

    def problems(self) -> list[str]:
        side, out = geo.MAIN_SIDE, []
        if not BAY.hollow(side).contains(self.outline(side)):
            out.append("Cirque adapter: doesn't go in through the well")
        bend = self.pad_cable(side, beyond=2.0)  # the board reaches 2 mm past J2
        for what, there in (("the adapter", self.outline(side)), ("the main PCB", geo.pcb_outline(side)),
                            ("the MCU module", geo.module_rect(side)), ("J5's cable", self.j5_cable(side))):
            if bend.intersection(there).area > 0.01:
                out.append(f"Cirque adapter: {what} is in the way of the pad's cable")
        return out


CIRQUE_ADAPTER = CirqueAdapter()


@dataclass(frozen=True)
class Pad:
    """A trackpad as mounted in the bay."""
    name: str
    mpn: str
    shape: str                      # module outline: "circle" or "rect"
    size: tuple[float, float]       # (d, d) or (width, height) as mounted, mm
    corner_r: float
    depth: float                    # from the case top to its lowest part
    flush: bool = False             # its own face is the surface, in a hole in the plate; else under a plain cover
    rim: float = 0.0                # flush pads: the flat edge underneath that rests on the back plate
    offset: tuple[float, float] = (0.0, 0.0)  # from the bay's centre, left-half frame (-x is nearer the keys)
    data_ready: bool = False        # it drives J5's RDY line high while it has data to read
    qmk_driver: str = ""
    qmk_defines: list[str] = field(default_factory=list)
    gloss: bool = False             # render: etched glass rather than textured plastic

    HOLE_GAP = 0.2                  # round a flush pad
    BACK_GAP = 0.3                  # from the back plate to the well
    BACK_T = 2.0

    def centre(self) -> tuple[float, float]:
        return geo.corne(BAY.centre[0] + self.offset[0], BAY.centre[1] + self.offset[1])

    def outline(self, side: str = geo.MAIN_SIDE, grow: float = 0.0) -> Polygon:
        """The module."""
        centre = (BAY.centre[0] + self.offset[0], BAY.centre[1] + self.offset[1])
        if self.shape == "circle":
            p = Point(*self.centre()).buffer(self.size[0] / 2 + grow, 64)
            return geo.mirror(p) if side == "right" else p
        return _rect(centre, self.size, self.corner_r, side, grow)

    def plate(self, side: str = geo.MAIN_SIDE) -> Polygon:
        """The plate flush with the case top."""
        whole = BAY.outline(side)
        return whole.difference(self.outline(side, self.HOLE_GAP)) if self.flush else whole

    def back(self, side: str = geo.MAIN_SIDE) -> Polygon | None:
        """Flush pads: the plate behind, taped to the first one. The pad's rim rests on it."""
        if not self.flush:
            return None
        return BAY.hollow(side, -self.BACK_GAP).difference(self.outline(side, -self.rim))

    def problems(self) -> list[str]:
        """Why it wouldn't fit the bay."""
        out = []
        if self.depth > BAY.depth:
            out.append(f"{self.name}: {self.depth:g} mm deep, the bay takes {BAY.depth:g}")
        if not BAY.hollow(grow=-0.1).contains(self.outline()):
            out.append(f"{self.name}: too big for the well")
        if self.flush:
            rest = self.outline().difference(self.outline(grow=-self.rim)).intersection(self.back()).area
            if rest < 0.999 * self.outline().difference(self.outline(grow=-self.rim)).area:
                out.append(f"{self.name}: its rim isn't on the back plate all round")
            if not BAY.outline(grow=-3.0).contains(self.outline()):
                out.append(f"{self.name}: too little plate beside it")
        return out


PADS = {
    # Azoteq TPS65 (IQS550). Azoteq EOL'd it in 2024 (GR-Trackpad65 is an open
    # clone). The -201A variant has no overlay, so it is glued under the plain
    # cover, 3 mm bigger all round. Azoteq: ground within 5 mm of the electrodes
    # costs edge sensitivity. The aluminium is 3.2 mm away at the surface, and the
    # ledge under the cover comes to 0.7 mm from the module's edge. Module
    # 2.03 mm with adhesive; its 2 mm ZIF (J1) and the FFC's fold under it need
    # ~4.7 mm below the cover. J1 sits 9.2 mm in from a long edge, 25.3 mm from an
    # end: turn the module so that is the back edge and the end nearer the keys,
    # which puts J1 right over J5.
    "tps65": Pad(
        name="Azoteq TPS65", mpn="TPS65-201A-S",
        shape="rect", size=(65.0, 49.0), corner_r=3.8, depth=5.7, gloss=True, data_ready=True,
        qmk_driver="azoteq_iqs5xx",
        qmk_defines=["AZOTEQ_IQS5XX_TPS65 // landscape; if both axes come out reversed add AZOTEQ_IQS5XX_ROTATION_180"],
    ),
    # Cirque Pinnacle Gen2, 40 mm round, flat overlay (TM040040 spec 1.1): 0.99 mm
    # board + overlay, 5.15 +/-0.2 in all, the parts kept 2 mm in from the rim. It
    # sits at the keys' end of the bay, level with the H row, right way up: that
    # puts its connector over the tray's hollow, which its cable needs
    # (CirqueAdapter). Cirque asks for no metal bezel: the aluminium is 4 mm away at
    # the surface, 1.9 mm at the ledge under the plate.
    "cirque40": Pad(
        name="Cirque TM040040 (Gen2, flat overlay)", mpn="TM040040-2023-302",
        shape="circle", size=(40.0, 40.0), corner_r=20.0, depth=5.35,
        flush=True, rim=2.0, offset=(-11.0, 3.3),
        qmk_driver="cirque_pinnacle_i2c",
        qmk_defines=["CIRQUE_PINNACLE_DIAMETER_MM 40", "CIRQUE_PINNACLE_TAP_ENABLE",
                     "POINTING_DEVICE_GESTURES_SCROLL_ENABLE // circular scroll round the rim"],
    ),
}

# Pads we have no driver or no unit of, kept here so the bay stays big enough:
# case3d checks these too (firmware/pointing-devices.md). Both under the plain
# cover: Cirque wants its rectangular pads held from behind, and the well leaves
# no room for a frame beside them.
CANDIDATES = {
    # 5.5 mm at its connector with Cirque's 0.3 mm plastic overlay, so 5.2 without.
    # That connector comes over the hollow in the tray, whichever way round it goes in.
    # Its corners are really notched, for 3.2 mm posts.
    "tm065049-2": Pad(name="Cirque TM065049-2 (Gen4), no overlay", mpn="TM065049-2",
                      shape="rect", size=(65.0, 49.0), corner_r=1.6, depth=6.35),
    # 65.80 x 49.80 x 4.80 mm at most, from its product page; corners assumed.
    "tm5957": Pad(name="Cirque TM5957 (Gen2/Gen3)", mpn="TM5957",
                  shape="rect", size=(65.8, 49.8), corner_r=1.0, depth=5.95),
}

MODEL = PADS["tps65"]
