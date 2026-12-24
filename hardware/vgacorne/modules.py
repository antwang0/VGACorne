"""Clip-in modules for the trackpad's bay: two trackballs, a trackpad, a blank cover.

They need nothing changed in the case or on the main board. A module is a deck,
flush in the bay's counterbore, on a printed body that reaches down into the
tray's hollow:

- two hooks on the body's outer side go under the frame's edge, which overhangs
  the hollow there. They are the hinge: a module goes in tilted, hooks first.
- a springy latch at the front, near the keys, snaps under the same edge. It has
  slopes both ways, so a fingernail in the deck's notch pulls it out again.
- six spring pins on the dock board, taped to the hollow's floor, press on gold
  pads under the module's own board. A 6-pin cable joins the dock to J5.

Everything here is in the bay's own frame: ``a`` runs from the bay's centre
towards the keys, ``b`` towards the front (the user), z up from the case's
underside. :func:`place` puts it on the main half. module3d.py makes the solids.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from . import geometry as geo
from . import mechanical as mech
from .trackpad import BAY, FFC_H, FFC_MOUTH, FFC_TAIL, PADS

ST = mech.STACK
TOP = ST.case_height
LEDGE_Z = TOP - BAY.recess      # the counterbore's ledge: the deck rests on it
LIP_Z = ST.plate_bottom         # the frame's underside, where hooks and latch hold

SIDE = geo.MAIN_SIDE
_S = 1 if SIDE == "right" else -1


def centre() -> tuple[float, float]:
    x, y = geo.corne(*BAY.centre)
    return geo.mirror_point(x, y) if SIDE == "right" else (x, y)


def place_point(a: float, b: float) -> tuple[float, float]:
    x, y = centre()
    return x + _S * a, y + b


def place(geom):
    """From the bay's frame to board coordinates."""
    x, y = centre()
    return affinity.affine_transform(geom, [_S, 0, 0, 1, x, y])


def unplace(geom):
    x, y = centre()
    return affinity.affine_transform(geom, [_S, 0, 0, 1, -_S * x, -y])


def _r(p: Polygon, r: float) -> Polygon:
    """Round its corners."""
    return p.buffer(-r).buffer(2 * r).buffer(-r)


# ---------------------------------------------------------------------------
# The room there is
# ---------------------------------------------------------------------------

def hollow() -> Polygon:
    """The tray's hollow under the bay, from its floor up to the frame."""
    return unplace(unary_union(mech.case(SIDE)["TRACKPAD_POCKET"]))


def well(grow: float = 0.0) -> Polygon:
    return unplace(BAY.hollow(SIDE, grow))


J5 = (BAY.centre[0] - BAY.j5[0], BAY.j5[1] - BAY.centre[1])  # in this frame


# ---------------------------------------------------------------------------
# Dock: a board on the hollow's floor
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Pin:
    """The spring pins: Xinyangze YZP0315-20073-02, LCSC C5157363, from its drawing.

    Six of them push a module up right beside its latch, so a light spring matters:
    the usual 100 g ones would lift it."""
    mpn: str = "YZP0315-20073-02"
    free: float = 6.5
    work: float = 5.5           # pressed: the gap between the two boards
    solid: float = 5.0          # as far as it goes
    force: float = 0.2          # N, when pressed (+/-20 %)
    base: float = 2.0
    plunger: float = 0.9
    pad: float = 2.2            # its solder pad
    post: tuple[float, float, float] = (0.6, 0.8, 0.8)  # centres it in the board: diameter, length, hole


PIN = Pin()


@dataclass(frozen=True)
class Dock:
    """It goes in the corner of the hollow nearest the keys, whose walls set its place."""
    tape: float = 0.5
    pcb: float = 1.2
    gap: float = 0.3            # to the hollow's walls
    # Contacts, outer end first. A module swings down on its hinge at the outer
    # side, so the first ones touch first: ground before everything, supply last.
    pins: tuple[str, ...] = ("GND", "TP_NRST", "I2C_RDY", "I2C_SDA", "I2C_SCL", "+3V3")
    first: tuple[float, float] = (14.4, 19.8)
    pitch: float = 2.8
    # The cable from J5: straight across, same side bare at both ends (type A).
    j1_cable: tuple[int, str] = (40, "same side")
    j1: tuple[float, float] = (J5[0], 20.8)
    parts: tuple[tuple[float, float], ...] = ((11.6, 12.9), (12.9, 15.9))  # F1, C1

    @property
    def z(self) -> float:
        """Its top."""
        return ST.floor + self.tape + self.pcb

    def pin(self, i: int) -> tuple[float, float]:
        return self.first[0] + i * self.pitch, self.first[1]

    def outline(self) -> Polygon:
        p = hollow().buffer(-self.gap).intersection(box(1.6, 11.0, 60.0, 26.8))
        return _r(p, 1.0).simplify(0.01)


