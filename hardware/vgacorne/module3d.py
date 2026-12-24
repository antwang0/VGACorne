"""The clip-in modules as solids: printable bodies, decks and the ball's ring (needs build123d).

modules.py has the dimensions. Bodies print the way up they go in and decks face
down, none with supports. :func:`check` puts each module into the case, looks for
collisions, and swings it out on its hooks.
"""

from __future__ import annotations

import math
from pathlib import Path

from build123d import (Align, Axis, Cylinder, Location, Part, Plane, Polyline, Sphere, Vector, extrude, make_face,
                       revolve)
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from . import mechanical as mech
from . import modules as mod
from .case3d import TAPPED, Half, _cut, _face, _flip, contents, corner_contents, prism, sound
from .modules import BOARD, BODY, DOCK, LEDGE_Z, LIP_Z, MODULES, PIN, SIDE, TOP, Module, Trackball
from .tent import check_parts, write_parts
from .trackpad import FFC_H, FFC_MOUTH, PADS

FOLDER = "modules"
S = mod._S

M2_TAP = 1.7                    # hole in plastic for an M2 screw to cut its own thread in
DRIVER_D = 5.0                  # way in for a screwdriver


def solid(geom, z0: float, z1: float) -> Part | None:
    """Extrude something drawn in the bay's frame."""
    return prism(mod.place(geom), z0, z1)


def _profile(points, a0: float, a1: float, along: str) -> Part:
    """Extrude a polygon of (b, z) from a0 to a1, or of (a, z) from b0 to b1."""
    pts = list(points)[:-1] if tuple(points[0]) == tuple(points[-1]) else list(points)

    def at(p, q):
        x, y = mod.place_point(q, p[0]) if along == "a" else mod.place_point(p[0], q)
        return Vector(x, -y, p[1])
    face = make_face(Polyline(*[at(p, a0) for p in pts], close=True))
    return extrude(face, amount=abs(a1 - a0), dir=(at(pts[0], a1) - at(pts[0], a0)).normalized())


def _spin(t: Trackball, points) -> Part:
    """Revolve a polygon of (radius, z) round the ball's vertical axis."""
    x, y = mod.place_point(*t.at)
    face = make_face(Polyline(*[Vector(x + r, -y, z) for r, z in points], close=True))
    return revolve(face, Axis((x, -y, 0), (0, 0, 1)), 360)


def ball_centre(t: Trackball) -> Vector:
    x, y = mod.place_point(*t.at)
    return Vector(x, -y, t.z)


def _ray(azimuth: float, elev: float) -> Vector:
    """From the ball's centre: azimuth from the keys' side towards the front, degrees up."""
    az, el = math.radians(azimuth), math.radians(elev)
    return Vector(S * math.cos(az) * math.cos(el), -math.sin(az) * math.cos(el), math.sin(el))


def sensor_plane(t: Trackball) -> Plane:
    """At the ball's centre: x towards the front, z from the ball to the sensor."""
    return Plane(origin=ball_centre(t), x_dir=(0, -1, 0), z_dir=_ray(180.0, -t.elev))


def tilted(t: Trackball, poly: Polygon, w0: float, w1: float) -> Part:
    """A prism on the sensor's axis, from ``w0`` to ``w1`` mm off the ball's centre."""
    out = prism(_flip(poly), w0, w1)
    return out.moved(sensor_plane(t).location)


# ---------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------

