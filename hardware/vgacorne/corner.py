"""The optional display in the full right case: a 1.09" OLED behind the trackpad.

The case's outline fills the corner beside the VGA plug, and the display lies in there
across the keyboard, centred behind the trackpad. It is a bare glass panel with a tail of
its own, stuck onto a board (vgacorne-display-corner) that is screwed to the tray. The
frame over it has a window (``case-right-frame-display``); the tray, with the board's two
threads and the room for its cable, is the same without a display.

The panel's tail leaves it at the end away from the plug, turns under the board and runs
along under it to J2, at the other end. All the parts are on that side too. A lead with six
wires joins J1 to six pads on the F446 module (circuits.DISPLAY_PINS): an SPI port of its
own, so the trackpad keeps its bus, J5 and its cable to itself. The lead runs over the
module under the frame's rim, past the main PCB's edge and into the tray's trough.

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
from .trackpad import BAY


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
    tail_wide: tuple[float, float, float, float]    # ...from here to there across at first, over this length, and at its end's width after that one
    tail_off: float                         # the end's middle, off the panel's
    tail_end: float                         # its width
    stiff: float                            # the stiffener at its end
    pins: tuple[str, ...]                   # 1 at the left. The contacts are on the back

    def tail_outline(self, length: float, room: float = 0.0) -> Polygon:
        """The first ``length`` of it, flat: across from the panel's middle, and down from the glass."""
        a, b, straight, narrow = self.tail_wide
        end = self.tail_off + self.tail_end / 2
        flat = Polygon([(a, 0), (b, 0), (b, straight), (end, narrow), (end, self.tail), (a, self.tail)])
        return flat.buffer(room, join_style="mitre").intersection(box(-50, 0, 50, length))


# BuyDisplay's data sheet of the ER-OLED1.09-2, rev. 1.0 of 2026-03-23: the drawing and the
# pins. An SSD1312 with 64 x 128 dots, wired for SPI. Others sell panels that look the same,
# with 14 to 16 pins in another order, or with another chip.
ER_OLED109 = Panel('1.09" OLED', "ER-OLED1.09-2W", (14.0, 31.96), 0.2, 1.22, 0.5, (1.6, 27.18), 10.86, (0.3, 28.6), 13.4,
                   43.0, 0.2, (-5.95, 5.55, 3.0, 7.0), -2.2, 7.5, 4.0,
                   ("C2P", "C2N", "C1P", "C1N", "VDD", "VSS", "CS", "RES", "DC", "SCLK", "SDIN", "IREF", "VCOMH", "VCC"))


@dataclass(frozen=True)
class Socket:
    """A connector for a tail, from its footprint's origin: the mouth at +y."""
    fp: str
    mpn: str
    height: float
    slot: float                             # the tail's middle, off the board
    mouth: float
    back: float                             # its latch closed
    half: float                             # its width, half of it, with the tolerance
    takes: tuple[float, float]              # so much of the tail


# Hirose's FH34 catalogue. Narrow enough for a tail that runs 2.2 mm off the middle, close
# to the board's back edge: the usual kind (Jushuo's AFC07) has lugs that would stick out.
FH34 = Socket("vgacorne:Hirose_FH34SRJ-14S-0.5SH_1x14-1MP_P0.50mm_Horizontal", "FH34SRJ-14S-0.5SH(50)",
              1.0, 0.45, 1.85, 1.95, 4.58, (2.0, 2.6))