DOCK = Dock()


# ---------------------------------------------------------------------------
# A module's own board
# ---------------------------------------------------------------------------

BALL_AT, CUP_R = (-3.36, 4.5), 14.4     # the 25 mm ball's cup, which every contact board leaves room for


@dataclass(frozen=True)
class ContactBoard:
    """The same in every module: pads underneath for the pins, and on top a 6-pin
    0.5 mm FFC connector (J2, wired like J5) and a 6-pin JST-SH one (J3, for a pigtail)."""
    pcb: float = 1.6
    pad: tuple[float, float] = (2.0, 3.6)
    j2: tuple[float, float] = (J5[0], 21.4)  # mouth to the back, right in front of a TPS65's own
    j3: tuple[float, float] = (23.5, 17.2)    # mouth to the outside
    holes: tuple[tuple[float, float], ...] = ((15.7, 15.3), (29.3, 15.3))
    hole_d: float = 2.2         # M2
    cup_gap: float = 0.6
    # J3's pins. A pigtail made the other way round (crossed) must not hurt: ground
    # stays ground, and the supply only meets a signal.
    j3_pins: tuple[str, ...] = ("GND", "+3V3", "I2C_SCL", "I2C_SDA", "I2C_RDY", "GND")
    pad_cable: tuple[int, str] = (40, "opposite sides")  # a TPS65's connector to J2: no fold, so type B

    @property
    def z(self) -> float:
        """Its underside."""
        return DOCK.z + PIN.work

    @property
    def top(self) -> float:
        return self.z + self.pcb

    def outline(self) -> Polygon:
        p = unary_union([box(12.4, 12.5, 31.1, 21.9), box(2.5, 13.8, 13.4, 24.0)])
        p = p.difference(Point(BALL_AT).buffer(CUP_R + self.cup_gap, 64))
        return _r(p, 0.8).simplify(0.002)


BOARD = ContactBoard()

# A 6-pin JST-SH side entry connector (SM06B-SRSS-TB): the footprint's centre to
# its mouth, its other end and its sides, and its height
SH_MOUTH, SH_TAIL, SH_HALF, SH_H = 2.55, 2.4, 4.0, 2.95


def sh_body(a: float, b: float, mouth: tuple[int, int]) -> Polygon:
    """Its body on a board, mouth to one side."""
    if mouth[0]:
        return box(min(a - mouth[0] * SH_TAIL, a + mouth[0] * SH_MOUTH), b - SH_HALF,
                   max(a - mouth[0] * SH_TAIL, a + mouth[0] * SH_MOUTH), b + SH_HALF)
    return box(a - SH_HALF, min(b - mouth[1] * SH_TAIL, b + mouth[1] * SH_MOUTH),
               a + SH_HALF, max(b - mouth[1] * SH_TAIL, b + mouth[1] * SH_MOUTH))


