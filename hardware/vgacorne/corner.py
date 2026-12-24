"""The optional display in the full right case: a 1.09" OLED behind the trackpad.

The case's outline fills the corner beside the VGA plug, and the display lies in there
across the keyboard, centred behind the trackpad. It is a bare glass panel with a tail of
its own, stuck onto a board (vgacorne-display-corner) that is screwed to the tray. The
frame over it has a window (``case-right-frame-display``); the tray, with the board's two
threads and the room for its cable, is the same without a display.

The panel's tail leaves it at the end away from the plug, turns under the board and goes
into J2 on the board's underside, where all the parts are. A lead with four wires joins J1
to the main PCB's expansion pads (circuits.EXPANSION): the trackpad's I2C bus. The
trackpad keeps J5 and its cable to itself.

Under the frame's ledge for the trackpad's plate there is only room for the board and its
screws' heads, not for the panel. So the hollow in the frame has two depths (``low`` and
``high``).

Positions are in the main PCB's coordinates (y to the front), heights above the case's
underside. The case and the board are both made from this; problems() checks it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import geometry as geo
from .display import Window, _round
from .trackpad import BAY, FFC_H, FFC_MOUTH, FFC_SLOT, FFC_TAIL


@dataclass(frozen=True)
class Panel:
    """A bare OLED panel as drawn: upright, the tail at the lower end. Lengths run down from its upper end."""
    name: str
    mpn: str
    size: tuple[float, float]               # width, length
    tolerance: float                        # of both
    height: float
    glass: float                            # from its back to the side of the front glass that the tail is stuck to
    lit: tuple[float, float]                # the picture: from, to
    lit_width: float
    dark: tuple[float, float]               # the polarizer
    dark_width: float
    tail: float                             # its length beyond the glass...
    tail_tolerance: float
    tail_wide: tuple[float, float, float]   # ...so wide at first, over this length, and down to its end's width after that one
    tail_end: float
    stiff: float                            # the stiffener at its end
    pins: tuple[str, ...]                   # 1 at the left. The contacts are on the back


# longtech-display.com, LGO64128B-109: the drawing and the pins. An SSD1312 with 64 x 128
# dots. Panels that look the same are sold by others for SPI only: with 14 or 15 pins, or
# another chip (CH1115). This one's IM1 chooses: high is I2C.
LGO64128B = Panel('1.09" OLED', "LGO64128B-109", (14.0, 31.96), 0.2, 1.2, 0.5, (1.6, 27.18), 10.86, (0.3, 28.6), 13.4,
                  21.5, 0.5, (11.48, 3.0, 7.0), 8.5, 5.5,
                  ("C2P", "C2N", "C1P", "C1N", "VBAT", "VPP", "VCOMH", "IREF", "VSS", "IM1", "CS", "DC", "RES", "VDD", "SCL", "SDA"))


@dataclass(frozen=True)
class Corner(Window):
    panel: Panel = LGO64128B
    pcb: float = 1.6
    tape: float = 1.0                           # foam tape between the board and the panel
    # The panel's end without the tail, as far towards the VGA plug as the frame's screw there
    # allows: that puts the picture's middle 0.4 mm from the trackpad's. In y, the window is
    # half way between the round along the case's back edge and the trackpad's counterbore.
    end: float = 147.8
    y: float = 30.45
    gap: float = 0.4                            # in the frame, round the board and the panel...
    end_gap: float = 0.47                       # ...and beside the panel at that end
    hollow_r: float = 1.0                       # its corners: a 2 mm cutter, or they would touch the glass's
    # The board: under the panel, with an ear for a screw at the plug's end, and past the
    # tail's turn a rail to the other screw
    back: float = 23.35
    front: float = 39.4
    ear: tuple[float, float] = (153.2, 30.4)    # to this x, and from this y on
    lobe: tuple[float, float] = (106.9, 34.0)
    rail: float = 36.7                          # from this y on
    turn: tuple[float, float] = (112.6, 116.3)  # between these x, the tail
    holes: tuple[tuple[float, float], ...] = ((109.7, 36.7), (150.38, 34.0))
    hole_d: float = 2.7
    head: tuple[float, float] = (4.7, 1.4)      # M2.5 x 5, ISO 7380: as the compact case's display
    screw: float = 5.0
    j2_x: float = 129.15                        # the tail's connector, facing it, level with the panel
    j2_fp: str = "vgacorne:Jushuo_AFC07-S16FCA-00_1x16-1MP_P0.50_Horizontal"
    j2_mpn: str = "AFC07-S16FCA-00"
    j1: tuple[float, float] = (140.0, 36.2)     # the lead's, facing the front
    j1_fp: str = "Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal"
    j1_mpn: str = "SM04B-SRSS-TB"
    j1_size: tuple[float, float, float] = (6.0, 4.25, 2.95)
    j1_mouth: float = 2.575                     # from its origin
    parts_h: float = 1.5                        # the others: 0805 capacitors
    lead: tuple[int, float] = (100, 1.1)        # length as sold, and one wire's thickness
    # The main PCB's expansion pads, TP16 to TP19, on its underside (checks.py compares)
    pad_row: tuple[float, float, float] = (153.6, 51.52, -2.54)
    # The case: the corner's own radius (the front one's too). A ninth screw for the frame,
    # and beside the window a place for the one at the plug: the bay behind the VGA board is
    # 2.25 mm wider than the board, so its corner is filled in. In the tray, a pocket for
    # what hangs under the board. Its end is a trough along the main PCB's tongue: the lead
    # comes down in it and goes to the expansion pads.
    corner_r: float = 10.0
    frame_screws: tuple[tuple[float, float], ...] = ((102.5, 28.2), (151.4, 24.47))
    bay_corner: tuple[float, float, float, float] = (150.0, 20.0, 155.0, 29.0)
    pocket_x: tuple[float, float] = (110.4, 146.5)
    pocket_back: float = 23.25
    trough: tuple[float, float, float, float] = (135.5, 38.6, 152.4, 43.5)
    trough_r: float = 2.0
    solid: float = 3.2                          # round a screw's hole, in the tray
    ledge_under_pad: float = 2.0                # the frame keeps this much under the trackpad's counterbore
    window: tuple[float, float] = (26.1, 11.4)
    land: tuple[float, float] = (1.8, 0.6)      # the pane is held at its ends

    # -- the panel ---------------------------------------------------------------

    @property
    def x(self) -> float:
        """The picture's middle, and the window's."""
        return self.end - sum(self.panel.lit) / 2

    @property
    def window_y(self) -> float:
        return self.y

    def lands(self) -> tuple[float, float]:
        return self.land

    def _along(self, span: tuple[float, float], width: float) -> Polygon:
        return box(self.end - span[1], self.y - width / 2, self.end - span[0], self.y + width / 2)

    def panel_outline(self) -> Polygon:
        return self._along((0.0, self.panel.size[1]), self.panel.size[0])

    def picture(self) -> Polygon:
        return self._along(self.panel.lit, self.panel.lit_width)

    @property
    def glass_end(self) -> float:
        """The panel's end with the tail."""
        return self.end - self.panel.size[1]

    def pin(self, i: int) -> float:
        """Where the tail's conductor ``i`` (from 0) lies in y. Upright and seen from the front, 1 is
        at the left; with the tail to the left, at the back. The turn under the board doesn't change that."""
        return self.y + (i - (len(self.panel.pins) - 1) / 2) * 0.5

    # The tail -------------------------------------------------------------------

    @property
    def j2_mouth(self) -> float:
        return self.j2_x - FFC_MOUTH

    @property
    def tail_step(self) -> float:
        """From where it leaves the glass down to J2's slot."""
        return self.pcb + self.tape + self.panel.glass + FFC_SLOT

    def tail_reach(self) -> float:
        """No further than this beyond the glass, however it curls: straight out, down and straight back."""
        p = self.panel
        free = p.tail + p.tail_tolerance - 3.0          # the least that goes into J2
        return (free - (self.j2_mouth - self.glass_end) - self.tail_step) / 2

    def tail_room(self) -> Polygon:
        """In plan, all of it: the turn, and what lies under the board."""
        end = self.panel.tail_end / 2 + 0.5
        return unary_union([self.turn_room(), box(self.glass_end, self.y - end, self.j2_mouth, self.y + end)])

    def turn_room(self) -> Polygon:
        wide = self.panel.tail_wide[0] / 2 + 0.25
        return box(self.glass_end - self.tail_reach(), self.y - wide, self.glass_end, self.y + wide)

    # -- the board ---------------------------------------------------------------

    def outline(self) -> Polygon:
        a, b = self.turn
        (ex, ey), (lx, ly) = self.ear, self.lobe
        p = unary_union([box(b, self.back, self.end, self.front),
                         box(self.end - 5.0, ey, ex, self.front),
                         box(a - 1.0, self.rail, b + 1.0, self.front),
                         box(lx, ly, a, self.front)])
        return _round(p, 1.0).simplify(0.002)

    def connectors(self) -> tuple[Polygon, Polygon]:
        """The lead's and the tail's, on the underside."""
        (x, y), (w, d, _) = self.j1, self.j1_size
        n = (len(self.panel.pins) - 1) * 0.25 + 3.05
        return (box(x - w / 2, y + self.j1_mouth - d, x + w / 2, y + self.j1_mouth),
                box(self.j2_mouth, self.y - n, self.j2_x + FFC_TAIL, self.y + n))

    def lead_room(self) -> Polygon:
        """In front of J1: the plug's end and the wires as they turn down into the trough."""
        x, y = self.j1
        return box(x - 2.6, y + self.j1_mouth, x + 2.6, y + self.j1_mouth + 3.6)

    def parts_room(self) -> Polygon:
        """The small parts' place, beside J2's pins."""
        j1, x0 = self.connectors()[0], self.j2_x + FFC_TAIL + 0.3
        return unary_union([box(x0, self.back + 0.7, 143.4, j1.bounds[1] - 0.3), box(x0, self.back + 0.7, j1.bounds[0] - 0.8, 37.6)])

    def pads(self) -> list[tuple[float, float]]:
        x, y, step = self.pad_row
        return [(x, y + i * step) for i in range(4)]

    def lead_way(self) -> Polygon:
        """Along the trough's floor, from under J1 to the main PCB's edge near the pads."""
        x, _ = self.j1
        _, y0, x1, y1 = self.trough
        return box(x - 2.6, y0 + 0.9, x1 - 2.5, y1 - 0.9)

    # -- the case ----------------------------------------------------------------

    def fill(self, outer: Polygon, face: float) -> Polygon:
        """The case's outline with the corner filled in, straight from the back face to the side."""
        x0 = outer.bounds[0]
        (_, cy), r = geo.corne(*BAY.centre), self.corner_r
        whole = box(x0, face, self.ear[0] + 20.0, cy)
        return unary_union([outer, whole.buffer(-r).buffer(r, 32), box(x0 + r, face, self.ear[0] + 20.0, cy)])

    def cavity(self, inner: Polygon, tool_r: float) -> Polygon:
        """The case's cavity without the bay's corner."""
        return inner.difference(box(*self.bay_corner)).buffer(-tool_r).buffer(tool_r, 16)

    def solids(self) -> Polygon:
        """What the tray's pocket leaves standing: a block under the outer end with the frame's
        ninth screw, round the board's threads, and at the plug's end round the frame's screw."""
        a, b = self.pocket_x
        top = self.trough[1]
        return unary_union([box(0.0, 0.0, a, self.holes[0][1] + self.solid), box(b, 0.0, 400.0, top),
                            *[Point(h).buffer(self.solid, 32) for h in self.holes]])

    def pocket(self, room: Polygon) -> Polygon:
        """The tray's pocket: under the trackpad and on into the corner. ``room`` is where the case's walls would allow one."""
        a, b = self.pocket_x
        return unary_union([room, box(a, self.pocket_back, b, self.trough[1] + 1.0)]).difference(self.solids())

    def trough_outline(self, pocket: Polygon, cavity: Polygon) -> Polygon:
        """Open to both."""
        p = box(*self.trough).buffer(-self.trough_r).buffer(self.trough_r, 16)
        rest = p.difference(unary_union([pocket, cavity]).buffer(-0.3))
        return max(getattr(rest, "geoms", [rest]), key=lambda g: g.area)

    def hollows(self) -> tuple[Polygon, Polygon]:
        """In the frame, ``low`` and ``high``: round the board, and round the panel and the tail's turn."""
        g = self.gap
        x0, y0, _, y1 = self.panel_outline().bounds
        low = _round(self.outline().union(box(self.turn[0] - 1, self.back, self.turn[1] + 1, self.rail + 1))
                     .buffer(g, 16), self.hollow_r)
        high = box(self.glass_end - self.tail_reach() - g, y0 - g, self.end + self.end_gap, y1 + g)
        low = low.difference(box(self.end + self.end_gap, 0.0, 400.0, self.ear[1] - g))
        return _round(low, self.hollow_r), _round(high, self.hollow_r)

    def hollow(self) -> Polygon:
        return unary_union(self.hollows())

    def cuts(self, stack) -> list[tuple[Polygon, float]]:
        """Both, and up to where: under the trackpad's ledge, and the window's."""
        low, high = self.hollows()
        return [(low, stack.case_height - BAY.recess - self.ledge_under_pad), (high, self.ledge_z(stack)[0])]

    def pocket_z(self, stack) -> float:
        """The trough's floor: the case's own."""
        return stack.floor

    # -- checks ------------------------------------------------------------------

    def problems(self, stack) -> list[str]:
        """Does the picture show in the window, and has everything its room?"""
        out = []
        p, hole, board = self.panel, self.hole(), self.outline()
        if board.geom_type != "Polygon":
            return ["the board is in pieces"]
        top = stack.plate_bottom + self.pcb
        glass = top + self.tape + p.height
        under, ledge = self.ledge_z(stack)
        picture = self.picture()
        if not box(*hole.bounds).contains(picture.buffer(0.25, join_style="mitre")):
            out.append("the window hides part of the picture")
        if not self._along(p.dark, p.dark_width).contains(hole):
            out.append("the window shows more than the black glass")
        if under - glass < 0.5:
            out.append(f"only {under - glass:.2f} mm between the glass and the window's ledge")
        # Seen from the front 40 degrees off the upright: how much of the picture's front edge is hidden?
        hidden = (ledge - self.bevel - glass) * math.tan(math.radians(40)) - (hole.bounds[3] - picture.bounds[3])
        if hidden > 1.0:
            out.append(f"the window's edge hides {hidden:.1f} mm of the picture from where you sit")
        cx = geo.mirror_point(*geo.corne(*BAY.centre))[0]
        if abs(self.x - cx) > 0.5:
            out.append(f"the picture is {abs(self.x - cx):.1f} mm off the trackpad's middle")
        # The frame: metal between the window, the trackpad and the back edge
        bay, recess = BAY.counterbore("right").bounds, self.recess().bounds
        if bay[1] - recess[3] < 1.0:
            out.append(f"only {bay[1] - recess[3]:.2f} mm between the pane and the trackpad")
        (low, z_low), (high, z_high) = self.cuts(stack)
        neck = math.hypot(bay[1] - high.bounds[3], stack.case_height - BAY.recess - z_high)
        if neck < 0.9:
            out.append(f"only {neck:.2f} mm between the hollow over the panel and the trackpad's counterbore")
        if BAY.hollow("right").bounds[1] - low.bounds[3] < 1.0:
            out.append("the hollow over the board comes too close to the trackpad's well")
        if z_low - (top + self.head[1]) < 0.2 or z_low - top < 0.3:
            out.append("no room over the board's screws")
        for part, room, what in ((self.panel_outline().buffer(p.tolerance / 2, join_style="mitre"), high, "the panel"),
                                 (board, low, "the board"), (self.tail_room(), low.union(high), "the tail")):
            if not room.contains(part):
                out.append(f"{what} doesn't fit into the frame's hollow")
        # The board
        for x, y in self.holes:
            head = Point(x, y).buffer(self.head[0] / 2)
            if not board.contains(head.buffer(0.15)):
                out.append(f"the screw's head at x {x:g} doesn't fit on the board")
            if head.distance(self.panel_outline()) < 0.2 or head.distance(self.tail_room()) < 0.2:
                out.append(f"the screw at x {x:g} is in the panel's way")
        if board.intersects(self.turn_room()):
            out.append("the board is in the way of the tail's turn")
        a, b = self.connectors()
        if not board.buffer(0.01).contains(unary_union([a, b])) or a.distance(b) < 1.0:
            out.append("the connectors don't fit under the board")
        # The tail: long enough for a gentle turn, wherever its tolerance leaves it
        shortest = p.tail - p.tail_tolerance - FFC_MOUTH - (self.j2_mouth - self.glass_end)
        if self.tail_step / 2 < 1.5 or shortest < math.pi / 2 * self.tail_step + 0.8:
            out.append("the tail's turn is too tight")
        return out


CORNER = Corner()

# The lead's wires as they are sold, "Qwiic" or "STEMMA QT", 1 to 4 on J1, and what the main
# PCB's expansion pads carry (circuits.EXPANSION)
LEAD = (("GND", "black"), ("+3V3", "red"), ("I2C_SDA", "blue"), ("I2C_SCL", "yellow"))

# The panel's pins on the board. IM1 high and CS low: I2C. DC is then the address's last bit:
# high is 0x3D, where the firmware looks for this display (the compact case's OLED has 0x3C)
NETS = {"VBAT": "+3V3", "VDD": "+3V3", "IM1": "+3V3", "DC": "+3V3", "VSS": "GND", "CS": "GND", "SDA": "I2C_SDA", "SCL": "I2C_SCL"}


def j2_pins(panel: Panel = LGO64128B) -> dict[str, str]:
    """J2's pins, by number. It hangs under the board with its mouth away from the plug, which
    puts its pin 1 at the front: where the tail, turned under, has its last."""
    n = len(panel.pins)
    return {str(n - i): NETS.get(pin, pin) for i, pin in enumerate(panel.pins)}
