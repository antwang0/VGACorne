"""3D case: a CNC aluminium bottom tray and top frame per half, as STEP files,
and a compact pair for the main half without a trackpad (:data:`mechanical.CASES`).

Everything comes from the 2D case plan (:func:`mechanical.case`, the layers of
``case-plan-*.dxf``) and the Z stack-up (:data:`mechanical.STACK`):

* **Tray** (z 0 to the seam at the plate's underside): the floor with its
  access holes and pockets, the walls, the lower gasket pockets, and M2.5
  clearance holes counterbored from below.
* **Frame** (seam to the top): the walls, the upper gasket pockets, the opening
  round the keys with its lip over the plate's edge, the 1.5 mm roof over the
  tab, bay and USB ear, the trackpad's counterbore and well (open down to the
  seam), the engraved wordmark, and blind M2.5 tap holes.
* Both of the main half's cases have a second **frame** with a window for a
  display (display.py: in the trackpad's place; corner.py: behind the trackpad):
  a clear pane flush with the top on a bevelled ledge, and a hollow over the
  display's board. The trays have that board's threads and its cable's pocket
  either way.
* Outside edges: a wide chamfer where the palms meet the frame, a round on the
  rest of its top, a chamfer each side of the seam and one round the underside
  (``EDGE_*``; chamfers throughout on a print).
* Both: the DE-15's D cutout and the USB-C opening through the flat back face.
  The jackscrew holes are U-slots in the tray, open to the seam: the frame
  closes them.
* Underneath: two 1/4"-20 mounts for tripods, tenting heads and desk arms, in
  bosses that rise into clear spots under the PCB, and two M3 threads in the
  front wall for a palm rest that tilts with the half.

Two builds (``BUILDS``) differ in their holes, and the printed one in a floor
2 mm thicker underneath: ``tapped`` for aluminium (drill and tap), ``inserts``
for FDM prints (heat-set inserts).

Each gasket pocket holds a strip under and over the plate tab at 25 %
compression (``GASKET_COMPRESSION``). :func:`fit_check` builds the parts
inside the case (PCB, plate, daughterboard, MCU module, trackpad, encoder,
USB-C) and the keycaps, pressed, as solids and reports any that run into the
tray or frame.

Coordinates are those of the DXFs: board millimetres with Y flipped (CAD is Y
up), Z up from the case underside.
"""

from __future__ import annotations

import functools
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from build123d import (Compound, Cylinder, Edge, ExportSVG, Face, Location, Part, Plane, RectangleRounded,
                       Wire, chamfer, export_step, export_stl, extrude, fillet)
from shapely import affinity
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import substring, unary_union

from . import geometry as geo
from . import mechanical as mech
from .corner import CORNER
from .display import DISPLAY, MODULES as DISPLAY_MODULES
from .trackpad import BAY, CANDIDATES, CIRQUE_ADAPTER, FFC_H, FFC_SLOT, PADS

ST = mech.STACK
SEAM = ST.plate_bottom          # tray / frame split
TOP = ST.case_height
GASKET_COMPRESSION = 0.25
GASKET_SET = ST.gasket * (1 - GASKET_COMPRESSION)  # each strip, compressed



@dataclass(frozen=True)
class Build:
    """How a case is made, and so how its M2.5 x 12 button-head screws (ISO 7380,
    4.7 mm head) hold the frame to the tray. The frame is only 6.5 mm tall, so
    the heads sit 1 mm above the floor's top, up deep counterbores: the screw
    reaches 3.9 mm into the frame (4.25 at the +0.35 length tolerance). The
    walls are 7.25 mm thick, so a 5.0 mm counterbore on their midline leaves
    1.1 mm of skin each side (an M3's 6.0 left 0.6)."""
    name: str                       # file suffix
    material: str
    clear: float                    # screw clearance hole through the tray
    head: tuple[float, float]       # counterbore: diameter, depth up from the underside
    hole: tuple[float, float]       # blind hole up into the frame: diameter, depth above the seam
    fastener: str                   # what makes the thread
    bottom: float                   # extra floor under the case (z 0 is the aluminium case's underside)
    mount_hole: tuple[float, float]  # each 1/4"-20 mount: diameter, depth up from the underside
    mount: str
    palm_hole: tuple[float, float]  # each palm rest thread: diameter, depth up from the underside
    palm: str
    folder: str                     # output directory under hardware/mechanical
    top_edge: float                 # the frame's outside top edge, away from the palms
    rounded: bool                   # that edge: a round, or a 45 degree chamfer
    palm_edge: float                # 45 degree chamfer along the front and thumb edge


EDGE_PALM = 2.5                 # see EDGE_SEAM below

# The mounts sit in bosses that stop 1 mm under the PCB, which moves down
# 0.15-0.45 mm under a hard press on the gaskets; the floor and boss give 6.5 mm.
# Tapped aluminium uses 6.0 of it, flat-bottomed (a drill point would break
# through), leaving 0.5 mm under the PCB side. Tripod screws stand up to 4.5 mm
# proud (ISO 1222), so the thread must be full for 4.5 mm: a plug tap's 3-5
# chamfered threads (4-6 mm at 1.27 mm pitch) can't do that in a 6 mm hole, a
# thread mill can (a bottoming tap's 1.5-3 chamfered threads plus its tip leave
# too little to spare). A screw longer than 5.5 mm in would push on the 0.5 mm
# skin: the drawing says so. A 6.4 mm insert needs 7.4 mm, so the printed
# floor is 2 mm thicker underneath: a pad round just the mounts would leave the
# rest of the floor overhanging the print bed.
# Frame holes: the screw reaches 3.9 mm above the seam (4.25 at its +0.35 length
# tolerance), so tapped ones need >= 4.5 mm of full thread in a 5.3 mm hole,
# which leaves 1.2 mm under the top face (0.6 under a 118 degree drill point).
# Hole sizes for prints are CAD sizes: printed holes come out ~0.2 mm small.
TAPPED = Build("tapped", "aluminium (CNC 6061, or printed AlSi10Mg)", 2.9, (5.0, 4.5), (2.05, 5.3),
               "M2.5 x 0.45-6H: 2.05 drill 5.3 deep, thread mill or bottoming tap, full thread >= 4.5 min",
               0.0, (5.1, 6.0),
               '1/4"-20 UNC-2B: #7 (5.1) hole 6.0 deep FLAT bottom (no drill point: 0.5 left), '
               'THREAD MILL ONLY, full thread >= 4.5 min; screws may reach 5.5 in at most',
               (2.5, 8.0), "M3 x 0.5-6H: 2.5 drill 8.0 deep, thread mill or bottoming tap, full thread >= 6.0 min",
               "case-machined", 1.5, True, EDGE_PALM)
INSERTS = Build("inserts", "FDM print (PLA, ABS/ASA, nylon)", 3.1, (5.2, 6.5), (4.2, 5.0),
                "M2.5 x 4.0 heat-set insert (CNC Kitchen M2.5 standard: 4.0 mm hole), flush", 2.0, (8.2, 7.4),
                '1/4"-20 x 6.4 heat-set insert (CNC Kitchen or ruthex "short"), flush with the underside',
                (4.2, 6.7), "M3 x 5.7 heat-set insert (CNC Kitchen or ruthex standard: 4.0 mm hole), flush with the underside",
                "case-printed", 1.0, False, EDGE_PALM - 0.5)
BOSS_TOP = ST.pcb_bottom - 1.0