# ---------------------------------------------------------------------------
# The body
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Body:
    """What holds a module in the bay. Printed the way up it goes in, no supports."""
    gap: float = 0.3            # to the well
    keys_gap: float = 0.9       # to the well on the keys' side: the lower corner swings out there
    side_gap: float = 0.8       # to the hollow
    swing_gap: float = 1.0      # and this much more towards the keys
    bottom: float = 6.9
    wall: float = 2.0
    # Hinge hooks, whose slopes meet the frame's lower edge. They lie between the slots
    # for the driver that reaches the sensor board's screws.
    hooks: tuple[tuple[float, float], ...] = ((-22.5, -7.5), (-0.5, 14.5))
    hook: float = 1.5           # under the frame
    # Latch: a beam along the front, fixed at the keys' end
    beam: tuple[float, float] = (13.6, 29.0)
    beam_t: float = 1.7
    beam_top: float = 13.4
    nub: tuple[float, float] = (14.0, 18.6)
    catch: float = 0.8          # under the frame
    preload: float = 0.35       # seated, the beam still pushes the module down by this much bend
    rail_z: float = 15.2        # from here up the front wall carries on over the beam (a 17 mm bridge)
    # What the contact board lies on, screwed down from above
    shelf: tuple[float, float, float, float] = (13.3, 12.0, 40.0, 17.4)
    # The way for the ball sensor's cable, along the front wall over everything else
    wires: tuple[float, float, float, float] = (-30.0, 19.4, 12.5, 23.2)
    wires_z: float = 13.0
    # J5's cable comes through here: half its width, and up to where
    cable: tuple[float, float] = (5.2, 13.0)

    def plan(self) -> Polygon:
        return well(-self.gap)

    def low(self) -> Polygon:
        """The part of the plan that may reach down into the hollow."""
        room = hollow().buffer(-self.side_gap)
        keys = box(-60.0, -60.0, well().bounds[2] - self.keys_gap, 60.0)
        low = self.plan().intersection(room).intersection(affinity.translate(room, -self.swing_gap, 0.0)).intersection(keys)
        return low.buffer(-3.0).buffer(3.0)

    def nub_profile(self) -> Polygon:
        """(b, z): slopes both ways, 45 degrees where it holds."""
        front = self.plan().bounds[3]
        lip = well().bounds[3]
        tip = lip + self.catch
        hold = LIP_Z + self.preload  # where the slope would cross the lip's edge if the beam were straight
        z = hold - (tip - lip)       # the tip's top
        inner = front - self.beam_t / 2
        return Polygon([(inner, z + (tip - inner)), (tip, z), (tip, z - 0.6),
                        (inner, z - 0.6 - (tip - inner) * 1.6)])

    def hook_profile(self) -> Polygon:
        """(a, z): 45 degrees above, to hold and to swing, and below, to print."""
        out, edge = self.plan().bounds[0], well().bounds[0]
        tip = edge - self.hook
        top = LIP_Z - 0.12 - self.hook
        inner = out + self.wall / 2
        return Polygon([(inner, top + (inner - tip)), (tip, top), (tip, top - 0.8), (inner, top - 0.8 - (inner - tip))])

    def latch_force(self, modulus: float = 2000.0) -> tuple[float, float, float]:
        """(hold in N, pull to open in N, strain) for a print of ``modulus`` MPa: how hard the
        seated beam presses the module down, its slope taken to be slippery, and what opens it."""
        l = self.beam[1] - sum(self.nub) / 2
        h = self.beam_top - self.bottom
        k = 3 * modulus * h * self.beam_t ** 3 / 12 / l ** 3
        mu = 0.3
        return k * self.preload, k * self.catch * (1 + mu) / (1 - mu), 1.5 * self.beam_t * self.catch / l ** 2

    def pin_lift(self) -> float:
        """What the spring pins push up with at the latch, in N, over the hinge at the outer side."""
        hinge = well().bounds[0]
        arm = sum(DOCK.pin(i)[0] - hinge for i in range(len(DOCK.pins)))
        return 1.2 * PIN.force * arm / (sum(self.nub) / 2 - hinge)


BODY = Body()