@dataclass(frozen=True)
class Corner(Window):
    panel: Panel = ER_OLED109
    j2: Socket = FH34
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
    lobe: tuple[float, float] = (106.5, 34.0)
    rail: float = 36.7                          # from this y on
    turn: tuple[float, float] = (112.6, 116.3)  # between these x, the tail
    holes: tuple[tuple[float, float], ...] = ((109.3, 36.9), (150.38, 34.0))
    hole_d: float = 2.7
    head: tuple[float, float] = (4.7, 1.4)      # M2.5 x 5, ISO 7380: as the compact case's display
    screw: float = 5.0
    j2_x: float = 144.05                        # the tail's connector: as far from the turn as the tray's pocket allows
    j1: tuple[float, float] = (139.8, 36.3)    # the lead's, facing the front
    j1_fp: str = "Connector_JST:JST_SH_SM06B-SRSS-TB_1x06-1MP_P1.00mm_Horizontal"
    j1_mpn: str = "SM06B-SRSS-TB"
    j1_size: tuple[float, float, float] = (8.0, 4.25, 2.95)
    j1_mouth: float = 2.575                     # from its origin
    parts_h: float = 1.5                        # the others: 0805 capacitors
    lead: tuple[int, float] = (100, 1.1)        # length as sold, and one wire's thickness
    # The pads on the F446 module, 1 at the back, and the lead's way from there: over the
    # module, at the right and along its back edge, and down between that and the tray's wall
    pad_col: tuple[float, float, float] = (172.65, 54.1, 1.2)
    over_module: tuple[tuple[float, float, float, float], ...] = ((168.4, 37.6, 173.0, 60.9), (153.7, 37.6, 173.0, 40.9))
    past_edge: tuple[tuple[float, float, float, float], ...] = ((153.7, 39.2, 154.7, 41.4), (151.9, 41.4, 154.7, 43.2))
    # The case: the corner's own radius (the front one's too). A ninth screw for the frame,
    # and beside the window a place for the one at the plug: the bay behind the VGA board is
    # 2.25 mm wider than the board, so its corner is filled in. In the tray, a pocket for
    # what hangs under the board. Its end is a trough along the main PCB's tongue: the lead
    # comes down into it from the module, and what is left over lies in there.
    corner_r: float = 10.0
    frame_screws: tuple[tuple[float, float], ...] = ((102.5, 28.2), (151.4, 24.47))
    bay_corner: tuple[float, float, float, float] = (150.0, 20.0, 155.0, 29.0)
    pocket_x: tuple[float, float] = (109.4, 146.5)
    notches: tuple[tuple[float, float], ...] = ((109.4, 116.0), (140.0, 147.3))     # its back corners, for the tail's turn and for J2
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
        return self.y + self.panel.tail_off + (i - (len(self.panel.pins) - 1) / 2) * 0.5

    # The tail -------------------------------------------------------------------

    @property
    def j2_mouth(self) -> float:
        return self.j2_x - self.j2.mouth

    @property
    def tail_step(self) -> float:
        """From where it leaves the glass down to J2's slot."""
        return self.pcb + self.tape + self.panel.glass + self.j2.slot

    def tail_reach(self) -> float:
        """No further than this beyond the glass, however it curls: straight out, down and straight back."""
        p = self.panel
        free = p.tail + p.tail_tolerance - self.j2.takes[0]
        return (free - (self.j2_mouth - self.glass_end) - self.tail_step) / 2

    def tail_room(self) -> Polygon:
        """In plan, all of it: the turn, and what lies under the board."""
        middle, half = self.y + self.panel.tail_off, self.panel.tail_end / 2 + 0.5
        return unary_union([self.turn_room(), box(self.glass_end, middle - half, self.j2_mouth, middle + half)])

    def turn_room(self) -> Polygon:
        """Seen from above. It has narrowed by the time it is halfway round: see ``tail_rooms``."""
        flat = self.panel.tail_outline(self.tail_reach(), 0.25)     # across, down: here that is y, and to the left
        return Polygon([(self.glass_end - along, self.y + across) for across, along in flat.exterior.coords])

    def tail_rooms(self, stack) -> dict[str, tuple[Polygon, float, float]]:
        """The tail's way: where in plan, and between which heights."""
        middle, half = self.y + self.panel.tail_off, self.panel.tail_end / 2 + 0.5
        seam, turn = stack.plate_bottom, self.turn_room()
        low, waist, high = seam - self.j2.slot - 1.0, seam + self.pcb / 2, seam + self.pcb + self.tape + self.panel.glass + 0.3
        return {"tail, coming off the panel": (turn, waist, high),
                "tail, turned": (turn.intersection(box(0.0, middle - half, 400.0, middle + half)), low, waist),
                "tail, under the board": (box(self.glass_end, middle - half, self.j2_mouth, middle + half), low, seam)}

    # -- the board ---------------------------------------------------------------

    def outline(self) -> Polygon:
        a, b = self.turn
        (ex, ey), (lx, ly) = self.ear, self.lobe
        p = unary_union([box(b, self.back, self.end, self.front),
                         box(self.end - 5.0, ey, ex, self.front),
                         box(a - 1.0, self.rail, b + 1.0, self.front),
                         box(lx, ly, a, self.front)])
        return _round(p.difference(self.turn_room().buffer(0.35, join_style="mitre")), 1.0).simplify(0.002)

    def connectors(self) -> tuple[Polygon, Polygon]:
        """The lead's and the tail's, on the underside."""
        (x, y), (w, d, _) = self.j1, self.j1_size
        middle, half = self.y + self.panel.tail_off, self.j2.half
        return (box(x - w / 2, y + self.j1_mouth - d, x + w / 2, y + self.j1_mouth),
                box(self.j2_mouth, middle - half, self.j2_x + self.j2.back, middle + half))

    def lead_room(self) -> Polygon:
        """In front of J1: the plug's end and the wires as they turn down into the trough."""
        x, y = self.j1
        return box(x - 3.6, y + self.j1_mouth, x + 3.6, y + self.j1_mouth + 3.6)

    def parts_room(self) -> Polygon:
        """The small parts' place, between the tail and the board's front edge."""
        return box(self.turn[1] + 0.7, self.y + self.panel.tail_off + self.panel.tail_end / 2 + 0.8,
                   self.connectors()[0].bounds[0] - 0.8, self.front - 0.7)

    def pads(self) -> list[tuple[float, float]]:
        x, y, step = self.pad_col
        return [(x, y + i * step) for i in range(6)]

    def lead_rooms(self, stack) -> dict[str, tuple[Polygon, float, float]]:
        """The lead's way: where in plan, and between which heights. A bundle of three by two wires."""
        x, _ = self.j1
        _, y0, x1, y1 = self.trough
        module, floor, two = stack.pcb_bottom + stack.pcb + stack.module_stack + stack.module_pcb, stack.floor + 0.1, 2 * self.lead[1] + 0.1
        over = stack.module_top + 0.1
        return {"at its plug": (self.lead_room(), floor, stack.plate_bottom),
                "in the trough": (box(x - 3.6, y0 + 0.9, x1 - 0.3, y1 - 0.9), floor, floor + two + 0.1),
                "up from the trough": (box(145.0, 41.4, x1 - 0.4, y1 - 0.9), floor, stack.plate_bottom - 0.05),
                "past the module": (unary_union([box(*b) for b in self.past_edge]), stack.pcb_bottom + stack.pcb + 0.05, stack.plate_bottom - 0.05),
                "beside the module": (box(*self.past_edge[0]).intersection(box(0, 0, 400, 40.9)), stack.plate_bottom - 0.05, over + two),
                "over the module": (unary_union([box(*b) for b in self.over_module]), over, over + two),
                "at its pads": (unary_union([Point(p) for p in self.pads()]).envelope.buffer(0.6), module, over)}

    def lead_length(self) -> float:
        """From its plug to the farthest pad, along the middle of its way."""
        (x, y), (px, py) = self.j1, self.pads()[-1]
        way = [(x, y + self.j1_mouth), (x, 42.2), (153.2, 42.2), (154.2, 39.2), (170.7, 39.2), (170.7, py), (px, py)]
        return sum(math.dist(p, q) for p, q in zip(way, way[1:])) + 8.0     # down into the trough, up again and over the module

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

    def finer(self, pocket: Polygon, cavity: Polygon) -> list[Polygon]:
        """What a finer tool cuts, as deep: the trough, open to both, and the pocket's two back corners."""
        r, out = self.trough_r, []
        for b in [self.trough, *((x0, self.pocket_back, x1, self.pocket_back + 2 * r + 0.1) for x0, x1 in self.notches)]:
            rest = box(*b).buffer(-r).buffer(r, 16).difference(unary_union([pocket, cavity]).buffer(-0.3))
            out.append(max(getattr(rest, "geoms", [rest]), key=lambda g: g.area))
        return out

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
        shortest = p.tail - p.tail_tolerance - self.j2.takes[1] - (self.j2_mouth - self.glass_end)
        if self.tail_step / 2 < 1.5 or shortest < math.pi / 2 * self.tail_step + 0.8:
            out.append("the tail's turn is too tight")
        if self.lead_length() > self.lead[0] - 10.0:
            out.append(f"the lead needs {self.lead_length():.0f} mm from its plug to the module's last pad")
        return out


CORNER = Corner()

# The lead's wires, 1 to 6 on J1 and on the F446 module's pads: SPI, without a line back
LEAD = ("OLED_SDI", "OLED_DC", "OLED_SCK", "OLED_CS", "+3V3", "GND")

# The panel's pins on the board, but for those of the parts beside it
NETS = {"VDD": "+3V3", "VSS": "GND", "CS": "OLED_CS", "DC": "OLED_DC", "SCLK": "OLED_SCK", "SDIN": "OLED_SDI"}


def j2_pins(panel: Panel = ER_OLED109) -> dict[str, str]:
    """J2's pins, by number: the panel's own. It hangs under the board with its mouth away from
    the plug, which puts its pin 1 at the back, as the tail does."""
    return {str(i + 1): NETS.get(pin, pin) for i, pin in enumerate(panel.pins)}
