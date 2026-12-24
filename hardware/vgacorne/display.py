"""The optional display in the compact right case: its board, and the window over it.

One of two displays lies upright over the MCU module, its pins to the front, soldered to
a board of its own (vgacorne-display). The board is screwed to the compact tray's solid
inner corner and takes the trackpad's connector J5, which that case leaves free. So it
stays on the tray, and the frame lifts off without a cable to unplug. The frame with the
window is a second one (``case-right-compact-frame-display``): the tray, which has the
board's threads and the cable's pocket either way, is the same without a display.

The connectors: J1 sits right above J5 and faces the same way, to the front. The cable
leaves J5, makes one U-turn and comes back into J1, so every conductor keeps its place,
and J1 has J5's pin numbers. Both take the cable's bare side down, and the turn puts the
other side down: it must be bare on opposite sides (type B). With the wrong type nothing
touches, so nothing can burn.

RDY tells the firmware what is there: a resistor on the board holds it low (display.c).

Positions are in the main PCB's coordinates (y to the front), heights above the case's
underside. The case and the board are both made from this; problems() checks it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import geometry as geo
from .trackpad import BAY, FFC_H, FFC_MOUTH, FFC_SLOT, FFC_TAIL


@dataclass(frozen=True)
class Module:
    """A display as bought, pins to the front. Lengths run to the back from the row of pins."""
    name: str
    width: float
    length: float
    pin_end: float                          # from the pins to the edge in front of them
    pins: tuple[str, ...]                   # left to right, 2.54 mm apart, centred
    pcb: float                              # its own board's thickness
    height: float                           # that board and the glass
    under: float                            # parts beneath it
    under_width: float                      # ...which get room this wide
    dark: tuple[float, float]               # the black glass: from, to
    dark_width: float
    picture: tuple[float, float]            # from, to
    picture_width: float
    picture_off: float = 0.0                # its centre, right of the module's
    grow: float = 0.0                       # what the maker says may be added to the outline

    def pin_x(self, i: int) -> float:
        return (i - (len(self.pins) - 1) / 2) * 2.54

    def outline(self, x: float, row: float) -> Polygon:
        w = self.width / 2 + self.grow / 2
        return box(x - w, row + self.pin_end - self.length - self.grow, x + w, row + self.pin_end + self.grow)

    def area(self, x: float, row: float, span: tuple[float, float], width: float) -> Polygon:
        return box(x - width / 2, row - span[1], x + width / 2, row - span[0])


# nicekeyboards.com/docs/nice-view/pinout-schematic: the drawing and the pinout. The
# panel, Sharp's LS011B7DH03, is a memory LCD of 160 x 68 dots. Its place on the board is
# "subject to positioning at time of assembly", and a V-cut may add 0.2 mm all round. Its
# cable, 9.5 mm wide, wraps round the end away from the pins. How far the other parts
# underneath spread, the drawing doesn't say.
NICE_VIEW = Module("nice!view", 14.0, 36.0, 1.3, ("I2C_SDA", "I2C_SCL", "+3V3", "GND", "I2C_RDY"), 1.0, 1.9, 1.0, 10.6,
                   (1.7, 31.03), 13.4, (3.3, 28.58), 10.744, grow=0.2)
# HS91L02W2C01 data sheet (LCSC C5248081), an SSD1306 with 128 x 32 dots. The other 0.91"
# modules with four pins in the order GND VCC SCL SDA look the same, but check theirs. The
# glass's last 3.3 mm are the driver's, and not black. Nothing is drawn underneath: 1.3 mm is
# what such modules carry (a regulator).
OLED = Module('0.91" OLED', 12.0, 38.0, 1.5, ("I2C_SDA", "I2C_SCL", "+3V3", "GND"), 1.2, 2.6, 1.3, 10.6,
              (4.0, 30.7), 11.56, (6.12, 28.5), 5.58, picture_off=-0.84)
MODULES = (NICE_VIEW, OLED)
PIN_NAMES = {NICE_VIEW.name: ("MOSI", "SCK", "VCC", "GND", "CS"), OLED.name: ("SDA", "SCL", "VCC", "GND")}


def _j5() -> tuple[float, float]:
    x, y = geo.corne(*BAY.j5)
    return geo.mirror_point(x, y) if geo.MAIN_SIDE == "right" else (x, y)


def _round(p, r: float):
    """Corners of radius ``r``, inside ones too."""
    return p.buffer(-r).buffer(2 * r, 16).buffer(-r, 16)


class Window:
    """The window over a display: a clear pane, taped into a recess flush with the frame's
    top. The ledge under it is bevelled, so that its lower edge frames the picture: seen from
    the front at a slant, an upright edge would hide the last lines."""
    window_r: float = 1.0                       # a 2 mm cutter
    pane_r: float = 1.5
    bevel: float = 0.6
    pane: float = 1.0
    bond: float = 0.1                           # clear tape or glue
    pane_gap: float = 0.1                       # all round
    ledge: float = 0.8

    def lands(self) -> tuple[float, float]:
        """How much of the ledge the pane rests on: at its ends (in x), and along its front and back."""
        raise NotImplementedError

    def _pane(self, grow: float, r: float, land: float = 0.0) -> Polygon:
        a, b = self.lands()
        w, h = self.window[0] / 2 + grow + land * a - r, self.window[1] / 2 + grow + land * b - r
        return box(self.x - w, self.window_y - h, self.x + w, self.window_y + h).buffer(r, 16)

    def hole(self) -> Polygon:
        """The window at its narrowest, at the ledge's underside."""
        return self._pane(0.0, self.window_r)

    def bevel_edge(self, beyond: float = 0.0) -> Polygon:
        """...and at its widest, at the ledge's top."""
        return self._pane(self.bevel + beyond, self.window_r + self.bevel + beyond)

    def recess(self) -> Polygon:
        return self._pane(self.bevel, self.pane_r, 1.0)

    def pane_outline(self) -> Polygon:
        return self._pane(self.bevel - self.pane_gap, self.pane_r - self.pane_gap, 1.0)

    def ledge_z(self, stack) -> tuple[float, float]:
        top = stack.case_height - self.pane - self.bond
        return top - self.ledge, top