# Outside edges. The top one is what the hands meet: a 1.5 mm round, the most
# that keeps the 1.6 mm back face and the 1.5 mm roof behind it at full
# thickness (the round's centre stays inside the corner they make) and leaves
# 1.5 mm of flat top beside the trackpad. A print's frame goes top-down on the
# bed, where a round starts as an overhang and comes out rough, so it gets
# 45 degree chamfers, 1.0 mm at the back face's corner for the same reason.
# Along the front and round the thumb cluster, where the palms rest, a 45 degree
# chamfer EDGE_PALM wide takes the round's place (0.5 less on a print, whose
# wider insert holes would keep only 0.4 mm beside it: 0.7 this way). It runs
# out over the last 10-15 mm at each end, just past the outer front corner and
# on the thumb cluster's inner side, as a chamfer mill leaves it when its path
# bends away from the edge. It can't go further: the wall beside the trackpad is
# 3 mm thick, the back face 1.6.
# The edge round the keys isn't modelled (OpenCascade can't follow that loop):
# the drawing asks for it to be broken.
# The seam's two chamfers make a 0.6 mm groove that hides any step between the
# parts. Underneath, 0.5 mm is the most the screw counterbores allow: they are
# 1.1 mm in from the outside (and it takes up a print's elephant foot).
EDGE_SEAM = 0.3
EDGE_BOTTOM = 0.5
# How gently the chamfer mill's path bends away from the edge (radius). Where the
# chamfer narrows to nothing it only grazes the round, and OpenCascade gets some
# radii wrong there without a word (45 and 60 here): sound() catches it.
PALM_RUNOUT = 80.0
PALM_AHEAD = 10.0               # ...and how far ahead it looks for the edge's own bend
BUILDS = (TAPPED, INSERTS)
SCREW = "M2.5 x 12 ISO 7380"
SCREW_EDGE = 1.0                # material between the counterbore and the cavity (and the outside)
SCREW_KEEP = 2.0                # from gasket pockets, ports and the trackpad
PALM_ROOF = 1.0                 # at least this between a palm rest hole and a gasket pocket's floor above it

DISPLAY_FRAME = "frame-display"  # the main half's second frame, in either case

LEDGE = 1.5                     # under the trackpad's counterbore, where the roof alone leaves 0.35
LIP_Z = ST.plate_top + mech.LIP_GAP  # underside of the edge round the keys
DB_HEIGHT = 13.0                # pcb.LINK_H: the daughterboard stands on edge, the DE-15 at its centre
ENCODER_BODY = (12.4, 13.4)
ENCODER_COLLAR_D = 7.0
CAP_GAP = 1.05                  # between keycaps 1u apart: 18.0 mm caps
CAP_WOBBLE = 0.5                # how far a cap may sit or lean off its key's centre

# Curves come from shapely as polylines, sampled ever finer by repeated
# buffering. _wire turns them back into the fewest lines and true arcs that
# stay within _FIT_TOL of every vertex: G1/G2/G3 moves for the machinist, and a
# compact STEP.
_FIT_TOL = 0.02
_CORNER = math.radians(15)      # a sharper turn always ends a line or arc
_MAX_ARC = math.radians(170)    # three-point arcs: keep each under a half turn
_CHORD_ANGLE = math.radians(12)  # shapely samples arcs at 5.6 degrees
_CHORD_SAG = 0.05


def _flip(geom):
    return affinity.scale(geom, 1, -1, origin=(0, 0))


def _polys(geom) -> list[Polygon]:
    """The polygons in ``geom``, without the slivers that 2D booleans leave."""
    if isinstance(geom, (list, tuple)):
        return [p for g in geom for p in _polys(g)]
    if isinstance(geom, MultiPolygon) or hasattr(geom, "geoms"):
        return [p for g in geom.geoms for p in _polys(g)]
    return [geom] if isinstance(geom, Polygon) and geom.area > 0.5 else []


def _circle(a, b, c):
    """Centre and radius of the circle through three points (None if nearly straight)."""
    (ax, ay), (bx, by), (cx, cy) = a, b, c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
    r = math.dist((ux, uy), a)
    return ((ux, uy), r) if r < 1000 else None


def _wire(ring) -> Wire:
    # 2D booleans leave micron-long segments pointing anywhere: as edges they
    # look like corners, and no fillet runs past one.
    pts = []
    for q in ring.coords[:-1]:
        if not pts or math.dist(pts[-1], q) > _FIT_TOL / 2:
            pts.append(q)
    if math.dist(pts[0], pts[-1]) <= _FIT_TOL / 2:
        pts.pop()
    n = len(pts)

    def p(i):
        return pts[i % n]

    def turn(i):  # signed turn at vertex i
        (ax, ay), (bx, by), (cx, cy) = p(i - 1), p(i), p(i + 1)
        a1, a2 = math.atan2(by - ay, bx - ax), math.atan2(cy - by, cx - bx)
        return (a2 - a1 + math.pi) % (2 * math.pi) - math.pi

    turns = [turn(i) for i in range(n)]
    corner = [abs(a) >= _CORNER for a in turns]

    def line_fits(i, j):
        (ax, ay), (bx, by) = p(i), p(j)
        length = math.dist((ax, ay), (bx, by))
        if length < 1e-9:
            return False
        return all(abs((bx - ax) * (ay - p(k)[1]) - (ax - p(k)[0]) * (by - ay)) / length <= _FIT_TOL
                   for k in range(i + 1, j))

    def middle(i, j):  # the vertex halfway along the run by length
        run = [math.dist(p(k), p(k + 1)) for k in range(i, j)]
        half, acc = sum(run) / 2, 0.0
        for k, length in enumerate(run):
            acc += length
            if acc >= half:
                return min(max(i + k + 1 if acc - half < length / 2 else i + k, i + 1), j - 1)
        return (i + j) // 2

    def arc_fits(i, j):
        m = middle(i, j)
        circle = _circle(p(i), p(m), p(j))
        if circle is None:
            return None
        centre, r = circle
        span = abs(sum(turns[k % n] for k in range(i + 1, j)))
        if span > _MAX_ARC or any(turns[k % n] * turns[(i + 1) % n] < 0 for k in range(i + 1, j)):
            return None
        on_circle = all(abs(math.dist(centre, p(k)) - r) <= _FIT_TOL for k in range(i, j + 1))
        # ...and every chord could be shapely's sampling of the arc: short and
        # shallow (a long straight side would bow out).
        chords = [math.dist(p(k), p(k + 1)) for k in range(i, j)]
        sampled = all(c <= 2 * r * math.sin(_CHORD_ANGLE / 2) and
                      r - math.sqrt(max(r * r - (c / 2) ** 2, 0)) <= _CHORD_SAG for c in chords)
        return m if on_circle and sampled else None

    # Start at a corner if there is one, so nothing wraps round the start.
    start = next((i for i in range(n) if corner[i]), 0)
    edges, i, end = [], start, start + n
    while i < end:
        j = i + 1
        while j < end and not corner[j % n] and line_fits(i, j + 1):
            j += 1
        a = i + 2
        if a <= end and not corner[(i + 1) % n] and arc_fits(i, a):
            while a < end and not corner[a % n] and arc_fits(i, a + 1):
                a += 1
        else:
            a = i
        if a > j:
            edges.append(Edge.make_three_point_arc((*p(i), 0), (*p(arc_fits(i, a)), 0), (*p(a), 0)))
            i = a
        else:
            edges.append(Edge.make_line((*p(i), 0), (*p(j), 0)))
            i = j
    return Wire(edges)


def _face(poly: Polygon) -> Face:
    poly = orient(_flip(poly))  # exterior anticlockwise: the face's normal is +Z
    return Face(_wire(poly.exterior), [_wire(r) for r in poly.interiors])


def prism(geom, z0: float, z1: float) -> Part | None:
    """Extrude 2D board-coordinate polygons between two heights. Overlapping
    polygons are merged first, so the solids are disjoint and go into one
    compound rather than through a fuse each."""
    polys = _polys(unary_union(_polys(geom))) if len(_polys(geom)) > 1 else _polys(geom)
    solids = [extrude(_face(p), amount=z1 - z0, dir=(0, 0, 1)).moved(Location((0, 0, z0))) for p in polys]
    if not solids:
        return None
    return solids[0] if len(solids) == 1 else Part(Compound(children=solids).wrapped)