# ---------------------------------------------------------------------------
# Trackball
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Trackball:
    """A 25 mm ball on three 2.5 mm ceramic balls, read from the side by a PMW3610.

    A sensor doesn't see the ball turn about its own line of sight. Right under the
    ball would be best, but takes 10 mm; at the side, a push forwards barely shows, and
    a sideways one drifts when the finger isn't dead centre. So it looks up at 45
    degrees, from the side away from the keys: opposite a finger that comes from there.
    That is as low as it goes, and sets how high the ball is."""
    at: tuple[float, float] = BALL_AT
    ball: float = 25.0
    z: float = 23.6             # its centre
    gap: float = 0.5            # ball to cup
    wall: float = 1.4
    rim: float = 26.6           # the cup's top: the ring goes on it
    bearing: float = 2.5
    bearing_fit: float = 0.05   # a drill or a slightly tight print: they are pressed in
    bearing_elev: float = 38.0  # below the ball's middle
    bearing_at: tuple[float, ...] = (0.0, 120.0, 240.0)  # from the keys' side; the sensor is at 180
    # Sensor. PixArt PMW3610DM-SUDU datasheet: 2.4 +/-0.2 mm from the lens to the surface.
    elev: float = 45.0          # below the ball's middle
    chip: float = 2.95          # the sensor's height over its board
    lens_gap: float = 2.4
    lens: float = 3.0           # from the lens's reference plane to the board's face
    shim: float = 0.3           # the seats stop this short, for paper to set the distance
    # Its board. Along: from the optical centre towards the front. Across: up, along the tilted board.
    pcb: float = 1.6
    along: tuple[float, float] = (-19.6, 15.8)
    across: tuple[float, float] = (-7.1, 7.4)
    holes: tuple[float, float] = (-8.8, 13.8)
    cutout: tuple[float, float, float, float] = (-5.96, -4.3, 11.0, 4.3)  # the datasheet's, for sensor and lens
    window: tuple[float, float] = (9.0, 8.0)    # in the cup: along, and up and down
    j1: float = -16.5           # its connector's centre, mouth to the back
    # Ring
    ring_r: float = 17.4
    ring_top: float = 28.6
    ring_gap: float = 0.25
    lugs: int = 3               # on the cup; the ring's go in between them and turn under
    lug: float = 0.9
    lug_arc: float = 50.0       # degrees
    lug_turn: float = 8.0       # the ring's, turned home: how far off the cup's
    lug_gap: float = 0.1
    deck_gap: float = 0.25      # the deck goes on over the lugs; the ring hides the hole

    @property
    def r(self) -> float:
        return self.ball / 2

    @property
    def board_d(self) -> float:
        """From the ball's centre to the sensor board's near face."""
        return self.r + self.lens_gap + self.lens

    @property
    def cup_in(self) -> float:
        return self.r + self.gap

    @property
    def cup_out(self) -> float:
        return self.cup_in + self.wall

    @property
    def deck_r(self) -> float:
        """The deck's hole."""
        return self.cup_out + self.lug + self.deck_gap

    @property
    def ring_in(self) -> float:
        """The ring's inside, below the ball: over the cup's lugs."""
        return self.cup_out + self.lug + 0.25

    @property
    def sensor_low(self) -> float:
        """The lowest corner of the sensor, over the case's underside."""
        s, c = math.sin(math.radians(self.elev)), math.cos(math.radians(self.elev))
        return self.z - (self.board_d + self.pcb + self.chip) * s - 5.45 * c

    def cup_profile(self, bottom: float) -> list[tuple[float, float]]:
        """(radius, z), inside then outside: a cylinder, then a 45 degree cone round the ball's lower half."""
        def cone(r, z):  # radius of a cone that touches a sphere of radius r at 45 degrees
            return r * math.sqrt(2) - (self.z - z)

        def bend(r):  # where that cone meets the cylinder of the same radius
            return self.z - r * (math.sqrt(2) - 1)

        i, o = self.cup_in, self.cup_out
        return [(cone(i, bottom), bottom), (i, bend(i)), (i, self.rim), (o, self.rim), (o, bend(o)), (cone(o, bottom), bottom)]

    def cup_lug(self) -> list[tuple[float, float]]:
        """(radius, z): 45 degrees underneath, to print and to pull the ring down square."""
        o, i, z = self.cup_out + self.lug, self.cup_out - 0.3, self.rim
        return [(i, z), (o, z), (o, z - 0.9), (i, z - 0.9 - self.lug - 0.3)]

    def ring_lug(self, z0: float) -> list[tuple[float, float]]:
        """The ring's, from its underside at ``z0``."""
        i, o = self.cup_out + 0.2, self.cup_out + self.lug + 0.5
        def slope(r):  # the cup lug's underside, moved down
            return self.rim - 0.9 - (self.cup_out + self.lug - r) - self.lug_gap * math.sqrt(2)
        return [(i, z0), (o, z0), (o, slope(o)), (i, slope(i))]

    def ball_r(self, z: float) -> float:
        d = abs(z - self.z)
        return math.sqrt(self.r ** 2 - d * d) if d < self.r else 0.0


BALL = Trackball()

# A 19 mm ball in a cup of its own, on the same boards: 6 mm lower. The sensor looks up
# a little flatter, which is worth 1 mm. It still sees a push forwards well enough for the firmware's
# one scale to do for both (1.22 would be right here, 1.15 for the other).
BALL_19 = replace(BALL, at=(-0.6, 4.5), ball=19.05, z=20.5, elev=40.0, rim=22.7, ring_top=24.7, ring_r=14.4)


# ---------------------------------------------------------------------------
# The modules
# ---------------------------------------------------------------------------

DECK_T = BAY.plate_t            # not taped down, so 0.15 mm lower than the case's top
TAPE = 0.2                      # between a body and its deck, or the pad
PAD_RIM = 3.0                   # a TPS65's edge, taken to be free of parts underneath: measure yours
_TPS65_T = 2.03                 # the pad with its adhesive