@dataclass(frozen=True)
class Display(Window):
    pcb: float = 1.6
    # Both modules are centred here, half way between the cavity's wall and the frame's
    # edge round the keys. Each has its own row of holes. The OLED's is 1.8 mm further
    # front and half a pitch over: that puts either glass right under the window, and
    # leaves 0.5 mm between the pads.
    x: float = 162.0
    rows: tuple[float, float] = (71.0, 72.8)
    # Under the display the board is open, for the parts on its back. Its edges, and all
    # of the front end, carry it.
    opening: tuple[float, float] = (156.4, 167.6)
    opening_front: float = 68.6
    # The screws, the frame's own kind but shorter: M2.5 x 5 into the tray's corner
    holes: tuple[tuple[float, float], ...] = ((147.2, 39.2), (149.2, 57.5))
    hole_d: float = 2.7
    head: tuple[float, float] = (4.7, 1.4)      # ISO 7380
    screw: float = 5.0
    # The cable
    cable: tuple[int, str] = (30, "opposite sides")
    cable_w: float = 3.5
    loop: tuple[float, float] = (10.9, 0.9)     # how far it bulges in front of J5's mouth, and past the two slots (see problems)
    pocket_room: tuple[float, float] = (0.9, 1.0)   # beside the cable, and in front of it and below
    window: tuple[float, float] = (11.3, 26.3)
    window_y: float = 55.2
    land: float = 1.5                           # the pane rests on this much of the ledge
    hollow_gap: float = 0.5                     # in the frame, round the board and either module

    # -- the board -----------------------------------------------------------

    @property
    def j1(self) -> tuple[float, float]:
        return _j5()

    def outline(self) -> Polygon:
        x, y = self.j1
        a, b = self.opening
        body = box(145.0, 36.3, 170.0, 74.4).difference(box(a, 30.0, b, self.opening_front))
        ear = box(x - 5.5, 37.6, 150.0, y + FFC_MOUTH + 0.5)
        return _round(unary_union([body, ear]), 1.0).simplify(0.002)

    def pin(self, module: Module, i: int) -> tuple[float, float]:
        return self.x + module.pin_x(i), self.rows[MODULES.index(module)]

    def module_outline(self, module: Module) -> Polygon:
        return module.outline(self.x, self.rows[MODULES.index(module)])

    def connector(self) -> Polygon:
        x, y = self.j1
        return box(x - 4.3, y - 0.75, x + 4.3, y + FFC_MOUTH)

    # -- the case --------------------------------------------------------------

    def cable_room(self) -> Polygon:
        x, y = self.j1
        w = self.cable_w / 2
        return box(x - w, y + FFC_MOUTH - 1.0, x + w, y + FFC_MOUTH + self.loop[0])

    def pocket(self) -> Polygon:
        """In the tray, for the cable's turn. Its open end runs into J5's cavity."""
        x0, y0, x1, y1 = self.cable_room().bounds
        side, front = self.pocket_room
        return _round(box(x0 - side, y0, x1 + side, y1 + front), 1.5)

    def pocket_z(self, stack) -> float:
        return stack.pcb_bottom + stack.pcb + FFC_SLOT - self.loop[1] - self.pocket_room[1]

    def hollow(self) -> Polygon:
        """In the frame, up to the roof."""
        return _round(unary_union([self.outline(), self.pocket().buffer(self.hollow_gap / 2),
                                   *[self.module_outline(m) for m in MODULES]]).buffer(self.hollow_gap, 16), 1.5)

    def cuts(self, stack) -> list[tuple[Polygon, float]]:
        """The frame's hollow, and up to where: the roof."""
        return [(self.hollow(), stack.case_height - stack.roof)]

    def lands(self) -> tuple[float, float]:
        return self.land, self.land

    # -- checks ----------------------------------------------------------------

    def problems(self, stack) -> list[str]:
        """Do both displays show in the window, and does everything have its room?"""
        out = []
        board, hole = self.outline(), self.hole()
        z, j5_top = stack.plate_bottom, stack.pcb_bottom + stack.pcb + FFC_H
        under, _ = self.ledge_z(stack)
        if board.geom_type != "Polygon":
            out.append("the board is in pieces")
        if z - j5_top < 1.0 or z - stack.module_top < 0.5:
            out.append("the board is too close to J5 or the MCU module")
        if z - self.pocket_z(stack) > 9.0 or self.pocket_z(stack) < stack.floor + 2.0:
            out.append("the cable's pocket is too deep")
        for m, row in zip(MODULES, self.rows):
            glass = z + self.pcb + m.height
            picture = m.area(self.x + m.picture_off, row, m.picture, m.picture_width)
            dark = m.area(self.x, row, m.dark, m.dark_width)
            if not hole.contains(picture) or not box(*hole.bounds).contains(picture.buffer(0.25, join_style="mitre")):
                out.append(f"{m.name}: the window hides part of the picture")
            if hole.difference(dark).area > 0.02 * hole.area:
                out.append(f"{m.name}: the window shows more than its glass")
            if under - glass < 0.3:
                out.append(f"{m.name}: only {under - glass:.2f} mm between its glass and the window's ledge")
            # The glass, seen from the front 40 degrees off the upright: how much of the picture's end is hidden?
            hidden = (under + self.ledge - self.bevel - glass) * math.tan(math.radians(40)) - (hole.bounds[3] - picture.bounds[3])
            if hidden > 1.0:
                out.append(f"{m.name}: the window's edge hides {hidden:.1f} mm of the picture from where you sit")
            a, b = self.opening
            if (b - a - m.under_width) / 2 < 0.2 or z + self.pcb - m.under < stack.module_top + 0.5:
                out.append(f"{m.name}: no room for the parts on its back")
            if (m.width - (b - a)) / 2 < 0.35:
                out.append(f"{m.name}: nothing under its long edges")
        gap = min(math.dist(self.pin(NICE_VIEW, i), self.pin(OLED, k)) for i in range(5) for k in range(4)) - 1.7
        if gap < 0.4:
            out.append(f"only {gap:.2f} mm between the two rows' pads")
        for x, y in self.holes:
            if not board.contains(Point(x, y).buffer(self.head[0] / 2 + 0.3)):
                out.append("a screw's head doesn't fit on the board")
        if self.cable_room().intersection(box(*board.bounds).intersection(board)).area > 1.6 * self.cable_w:
            out.append("the board is in the way of the cable's turn")
        reach, past = cable_loop(self.cable[0], self.slot_step(stack))
        if reach > self.loop[0] or past > self.loop[1]:
            out.append(f"the cable bulges {reach:.1f} mm to the front and {past:.1f} past its slots")
        return out

    def slot_step(self, stack) -> float:
        """From J5's slot up to J1's."""
        return stack.plate_bottom + self.pcb - (stack.pcb_bottom + stack.pcb)