class Body:
    def __init__(self, m: Module):
        self.m, self.name = m, f"{m.name}-body"

    def walls(self) -> Polygon:
        low = BODY.low()
        return low.difference(low.buffer(-BODY.wall))

    def part(self) -> Part:
        m, b = self.m, BODY
        z0, top = b.bottom, m.top
        # Walls round the hollow. Under a pad only its rim is known to be bare.
        if m.pad:
            under = TOP - PADS[m.pad].depth - 0.3
            rim = unary_union([self.walls().difference(mod.unplace(PADS[m.pad].outline(SIDE, -mod.PAD_RIM)))])
            part = solid(self.walls(), z0, under) + solid(rim, z0, top)
        else:
            part = solid(self.walls(), z0, top)
        front = b.plan().bounds[3]
        shelf = box(*b.shelf).intersection(b.low())
        if m.board:
            part = part + solid(shelf, z0, BOARD.z)
        if not m.ball:  # a tie across the middle: J5's cable and the latch cut the walls in two
            part = part + solid(box(-60, 11.5, 60, 13.5).intersection(b.low()), z0, BOARD.z - 0.3)
        adds, cuts = [], []
        if m.ball:
            a2, c2 = self._cup()
            adds += a2
            cuts += c2
        for x in adds:
            part = part + x
        # Hooks
        for b0, b1 in b.hooks:
            part = part + _profile(b.hook_profile().exterior.coords, b0, b1, "b")
        # The latch: free it from the wall, keep the wall's top as a rail over it
        a0, a1 = b.beam
        rail = b.rail_z if top - b.rail_z > 1.5 else top + 1
        part = part - solid(box(a0 - 1.2, front - b.wall - 0.01, a1, front + 1), z0 - 1, rail)
        part = part + solid(box(a0, front - b.beam_t, a1 + 0.5, front), z0, b.beam_top)
        part = part + _profile(b.nub_profile().exterior.coords, *b.nub, "a")
        # J5's cable
        half, up = b.cable
        jx = mod.J5[0]
        cuts.append(solid(box(jx - half, -14.0, jx + half, -4.0).difference(self._cup_plan()), z0 - 1,
                          top + 1 if m.pad else up))
        if m.board:
            for a, bb in BOARD.holes:
                cuts.append(self._hole(a, bb, M2_TAP, z0 - 1, BOARD.z + 1))
            # Whatever of the walls would be in the board's way
            cuts.append(solid(BOARD.outline().buffer(0.3), BOARD.z, BOARD.top + 3.3))
        return _cut(part, cuts)

    def _cup_plan(self) -> Polygon:
        return Point(self.m.ball.at).buffer(self.m.ball.cup_out) if self.m.ball else Polygon()

    @staticmethod
    def _hole(a, b, d, z0, z1) -> Part:
        x, y = mod.place_point(a, b)
        return Cylinder(d / 2, z1 - z0).moved(Location((x, -y, (z0 + z1) / 2)))

    def _cup(self) -> tuple[list, list]:
        t, z0, top = self.m.ball, BODY.bottom, self.m.top
        prof = t.cup_profile(z0)
        c = ball_centre(t)
        adds = [_spin(t, prof)]
        adds += [_wedge(t, t.cup_lug(), i * 360 / t.lugs, t.lug_arc) for i in range(t.lugs)]
        # Bosses round the bearings, on struts to the bed
        for az in t.bearing_at:
            d = _ray(az, -t.bearing_elev)
            boss = Plane(origin=c + d * (t.r + 0.2), z_dir=d) * Cylinder(2.7, 3.6, align=_BASE)
            adds.append(boss)
        # Seats for the sensor board, tied to the cup and to the wall beside them
        seats = []
        for u in t.holes:
            a, b = t.at[0], t.at[1] + u
            line = LineString([(a - t.r - 7.5, b), (a - t.r + 0.5, b), (a, t.at[1] + u * 0.45)])
            seats.append(line.buffer(2.6, cap_style="flat", join_style="mitre"))
        adds.append(solid(unary_union(seats).intersection(BODY.low()), z0, top))
        # Ribs from the cup to the walls
        a, b = t.at
        ribs = [LineString([(a, b), (a, -40.0)]), LineString([(a, b), (20.0, b)]), LineString([(a, b), (a, 40.0)]),
                LineString([(a, b), (14.5, 13.0)])]
        ribs = unary_union([r.buffer(BODY.wall / 2, cap_style="flat") for r in ribs]).intersection(BODY.low())
        adds.append(solid(ribs, z0, top))
        cuts = [_spin(t, _inner(prof, z0, t.rim))]
        # Everything beyond the seats' face
        (u0, u1), (v0, v1) = t.along, t.across
        cuts.append(tilted(t, box(u0 - 0.6, v0 - 0.6, u1 + 0.6, v1 + 3.0), t.board_d - t.shim, t.board_d + 9.0))
        w, h = t.window
        cuts.append(tilted(t, box(-w / 2, -h / 2, w / 2, h / 2), t.r - 3.0, t.board_d))
        # room for the lens and the ends of the sensor's pins between cup and board
        lens = box(*t.cutout)
        cuts.append(tilted(t, box(lens.bounds[0] - 0.3, -6.2, lens.bounds[2] + 0.3, 6.2), t.cup_out + 0.2, t.board_d))
        cuts.append(solid(box(*BODY.wires), BODY.wires_z, top + 1))
        for u in t.holes:
            p = Point(u, 0)
            cuts.append(tilted(t, p.buffer(M2_TAP / 2, 32), t.board_d - 7.5, t.board_d))
            cuts.append(tilted(t, p.buffer(DRIVER_D / 2, 32), t.board_d + 1.0, t.board_d + 25.0))
        for az in t.bearing_at:
            d = _ray(az, -t.bearing_elev)
            r = (t.bearing + t.bearing_fit) / 2
            cuts.append(Plane(origin=c + d * (t.r - 1.0), z_dir=d) * Cylinder(r, 1.0 + t.bearing, align=_BASE))
        return adds, cuts

    def problems(self, part: Part) -> list[str]:
        out = sound(part, self.name)
        if len(part.solids()) != 1:
            out.append(f"{self.name}: {len(part.solids())} separate pieces")
        return out