def _cut(part: Part, cutters) -> Part:
    for c in cutters:
        if c is not None:
            part = part - c
    return part


def _through_back(cx: float, cz: float, w: float, h: float, r: float, y0: float, y1: float) -> Part:
    """A w x h opening (corner radius r) centred on board x ``cx`` and height ``cz``,
    from board y ``y0`` to ``y1``."""
    sk = Plane.XZ * RectangleRounded(w, h, r)
    return extrude(sk, amount=(y1 - y0) / 2, both=True).moved(Location((cx, -(y0 + y1) / 2, cz)))


def _through_back_poly(poly: Polygon, y0: float, y1: float) -> Part:
    """A polygon in (board x, height) coordinates cut through the back face, from board y ``y0`` to ``y1``."""
    face = Face(_wire(orient(poly).exterior)).moved(Plane.XZ.location)  # local (u, v) -> (x, 0, z)
    return extrude(face, amount=(y1 - y0) / 2, both=True).moved(Location((0, -(y0 + y1) / 2, 0)))


def _edges_at(part: Part, z: float):
    """The edges of ``part`` that lie flat at height ``z``."""
    return part.edges().filter_by(lambda e: abs(e.bounding_box().min.Z - z) < 1e-6 and
                                  abs(e.bounding_box().max.Z - z) < 1e-6)


def _hole(x: float, y: float, d: float, z0: float, z1: float) -> Part:
    return Cylinder(d / 2, z1 - z0).moved(Location((x, -y, (z0 + z1) / 2)))


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

