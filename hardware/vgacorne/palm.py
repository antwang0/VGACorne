"""Printable palm rests, one per half, flat or for a tented half (needs build123d).

Each follows the case's front edge from the outer corner to the thumb cluster
and stands on feet of its own, at the wedge's angle (tent.py), so the weight of
the hands goes to the desk and can't tip the keyboard.

- Tented (5, 10, 15 degrees): two lobes reach through the wedge's slots to the
  M3 threads in the tray's front wall. Screwed on, the rest tilts with the half.
- Flat: a tray on 2 mm feet leaves no room under it for a bracket and a screw
  head, so this one is loose. The step in the case's outline keeps it from
  sliding sideways.

They print desk side down without supports. The heads sit in 90 degree
countersinks, whose sides a printer can build as an overhang. The same rest
fits both builds: its top is 3 mm under the aluminium case's, 5 mm under the
printed one's, for a soft cover about 3 mm thick (foam-palm-rest-*.dxf). The
right one also fits the compact case, whose front is the same.

Coordinates are the case's: board millimetres, Y flipped, z 0 at the tray's
underside.
"""

from __future__ import annotations

from pathlib import Path

from build123d import Cone, Location, Part, chamfer, fillet
from shapely.geometry import Point, Polygon

from . import mechanical as mech
from .case3d import _cut, _edges_at, _hole, prism, sound
from .tent import ANGLES, OnDesk, Wedge, check_parts, write_parts

FOLDER = "palm-rests"

TOP = 16.0                      # its bare top: a cover brings it level with the case's
SLACK = 0.2                     # the lobes stop this short of the tray: the screws close it
SCREW_L = 8.0                   # M3 x 8 countersunk, DIN 7991 or ISO 10642, length with its head
HEAD_D = 6.0
HEAD_TOP = 2.9                  # the head's top face, below the tray's underside
SCREW_CLEAR = 3.4
ACCESS_D = 7.0                  # up to the head, for the key
MAX_REACH = 6.0                 # into the thread: the least the aluminium tray's is tapped to
PAD_R = mech.FOOT_D / 2 + 1.5   # from a foot's centre to the edge
HAND = 15.0                     # hands press at least this far in from the rest's edge


class Rest(OnDesk):
    def __init__(self, side: str, angle: float):
        super().__init__(side, angle)
        self.name = f"palm-rest-{side}-{f'{angle:g}' if angle else 'flat'}"
        plan = mech.palm_rest(side)
        self.body, self.top, self.cover = plan["BODY"], plan["TOP"], plan["COVER"]
        self.lobes = plan["LOBES"] if angle else []
        self.threads = [(p.centroid.x, p.centroid.y) for p in self.layers["PALM_MOUNTS"]]
        self.feet = self._feet()

    def _feet(self) -> list[Polygon]:
        room = self.body.buffer(-PAD_R)
        spots = self.body.buffer(-HAND).simplify(0.5).exterior.coords
        loads = [Point(px, y) for x, y in spots for px in (x, self.straight_down(x, TOP))]
        return mech.place_feet(room, self.body, loads, self.name)

    def part(self) -> Part:
        deep = self.deep
        # Chamfered all round, then its front and ends cut to a bigger round. The
        # block that does it stands 0.3 mm out, so no face lies in one of the
        # body's, and carries on under the case, where only the chamfer is left.
        out, round_ = 0.3, mech.PALM_REST_ROUND
        part = prism(self.body, -deep, TOP)
        part = chamfer(_edges_at(part, TOP), mech.PALM_REST_CHAMFER)
        block = prism(self.top.buffer(out, 32), -deep - 1.0, TOP)
        part = part & fillet(_edges_at(block, TOP), round_ + out)
        cutters = []
        if self.lobes:
            part = part + prism(self.lobes, -deep, -SLACK)
            seat = (ACCESS_D - HEAD_D) / 2  # the head goes this far up the wider countersink
            low, cone = -HEAD_TOP - seat, (ACCESS_D - SCREW_CLEAR) / 2
            for x, y in self.threads:
                cutters += [_hole(x, y, ACCESS_D, -deep - 1.0, low), _hole(x, y, SCREW_CLEAR, -deep - 1.0, 1.0),
                            Cone(ACCESS_D / 2, SCREW_CLEAR / 2, cone).moved(Location((x, -y, low + cone / 2)))]
        return _cut(part, [*cutters, self.below(mech.PALM_REST_Y1 - self.outer.bounds[3] + 5.0)])

    def problems(self, part: Part) -> list[str]:
        out = sound(part, self.name)
        if len(part.solids()) != 1:
            out.append(f"{self.name}: {len(part.solids())} separate pieces")
        for case in (c for c in mech.CASES if mech.half_of(c) == self.side):
            layers = mech.case(case, floor_access=False)
            gap = self.body.distance(layers["OUTER_WALL"][0])
            if not mech.PALM_REST_GAP - 0.05 < gap < mech.PALM_REST_GAP + 0.05:
                out.append(f"{self.name}: {gap:.2f} mm from the {case} case")
            if any(p.centroid.distance(Point(t)) > 0.01 for p, t in zip(layers["PALM_MOUNTS"], self.threads)):
                out.append(f"{self.name}: its screws miss the {case} case's threads")
        for f in self.feet:
            if not self.body.contains(f):
                out.append(f"{self.name}: a foot at {f.centroid.x:.0f}, {f.centroid.y:.0f} hangs over its edge")
        if self.lobes:
            if not 4.5 <= SCREW_L - HEAD_TOP <= MAX_REACH - SLACK:
                out.append(f"{self.name}: its screws reach {SCREW_L - HEAD_TOP:.1f} mm into the tray")
            wedges = [Wedge(c, self.angle).plan for c in mech.CASES if mech.half_of(c) == self.side]
            for (x, y), lobe in zip(self.threads, self.lobes):
                if min(map(lobe.distance, wedges)) < 0.5:
                    out.append(f"{self.name}: doesn't fit the tent wedge's slots")
                if self.thickness(x) - HEAD_D / 2 * self.tan < HEAD_TOP:
                    out.append(f"{self.name}: a screw head sticks out underneath")
                if not Point(x, y).buffer(ACCESS_D / 2 + 2.0).within(lobe.buffer(0.01)):
                    out.append(f"{self.name}: too little round a screw")
        return out


def rests() -> list[Rest]:
    return [Rest(side, angle) for side in ("left", "right") for angle in (0, *ANGLES)]


def write(out: Path) -> tuple[list[Path], list[str]]:
    return write_parts(rests(), out / FOLDER)


def check() -> list[str]:
    return check_parts(rests(), mech.OUT / FOLDER)