def _inner(prof, z0, rim):
    (r0, _), (r1, z1) = prof[0], prof[1]
    foot = [(0.0, z0 - 1), (r0 - 1, z0 - 1)] if r0 > 1 else [(0.0, z0 - r0)]  # a small ball's cone ends sooner
    return [*foot, (r1, z1), (r1, rim + 1), (0.0, rim + 1)]


class Deck:
    """The flat top, 1 mm: printed face down, with a bevel under the fingernail notch."""
    def __init__(self, m: Module):
        self.m, self.name = m, f"{m.name}-deck"

    def part(self) -> Part:
        z0, z1 = LEDGE_Z, LEDGE_Z + mod.DECK_T
        part = extrude(_face(mod.place(self.m.deck())).moved(Location((0, 0, z0))), amount=z1 - z0, dir=(0, 0, 1))
        inward, up = Module.BEVEL
        steps = 5  # a bevel in steps of 0.1 mm: finer than a layer
        cuts = [solid(self.m.notch(inward * (1 - i / steps)), z0 - 1, z0 + up * (i + 1) / steps) for i in range(steps)]
        return _cut(part, cuts)

    def problems(self, part: Part) -> list[str]:
        out = sound(part, self.name)
        if len(part.solids()) != 1:
            out.append(f"{self.name}: in pieces")
        return out


class Ring:
    """Keeps the ball in: pushed over the cup's three lugs and turned. Printed top down."""
    def __init__(self, m: Module):
        self.m, self.name = m, f"{m.name}-ring"

    def part(self) -> Part:
        t = self.m.ball
        hole = t.ball_r(t.ring_top) + t.ring_gap
        under = t.rim + 0.05
        z0 = LEDGE_Z + mod.DECK_T + 0.1
        inner = t.ring_in
        # outside, then in over the rim and down the inside, following the ball
        steps = [t.ring_top - i * (t.ring_top - under) / 6 for i in range(7)]
        ball = [(max(hole, math.sqrt(max((t.r + t.ring_gap) ** 2 - (z - t.z) ** 2, 0))), z) for z in steps]
        prof = [(inner, z0), (t.ring_r, z0), (t.ring_r, t.ring_top - 1.2), (t.ring_r - 1.2, t.ring_top), *ball,
                (inner, under)]
        part = _spin(t, prof)
        for i in range(t.lugs):
            part = part + _wedge(t, t.ring_lug(z0), i * 360 / t.lugs + t.lug_turn, t.lug_arc)
        return part

    def problems(self, part: Part) -> list[str]:
        out = sound(part, self.name)
        if len(part.solids()) != 1:
            out.append(f"{self.name}: {len(part.solids())} separate pieces")
        return out