class Half:
    def __init__(self, name: str, build: Build = TAPPED):
        self.name, self.side, self.build = name, mech.half_of(name), build  # name: one of mech.CASES
        self.main = self.side == geo.MAIN_SIDE
        self.layers = mech.case(name)
        self.outer = self.layers["OUTER_WALL"][0]
        self.inner = self.layers["INNER_WALL"][0]
        self.roof = unary_union(self.layers["ROOF"])
        self.lip = unary_union(self.layers["LIP"])
        self.pockets = self.layers["GASKET_POCKETS"]
        db = self.layers["DAUGHTERBOARD"][0]
        self.db = db
        self.display = mech.DISPLAYS.get(name)
        self.face = db.bounds[1] - mech.PORT_WALL          # board y of the back face
        self.through = (self.face - 1.0, db.bounds[1] + 0.5)
        self.vga_x = (db.bounds[0] + db.bounds[2]) / 2
        self.screws = self._screw_positions()
        self.palms = self._palm_positions()
        self.display_screws = [(p.centroid.x, p.centroid.y) for p in self.layers.get("DISPLAY_SCREWS", [])]

    def parts(self) -> dict[str, Part]:
        """What the case is made of, by the name in the files. A frame is the last one or two."""
        out = {"tray": self.tray(), "frame": self.frame()}
        if self.display:
            out[DISPLAY_FRAME] = self.frame(display=True)
        return out

    def _palm_positions(self) -> list[tuple[float, float]]:
        """The palm rest's two holes, checked: a wall round them as good as round
        the frame's screws, and nothing else underneath where its bracket goes."""
        out = [(p.centroid.x, p.centroid.y) for p in self.layers["PALM_MOUNTS"]]
        wall = self.outer.difference(self.inner)
        need = max(b.palm_hole[0] for b in BUILDS) / 2 + SCREW_EDGE
        taken = unary_union([Point(s).buffer(max(b.head[0] for b in BUILDS) / 2) for s in self.screws]
                            + self.layers["FEET"] + self.layers["MOUNT_ZONE"] + self.layers.get("FLOOR_ACCESS", []))
        for p in map(Point, out):
            if not wall.contains(p.buffer(need, 16)) or taken.intersects(p.buffer(mech.PALM_BRACKET_R)):
                raise ValueError(f"{self.name}: no room for the palm rest's hole at x {p.x:.1f}")
        for b in BUILDS:
            if b.palm_hole[1] - b.bottom > SEAM - GASKET_SET - PALM_ROOF:
                raise ValueError(f"{b.name}: the palm rest's holes run into the gasket pockets")
        return out

    def _keepout(self):
        keep = [p.buffer(SCREW_KEEP) for p in self.pockets]
        keep += [p.buffer(SCREW_KEEP) for p in self.layers["PORTS"] + self.layers["JACKSCREWS"]]
        keep += [p.buffer(SCREW_KEEP) for name in ("TRACKPAD", "TRACKPAD_WELL", "TRACKPAD_POCKET")
                 for p in self.layers.get(name, [])]
        keep += [p.buffer(SCREW_EDGE) for p in self.layers.get("DISPLAY_HOLLOW", [])]
        return unary_union(keep)

    def _screw_positions(self) -> list[tuple[float, float]]:
        """Evenly spread points on the wall's midline with room for the hole."""
        wall = self.outer.difference(self.inner)
        need = max(b.head[0] for b in BUILDS) / 2 + SCREW_EDGE  # same places in every build
        hole = max(max(b.clear, b.hole[0]) for b in BUILDS)
        line = self.inner.buffer(mech.WALL / 2).exterior
        keep = self._keepout()
        cands = []
        for i in range(int(line.length)):
            p = line.interpolate(i)
            if wall.contains(p.buffer(need, 16)) and not keep.intersects(p.buffer(hole / 2)):
                cands.append((p.x, p.y))
        count = max(6, min(8, round(self.outer.exterior.length / 60)))
        # Farthest-point sampling from the point nearest the back face's middle.
        if self.display is CORNER:      # one more, in the corner behind the trackpad
            chosen, count = list(CORNER.frame_screws), count + 1
        else:
            chosen = [min(cands, key=lambda c: math.dist(c, (self.vga_x, self.face)))]
        while len(chosen) < count:
            chosen.append(max(cands, key=lambda c: min(math.dist(c, q) for q in chosen)))
        cx, cy = self.outer.centroid.x, self.outer.centroid.y
        return sorted(chosen, key=lambda c: math.atan2(c[1] - cy, c[0] - cx))  # numbered round the case

    # -- ports ---------------------------------------------------------------

    def jackscrew_slots(self) -> list[Polygon]:
        """The jackscrew holes as U-slots in (board x, height): a hole would leave
        only 0.5 mm of wall up to the seam, so each opens up through it and the
        frame closes it."""
        out = []
        for hole in self.layers["JACKSCREWS"]:
            x0, _, x1, _ = hole.bounds
            x, r = (x0 + x1) / 2, (x1 - x0) / 2
            out.append(unary_union([Point(x, mech.VGA_Z).buffer(r, 64),
                                    box(x - r, mech.VGA_Z, x + r, SEAM + 1.0)]))
        return out

    def _ports(self, slots: bool = True) -> list[Part]:
        y0, y1 = self.through
        cut = [_through_back_poly(mech.de15_cutout(self.vga_x, mech.VGA_Z), y0, y1)]
        if slots:
            cut += [_through_back_poly(s, y0, y1) for s in self.jackscrew_slots()]
        if self.main:
            ux, _ = geo.anchor("USB", self.side)
            cut.append(_through_back(ux, mech.USB_Z, *mech.USB_OPENING, 1.0, y0, y1))
        return cut

    # -- the palms' edge -----------------------------------------------------

    def palm_line(self) -> Polygon:
        """What the palm chamfer is cut round. The outline is the case's own along
        the front and the thumb cluster; at each end it bends away outwards, so
        the chamfer narrows to nothing, and everywhere else it stays well outside."""
        clear = 6.0
        ring = self.outer.exterior
        length = ring.length
        # In the left half's frame: just past the outer front corner, and the end
        # of the thumb cluster's straight inner side.
        starts = [(3.4, 98.0), (150.5, 111.8)]
        if self.side == "right":
            starts = [geo.mirror_point(*p) for p in starts]
        at = [ring.project(Point(p)) for p in starts]
        front = max(ring.coords, key=lambda p: p[1])        # the thumb cluster's tip
        run = (ring.project(Point(front)) - at[0]) % length  # the way round from the first start, if ``forward``
        forward = run < (at[1] - at[0]) % length
        parts, back = [self.outer], []
        for i, s in enumerate(at):
            sign = -1 if forward == (i == 0) else 1         # along the ring, away from the front

            def point(d):
                q = ring.interpolate((s + sign * d) % length)
                return q.x, q.y

            (px, py), (qx, qy), (ox, oy) = point(0), point(0.5), point(-0.5)
            n = math.dist((qx, qy), (ox, oy))
            tx, ty = (qx - ox) / n, (qy - oy) / n
            nx, ny = ty, -tx
            if self.outer.contains(Point(px + nx, py + ny)):
                nx, ny = -nx, -ny
            # Where the outline itself bends outwards from here (the main half's,
            # round to the trackpad), the mill has to bend that much faster.
            x, y = point(PALM_AHEAD)
            gone = max((x - px) * nx + (y - py) * ny, 0.0)
            r = 1 / (1 / PALM_RUNOUT + 2 * gone / PALM_AHEAD ** 2)
            far = math.sqrt(2 * r * clear - clear ** 2)

            def local(u, v):  # along the edge, outwards
                return px + tx * u + nx * v, py + ty * u + ny * v

            beside = Polygon([local(0, -clear), local(far, -clear), local(far, clear), local(0, clear)])
            parts.append(beside.difference(Point(local(0, r)).buffer(r, 128)))
            back.append((s + sign * far * 0.8) % length)
        a, z = back if not forward else back[::-1]
        rest = substring(ring, a, z) if a < z else unary_union([substring(ring, a, length), substring(ring, 0, z)])
        parts.append(rest.buffer(clear))
        shape = unary_union(parts).buffer(clear, 32).buffer(-2 * clear, 32).buffer(clear, 32)
        return Polygon(shape.exterior)

    def _palm_cutter(self) -> Part:
        """The frame's inside of the palm chamfer: a block with that chamfer all
        round, 1 mm bigger every way so none of its faces lies in one of the frame's."""
        w, over = self.build.palm_edge, 1.0
        block = prism(self.palm_line().buffer(over, 32), SEAM - 1, TOP + over)
        return chamfer(_edges_at(block, TOP + over), w + 2 * over)

    # -- parts ---------------------------------------------------------------

    def tray(self) -> Part:
        b = self.build
        under = -b.bottom
        part = prism(self.outer, under, SEAM)
        part = chamfer(_edges_at(part, under), EDGE_BOTTOM)
        part = chamfer(_edges_at(part, SEAM), EDGE_SEAM)
        part = part - prism(self.inner, ST.floor, SEAM + 1)
        part = part + prism(self.layers["MOUNTS"], ST.floor - 1.0, BOSS_TOP)  # overlaps the floor
        cutters = [prism(self.pockets, SEAM - GASKET_SET, SEAM + 1),
                   prism(self.layers.get("TRACKPAD_POCKET", []), ST.floor, SEAM + 1),
                   prism(self.layers.get("CABLE_SLOT", []), mech.CABLE_SLOT_Z, SEAM + 1),
                   prism(self.layers.get("DISPLAY_POCKET", []), self.display.pocket_z(ST) if self.display else 0, SEAM + 1),
                   prism(self.layers.get("FLOOR_ACCESS", []), under - 1, ST.floor + 1),
                   prism(self.layers.get("FLOOR_POCKETS", []), ST.floor - mech.FLOOR_POCKET, ST.floor + 1),
                   *self._ports()]
        for x, y in self.screws:  # the heads sit at the same height in every build
            cutters += [_hole(x, y, b.clear, under - 1, SEAM + 1), _hole(x, y, b.head[0], under - 1, under + b.head[1])]
        for x, y in self.display_screws:
            cutters.append(_hole(x, y, b.hole[0], SEAM - b.hole[1], SEAM + 1))
        for x, y in geo.mounts(self.side):
            cutters.append(_hole(x, y, b.mount_hole[0], under - 1, under + b.mount_hole[1]))
        for x, y in self.palms:
            cutters.append(_hole(x, y, b.palm_hole[0], under - 1, under + b.palm_hole[1]))
        return _cut(part, cutters)

    def frame(self, display: bool = False) -> Part:
        # The outside is shaped first, while it is one smooth loop. Then the
        # cavity is cut from below, up to the roof, and the edge round the keys
        # is put back under it, grown 0.05 mm so it overlaps the walls and roof
        # rather than meeting them face to face (near-coincident faces break
        # OpenCascade's booleans). The opening goes through both in one cut.
        b = self.build
        ease = fillet if b.rounded else chamfer
        part = prism(self.outer, SEAM, TOP)
        part = ease(_edges_at(part, TOP), b.top_edge)
        part = part & self._palm_cutter()
        part = chamfer(_edges_at(part, SEAM), EDGE_SEAM)
        part = part - prism(self.inner, SEAM - 1, TOP - ST.roof)
        hole = self.inner.difference(self.roof)
        part = part + prism(self.lip.union(hole).buffer(0.05, join_style="mitre"), LIP_Z, TOP - ST.roof + 0.05)
        # Under the trackpad's counterbore the roof keeps only 0.35 mm where it
        # spans the cavity: thicken it there.
        for pad in self.layers.get("TRACKPAD", []):
            under = pad.intersection(self.inner.buffer(0.05, join_style="mitre"))
            part = part + prism(under, TOP - BAY.recess - LEDGE, TOP - ST.roof + 0.05)
        part = part - prism(hole, SEAM - 1, TOP + 1)
        if display:
            part = self._window(part)
        cutters = [prism(self.pockets, SEAM - 1, ST.plate_top + GASKET_SET), *self._ports(slots=False)]
        for pad in self.layers.get("TRACKPAD", []):
            cutters.append(prism(pad, TOP - BAY.recess, TOP + 1))
        # The well goes right down to the seam: stopping at the module's depth
        # would leave a 0.8 mm web over the tray outside the cavity (and a 45 mm
        # bridge in a print). The plate still sits on the counterbore's ledge.
        for well in self.layers.get("TRACKPAD_WELL", []):
            cutters.append(prism(well, SEAM - 1, TOP - BAY.recess + 0.01))
        cutters.append(prism(self.layers.get("WORDMARK", []), TOP - mech.WORDMARK_DEPTH, TOP + 1))
        for x, y in self.screws:
            cutters.append(_hole(x, y, self.build.hole[0], SEAM - 1, SEAM + self.build.hole[1]))
        return _cut(part, cutters)

    def _window(self, part: Part) -> Part:
        """The frame, hollowed out over the display's board, with a window over the display."""
        d = self.display
        under, ledge = d.ledge_z(ST)
        for hollow, top in d.cuts(ST):
            part = part - prism(hollow, SEAM - 1, top)
        # The roof is too thin to hold a ledge under the pane: thicken it where it is all there is.
        thin = unary_union([self.inner, *[hollow for hollow, top in d.cuts(ST) if top > under]])
        round_it = d.recess().buffer(1.0, 16).intersection(thin)
        if not round_it.is_empty:
            part = part + prism(round_it.buffer(0.05, join_style="mitre"), under, TOP - ST.roof + 0.05)
        # Upright for the first fraction of a millimetre, then bevelled up to the ledge.
        # The bevel's cutter runs on at both ends, so none of its edges lies on another.
        low, high = 0.1, 0.2
        cone = prism(d.bevel_edge(high), ledge - d.bevel - low, TOP + 1)
        cone = chamfer(_edges_at(cone, ledge - d.bevel - low), low + d.bevel + high)
        return _cut(part, [prism(d.hole(), under - 1, ledge), cone, prism(d.recess(), ledge, TOP + 1)])

    # -- what goes inside ----------------------------------------------------

    def contents(self, frame: str = "frame") -> dict[str, Part]:
        out = contents(self.side, "TRACKPAD" in self.layers)
        return {**out, **display_contents(self.name)} if frame == DISPLAY_FRAME else out


