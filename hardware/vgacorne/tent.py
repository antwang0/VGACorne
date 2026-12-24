"""Printable wedges that tent each half by 5, 10 or 15 degrees (needs build123d).

One solid per case and angle, screwed flat against the tray's underside through
its two 1/4"-20 mounts. It has the tray's outline, so it looks like the case
carried on down to the desk, and is as low as the angle allows: 1.5 mm thick
under the outer (pinky) edge, thickest under the inner one. The tilt is to the
side only; front and back stay level.

It is hollow from below and prints without supports, tray face down: the skin,
the walls and the ribs all grow straight up from it, and the slope that faces
the desk comes last. The keyboard's rubber feet go on the wedge, not the tray.

The tray's underside is the same in both builds, so one wedge fits either.
Coordinates are the case's: board millimetres, Y flipped, z 0 at the tray's
underside.
"""

from __future__ import annotations

import math
from pathlib import Path

from build123d import Part, export_step
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from . import geometry as geo
from . import mechanical as mech
from .case3d import _cut, _export, _hole, _step_body, _stl, _through_back_poly, prism, sound

ANGLES = (5, 10, 15)            # most people in the largest lab comparison liked 8 to 14 best (docs/mounting.md)
FOLDER = "tent-wedges"

EDGE_T = 1.5                    # thickness at the case's outer edge: every mm here lifts all the keys
INSET = 1.5                     # in from the case's outline: a shadow line hides a print's rough edge
SKIN = 2.4                      # against the tray
WALL = 2.4                      # round the outside, and the ribs
SCREW_L = 9.525                 # 1/4"-20 x 3/8" button head (ASME B18.3)
SCREW_HEAD_H = 3.4
SCREW_CLEAR = 6.9
HEAD_D = 14.0                   # room for the 11.1 mm head, or a hex head
# What the head clamps. The screw then reaches 5.0 mm into the mount, 4.3 at the
# short end of its length tolerance: the aluminium tray takes at most 5.5
# (case3d.TAPPED), the printed one's insert 6.4.
WEB = 4.5
MAX_REACH = 5.5
PAD_R = mech.FOOT_D / 2 + 1.0   # solid under each foot
ACCESS = 1.5                    # wider than the tray's BOOT and RESET holes by this all round


class OnDesk:
    """A part under or beside a tented half: where the desk is, in the case's coordinates."""

    def __init__(self, case: str, angle: float):
        self.case, self.side, self.angle = case, mech.half_of(case), angle  # case: one of mech.CASES
        self.tan = math.tan(math.radians(angle))
        self.edge = EDGE_T if angle else 0.0  # flat, the feet go straight on the tray
        self.layers = mech.case(case)
        self.outer = self.layers["OUTER_WALL"][0]

    def across(self, x: float) -> float:
        """Distance in from the case's outer edge, which stays down."""
        x0, _, x1, _ = self.outer.bounds
        return x - x0 if self.side == "left" else x1 - x

    def board_x(self, across: float) -> float:
        x0, _, x1, _ = self.outer.bounds
        return x0 + across if self.side == "left" else x1 - across

    def thickness(self, x: float) -> float:
        """From the tray's underside down to the desk plane, where the feet go on."""
        return self.edge + self.across(x) * self.tan

    @property
    def deep(self) -> float:
        """Further down than any of the part."""
        x0, _, x1, _ = self.outer.bounds
        return self.edge + (x1 - x0) * self.tan + 5.0

    def below(self, front: float = 5.0) -> Part:
        """Everything below the desk plane, to ``front`` mm past the case: a big triangle seen from the front."""
        x0, y0, x1, y1 = self.outer.bounds
        ends = [self.board_x(-5.0), self.board_x(x1 - x0 + 5.0)]
        desk = [(x, -self.thickness(x)) for x in ends]
        return _through_back_poly(Polygon(desk + [(ends[1], -self.deep - 5.0), (ends[0], -self.deep - 5.0)]),
                                  y0 - 5.0, y1 + front)

    def straight_down(self, x: float, z: float) -> float:
        """Board x where a weight on a point ``z`` above the tray's underside
        meets the desk plane. Tented parts lean outwards, so what is high up
        hangs further out than its base."""
        cos, sin = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        return self.board_x((self.across(x) * cos - (z + self.edge) * sin) * cos)