def _wedge(t: Trackball, points, start: float, arc: float) -> Part:
    """Part of a turn of a (radius, z) profile, from ``start`` degrees round the ball, for ``arc``."""
    x, y = mod.place_point(*t.at)
    face = make_face(Polyline(*[Vector(r, 0, z) for r, z in points], close=True))
    turned = revolve(face, Axis((0, 0, 0), (0, 0, 1)), arc)
    return turned.rotate(Axis((0, 0, 0), (0, 0, 1)), start).moved(Location((x, -y, 0)))


# ---------------------------------------------------------------------------
# What goes on them, for the checks
# ---------------------------------------------------------------------------

def _boxes(items) -> Part:
    out = None
    for b, z0, z1 in items:
        p = solid(b, z0, z1)
        out = p if out is None else out + p
    return out


def fittings(m: Module) -> dict[str, Part]:
    """What a module carries besides its printed parts."""
    out = {}
    if m.board:
        out["contact board"] = solid(BOARD.outline(), BOARD.z, BOARD.top)
        a, b = BOARD.j2
        items = [(box(a - 4.3, b - FFC_MOUTH, a + 4.3, b + 0.75), BOARD.top, BOARD.top + FFC_H)]
        if m.ball:
            a, b = BOARD.j3
            items.append((mod.sh_body(a, b, (-1, 0)), BOARD.top, BOARD.top + mod.SH_H))
        out["contact board's connectors"] = _boxes(items)
        out["contact board's screws"] = _boxes([(Point(h).buffer(1.9), BOARD.top, BOARD.top + 1.4) for h in BOARD.holes])
    if m.pad:
        pad = PADS[m.pad]
        z = LEDGE_Z
        out["pad"] = solid(mod.unplace(pad.outline(SIDE)), z - mod._TPS65_T, z)
        jx, jy = mod.J5
        out["pad's connector"] = solid(box(jx - 4.3, jy - 1.5, jx + 4.3, jy + 4.0), z - mod._TPS65_T - FFC_H, z - mod._TPS65_T)
        out["pad's cable"] = solid(box(jx - 1.8, jy + 4.0, jx + 1.8, BOARD.j2[1] - FFC_MOUTH), BOARD.top + 0.4, z - mod._TPS65_T - 0.5)
    if m.ball:
        t = m.ball
        c = ball_centre(t)
        out["ball"] = Sphere(t.r).moved(Location(c))
        at = [c + _ray(az, -t.bearing_elev) * (t.r + t.bearing / 2) for az in t.bearing_at]
        out["bearings"] = Part() + [Sphere(t.bearing / 2).moved(Location(p)) for p in at]
        d = t.board_d
        (u0, u1), (v0, v1) = t.along, t.across
        out["sensor board"] = tilted(t, box(u0, v0, u1, v1), d, d + t.pcb)
        c0, c1, c2, c3 = t.cutout
        out["sensor"] = tilted(t, box(c0 + 0.4, -5.45, c2 - 0.4, 5.45), d + t.pcb, d + t.pcb + t.chip)
        out["lens"] = tilted(t, box(c0 + 0.1, c1, c2 - 0.1, c3), t.r + t.lens_gap, d)
        out["sensor's pins"] = tilted(t, unary_union([box(-3.8, 4.7, 10.8, 6.0), box(-3.8, -6.0, 10.8, -4.7)]), d - 1.4, d)
        out["sensor board's connector"] = tilted(t, mod.sh_body(t.j1, 0.4, (-1, 0)), d + t.pcb, d + t.pcb + mod.SH_H)
        out["sensor board's screws"] = Part() + [tilted(t, Point(u, 0).buffer(1.9), d + t.pcb, d + t.pcb + 1.4) for u in t.holes]
        out["sensor board's plug"] = tilted(t, box(t.j1 - mod.SH_MOUTH - 5.0, -3.6, t.j1 - mod.SH_MOUTH, 4.4),
                                            d + t.pcb + 0.2, d + t.pcb + 2.7)
    return out