@functools.cache
def contents(side: str, trackpad: bool) -> dict[str, Part]:
    """Solids for the parts inside the case, at their nominal positions, inset
    FIT_SLACK in plan so parts that touch by design (the DE-15's flange on the
    back wall) don't count."""
    def body(geom, z0, z1):
        return prism(_inset(geom), z0, z1)

    main = side == geo.MAIN_SIDE
    pcb_top = ST.pcb_bottom + ST.pcb
    board = "main" if main else "satellite"
    under = mech.bottom_side(mech.HARDWARE / "kicad" / board / f"vgacorne-{board}.kicad_pcb")
    db = mech.daughterboard_footprint(side)
    # Against the wall there is only the DE-15's flange
    (x0, y0, x1, y1), (flange, board_y) = db.bounds, mech.DE15_FLANGE
    db = box(x0, y0 + board_y, x1, y1).union(box((x0 + x1 - flange) / 2, y0, (x0 + x1 + flange) / 2, y1))
    out = {
        "PCB": body(geo.pcb_outline(side), ST.pcb_bottom, pcb_top),
        "plate": body(mech.plate(side)[0], ST.plate_bottom, ST.plate_top),
        "daughterboard": body(db, mech.VGA_Z - DB_HEIGHT / 2, mech.VGA_Z + DB_HEIGHT / 2),
        "keycaps (pressed, 0.5 mm off centre)": body(
            unary_union([k.cell(-CAP_GAP / 2).buffer(CAP_WOBBLE, 16) for k in geo.keys_for(side)]),
            ST.plate_top + mech.KEYCAP_SKIRT - mech.KEY_TRAVEL, TOP + 5.0),
    }
    for depth in sorted({d for _, d in under}):
        out[f"parts under the PCB ({depth:g} mm)"] = body(
            [p for p, d in under if d == depth], ST.pcb_bottom - depth, ST.pcb_bottom)
    if main:
        out["MCU module"] = body(geo.module_rect(side), pcb_top, ST.module_top)
    if trackpad:
        # Every pad the bay is meant to take, whichever one is chosen.
        under_plate = TOP - BAY.plate_t
        out["trackpad plate"] = body(BAY.outline(side), under_plate, TOP)
        for pad in [*PADS.values(), *CANDIDATES.values()]:
            out[f"trackpad {pad.name}"] = body(pad.outline(side), TOP - pad.depth, under_plate)
            if pad.flush:
                out[f"{pad.name}'s back plate"] = body(pad.back(side), TOP - BAY.recess - pad.BACK_T, TOP - BAY.recess)
        a = CIRQUE_ADAPTER
        z = ST.floor + a.tape + a.pcb
        out["Cirque adapter"] = body(a.outline(side), ST.floor + a.tape, z)
        out["Cirque adapter's connectors"] = body(a.connectors(side), z, z + FFC_H)
        # The room the two cables need, not the cables: from above J5 to under the pad.
        out["cable at J5"] = body(a.j5_cable(side), pcb_top + 0.5, pcb_top + 3.5)
        out["the round Cirque's cable"] = body(a.pad_cable(side), ST.floor + 0.1, TOP - PADS["cirque40"].depth)
    if not main:
        x, y = geo.corne(*geo.ENCODER)
        if side == "right":
            x, y = geo.mirror_point(x, y)
        w, h = ENCODER_BODY
        out["encoder"] = body(box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), pcb_top, ST.plate_top + 0.1)
        out["encoder collar"] = body(Point(x, y).buffer(ENCODER_COLLAR_D / 2, 32), pcb_top,
                                     pcb_top + geo.ENCODER_COLLAR)
        knob_top = pcb_top + geo.ENCODER_SHAFT + 2.0  # pushed on to leave 2 mm above the shaft
        out["knob"] = body(Point(x, y).buffer(geo.KNOB_D / 2, 64), knob_top - geo.KNOB_H, knob_top)
    return out


def display_contents(case: str) -> dict[str, Part]:
    return corner_contents() if mech.DISPLAYS[case] is CORNER else compact_contents()


@functools.cache
def corner_contents() -> dict[str, Part]:
    """The corner display with its board, and the room for its tail and its lead."""
    def body(geom, z0, z1):
        return prism(_inset(geom), z0, z1)

    d, p, top = CORNER, CORNER.panel, SEAM + CORNER.pcb
    back = top + d.tape
    j1, j2 = d.connectors()
    x0, _, x1, _ = d.trough
    pads = unary_union([Point(xy) for xy in d.pads()]).envelope.buffer(1.2)
    return {
        "display board": body(d.outline(), SEAM, top),
        "display": body(d.panel_outline().buffer(p.tolerance / 2, join_style="mitre"), back, back + p.height),
        "display's tape": body(d.panel_outline().intersection(d.outline()), top, back),
        # Its tail: past the end of the glass, and flat under the board
        "display's tail": body(d.turn_room(), SEAM - FFC_SLOT - 1.0, back + p.glass + 0.3),
        "display's tail under the board": body(d.tail_room().difference(d.turn_room()), SEAM - FFC_SLOT - 1.0, SEAM),
        "display board's connector for the lead": body(j1, SEAM - d.j1_size[2], SEAM),
        "display board's connector": body(j2, SEAM - FFC_H, SEAM),
        "display board's other parts": body(d.parts_room(), SEAM - d.parts_h, SEAM),
        "display board's screws": body([Point(xy).buffer(d.head[0] / 2, 32) for xy in d.holes], top, top + d.head[1]),
        # The lead: its plug, down the trough, and over the case foam to the pads under the main PCB
        "display's lead, at its plug": body(d.lead_room(), ST.floor + 0.1, SEAM),
        "display's lead": body(d.lead_way(), ST.floor + 0.1, ST.floor + 0.1 + 2 * d.lead[1] + 0.3),
        "display's lead at the pads": body(pads, ST.floor + ST.case_foam + ST.foam_gap - d.lead[1], ST.floor + ST.case_foam + ST.foam_gap),
        "window pane": body(d.pane_outline(), TOP - d.pane, TOP),
    }


@functools.cache
def compact_contents() -> dict[str, Part]:
    """The display's board and all that is on it, with the room for either display and for the cable's turn."""
    def body(geom, z0, z1):
        return prism(_inset(geom), z0, z1)

    d, pcb_top = DISPLAY, ST.pcb_bottom + ST.pcb
    top = SEAM + d.pcb
    out = {
        "display board": body(d.outline(), SEAM, top),
        "display board's connector": body(d.connector(), top, top + FFC_H),
        "display board's cable": body(d.cable_room().intersection(box(-1e3, d.outline().bounds[1], 1e3, 1e3))
                                      .difference(d.outline()), pcb_top + FFC_SLOT - d.loop[1], top + FFC_SLOT + d.loop[1]),
        "display board's screws": body([Point(xy).buffer(d.head[0] / 2, 32) for xy in d.holes], top, top + d.head[1]),
        # A header's plastic, from below, and its pins, cut off flush
        "display's header": body([box(d.pin(m, 0)[0] - 1.27, y - 1.27, d.pin(m, len(m.pins) - 1)[0] + 1.27, y + 1.27)
                                  for m, y in zip(DISPLAY_MODULES, d.rows)], SEAM - 2.54 - 0.4, SEAM),
        "window pane": body(d.pane_outline(), TOP - d.pane, TOP),
    }
    for m, row in zip(DISPLAY_MODULES, d.rows):
        out[m.name] = body(d.module_outline(m), top, top + m.height)
        out[f"parts under the {m.name}"] = body(box(d.x - m.under_width / 2, d.module_outline(m).bounds[1], d.x + m.under_width / 2,
                                                   d.opening_front - 0.5), top - m.under, top)
    return out