class Wedge(OnDesk):
    def __init__(self, case: str, angle: float):
        super().__init__(case, angle)
        self.name = f"tent-{case}-{angle:g}"
        layers = self.layers
        self.mounts = geo.mounts(self.side)
        self.access = [p.buffer(ACCESS) for p in layers.get("FLOOR_ACCESS", [])]
        # The palm rest's bracket goes flat against the tray, so the wedge stops short of it.
        notches = [p.centroid.buffer(mech.PALM_BRACKET_R, 32) for p in layers["PALM_MOUNTS"]]
        self.plan = self.outer.buffer(-INSET).difference(unary_union(notches)).buffer(-2.0).buffer(2.0)
        self.feet = self._feet()
        self.solid = self._solid()

    def _loads(self) -> list[Point]:
        """Where each key's press meets the wedge's underside, seen along the
        key and seen straight down."""
        top = mech.STACK.plate_top + mech.KEYCAP_SKIRT + mech.KEYCAP_TOP
        return [Point(x, k.y) for k in geo.keys_for(self.side) for x in (k.x, self.straight_down(k.x, top))]

    def _feet(self) -> list[Polygon]:
        keep = [Point(m).buffer(HEAD_D / 2 + PAD_R) for m in self.mounts] + [a.buffer(PAD_R) for a in self.access]
        room = self.plan.buffer(-PAD_R).difference(unary_union(keep))
        return mech.place_feet(room, self.outer, self._loads(), self.name)

    def _solid(self) -> Polygon:
        """What reaches the desk side, in plan: the outside wall, a tube round
        each screw, a column over each foot, and ribs from wall to wall."""
        x0, y0, x1, y1 = self.outer.bounds
        tubes = [Point(m).buffer(HEAD_D / 2 + WALL, 64) for m in self.mounts]
        columns = [f.centroid.buffer(PAD_R, 64) for f in self.feet]
        # Cross ribs run tangent to the tubes' far sides, off the BOOT and RESET holes.
        (mx, back), (_, front) = sorted(self.mounts, key=lambda m: m[1])
        off = HEAD_D / 2 + WALL / 2
        ribs = [LineString([(x0, y), (x1, y)]) for y in (back - off, front + off)] + [LineString([(mx, y0), (mx, y1)])]
        for f in self.feet:  # tie each column to the nearest wall
            ribs.append(LineString([f.centroid, self.plan.exterior.interpolate(self.plan.exterior.project(f.centroid))]))
        solid = unary_union([self.plan.difference(self.plan.buffer(-WALL)), *tubes, *columns,
                             *(r.buffer(WALL / 2, cap_style="flat") for r in ribs)])
        solid = solid.difference(unary_union([a.buffer(WALL) for a in self.access])) if self.access else solid
        return solid.intersection(self.plan)

    def part(self) -> Part:
        deep = self.deep
        hollow = self.plan.difference(self.solid).buffer(-1.0).buffer(1.0)
        part = prism(self.plan, -deep, 0.0)
        cutters = [prism(hollow, -deep - 1.0, -SKIN), prism(self.access, -deep - 1.0, 1.0)]
        for x, y in self.mounts:
            cutters += [_hole(x, y, SCREW_CLEAR, -deep - 1.0, 1.0), _hole(x, y, HEAD_D, -deep - 1.0, -WEB)]
        return _cut(part, [*cutters, self.below()])

    def height(self, key: str, bottom: float = 0.0) -> float:
        """How far the top of a key's cap is above the desk (``bottom``: the case build's extra floor)."""
        k = next(k for k in geo.keys_for(self.side) if k.name == key)
        up = mech.STACK.plate_top + mech.KEYCAP_SKIRT + mech.KEYCAP_TOP + bottom + EDGE_T
        a = math.radians(self.angle)
        return mech.FOOT_T + self.across(k.x) * math.sin(a) + up * math.cos(a)

    def problems(self, part: Part) -> list[str]:
        out = sound(part, self.name)
        if len(part.solids()) != 1:
            out.append(f"{self.name}: {len(part.solids())} separate pieces")
        if SCREW_L - WEB > MAX_REACH - 0.3:
            out.append(f"{self.name}: its screws reach {SCREW_L - WEB:.1f} mm into the mounts")
        for x, y in self.mounts:
            if self.thickness(x) < WEB + SCREW_HEAD_H + 0.5:
                out.append(f"{self.name}: a screw head sticks out underneath")
        for f in self.feet:
            if not self.solid.buffer(0.01).contains(f):
                out.append(f"{self.name}: a foot at {f.centroid.x:.0f}, {f.centroid.y:.0f} has no solid ground")
        return out


def wedges() -> list[Wedge]:
    return [Wedge(case, angle) for case in ("left", "right", mech.COMPACT) for angle in ANGLES]


def write_parts(parts, folder: Path) -> tuple[list[Path], list[str]]:
    """Write each part's ``<name>.step`` and ``.stl``; return the paths written and any problems."""
    written, problems = [], []
    folder.mkdir(parents=True, exist_ok=True)
    for w in parts:
        part = w.part()
        path = folder / f"{w.name}.step"
        stl = path.with_suffix(".stl")
        if _export(part, path):
            written.append(path)
        if path in written or not stl.exists():
            _stl(part, stl)
            written.append(stl)
        problems += w.problems(part)
    return written, problems


def check_parts(parts, folder: Path) -> list[str]:
    """Problems with the parts, and any STEP file that is out of date."""
    problems = []
    folder.mkdir(parents=True, exist_ok=True)
    for w in parts:
        part = w.part()
        path = folder / f"{w.name}.step"
        tmp = path.with_suffix(".check")
        part.label = path.stem
        export_step(part, str(tmp))
        if _step_body(tmp) != _step_body(path):
            problems.append(f"{path.name} is out of date: run generate.py case")
        tmp.unlink()
        problems += w.problems(part)
    return problems


def write(out: Path) -> tuple[list[Path], list[str]]:
    return write_parts(wedges(), out / FOLDER)


def check() -> list[str]:
    return check_parts(wedges(), mech.OUT / FOLDER)