def under() -> dict[str, Part]:
    """What is in the hollow under every module: the dock and its cable."""
    a, b = DOCK.j1
    jx, jy = mod.J5
    room = Polygon([(jy + FFC_MOUTH, 9.6), (jy + FFC_MOUTH, 12.0), (-9.2, 12.0), (-7.5, 10.6), (-6.0, 9.0), (-5.0, 7.0), (-4.6, 5.2),
                    (b - FFC_MOUTH - 6.0, 5.2), (b - FFC_MOUTH - 4.0, DOCK.z + 1.1), (b - FFC_MOUTH, DOCK.z + 1.1), (b - FFC_MOUTH, DOCK.z + 0.1),
                    (b - FFC_MOUTH - 6.6, DOCK.z + 0.1), (b - FFC_MOUTH - 7.4, 3.6), (-10.0, 3.6), (-10.2, 8.6), (jy + FFC_MOUTH + 1.5, 9.4)])
    return {
        "dock": solid(DOCK.outline(), DOCK.z - DOCK.pcb, DOCK.z),
        "dock's connector": solid(box(a - 4.3, b - FFC_MOUTH, a + 4.3, b + 0.75), DOCK.z, DOCK.z + FFC_H),
        "dock's parts": _boxes([(box(x - 1.6, y - 0.9, x + 1.6, y + 0.9), DOCK.z, DOCK.z + 1.1) for x, y in DOCK.parts]),
        "dock's pins": _boxes([(Point(DOCK.pin(i)).buffer(PIN.base / 2, 16), DOCK.z, BOARD.z - 0.02) for i in range(len(DOCK.pins))]),
        "J5": solid(box(jx - 4.3, jy - 0.75, jx + 4.3, jy + FFC_MOUTH), mech.STACK.pcb_bottom + mech.STACK.pcb,
                    mech.STACK.pcb_bottom + mech.STACK.pcb + FFC_H),
        "J5's cable": _profile(list(room.exterior.coords), jx - 1.8, jx + 1.8, "a"),
    }


_BASE = (Align.CENTER, Align.CENTER, Align.MIN)


# ---------------------------------------------------------------------------
# In and out of the bay
# ---------------------------------------------------------------------------

SWING = 14.0                    # degrees: from here the hooks are clear of the frame
TIGHT = 0.03                    # how much of a squeeze to allow on the way: less than a print's or a mill's error


def _points(part: Part, step: float = 0.8):
    """Points all over its surface, in the bay's frame."""
    import numpy as np

    verts, tris = part.tessellate(0.05, 0.2)
    p = np.array([(v.X, v.Y, v.Z) for v in verts])[np.array(tris)]
    side = np.linalg.norm(p - np.roll(p, 1, axis=1), axis=2).max(axis=1)
    out = []
    for n in np.unique(np.minimum(np.ceil(side / step).astype(int), 160)):
        t = p[np.minimum(np.ceil(side / step).astype(int), 160) == n]
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
        i, j = i[i + j <= n] / n, j[i + j <= n] / n
        out.append((t[:, None, 0] * (1 - i - j)[None, :, None] + t[:, None, 1] * i[None, :, None]
                    + t[:, None, 2] * j[None, :, None]).reshape(-1, 3))
    q = np.concatenate(out)
    x, y = mod.centre()
    return np.unique(np.round(np.c_[S * (q[:, 0] - x), -q[:, 1] - y, q[:, 2]], 2), axis=0)