def display_problems(half: Half, tolerance: float = 1e-3) -> list[str]:
    """The display's own rules, and its parts against each other and what else is in the case."""
    display, corner = half.display, half.display is CORNER
    out = [f"display: {p}" for p in display.problems(ST)]
    new, old = display_contents(half.name), half.contents()
    names = list(new)
    displays = [m.name for m in DISPLAY_MODULES]
    for i, a in enumerate(names):
        for b, body in [*((b, new[b]) for b in names[:i]), *old.items()]:
            if any(n in a for n in displays) and any(n in b for n in displays) and not (a.endswith(b) or b.endswith(a)):
                continue        # one or the other
            if corner and any(what in a and what in b for what in ("tail", "lead")):
                continue        # the room of one thing
            v = (new[a] & body).volume
            if v > tolerance:
                out.append(f"{a} runs into the {b} ({v:.2f} mm^3)")
    # The frame's screws keep a wall round them beside the hollow and the cable's pocket
    b = half.build
    for what, name, r in (("frame", "DISPLAY_HOLLOW", b.hole[0]), ("tray", "DISPLAY_POCKET", b.head[0])):
        room = unary_union(half.layers[name] + (half.layers.get("TRACKPAD_POCKET", []) if what == "tray" else []))
        worst = min(room.distance(Point(s)) for s in half.screws) - r / 2
        if worst < SCREW_EDGE:
            out.append(f"{what}: only {worst:.2f} mm between a screw's hole and the display's {name.split('_')[1].lower()}")
    wall = half.outer.difference(half.inner)
    for xy in half.screws:
        if not wall.contains(Point(xy).buffer(b.head[0] / 2 + SCREW_EDGE - 0.01, 16)):
            out.append(f"no room for the frame's screw at x {xy[0]:.1f}, y {xy[1]:.1f}")
    wall = wall.difference(
        unary_union(half.layers["DISPLAY_POCKET"] + half.layers.get("TRACKPAD_POCKET", [])))
    for xy in half.display_screws:
        if not wall.contains(Point(xy).buffer(b.hole[0] / 2 + SCREW_EDGE, 16)):
            out.append(f"no room for the display board's thread at x {xy[0]:.1f}, y {xy[1]:.1f}")
    if display.screw - display.pcb < 3.0 or display.screw - display.pcb > b.hole[1] - 0.5:
        out.append("the display board's screws are the wrong length")
    if display.outline().intersection(wall).area < (90.0 if corner else 150.0):
        out.append("the display's board has too little under it")
    return out


def thin_walls(half: Half) -> list[str]:
    """Where a wall is thinner than MIN_WALL, away from the flat back face."""
    out = []
    ring = half.outer.exterior
    for name, polys in (("cavity", [half.inner]), ("gasket pocket", half.pockets),
                        ("trackpad", half.layers.get("TRACKPAD", []) + half.layers.get("TRACKPAD_POCKET", [])),
                        ("display's board", half.layers.get("DISPLAY_HOLLOW", []) + half.layers.get("DISPLAY_POCKET", []))):
        for p in polys:
            spots = [q for q in (p.exterior.interpolate(d / 4) for d in range(int(p.exterior.length * 4)))
                     if q.y > half.face + mech.MIN_WALL]
            worst = min(spots, key=lambda q: ring.distance(q) if half.outer.contains(q) else -ring.distance(q))
            wall = ring.distance(worst) if half.outer.contains(worst) else 0.0
            if wall < mech.MIN_WALL - 0.02:
                out.append(f"{half.name}: only {wall:.2f} mm of wall outside the {name} at {worst.x:.0f}, {worst.y:.0f}")
    return out


FIT_SLACK = 0.05


def _inset(geom):
    return unary_union([p.buffer(-FIT_SLACK, join_style="mitre") for p in _polys(geom)])


def fit_check(half: Half, parts: dict[str, Part], tolerance: float = 1e-3) -> list[str]:
    """Thin walls, and interference between the case parts and what goes inside (mm^3 above ``tolerance``)."""
    problems = thin_walls(half)
    frames = [name for name in parts if name != "tray"]
    inside = {frame: half.contents(frame) for frame in frames}
    for part_name, part in parts.items():  # the tray with whatever any frame allows
        for name, body in inside[part_name if part_name != "tray" else frames[-1]].items():
            v = (body & part).volume
            if v > tolerance:
                problems.append(f"{half.name} {name} runs into the {part_name} ({v:.2f} mm^3)")
        if part_name != "tray" and (v := (parts["tray"] & part).volume) > tolerance:
            problems.append(f"{half.name} tray and {part_name} overlap ({v:.2f} mm^3)")
    if DISPLAY_FRAME in parts:
        problems += display_problems(half)
    return problems


def sound(part: Part, name: str) -> list[str]:
    """Signs that OpenCascade built ``part`` wrong, which its own validity check
    misses: faces turned inside out, a mesh with gaps, or a mesh that holds a
    different volume than the solid. Call it last: meshing a part changes the
    bounding boxes that _edges_at() goes by."""
    problems = []
    flipped = [f for f in part.faces() if f.area <= 0]
    if flipped:
        problems.append(f"{name}: {len(flipped)} faces are inside out")
    points, triangles = part.tessellate(0.01, 0.1)
    pts = [(p.X, p.Y, p.Z) for p in points]
    keys = [tuple(round(v, 5) for v in p) for p in pts]
    edges, volume = Counter(), 0.0
    for a, b, c in triangles:
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = pts[a], pts[b], pts[c]
        volume += (ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)) / 6
        for i, j in ((a, b), (b, c), (c, a)):
            if keys[i] != keys[j]:
                edges[keys[i], keys[j]] += 1
    gaps = sum(n != edges.get((j, i), 0) for (i, j), n in edges.items())
    if gaps:
        problems.append(f"{name}: its mesh has {gaps} open edges")
    if abs(volume - part.volume) > 0.003 * part.volume:
        problems.append(f"{name}: solid {part.volume:.0f} mm^3, but its mesh holds {volume:.0f}")
    return problems


def _step_body(path: Path) -> str:
    """A STEP file without its header, which carries a timestamp."""
    return path.read_text().split("ENDSEC;", 1)[1] if path.exists() else ""


def _export(part: Part, path: Path) -> bool:
    """Write ``path`` unless only its header would change; True if written."""
    part.label = path.stem
    tmp = path.with_suffix(".tmp")
    export_step(part, str(tmp))
    if _step_body(tmp) == _step_body(path):
        tmp.unlink()
        return False
    tmp.replace(path)
    return True