def cable_loop(length: float, step: float, n: int = 60) -> tuple[float, float]:
    """A cable between two connectors one above the other that face the same way, as a
    springy strip clamped in both: how far it reaches in front of them, and past them up
    and down. The least 3 mm goes into each, and its stiff ends stand out 1 mm."""
    free, stiff = length - 2 * 3.0, 1.0
    h = (free - 2 * stiff) / n
    # Angles of the pieces, from 0 to 180 degrees. The shape is symmetrical, so one
    # number decides it: how much it bulges. Bending energy is least for angles that
    # follow a pendulum's equation; solve that by shooting.
    def shape(force: float) -> list[float]:
        lo, hi = -5.0, 5.0      # first bend, rad per piece
        for _ in range(80):
            bend = (lo + hi) / 2
            a, da = 0.0, bend
            for _ in range(n // 2):
                a += da
                da += force * math.cos(a)
            lo, hi = (bend, hi) if a < math.pi / 2 else (lo, bend)
        angles, a, da = [], 0.0, (lo + hi) / 2
        for _ in range(n // 2):
            angles.append(a + da / 2)
            a += da
            da += force * math.cos(a)
        return angles

    def rise(force: float) -> float:
        return 2 * h * sum(math.sin(a) for a in shape(force))

    lo, hi = -0.02, 0.02        # the force that pushes the two ends together, or apart
    up = rise(hi) > rise(lo)
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if (rise(mid) < step) == up else (lo, mid)
    y = z = low = 0.0
    for a in shape((lo + hi) / 2):
        y, z = y + h * math.cos(a), z + h * math.sin(a)
        low = min(low, z)
    return y + stiff, -low


DISPLAY = Display()