def swing(m: Module) -> tuple[float, float, list[tuple[float, float, float, float]]]:
    """Swing a module out on its hooks: the worst squeeze on the way in mm, how
    hard the hooks bite when it is lifted 1 mm without swinging, and the way
    itself, (degrees, a, z, squeeze) with the shift of the deck's outer lower
    edge. The latch's nub gives, so it is left out."""
    import numpy as np
    import shapely

    pts = np.concatenate([_points(p) for p in (Body(m).part(), Deck(m).part())])
    a0, a1 = BODY.nub
    front = BODY.plan().bounds[3]
    pts = pts[~((pts[:, 1] > front + 0.02) & (pts[:, 2] < LEDGE_Z - 1) & (pts[:, 0] > a0 - 0.1) & (pts[:, 0] < a1 + 0.1))]
    # Where a point may be at each height: the case is made of layers
    layers = [(-1e9, LIP_Z, mod.hollow()), (LIP_Z, LEDGE_Z, mod.well()),
              (LEDGE_Z, TOP, mod.unplace(mod.BAY.counterbore(SIDE)))]
    layers = [(z0, z1, room.simplify(0.01)) for z0, z1, room in layers]
    for _, _, room in layers:
        shapely.prepare(room)
    edges = shapely.union_all([room.exterior for _, _, room in layers])
    pivot = np.array([-mod.BAY.plate[0] / 2, LEDGE_Z])
    rel = pts - [pivot[0], 0.0, pivot[1]]

    def turned(q, deg, da, dz):
        t = math.radians(deg)
        return (pivot[0] + da + q[:, 0] * math.cos(t) - q[:, 2] * math.sin(t), q[:, 1],
                pivot[1] + dz + q[:, 0] * math.sin(t) + q[:, 2] * math.cos(t))

    def squeeze(q, deg, da, dz) -> float:
        """How deep the points ``q`` are in the case at worst."""
        a, b, z = turned(q, deg, da, dz)
        worst = 0.0
        for i, (z0, z1, room) in enumerate(layers):
            here = (z > z0) & (z <= z1)
            here[here] = ~shapely.contains_xy(room, a[here], b[here])
            if not here.any():
                continue
            ah, bh, zh = a[here], b[here], z[here]
            d = shapely.distance(room, shapely.points(ah, bh))
            for other, gap in ((i + 1, z1 - zh), (i - 1, zh - z0)):  # the nearest way out may be up or down
                free = shapely.contains_xy(layers[other][2], ah, bh) if 0 <= other < len(layers) else other == len(layers)
                d = np.where(free, np.minimum(d, gap), d)
            worst = max(worst, float(d.max()))
        return worst

    way, worst, da, dz = [(0.0, 0.0, 0.0, round(squeeze(rel, 0.0, 0.0, 0.0), 3))], 0.0, 0.0, 0.0
    for deg in np.arange(1.0, SWING + 0.1, 1.0):
        a, b, z = turned(rel, deg, da, dz)
        close = z < TOP + 0.6
        close[close] = shapely.distance(edges, shapely.points(a[close], b[close])) < 1.0
        q, h = rel[close], 0.2
        best = squeeze(q, deg, da, dz)
        while h > 0.01 and best > 0.0:
            tries = [(squeeze(q, deg, da + x * h, dz + y * h), abs(x) + abs(y), da + x * h, dz + y * h)
                     for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y]
            got = min(tries)
            if got[0] < best - 1e-4:
                best, _, da, dz = got
            else:
                h /= 2
        got = squeeze(rel, deg, da, dz)
        worst = max(worst, got)
        way.append((float(deg), round(da, 3), round(dz, 3), round(got, 3)))
    held = min(squeeze(rel, 0.0, x, 1.0) for x in (-mod.BAY.gap, 0.0, mod.BAY.gap))
    return worst, held, way