def preview(tray: Part, frame: Part, name: str, path: Path) -> Path | None:
    """Exploded view of the tray and frame, visible edges only; None if unchanged."""
    bb = tray.bounding_box()
    cx, cy = (bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2
    away = -1 if mech.half_of(name) == "right" else 1  # look from the outer end
    shapes = Compound(children=[tray, frame.moved(Location((0, 0, 30)))])
    visible, _ = shapes.project_to_viewport((cx - away * 250, cy - 300, 300), viewport_up=(0, 0, 1),
                                            look_at=(cx, cy, 20))
    svg = ExportSVG(scale=200 / max(*Compound(children=visible).bounding_box().size))
    svg.add_layer("visible", line_weight=0.12)
    svg.add_shape(visible, layer="visible")
    tmp = path.with_suffix(".tmp")
    svg.write(str(tmp))
    if path.exists() and path.read_bytes() == tmp.read_bytes():
        tmp.unlink()
        return None
    tmp.replace(path)
    return path


DRAWING_NOTES = [
    "Units mm. Plan view from above; holes marked * are drilled from below.",
    "Material: aluminium 6061-T6 (CNC) or AlSi10Mg (SLM). General tolerance +/-0.1.",
    "Threads as tabulated (never a plug tap); full-thread depths are minimums, hole depths from the face drilled.",
    "Mask all tapped holes when anodising.",
    f"Back face behind the ports: {mech.PORT_WALL:g} +0/-0.1 thick (the plugs only mate fully through it).",
    f"Gasket pockets: depth +/-0.05 (tray {GASKET_SET:.2f} below the seam; frame to {ST.plate_top + GASKET_SET - SEAM:.2f} above it).",
    f"Trackpad counterbore (frame, right): {BAY.recess:g} +0.1/-0 deep.",
    f"Slot for the trackpad's cable (tray, right): {BAY.j5_slot:g} wide, {SEAM - mech.CABLE_SLOT_Z:g} deep from the seam.",
    f"WORDMARK layer (frame, left): engrave {mech.WORDMARK_DEPTH:g} deep with a {mech.WORDMARK_STROKE:g} cutter, after anodising (bright letters).",
    "Inside corners r >= 1.5 except the port cutouts (r 1.0, through the 1.6 back face).",
    f"Outside edges as modelled: {TAPPED.palm_edge:g} x 45 deg along the frame's front and thumb edge, running out at both ends;",
    f"R{TAPPED.top_edge:g} round the rest of its top; {EDGE_SEAM:g} x 45 deg on both parts at the seam;",
    f"{EDGE_BOTTOM:g} x 45 deg round the underside (no more: the counterbores are 1.1 in).",
    "Break all other sharp edges 0.2-0.5, the opening round the keys included. Leave the trackpad counterbore's rim sharp.",
    "Bead blast, then anodise.",
    "BARE layer: no anodising (mask, or skim 0.05 after). Chem film per MIL-DTL-5541 Type II Class 3.",
    "Bare areas: the seam face (tray top / frame underside), the DE-15 flange seat inside the back wall",
    "the D pads on the floor top and, in the tray, the floors of the two gasket pockets drawn BARE.",
    "Under 0.1 ohm between any two bare areas of a part.",
]


def _notes(half: Half, part: str) -> list[str]:
    """The drawing's notes: the compact case has no trackpad, and the main half's frames no wordmark."""
    if not half.display:
        return DRAWING_NOTES
    d, compact = half.display, half.name == mech.COMPACT
    z = d.ledge_z(ST)
    out = [n for n in DRAWING_NOTES if not compact or not n.startswith(("Trackpad", "Slot for the trackpad", "WORDMARK"))]
    sharp = " Leave the trackpad counterbore's rim sharp."
    own, rim = [], "" if compact else sharp
    if part == "tray":
        own = [f"DISPLAY layer: pocket {SEAM - d.pocket_z(ST):g} deep from the seam."]
    elif part == DISPLAY_FRAME:
        own = [f"DISPLAY layer: from below, hollow {TOP - ST.roof - SEAM:g} deep from the seam (up to the {ST.roof:g} roof);" if compact else
               "DISPLAY layer: from below, hollow " + ", and ".join(f"{top - SEAM:.2f} deep {where}" for (_, top), where in
                                                                 zip(d.cuts(ST), ("from the seam", "in the rectangle over the display;"))),
               f"from above, a recess {TOP - z[1]:g} +0.1/-0 deep for a clear pane, and in it the window, bevelled "
               f"{d.bevel:g} x 45 deg from above (outer line: the bevel's edge)."]
        rim = sharp.replace("trackpad counterbore's rim", "window recess's rim" if compact else "rims of the trackpad counterbore and the window recess")
    out = [n.replace(sharp, rim) for n in out]
    if part == DISPLAY_FRAME:
        out = [n.replace("(r 1.0, through the 1.6 back face)", f"(r 1.0, through the 1.6 back face) and the window (r {d.window_r:.1f})") for n in out]
    at = next(i for i, n in enumerate(out) if n.startswith("Inside corners"))
    return out[:at] + own + out[at:]


def _back_view(half: Half, part: str) -> tuple[dict[str, list], list[str], float]:
    """The back wall of one part seen from inside the case (board x to the right,
    as in the plan; height up): its outline, the port cutouts and the bare
    flange seat, as (layer -> rings in (x, z)), notes, and the view's lowest z."""
    from shapely.geometry import LineString

    z0, z1 = (0.0 - half.build.bottom, SEAM) if part == "tray" else (SEAM, TOP)
    seg = half.outer.intersection(LineString([(half.outer.bounds[0] - 1, half.face + 0.01),
                                              (half.outer.bounds[2] + 1, half.face + 0.01)]))
    x0, _, x1, _ = seg.bounds
    band = box(x0, z0, x1, z1)
    cuts = [mech.de15_cutout(half.vga_x, mech.VGA_Z)]
    if part == "tray":
        cuts += half.jackscrew_slots()
    if half.main:
        ux, _ = geo.anchor("USB", half.side)
        w, h = mech.USB_OPENING
        cuts.append(box(ux - w / 2, mech.USB_Z - h / 2, ux + w / 2, mech.USB_Z + h / 2).buffer(-1.0).buffer(1.0))
    fw, fh = mech.FLANGE_SEAT
    seat = box(half.vga_x - fw / 2, mech.VGA_Z - fh / 2, half.vga_x + fw / 2, mech.VGA_Z + fh / 2)
    rings = {"OUTLINE": [band.exterior], "HOLES": [], "BARE": []}
    for c in cuts:
        g = c.intersection(band)
        rings["HOLES"] += [p.exterior for p in getattr(g, "geoms", [g]) if not p.is_empty]
    g = seat.intersection(band).difference(unary_union(cuts))
    rings["BARE"] += [r for p in getattr(g, "geoms", [g]) for r in [p.exterior, *p.interiors]]
    w, h = mech.DE15_CUTOUT
    notes = [f"Back wall seen from inside (x as in the plan, z up from the case underside): "
             f"z {z0:g} to {z1:g}, {mech.PORT_WALL:g} +0/-0.1 thick.",
             f"DE-15: D cutout {w:g} wide at the top x {h:g}, {mech.DE15_FLANK:g} deg flanks, r {mech.DE15_CUTOUT_R:g}, "
             f"centre x {half.vga_x:.2f}, z {mech.VGA_Z:g} (wide side up)."]
    if part == "tray":
        notes.append(f"Jackscrews: {mech.JACKSCREW_D:g} U-slots, centres {mech.JACKSCREW_PITCH:g} apart at z {mech.VGA_Z:g}, "
                     "open to the seam (the frame closes them).")
    else:
        notes.append("No jackscrew holes in the frame: it closes the tray's U-slots.")
    if half.main:
        notes.append(f"USB-C: {mech.USB_OPENING[0]:g} x {mech.USB_OPENING[1]:g} r 1, centre z {mech.USB_Z:.2f}.")
    notes.append(f"BARE: DE-15 flange seat {fw:g} x {fh:g}, centred on the D, inside face.")
    return rings, notes, z0


def drawing(half: Half, part: str, path: Path) -> Path | None:
    """The tapped holes of one part of a ``tapped`` half as a DXF drawing: what
    CNC shops need beside the STEP, since none reads threads from it. Below the
    plan and its notes, a view of the back wall from inside."""
    import ezdxf

    b = half.build
    holes = []
    # The seam face: the wall ring, where neither part has an opening for the trackpad.
    bare = [half.layers["BARE"][0]]
    for name in {"tray": ("TRACKPAD_POCKET", "CABLE_SLOT", "DISPLAY_POCKET"), "frame": ("TRACKPAD_WELL",),
                 DISPLAY_FRAME: ("DISPLAY_HOLLOW",)}[part]:
        for opening in half.layers.get(name, []):
            bare[0] = bare[0].difference(opening)
    if part != "tray":
        # Blind from the seam face, i.e. from below in the plan.
        holes += [("A", xy, f"{b.fastener}*, from the seam face") for xy in half.screws]
    else:
        holes += [("B", xy, f"Clearance {b.clear:g} thru, counterbore {b.head[0]:g} x {b.head[1]:g} deep, "
                            f"flat bottom* (for {SCREW})") for xy in half.screws]
        holes += [("C", xy, f"{b.mount}*") for xy in geo.mounts(half.side)]
        holes += [("D", (p.centroid.x, p.centroid.y), f"Bare pad dia {mech.BARE_PAD_D:g} on the floor top, no anodising")
                  for p in half.layers.get("BARE_FLOOR", [])]
        holes += [("E", xy, f"Palm rest: {b.palm}*") for xy in half.palms]
        holes += [("F", xy, f"Display's board: {b.fastener}, from the seam face") for xy in half.display_screws]
        bare += half.layers["BARE"][1:]                  # the DE-15 flange seat (tray: the lower part of the back wall)
        bare += half.layers.get("BARE_POCKETS", [])      # floors of the two pockets with a conductive gasket
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()
    for name in ("OUTLINE", "HOLES", "BARE", "WORDMARK", "TEXT", *(["DISPLAY"] if half.display else [])):
        doc.layers.add(name)
    for letter in half.layers.get("WORDMARK", []) if part == "frame" else []:
        for ring in [letter.exterior, *letter.interiors]:
            msp.add_lwpolyline([(x, -y) for x, y in ring.coords], close=True, dxfattribs={"layer": "WORDMARK"})
    # Pocket, recess and window for the display
    d = half.display
    shown = []
    if d and part == "tray":
        shown = half.layers["DISPLAY_POCKET"]
    elif d and part == DISPLAY_FRAME:
        shown = [d.recess(), d.hole(), d.bevel_edge(), *(h for h, _ in d.cuts(ST) if d is CORNER)]
    for poly in shown:
        msp.add_lwpolyline([(x, -y) for x, y in poly.exterior.coords], close=True, dxfattribs={"layer": "DISPLAY"})
    for ring in [half.outer.exterior]:
        msp.add_lwpolyline([(x, -y) for x, y in ring.coords], close=True, dxfattribs={"layer": "OUTLINE"})
    for poly in bare:
        for g in getattr(poly, "geoms", [poly]):
            for ring in [g.exterior, *g.interiors]:
                msp.add_lwpolyline([(x, -y) for x, y in ring.coords], close=True, dxfattribs={"layer": "BARE"})
    rows = {}
    for kind, (x, y), spec in holes:
        n = sum(1 for k in rows if k.startswith(kind)) + 1
        rows[f"{kind}{n}"] = spec
        d = {"A": b.hole[0], "B": b.clear, "C": b.mount_hole[0], "D": mech.BARE_PAD_D, "E": b.palm_hole[0],
             "F": b.hole[0]}[kind]
        msp.add_circle((x, -y), d / 2, dxfattribs={"layer": "HOLES" if kind != "D" else "BARE"})
        msp.add_text(f"{kind}{n}", height=2.0, dxfattribs={"layer": "TEXT"}).set_placement((x + 3, -y + 1))
    x0, y0, x1, y1 = half.outer.bounds
    lines = [f"{path.stem}: {b.material}"] + _notes(half, part) + [""]
    for kind in sorted({k[0] for k in rows}):
        refs = [k for k in rows if k[0] == kind]
        lines.append(f"{refs[0]}-{refs[-1]} ({len(refs)}x): {rows[refs[0]]}")
    for i, line in enumerate(lines):
        msp.add_text(line, height=2.5, dxfattribs={"layer": "TEXT"}).set_placement((x0, -y1 - 10 - 4.5 * i))
    # The back wall from inside, below the notes: same x as the plan.
    view, notes, z0 = _back_view(half, part)
    base = -y1 - 10 - 4.5 * len(lines) - 10 - TOP
    for layer, rings in view.items():
        for ring in rings:
            msp.add_lwpolyline([(x, base + z) for x, z in ring.coords], close=True, dxfattribs={"layer": layer})
    for i, line in enumerate(notes):
        msp.add_text(line, height=2.5, dxfattribs={"layer": "TEXT"}).set_placement((x0, base + z0 - 6 - 4.5 * i))
    tmp = path.with_suffix(".tmp")
    doc.saveas(tmp)
    # ezdxf stamps a time and fresh handles: keep the old file unless the drawing changed.
    if path.exists() and _dxf_entities(path) == _dxf_entities(tmp):
        tmp.unlink()
        return None
    tmp.replace(path)
    return path


def _dxf_entities(path: Path) -> list:
    import ezdxf

    return sorted(str((e.dxftype(), e.dxf.layer, getattr(e.dxf, "text", ""),
                       [tuple(round(v, 4) for v in p) for p in e.get_points()] if e.dxftype() == "LWPOLYLINE"
                       else tuple(round(v, 4) for v in getattr(e.dxf, "center", getattr(e.dxf, "insert", ())))))
                  for e in ezdxf.readfile(path).modelspace())


def _stl(part: Part, path: Path) -> None:
    export_stl(part, str(path), tolerance=0.01, angular_tolerance=0.1)


def write_meshes(out: Path) -> None:
    """The aluminium build's parts as STLs, for render.py (whose Python has no build123d)."""
    out.mkdir(parents=True, exist_ok=True)
    for case in mech.CASES:
        for name, part in Half(case).parts().items():
            _stl(part, out / f"case-{case}-{name}.stl")


def write(case: str, out: Path) -> tuple[list[Path], list[str]]:
    """Write each build's ``case-<case>-<tray|frame>.step`` into its own folder
    (``case-machined/`` with a hole drawing per part, ``case-printed/`` with an
    STL per part) plus a ``case-<case>.svg`` preview; return the paths written
    and any fit problems."""
    written, problems = [], []
    for build in BUILDS:
        half = Half(case, build)
        parts = half.parts()
        folder = out / build.folder
        folder.mkdir(parents=True, exist_ok=True)
        for name, part in parts.items():
            path = folder / f"case-{case}-{name}.step"
            stl = path.with_suffix(".stl")
            if _export(part, path):
                written.append(path)
            if build is INSERTS and (path in written or not stl.exists()):
                _stl(part, stl)
                written.append(stl)
        problems += fit_check(half, parts)
        if build is TAPPED:
            written += [p for p in [preview(parts["tray"], parts["frame"], case, out / f"case-{case}.svg"),
                                    *(drawing(half, name, folder / f"case-{case}-{name}.dxf") for name in parts)] if p]
        for name, part in parts.items():
            problems += sound(part, f"{build.name} {case} {name}")
    return written, problems


def check(cases: tuple[str, ...] = mech.CASES) -> list[str]:
    """Fit problems, and any STEP file that is out of date."""
    problems = []
    for case in cases:
        for build in BUILDS:
            half = Half(case, build)
            parts = half.parts()
            problems += fit_check(half, parts)
            for name, part in parts.items():
                path = mech.OUT / build.folder / f"case-{case}-{name}.step"
                tmp = path.with_suffix(".check")
                part.label = path.stem
                export_step(part, str(tmp))
                if _step_body(tmp) != _step_body(path):
                    problems.append(f"{path.name} is out of date: run generate.py case")
                tmp.unlink()
                problems += sound(part, f"{build.name} {case} {name}")
    return problems