@dataclass(frozen=True)
class Module:
    name: str
    title: str
    top: float = LEDGE_Z - TAPE  # its body's top face
    board: bool = True          # has a contact board
    ball: Trackball | None = None
    pad: str | None = None

    # The fingernail notch in the deck's front edge: place, half its width, depth,
    # and the bevel under it (in, up)
    NOTCH = (24.2, 6.0, 1.9)
    BEVEL = (1.2, 0.5)

    def deck(self) -> Polygon:
        """Its outline from above."""
        p = unplace(BAY.outline(SIDE)).difference(self.notch())
        if self.ball:
            p = p.difference(Point(self.ball.at).buffer(self.ball.deck_r, 64))
        return p

    def notch(self, grow: float = 0.0) -> Polygon:
        a, half, deep = self.NOTCH
        front = BAY.plate[1] / 2
        r = (half * half + deep * deep) / (2 * deep)
        return Point(a, front - deep + r).buffer(r + grow, 128)


MODULES = {
    "blank": Module("module-blank", "blank cover", board=False),
    "trackball": Module("module-trackball", "25 mm trackball", ball=BALL),
    "trackball19": Module("module-trackball19", "19 mm trackball", ball=BALL_19),
    # The TPS65 fills the well, so its body hangs from the back of the pad.
    "tps65": Module("module-tps65", "Azoteq TPS65", LEDGE_Z - _TPS65_T - TAPE, pad="tps65"),
}


def problems() -> list[str]:
    """What the dimensions alone show to be wrong."""
    out = []
    if BODY.catch - BODY.gap < 0.4:
        out.append("modules: the latch barely reaches under the frame")
    hold, pull, strain = BODY.latch_force()
    if strain > 0.015:
        out.append(f"modules: the latch bends too far for a print ({strain:.1%})")
    if not 5.0 < pull < 15.0:
        out.append(f"modules: the latch lets go at {pull:.0f} N")
    if hold < 1.5 * BODY.pin_lift():  # a print under load gives way over the months
        out.append(f"modules: the spring pins lift the module ({BODY.pin_lift():.1f} N, the latch holds {hold:.1f})")
    dock, board = DOCK.outline(), BOARD.outline()
    if not hollow().buffer(-0.2).contains(dock) or not well(-0.2).contains(affinity.translate(dock, -4.0, -4.0)):
        out.append("modules: the dock doesn't go in through the well and lie flat")
    w, h = BOARD.pad
    for i, name in enumerate(DOCK.pins):
        a, b = DOCK.pin(i)
        if not board.buffer(-0.25).contains(box(a - w / 2, b - h / 2, a + w / 2, b + h / 2)):
            out.append(f"modules: {name}'s pad hangs over the contact board's edge")
        if w / 2 - PIN.plunger / 2 < 0.5:
            out.append(f"modules: {name}'s pad is too small for where the pin may land")
    if not PIN.solid + 0.4 < BOARD.z - DOCK.z < PIN.free - 0.8:
        out.append("modules: the spring pins barely press, or bottom out")
    if PIN.post[1] > DOCK.pcb - 0.2:
        out.append("modules: the spring pins' posts come out under the dock")
    for m in MODULES.values():
        if m.ball:
            out += [f"modules: {p} ({m.title})" for p in _ball_problems(m.ball)]
    return out


def _ball_problems(t: Trackball) -> list[str]:
    out = []
    if math.dist(t.at, BALL_AT) + t.cup_out > CUP_R + 0.01:
        out.append("the contact board is cut for another cup")
    if any(getattr(t, f) != getattr(BALL, f) for f in ("pcb", "along", "across", "holes", "cutout", "j1", "chip", "lens", "lens_gap")):
        out.append("needs a sensor board of its own: only one is drawn")
    if t.sensor_low < ST.floor + 0.3:
        out.append(f"the ball's sensor is {t.sensor_low - ST.floor:.2f} mm off the tray's floor")
    if math.sin(math.radians(t.elev + 15.0)) < 0.8:  # the finger rests that far off the top
        out.append("the ball's sensor hardly sees it roll forwards")
    if t.z - t.r - DOCK.z < 0.2:
        out.append("the ball touches the dock")
    if t.ball_r(t.ring_top) + t.ring_gap > t.r - 0.5:
        out.append("the ring lets the ball out")
    if t.deck_r > t.ring_r - 1.0:
        out.append("the ring doesn't cover the deck's hole")
    return out