def parts() -> list:
    out = []
    for m in MODULES.values():
        out += [Body(m), Deck(m)]
        if m.ball:
            out.append(Ring(m))
    return out


def _volume(a: Part, b: Part) -> float:
    both = a & b
    return both.volume if both is not None else 0.0


def assembly(m: Module, body: Part) -> list[str]:
    """Can the deck, the ball and its ring go on from above, over the cup and its lugs?"""
    t, out = m.ball, []
    deck = solid(m.deck(), LEDGE_Z, t.ring_top)
    if (v := _volume(deck, body)) > 1e-3:
        out.append(f"{m.name}: its deck doesn't go on over the cup ({v:.1f} mm^3 in the way)")
    if (v := _volume(_spin(t, [(0.0, t.z), (t.r, t.z), (t.r, t.ring_top), (0.0, t.ring_top)]), body)) > 1e-3:
        out.append(f"{m.name}: its ball doesn't go into the cup ({v:.1f} mm^3 in the way)")
    # The ring comes down with its lugs in the gaps between the cup's, then turns home
    ring = Ring(m).part()
    x, y = mod.place_point(*t.at)
    axis = Axis((x, -y, 0), (0, 0, 1))
    gap = 360 / t.lugs - t.lug_arc
    start = t.lug_arc + (gap - t.lug_arc) / 2 - t.lug_turn
    way = [(start, z) for z in (6.0, 4.0, 3.0, 2.0, 1.0, 0.5, 0.0)] + [(start * i / 6, 0.0) for i in range(6)]
    for turn, up in way:
        if (v := _volume(ring.rotate(axis, turn).moved(Location((0, 0, up))), body)) > 1e-3:
            out.append(f"{m.name}: its ring catches on the cup, {up:g} mm up and {turn:.0f} degrees off ({v:.1f} mm^3)")
            break
    return out


LATCH_BITE = 0.5                # mm^3: the latch pushes the module down by this overlap with the frame


def fit(m: Module) -> list[str]:
    """Put a module into the case: anything that runs into anything else, and its way in."""
    printed = {"body": Body(m).part(), "deck": Deck(m).part()}
    if m.ball:
        printed["ring"] = Ring(m).part()
    mine = {**printed, **fittings(m)}
    half = Half(SIDE, TAPPED)
    near = solid(box(-45.0, -45.0, 45.0, 45.0), -1.0, 31.5)  # enough of the case
    case = {"tray": half.tray() & near, "frame": half.frame() & near, **under()}
    display = corner_contents()     # which may be there too, behind the bay, with its lead across the MCU module
    for name, body in {**contents(SIDE, True), **display}.items():
        if name in ("PCB", "plate", *display) or name.startswith(("parts under", "keycaps", "MCU module")):
            body = body & near
            if body is not None and body.volume > 0:
                case[name] = body
    out, names = [], list(mine)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if (v := _volume(mine[a], mine[b])) > 1e-3:
                out.append(f"{m.name}: its {a} and {b} overlap ({v:.2f} mm^3)")
        for b, there in case.items():
            v = _volume(mine[a], there)
            if v > (LATCH_BITE if (a, b) == ("body", "frame") else 1e-3):
                out.append(f"{m.name}: its {a} runs into the {b} ({v:.2f} mm^3)")
    if m.ball:
        out += assembly(m, printed["body"])
    worst, held, _ = swing(m)
    if worst > TIGHT:
        out.append(f"{m.name}: catches on the case on its way in ({worst:.2f} mm)")
    if held < 0.3:
        out.append(f"{m.name}: its hooks don't hold it")
    return out


def write(out: Path) -> tuple[list[Path], list[str]]:
    written, problems = write_parts(parts(), out / FOLDER)
    return written, problems + mod.problems()


def check() -> list[str]:
    return check_parts(parts(), mech.OUT / FOLDER) + mod.problems()
