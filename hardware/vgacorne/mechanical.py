"""Plate, foam and case-planning outputs derived from :mod:`geometry`.

Everything is 2D (DXF, millimetres, Y up as CAD tools expect) plus a KiCad
board for an FR4 plate. The Z stack-up the case must honour lives in
``STACK`` and is documented in docs/mechanical.md.

Mounting concept: HE switches are held only by the plate, so the plate and
PCB are bolted into one rigid sandwich with M2 standoffs; that sandwich is
then gasket-mounted (poron or silicone) between an aluminium top frame and
bottom tray. The VGA daughterboard is held against the back wall by the DE-15's
screwlocks, so cable forces never reach the floating sandwich.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import ezdxf
from shapely import affinity
from shapely.geometry import LineString, MultiPoint, MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

from . import geometry as geo
from .corner import CORNER
from .display import DISPLAY
from .trackpad import BAY, FFC_MOUTH, PADS

HARDWARE = Path(__file__).resolve().parent.parent
OUT = HARDWARE / "mechanical"

# The cases, by the name their files carry. The compact one holds the main half
# without a trackpad: same board, plate and foams, 34 mm narrower.
COMPACT = f"{geo.MAIN_SIDE}-compact"
CASES = (geo.MAIN_SIDE, geo.SATELLITE_SIDE, COMPACT)
# Both of the main half's have a second frame, with a window for a display: behind the
# trackpad, or in its place over the MCU module.
DISPLAYS = {geo.MAIN_SIDE: CORNER, COMPACT: DISPLAY}


def half_of(case_name: str) -> str:
    """The keyboard half ("left" or "right") that goes into a case."""
    return geo.MAIN_SIDE if case_name == COMPACT else case_name


@dataclass(frozen=True)
class Stack:
    """Z stack-up in mm, measured up from the outside of the case floor."""
    floor: float = 3.5            # bottom tray floor: room for the tripod sockets' bosses 1 mm under the PCB
    case_foam: float = 1.5        # PORON 1.57 mm: thicker leaves too little air once tolerance and adhesive add up
    foam_gap: float = 1.0         # air between the foam and the lowest parts over it (edge keys flex up to ~0.45 mm)
    bottom_parts: float = 1.5     # B-side parts over the foam: SOT-23-5/6 1.45 mm max, sensors 1.12 mm
    component_max: float = 3.3    # tallest B-side part (USB-C receptacle, 3.26 mm), over a foam relief
    pcb: float = 1.6
    plate_gap: float = 3.5        # MX standard: plate top is 5.0 mm above PCB top
    plate: float = 1.5
    gasket: float = 3.18          # each gasket strip, uncompressed: PORON 4701-30's standard 0.125"
    frame_above_plate: float = 5.0  # also sets the VGA bay's 14.1 mm clear height (bay_interior) for the 12.55 mm DE-15 flange
    roof: float = 1.5               # top-frame thickness over the inner column and the VGA bay

    @property
    def pcb_bottom(self) -> float:
        return self.floor + max(self.case_foam + self.foam_gap + self.bottom_parts, self.component_max + 0.5)

    @property
    def plate_bottom(self) -> float:
        return self.pcb_bottom + self.pcb + self.plate_gap

    @property
    def plate_top(self) -> float:
        return self.plate_bottom + self.plate

    @property
    def case_height(self) -> float:
        return self.plate_top + self.frame_above_plate

    # MCU module: castellated, soldered flat on the main PCB (~0.1 mm of solder),
    # 1.0 mm module PCB, LQFP-64 (1.6 mm) on its top side.
    module_stack: float = 0.1
    module_pcb: float = 1.0
    module_top_parts: float = 1.6

    @property
    def module_top(self) -> float:
        return self.pcb_bottom + self.pcb + self.module_stack + self.module_pcb + self.module_top_parts

    @property
    def module_clearance(self) -> float:
        """Gap between the module's tallest part and the lowest a trackpad may hang above it."""
        return self.case_height - BAY.depth - self.module_top

    @property
    def bay_interior(self) -> float:
        """Clear height at the VGA daughterboard: must exceed the 12.55 mm DE-15 flange."""
        return self.case_height - self.roof - self.floor


STACK = Stack()

# USB-C (main half). The receptacle's mating centreline is ~1.69 mm under the
# PCB (HRO TYPE-C-31-M-12 drawing). Fully seated, a plug's overmould stops
# 6.65 - 6.20 = 0.45 mm short of the receptacle face (USB Type-C R2.5, figs 3-1
# and 3-3), and that face is WALL_CLEARANCE + PORT_WALL - geometry.USB_OVERHANG =
# 1.89 mm inside the back face, so the overmould goes ~1.4 mm into the wall. The
# opening takes the largest overmould the spec allows plus 0.55 mm all round for
# the floating sandwich.
USB_Z = STACK.pcb_bottom - 1.69            # opening centre above the case underside
USB_OVERMOLD = (12.85, 7.0)                # spec maximum, width x height
USB_OPENING = (USB_OVERMOLD[0] + 1.1, USB_OVERMOLD[1] + 1.1)

SWITCH_CUTOUT = 14.0
SWITCH_CUTOUT_R = 0.3
STANDOFF_HOLE = 2.2
PLATE_FOAM_SWITCH = 15.0
TAB_W, TAB_L, TAB_R = 10.0, 4.5, 1.0
LEDGE_TAB_L = 3.7      # the short tabs behind T and Y: the VGA bay starts 5.0 mm behind the plate there
KEYCAP_SKIRT = 7.0     # keycap skirts above the plate, MX stems at rest...
KEY_TRAVEL = 4.0       # ...and how far they come down
KEYCAP_TOP = 8.0       # tops above the skirts: about right for Cherry-profile caps, home row
WALL_CLEARANCE = 0.75  # plate/PCB edge to inner wall
# The frame's edge round the keys overhangs that gap, so none of it shows from
# above: 0.15 mm past the plate's edge, 0.87 from the keycaps. It comes down to
# 1.0 mm over the plate (the bottom strips, squeezed 0.8 mm, can't push the
# plate up further than that). Where the cavity runs on behind it, under the
# roof, it is a rib LIP_RIB wider.
LIP = 0.9
LIP_GAP = 1.0
LIP_RIB = 1.5
MIN_WALL = 3.0         # thinnest wall: behind the gasket pockets
WALL = TAB_L + 0.5 - WALL_CLEARANCE + MIN_WALL  # walls thick enough to hold the gasket pockets
PORT_WALL = 1.6        # flat back face at the connectors: plugs only mate fully through a thin panel
FLOOR_POCKET = 1.0     # extra depth in the floor under the USB-C and the encoder's pins
PAD_POCKET_R = 5.0     # inside corners of the pocket under the trackpad: a 10 mm cutter clears it
# Underneath, the zone round the two 1/4"-20 mounts (geometry.mounts) stays
# clear of feet, 40 mm wide, so a 38 mm Arca plate seats flat. Stick-on feet go
# near the corners (FEET).
MOUNT_ZONE_W = 40.0
FOOT_D = 10.0
FOOT_T = 2.0           # and no thicker than this: the lower the keys, the better (docs/mechanical.md)
FOOT_INSET = 12.0      # foot centre from the outside edge: clear of the screw counterbores
# Two M3 threads in the front wall's underside, for a palm rest that has to tilt
# with a tented half, one under the pinky columns and one under the thumb keys,
# about 88 mm apart. Left half's x; mirrored on the right, so the holes sit
# alike on both.
PALM_X = (26.0, 112.0)
PALM_BRACKET_R = 8.0   # nothing else underneath within this of a hole
OUTSIDE_R = 25.0       # smallest concave radius on the outside: one smooth profile, big cutter
CORNER_R = 6.0         # convex corners where the flat port face meets the sides (< WALL keeps PORT_WALL)
TOOL_R = 1.5           # smallest radius inside the cavity (3 mm end mill)

# Gasket tab anchors (Corne frame): a point near the edge; the tab is placed at
# the closest outline point, pointing outward. The inner side differs: the main
# half's is on the thumb key's inner edge, below the trackpad; the satellite's on
# the mouse column, beside M1 (beside the knob it left M1 hanging: 0.78 mm under
# a 5 N press, against 0.42 with this one and the short one behind T).
_TAB_ANCHORS = [
    (-140.0, 11.9), (-119.0, -19.0), (-71.4, -26.0),
    (-119.0, 43.0), (-61.9, 59.0), (-41.0, 61.5), (-9.0, 56.5),
]
_INNER_TAB_ANCHOR = {geo.MAIN_SIDE: (-3.0, 45.0), geo.SATELLITE_SIDE: (-2.0, -9.5)}
# A ninth, shorter tab stands behind T (behind Y on the main half, which has
# nothing else to hold the plate on the trackpad's side), on the ledge between the
# plate and the VGA bay. Its pocket runs right through the 3.5 mm ledge: the web
# left behind it would be 0.5 mm thick.
_LEDGE_TAB_ANCHOR = (-33.3375, -22.0)


def _rounded_square(k: geo.Key, size: float, r: float) -> Polygon:
    return k.square(size - 2 * r).buffer(r, join_style="round") if r else k.square(size)


def plate_outline(side: str) -> Polygon:
    return geo.plate_outline(side)


def _tab(side: str, anchor: tuple[float, float], length: float) -> Polygon:
    """A gasket tab reaching ``length`` out from the plate's edge at the point nearest ``anchor``."""
    base = geo.frame_outline(side, with_tab=False)
    ring = base.exterior
    on = nearest_points(ring, Point(*geo.corne(*anchor)))[0]
    d = ring.project(on)
    a, b = ring.interpolate(max(d - 1, 0)), ring.interpolate(d + 1)
    tx, ty = b.x - a.x, b.y - a.y
    n = math.hypot(tx, ty)
    nx, ny = ty / n, -tx / n
    if base.contains(Point(on.x + nx, on.y + ny)):
        nx, ny = -nx, -ny
    tab = box(-1.0, -TAB_W / 2, length, TAB_W / 2)
    tab = affinity.rotate(tab, math.degrees(math.atan2(ny, nx)), origin=(0, 0))
    tab = affinity.translate(tab, on.x, on.y).buffer(-TAB_R).buffer(TAB_R)
    return geo.mirror(tab) if side == "right" else tab


def gasket_tabs(side: str, through: float = 0.0) -> list[Polygon]:
    """The plate's gasket tabs; ``through`` lengthens the one on the ledge, for its pocket."""
    return ([_tab(side, anchor, TAB_L) for anchor in _TAB_ANCHORS + [_INNER_TAB_ANCHOR[side]]]
            + [_tab(side, _LEDGE_TAB_ANCHOR, LEDGE_TAB_L + through)])


def encoder_square(side: str, size: float) -> Polygon | None:
    """Satellite: a switch-sized square round the rotary encoder's shaft (its body is 12.4 x 13.4 mm)."""
    if side != geo.SATELLITE_SIDE:
        return None
    x, y = geo.corne(*geo.ENCODER)
    if side == "right":
        x, y = geo.mirror_point(x, y)
    return box(x - size / 2, y - size / 2, x + size / 2, y + size / 2)


def plate(side: str) -> tuple[Polygon, list[Polygon], list[Polygon]]:
    """(outline incl. gasket tabs, switch cutouts, standoff holes)."""
    outline = unary_union([plate_outline(side), *gasket_tabs(side)])
    cutouts = [_rounded_square(k, SWITCH_CUTOUT, SWITCH_CUTOUT_R) for k in geo.keys_for(side)]
    enc = encoder_square(side, SWITCH_CUTOUT - 2 * SWITCH_CUTOUT_R)
    if enc is not None:
        cutouts.append(enc.buffer(SWITCH_CUTOUT_R, join_style="round"))
    holes = [Point(x, y).buffer(STANDOFF_HOLE / 2, 32) for x, y in geo.standoffs(side)]
    return outline, cutouts, holes


def encoder_pins(side: str) -> Polygon | None:
    """Satellite: the encoder's A/C/B pins, 7.5 mm to one side of the shaft, with 1.5 mm round them."""
    if side != geo.SATELLITE_SIDE:
        return None
    x, y, rot = geo.encoder_placement(side)  # pin A; C and B follow 2.5 and 5 mm along the footprint's Y
    return affinity.rotate(box(x - 1.5, y - 1.5, x + 1.5, y + 6.5), -rot, origin=(x, y))


def plate_foam(side: str) -> tuple[Polygon, list[Polygon]]:
    outline = plate_outline(side).buffer(-0.5)
    cut = [k.square(PLATE_FOAM_SWITCH) for k in geo.keys_for(side)]
    cut += [Point(x, y).buffer(2.75, 32) for x, y in geo.standoffs(side)]
    enc = encoder_square(side, PLATE_FOAM_SWITCH)
    if enc is not None:
        cut += [enc, encoder_pins(side)]
    if side == geo.MAIN_SIDE:
        # The module's outer edge runs just under column 5's plate edge.
        cut.append(geo.module_rect(side).buffer(0.5, join_style="mitre"))
    return outline, cut


def case_foam(side: str, board_pcb: Path | None) -> tuple[Polygon, list[Polygon]]:
    """Case foam under the PCB with reliefs for tall bottom-side parts and the mount bosses."""
    outline = geo.pcb_outline(side).buffer(-0.5)
    cut = [Point(x, y).buffer(3.0, 32) for x, y in geo.standoffs(side)]  # screw heads
    cut += [Point(x, y).buffer(geo.MOUNT_BOSS / 2 + 0.5, 32) for x, y in geo.mounts(side)]
    if board_pcb and board_pcb.exists():
        cut += _tall_parts(board_pcb)
    return outline, cut


# Bottom-side parts taller than STACK.bottom_parts get a relief in the case
# foam, and so do the rotary encoder's through-hole legs. The spring fingers
# G1-G3 reach the floor by design (docs/grounding.md).
TALL_PARTS = {"J1", "J2", "J3", "SW22", "SW23", "ENC1", "G1", "G2", "G3"}


def bottom_side(pcb_path: Path) -> list[tuple[Polygon, float]]:
    """What hangs under the PCB, as (plan outline, depth below the PCB): each
    bottom-side part's courtyard (TALL_PARTS at their full height), the leads of
    through-hole parts on top (trimmed to 2 mm) and the standoff screw heads."""
    import pcbnew

    board = pcbnew.LoadBoard(str(pcb_path))
    out = []
    for fp in board.GetFootprints():
        if fp.GetLayer() == pcbnew.B_Cu:
            fp.BuildCourtyardCaches()
            cy = fp.GetCourtyard(pcbnew.B_CrtYd)
            bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
            depth = STACK.component_max if fp.GetReference() in TALL_PARTS else STACK.bottom_parts
            out.append((box(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()),
                            pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())), depth))
        else:
            for pad in fp.Pads():
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    bb = pad.GetBoundingBox()
                    out.append((box(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()),
                                    pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())), 2.0))
    side = geo.MAIN_SIDE if "main" in pcb_path.name else geo.SATELLITE_SIDE
    out += [(Point(x, y).buffer(1.9, 16), 2.0) for x, y in geo.standoffs(side)]  # M2 heads
    return out


def _tall_parts(pcb_path: Path) -> list[Polygon]:
    import pcbnew  # only needed here

    board = pcbnew.LoadBoard(str(pcb_path))
    out = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref not in TALL_PARTS or (fp.GetLayer() != pcbnew.B_Cu and ref != "ENC1"):
            continue
        if ref == "ENC1":  # top-side part: only its legs come through
            pads = [p.GetBoundingBox() for p in fp.Pads()]
            x0 = min(pcbnew.ToMM(b.GetX()) for b in pads)
            y0 = min(pcbnew.ToMM(b.GetY()) for b in pads)
            x1 = max(pcbnew.ToMM(b.GetRight()) for b in pads)
            y1 = max(pcbnew.ToMM(b.GetBottom()) for b in pads)
            out.append(box(x0, y0, x1, y1).buffer(1.0))
            continue
        fp.BuildCourtyardCaches()
        bb = fp.GetCourtyard(pcbnew.B_CrtYd).BBox()
        out.append(box(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()),
                       pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())).buffer(0.5))
    return out


# ---------------------------------------------------------------------------
# Case planning
# ---------------------------------------------------------------------------

# Rear-mount D cutout for shell size E (Spectrum Control's D-sub panel-cutout
# table): a D 19.74 mm wide at its top and 11.18 mm tall with 10 degree flanks,
# centred on the jackscrew holes 24.99 mm apart. It leaves ~2 mm of web beside
# each hole, where a 20.5 x 11.4 rectangle left 0.65. The wide side is up, as the
# footprint's pins 1-5 are on the link board's top edge. The plug's shell reaches
# ~1 mm into the 1.6 mm wall. That wall is at the limit for full mating, so the
# 4-40 jackscrews outside it must have hexes <= 4.8 mm tall.
DE15_CUTOUT = (19.74, 11.18)   # width at the top, height
DE15_FLANK = 10.0              # degrees off vertical: the bottom is 15.80 wide
DE15_CUTOUT_R = 1.0
JACKSCREW_PITCH = 24.99
JACKSCREW_D = 3.2
VGA_Z = STACK.floor + 7.0  # DE-15 shell centre: its 12.55 mm flange between floor and roof


def de15_cutout(cx: float, cz: float) -> Polygon:
    """The D cutout in the back face, in (board x, height) coordinates: wide side up."""
    w, h = DE15_CUTOUT
    r = DE15_CUTOUT_R
    bottom = w - 2 * h * math.tan(math.radians(DE15_FLANK))
    d = Polygon([(cx - w / 2, cz + h / 2), (cx + w / 2, cz + h / 2),
                 (cx + bottom / 2, cz - h / 2), (cx - bottom / 2, cz - h / 2)])
    return d.buffer(-r, join_style="mitre").buffer(r, join_style="round")
DB_WIDTH = 33.0                # pcb.LINK_W
# Wall to the back of the daughterboard's wiring: the Amphenol 10090929's flange
# face is 6.1 +/-0.3 mm from the board (its drawing may mean the flange's back
# face, 0.8 mm more), then the 1.6 mm board, pin tails clipped to 1.5 mm, and
# the pigtail's pads and bend in what's left (~3-4 mm).
DB_DEPTH = 13.0
DE15_FLANGE = (31.2, 5.8)      # its width (30.81 +/-0.38), and at least so far from the wall to the wider board


def daughterboard_footprint(side: str) -> Polygon:
    """Plan-view envelope of the vertical daughterboard, DE-15 flange against the back wall."""
    x0, y0, x1, y1 = geo.bay_left().bounds
    cx, wall = (x0 + x1) / 2, y0 - WALL_CLEARANCE
    db = box(cx - DB_WIDTH / 2, wall, cx + DB_WIDTH / 2, wall + DB_DEPTH)
    return geo.mirror(db) if side == "right" else db


def access_holes(pcb_path: Path) -> list[Polygon]:
    """Floor holes under the BOOT/RESET buttons (main half only)."""
    import pcbnew

    if not pcb_path.exists():
        return []
    board = pcbnew.LoadBoard(str(pcb_path))
    return [Point(pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)).buffer(1.5, 24)
            for fp in board.GetFootprints() if fp.GetReference() in ("SW22", "SW23")]


def floor_pockets(pcb_path: Path) -> list[Polygon]:
    """FLOOR_POCKET-deep pockets in the floor top under the parts that come closest
    to it: the USB-C shell (0.7 mm above the floor otherwise) and the encoder's
    pins and legs (trim them to ~2 mm after soldering). :func:`case` clips them to
    the cavity and rounds their corners to TOOL_R, so each is grown enough that
    the rounding still clears the part: the USB-C's courtyard by 1.0 mm (0.8 at
    its corners), the encoder's pads by 1.5."""
    import pcbnew

    if not pcb_path.exists():
        return []
    out = []
    for fp in pcbnew.LoadBoard(str(pcb_path)).GetFootprints():
        ref = fp.GetReference()
        if ref == "ENC1":
            pads = [p.GetBoundingBox() for p in fp.Pads()]
            out.append(box(min(pcbnew.ToMM(b.GetX()) for b in pads), min(pcbnew.ToMM(b.GetY()) for b in pads),
                           max(pcbnew.ToMM(b.GetRight()) for b in pads),
                           max(pcbnew.ToMM(b.GetBottom()) for b in pads)).buffer(TOOL_R))
        elif ref == "J1" and fp.GetLayer() == pcbnew.B_Cu and fp.GetFPID().GetLibItemName().wx_str().startswith("USB_C"):
            fp.BuildCourtyardCaches()
            bb = fp.GetCourtyard(pcbnew.B_CrtYd).BBox()
            out.append(box(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()),
                           pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())).buffer(1.0, join_style="mitre"))
    return out


def _tool_round(poly: Polygon) -> Polygon:
    """``poly`` with every corner a pocket cutter can't reach rounded to TOOL_R."""
    return poly.buffer(-TOOL_R, join_style="round").buffer(TOOL_R, join_style="round")


def pad_pocket(outer: Polygon, inner_wall: Polygon, gasket_pockets: list[Polygon]) -> Polygon:
    """Main half: a pocket in the tray under the trackpad and in the corner behind it
    (corner.py), from the seam down to the floor, MIN_WALL inside the outline and
    MIN_WALL from the cavity. The tray was solid there: 71 g of aluminium, where the
    other half weighs 280 in all."""
    keep = unary_union([p.buffer(MIN_WALL, join_style="round") for p in [inner_wall, *gasket_pockets]])
    room = CORNER.pocket(outer.buffer(-MIN_WALL, join_style="round").difference(keep))
    room = room.buffer(-PAD_POCKET_R, join_style="round").buffer(PAD_POCKET_R, join_style="round")
    return max(getattr(room, "geoms", [room]), key=lambda p: p.area)


def pad_foam(side: str) -> Polygon | None:
    """Soft foam for that pocket, 0.5 mm smaller all round. Not in the corner behind the trackpad."""
    pocket = case(side, floor_access=False).get("TRACKPAD_POCKET")
    if not pocket:
        return None
    back = CORNER.trough[1] + 1.5
    return pocket[0].intersection(box(-1e3, back, 1e3, 1e3)).buffer(-3.5).buffer(3.0, 16)


CABLE_SLOT_Z = STACK.pcb_bottom + STACK.pcb - 0.6  # its floor: the cable leaves J5 1 mm above the PCB


def cable_slot(side: str, inner_wall: Polygon, pocket: Polygon) -> Polygon:
    """A slot through the top of the wall between J5 and that pocket. The wall is
    2.5 mm higher than the cable and 1.9 mm from J5, too close to bend its stiff end up."""
    x, y = geo.corne(*BAY.j5)
    w = BAY.j5_slot / 2
    p = box(x - w, y + FFC_MOUTH, x + w, y + 15.0)
    p = geo.mirror(p) if side == "right" else p
    rest = p.difference(unary_union([inner_wall, pocket]).buffer(-0.5))
    return max(getattr(rest, "geoms", [rest]), key=lambda g: g.area)


PAD_PLATES = "trackpad-plates"


def trackpad_plates() -> list[tuple[str, Polygon, float]]:
    """The flat parts that hold a trackpad in the bay, as (name, plan from above,
    thickness): one plain cover, and two plates for each pad that sits flush."""
    out = [("trackpad-cover", BAY.outline(), BAY.plate_t)]
    for key, pad in PADS.items():
        if pad.flush:
            out += [(f"trackpad-{key}-plate", pad.plate(), BAY.plate_t), (f"trackpad-{key}-back", pad.back(), pad.BACK_T)]
    return out


BARE_PAD_D = 8.0        # bare floor pad under each spring finger (docs/grounding.md)
FLANGE_SEAT = (32.0, 13.0)  # DE-15 flange face, kept bare on the inside of the back wall


def ground_pads(pcb_path: Path) -> list[Polygon]:
    """Floor spots the spring fingers (G1, G2, and the satellite's G3) press on: left unanodised."""
    import pcbnew

    if not pcb_path.exists():
        return []
    return [Point(pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)).buffer(BARE_PAD_D / 2, 32)
            for fp in pcbnew.LoadBoard(str(pcb_path)).GetFootprints() if re.fullmatch(r"G\d+", fp.GetReference())]


def mount_zone(side: str) -> Polygon:
    """Where a plate on the two mounts sits under the floor: no feet here."""
    return unary_union([Point(x, y).buffer(MOUNT_ZONE_W / 2, 64) for x, y in geo.mounts(side)]).convex_hull


def palm_mounts(side: str, inner_wall: Polygon) -> list[tuple[float, float]]:
    """The palm rest's two holes, on the midline of the front wall at PALM_X."""
    midline = inner_wall.buffer(WALL / 2, join_style="round").exterior
    out = []
    for x in PALM_X:
        x = x if side == "left" else geo.mirror_point(x, 0.0)[0]
        hits = midline.intersection(LineString([(x, -500.0), (x, 500.0)]))
        out.append((x, max(p.y for p in hits.geoms)))
    return out


# The palm rest (palm.py) lies along the front edge from the outer corner to the
# thumb cluster, where both halves have the same outline. Left half's board mm.
PALM_REST_X1 = 126.0    # its inner end
PALM_REST_Y1 = 200.0    # its front edge, 133 mm from the home row: the heel of the hand lies on it, the wrist past it
PALM_REST_GAP = 0.8     # to the case
PALM_REST_R = 22.0      # front corners
PALM_REST_ROUND = 8.0   # round along the top of its front and ends
PALM_REST_CHAMFER = 1.2  # and the chamfer beside the case
PALM_LOBE_R = 7.0       # what goes under the tray to each thread, inside PALM_BRACKET_R


def palm_rest(side: str) -> dict[str, Polygon | list[Polygon]]:
    """The palm rest in plan: its body, the shape its rounded top is cut from
    (which carries on under the case), a lobe to each M3 thread, and a cover for
    the flat of its top. The compact case takes the main half's (palm.py checks)."""
    def mirrored(g):
        return g if side == "left" else affinity.scale(g, -1, 1, origin=(geo.mirror_point(0.0, 0.0)[0] / 2, 0.0))

    layers = case(side, floor_access=False)
    outer = mirrored(layers["OUTER_WALL"][0])
    threads = [mirrored(p).centroid for p in layers["PALM_MOUNTS"]]
    x0 = outer.bounds[0]
    edge = max(p[1] for p in outer.intersection(LineString([(threads[0].x, 0.0), (threads[0].x, 500.0)])).coords)
    top = box(x0, edge - 60.0, PALM_REST_X1, PALM_REST_Y1).buffer(-PALM_REST_R).buffer(PALM_REST_R, 32)
    # Square to the case's outer corner, which curves away from it.
    body = top.difference(outer.buffer(PALM_REST_GAP, 32)).intersection(box(x0, edge + PALM_REST_GAP, 500.0, 500.0))
    body = body.buffer(-4.0, 32).buffer(4.0, 32)
    lobes = []
    for t in threads:
        near = outer.exterior.interpolate(outer.exterior.project(t))
        d = t.distance(near)
        reach = d + PALM_REST_GAP + 6.0  # well into the body
        lobes.append(LineString([t, (t.x + (near.x - t.x) / d * reach, t.y + (near.y - t.y) / d * reach)])
                     .buffer(PALM_LOBE_R, 32))
    cover = top.buffer(-PALM_REST_ROUND, 32).intersection(body.buffer(-PALM_REST_CHAMFER - 0.8, 32))
    cover = cover.buffer(-3.0, 32).buffer(3.0, 32)
    return {"BODY": mirrored(body), "TOP": mirrored(top), "LOBES": [mirrored(p) for p in lobes], "COVER": mirrored(cover)}


FOOT_TIP = 3.0  # a key centre this far outside the feet's support polygon can't tip the case


def feet(side: str, outer: Polygon, avoid: list[Polygon]) -> list[Polygon]:
    """Stick-on feet under the tray, clear of the mount zone and ``avoid``. The
    right half needs two under its thumb cluster: the corners alone put its feet
    behind it, the mount zone between them."""
    room = outer.buffer(-FOOT_INSET).difference(unary_union([mount_zone(side).buffer(3.0)]
                                                            + [a.buffer(FOOT_D / 2 + 1.0) for a in avoid]))
    return place_feet(room, outer, [Point(k.x, k.y) for k in geo.keys_for(side)], side)


def place_feet(room: Polygon, outer: Polygon, loads: list[Point], name: str) -> list[Polygon]:
    """Feet with their centres in ``room``: one near each corner of the outline,
    then more until every point in ``loads`` is within the feet's support
    polygon, so pressing there doesn't tip the keyboard."""
    x0, y0, x1, y1 = outer.bounds
    pts = [nearest_points(room, Point(corner))[0] for corner in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
    for _ in range(4):
        hull = MultiPoint(pts).convex_hull
        out = [p for p in loads if not hull.contains(p) and hull.exterior.distance(p) > FOOT_TIP]
        if not out:
            break
        pts.append(nearest_points(room, max(out, key=hull.exterior.distance))[0])
    else:
        raise ValueError(f"{name}: no room for feet under every key")
    return [p.buffer(FOOT_D / 2, 32) for p in pts]


def _straight_back(outer: Polygon, side: str) -> Polygon:
    """The main half's back edge as one straight run from the flat port face to
    the outer corner. Following the columns' stagger behind the USB ear took nine
    changes of direction, against the satellite's three."""
    ux, _ = geo.anchor("USB", side)
    x0, y0, x1, y1 = outer.bounds
    back = box(ux, y0, x1, y0 + 40.0) if side == "right" else box(x0, y0, ux, y0 + 40.0)
    outer = unary_union([outer, outer.intersection(back).convex_hull])
    return outer.buffer(OUTSIDE_R, join_style="round").buffer(-OUTSIDE_R, join_style="round")


def _compact_side(outer: Polygon, side: str) -> Polygon:
    """The compact case's inner side. The PCB's tongue for the trackpad's
    connector stays on and decides the width: the side runs straight past it,
    MIN_WALL from the cavity, until it meets the line of the tilted thumb key's
    inner edge, and follows that down to the front."""
    tongue = geo.pad_tongue(side)
    left = side == "left"
    out = 1 if left else -1                         # the x direction out of the case here
    edge = tongue.bounds[2 if left else 0] + out * (WALL_CLEARANCE + MIN_WALL)
    thumb = next(k for k in geo.keys_for(side) if k.name == "T2")
    a = math.radians(90.0 - abs(thumb.rot))
    nx, ny = out * math.cos(a), math.sin(a)         # out of the thumb key's inner edge
    x0, y0, x1, y1 = outer.bounds
    line, touch = max((x * nx + y * ny, y) for x, y in outer.exterior.coords if y > thumb.y - geo.U)
    tip = max(outer.exterior.coords, key=lambda p: p[1])[0]
    # What lies behind the point where that line touches the thumb cluster, up to
    # the straight side, cut off along the line. In front of it nothing changes.
    foot = (nx * line, ny * line)
    along = (-ny * 500.0, nx * 500.0)
    away = (nx * 500.0, ny * 500.0)
    beyond = Polygon([(foot[0] - along[0], foot[1] - along[1]), (foot[0] + along[0], foot[1] + along[1]),
                      (foot[0] + along[0] + away[0], foot[1] + along[1] + away[1]),
                      (foot[0] - along[0] + away[0], foot[1] - along[1] + away[1])])
    strip = box(min(edge, tip), y0, max(edge, tip), touch).difference(beyond)
    beside = box(x0 - 1, y0 - 1, edge, y1 + 1) if not left else box(edge, y0 - 1, x1 + 1, y1 + 1)
    return unary_union([outer.difference(beside), strip])


# Wordmark, engraved in the satellite's roof over the VGA bay. Each letter is
# drawn as the path of a round cutter, in units of the cap height with y down:
# straight-sided capitals on half-round ends, like the case's own corners.
WORDMARK = "VGACORNE"
WORDMARK_H = 3.5       # cap height, to the outside of the strokes
WORDMARK_STROKE = 0.6  # the cutter's diameter
WORDMARK_GAP = 1.3     # between letters
WORDMARK_DEPTH = 0.4   # two 0.2 mm layers of a print; leaves 1.1 mm of roof


def _arc(cx: float, cy: float, r: float, a0: float, a1: float) -> list[tuple[float, float]]:
    """Points along an arc, in degrees clockwise from three o'clock (y down)."""
    n = max(2, math.ceil(abs(a1 - a0) / 5))
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


_R = 0.35  # the round letters' ends: they are 2 _R wide
_GLYPHS: dict[str, tuple[float, list[list[tuple[float, float]]]]] = {  # width, strokes
    "V": (0.80, [[(0, 0), (0.40, 1), (0.80, 0)]]),
    "A": (0.80, [[(0, 1), (0.40, 0), (0.80, 1)], [(0.14, 0.65), (0.66, 0.65)]]),
    "O": (2 * _R, [_arc(_R, _R, _R, 180, 360) + _arc(_R, 1 - _R, _R, 0, 180) + [(0, _R)]]),
    "C": (2 * _R, [_arc(_R, _R, _R, 345, 180) + _arc(_R, 1 - _R, _R, 180, 15)]),
    "G": (2 * _R, [_arc(_R, _R, _R, 345, 180) + _arc(_R, 1 - _R, _R, 180, 0) + [(2 * _R, 0.54), (0.42, 0.54)]]),
    "R": (0.68, [[(0, 1), (0, 0)] + _arc(0.40, 0.27, 0.27, -90, 90) + [(0, 0.54)], [(0.36, 0.54), (0.68, 1)]]),
    "N": (0.70, [[(0, 1), (0, 0), (0.70, 1), (0.70, 0)]]),
    "E": (0.58, [[(0.58, 0), (0, 0), (0, 1), (0.58, 1)], [(0, 0.5), (0.50, 0.5)]]),
}


def wordmark(side: str) -> list[Polygon]:
    """The wordmark's letters on the roof, centred over the VGA bay between the port face and the bay's front."""
    x0, y0, x1, _ = daughterboard_footprint(side).bounds
    _, front = geo.corne(0, geo.INNER_TOP)
    scale = WORDMARK_H - WORDMARK_STROKE
    step = WORDMARK_GAP + WORDMARK_STROKE
    width = sum(_GLYPHS[c][0] * scale for c in WORDMARK) + step * (len(WORDMARK) - 1)
    x, y = (x0 + x1 - width) / 2, (y0 - PORT_WALL + front - scale) / 2
    letters = []
    for c in WORDMARK:
        w, strokes = _GLYPHS[c]
        letters.append(unary_union([LineString([(x + u * scale, y + v * scale) for u, v in path])
                                    .buffer(WORDMARK_STROKE / 2, 16) for path in strokes]))
        x += w * scale + step
    return letters


def display_rest(name: str):
    """Where a display's board lies on the tray: bare metal, on an aluminium one."""
    layers = case(name)
    return layers["OUTER_WALL"][0].difference(unary_union(
        [layers["INNER_WALL"][0], *layers["GASKET_POCKETS"], *layers.get("TRACKPAD_POCKET", []), *layers["DISPLAY_POCKET"]]))


def case(name: str, floor_access: bool = True) -> dict[str, list[Polygon]]:
    """Case-plan layers of one of CASES. ``floor_access`` reads the button positions from the PCB (needs pcbnew)."""
    side, compact = half_of(name), name == COMPACT
    outline, _, _ = plate(side)
    # Cavity: PCB + clearance, and the daughterboard bay behind the keys. Inside
    # corners no tighter than a 3 mm end mill.
    inner_wall = unary_union([geo.pcb_outline(side).buffer(WALL_CLEARANCE, join_style="round"),
                              geo.bay(side).buffer(WALL_CLEARANCE, join_style="mitre")])
    inner_wall = inner_wall.buffer(-TOOL_R, join_style="round").buffer(TOOL_R, join_style="round")
    if DISPLAYS.get(name) is CORNER:
        inner_wall = CORNER.cavity(inner_wall, TOOL_R)
    gasket_pockets = [t.buffer(0.5, join_style="round") for t in gasket_tabs(side, through=2.0)]
    # Outside: a uniform wall that swallows the gasket pockets, then one smooth
    # profile (no concave radius under OUTSIDE_R) instead of following every pocket.
    trackpad = []
    main = side == geo.MAIN_SIDE
    if main and not compact:
        # The pad's plate sits in a counterbore flush with the top, its rim on a
        # ledge; the pad hangs into a well that opens into the tab cavity.
        trackpad = [BAY.counterbore(side), BAY.hollow(side)]
    outer = unary_union([inner_wall.buffer(WALL, join_style="round"),
                         geo.inner_column(side).buffer(WALL_CLEARANCE + WALL, join_style="round"),
                         *[p.buffer(MIN_WALL, join_style="round") for p in gasket_pockets],
                         *[t.buffer(MIN_WALL, join_style="round") for t in trackpad[:1]]])
    outer = outer.buffer(OUTSIDE_R, join_style="round").buffer(-OUTSIDE_R, join_style="round")
    # Flat back face PORT_WALL behind the bay: both plugs mate through a thin wall,
    # so the ports are plain through-cuts with no side-milled reliefs.
    db = daughterboard_footprint(side)
    minx, miny, maxx, maxy = db.bounds
    face = miny - PORT_WALL
    ox0, _, ox1, oy1 = outer.bounds
    outer = outer.intersection(box(ox0 - 1, face, ox1 + 1, oy1 + 1))
    if main:
        outer = _straight_back(outer, side)
    if compact:
        outer = _compact_side(outer, side)
    elif main:
        outer = CORNER.fill(outer, face)
    outer = outer.buffer(-CORNER_R, join_style="round").buffer(CORNER_R, join_style="round")
    # Ports through the back face: DE-15 shell cutout, 4-40 screwlocks 24.99 mm
    # apart, and the USB-C opening on the main half.
    cx = (minx + maxx) / 2
    through = (face - 1.0, miny + 0.5)
    ports = [box(cx - DE15_CUTOUT[0] / 2, through[0], cx + DE15_CUTOUT[0] / 2, through[1])]
    jackscrews = [box(x - JACKSCREW_D / 2, through[0], x + JACKSCREW_D / 2, through[1])
                  for x in (cx - JACKSCREW_PITCH / 2, cx + JACKSCREW_PITCH / 2)]
    if main:
        ux, _ = geo.anchor("USB", side)
        ports.append(box(ux - USB_OPENING[0] / 2, through[0], ux + USB_OPENING[0] / 2, through[1]))
    # The top frame is a thin roof wherever the cavity isn't under the plate
    # opening: over the MCU module, the bay and the USB ear, and LIP wide all
    # round the keys. No corner of the opening is tighter than TOOL_R.
    opening = plate_outline(side)
    hole = _tool_round(opening.buffer(WALL_CLEARANCE - LIP, join_style="round"))
    roof = inner_wall.difference(hole)
    # Under the roof, the edge round the keys comes down to LIP_GAP over the
    # plate, up to the walls or LIP_RIB wider; what's left of the cavity behind
    # it has no corner tighter than TOOL_R either.
    behind = _tool_round(inner_wall.difference(opening.buffer(WALL_CLEARANCE + LIP_RIB, join_style="round")))
    lip = inner_wall.difference(behind).difference(hole)
    lip = unary_union([p for p in getattr(lip, "geoms", [lip]) if p.area > 0.5])  # without the slivers
    layers = {"OUTER_WALL": [outer], "INNER_WALL": [inner_wall], "GASKET_POCKETS": gasket_pockets,
              "PLATE": [outline], "ROOF": [roof], "LIP": [lip], "DAUGHTERBOARD": [db],
              "PORTS": ports, "JACKSCREWS": jackscrews}
    if main:
        layers["MCU_MODULE"] = [geo.module_rect(side)]
    if trackpad:
        layers["TRACKPAD"] = trackpad[:1]
        layers["TRACKPAD_WELL"] = trackpad[1:]
        layers["TRACKPAD_POCKET"] = [pad_pocket(outer, inner_wall, gasket_pockets)]
        layers["CABLE_SLOT"] = [cable_slot(side, inner_wall, layers["TRACKPAD_POCKET"][0])]
    if (display := DISPLAYS.get(name)) is not None:
        # In the tray: room for its cable, and M2.5 threads. The rest: in the frame with the window
        layers["DISPLAY_POCKET"] = ([DISPLAY.pocket()] if compact else
                                    [CORNER.trough_outline(layers["TRACKPAD_POCKET"][0], inner_wall)])
        layers["DISPLAY_SCREWS"] = [Point(xy).buffer(1.25, 32) for xy in display.holes]
        layers["DISPLAY_HOLLOW"] = [display.hollow()]
        layers["DISPLAY_PANE"] = [display.recess()]
        layers["DISPLAY_WINDOW"] = [display.hole()]
    layers["MOUNTS"] = [Point(x, y).buffer(geo.MOUNT_BOSS / 2, 64) for x, y in geo.mounts(side)]
    layers["MOUNT_ZONE"] = [mount_zone(side)]
    # Left bare when anodising, so the case is one conductor and bonds to the
    # PCB (docs/grounding.md): the seam faces (the wall ring: tray top and frame
    # underside) and the DE-15 flange seat on the inside of the back wall, drawn
    # as the wall behind it.
    # Two pockets, as far apart as they come, take a conductive gasket under the
    # plate tab instead of the plain one: the plate's own bond to the case
    # (docs/grounding.md). Their floors in the tray stay bare.
    far = max(((a, b) for i, a in enumerate(gasket_pockets) for b in gasket_pockets[i + 1:]),
              key=lambda ab: ab[0].centroid.distance(ab[1].centroid))
    layers["BARE_POCKETS"] = list(far)
    layers["BARE"] = [outer.difference(inner_wall),
                      box(cx - FLANGE_SEAT[0] / 2, face, cx + FLANGE_SEAT[0] / 2, miny).intersection(outer)]
    if floor_access:
        board = "main" if main else "satellite"
        pcb_path = HARDWARE / "kicad" / board / f"vgacorne-{board}.kicad_pcb"
        if main:
            layers["FLOOR_ACCESS"] = access_holes(pcb_path)
        layers["FLOOR_POCKETS"] = [_tool_round(p.intersection(inner_wall)) for p in floor_pockets(pcb_path)]
        layers["BARE_FLOOR"] = ground_pads(pcb_path)   # under the spring fingers
    if not main:
        layers["WORDMARK"] = wordmark(side)
    layers["PALM_MOUNTS"] = [Point(xy).buffer(1.5, 32) for xy in palm_mounts(side, inner_wall)]
    layers["FEET"] = feet(side, outer, layers.get("FLOOR_ACCESS", [])
                          + ([Point(xy).buffer(3.0) for xy in CORNER.frame_screws] if trackpad else [])
                          + [p.centroid.buffer(PALM_BRACKET_R) for p in layers["PALM_MOUNTS"]])
    return layers


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def _flip(poly):
    """Board coordinates are Y-down; DXF/CAD is Y-up."""
    return affinity.scale(poly, 1, -1, origin=(0, 0))


def _add(msp, geom, layer):
    geoms = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    for g in geoms:
        g = _flip(g)
        for ring in [g.exterior, *g.interiors]:
            msp.add_lwpolyline(list(ring.coords), close=True, dxfattribs={"layer": layer})


_SVG_COLOURS = ["#1f2937", "#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed", "#db2777", "#0891b2"]


def _svg(path: Path, layers: dict[str, list[Polygon]]) -> Path:
    """Quick-look preview of the same geometry (Y-down, like the PCB)."""
    allg = unary_union([g for gs in layers.values() for g in gs])
    minx, miny, maxx, maxy = allg.bounds
    pad = 4
    body = []
    for i, (name, geoms) in enumerate(layers.items()):
        colour = _SVG_COLOURS[i % len(_SVG_COLOURS)]
        for g in geoms:
            for poly in (g.geoms if isinstance(g, MultiPolygon) else [g]):
                for ring in [poly.exterior, *poly.interiors]:
                    pts = " ".join(f"{x - minx + pad:.3f},{y - miny + pad:.3f}" for x, y in ring.coords)
                    body.append(f'<polygon points="{pts}" fill="none" stroke="{colour}" stroke-width="0.25"/>')
        body.append(f'<text x="{pad}" y="{maxy - miny + 2 * pad + 4 * i + 3:.1f}" font-size="3" '
                    f'fill="{colour}" font-family="sans-serif">{name}</text>')
    w, h = maxx - minx + 2 * pad, maxy - miny + 2 * pad + 4 * len(layers) + 2
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * 4:.0f}" height="{h * 4:.0f}" '
                    f'viewBox="0 0 {w:.2f} {h:.2f}"><rect width="100%" height="100%" fill="white"/>'
                    + "".join(body) + "</svg>\n")
    return path


def _dxf(path: Path, layers: dict[str, list[Polygon]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _svg(path.with_suffix(".svg"), layers)
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()
    for i, (name, geoms) in enumerate(layers.items()):
        doc.layers.add(name, color=(i % 7) + 1)
        for g in geoms:
            _add(msp, g, name)
    doc.saveas(path)
    return path


def write_plate_pcb(side: str) -> Path:
    """FR4 plate as a KiCad board (Edge.Cuts only) -- order it with the PCBs, 1.6 mm
    thick: JLC has no 1.5 (STACK.plate, the aluminium one)."""
    import pcbnew

    outline, cutouts, holes = plate(side)
    path = OUT / f"plate-{side}" / f"vgacorne-plate-{side}.kicad_pcb"
    path.parent.mkdir(parents=True, exist_ok=True)
    board = pcbnew.NewBoard(str(path))
    board.GetDesignSettings().SetBoardThickness(pcbnew.FromMM(1.6))
    for ring in [outline.exterior, *[c.exterior for c in cutouts], *[h.exterior for h in holes]]:
        # Without points under 1 um apart: a segment of no length makes the outline malformed.
        pts = [q for i, q in enumerate(ring.coords[:-1]) if math.dist(q, ring.coords[i - 1 if i else -2]) > 1e-3]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            s = pcbnew.PCB_SHAPE(board)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
            s.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(b[0]), pcbnew.FromMM(b[1])))
            s.SetLayer(pcbnew.Edge_Cuts)
            s.SetWidth(pcbnew.FromMM(0.1))
            board.Add(s)
    board.Save(str(path))
    return path


def write_all() -> list[Path]:
    out = []
    kicad = HARDWARE / "kicad"
    for side, board in ((geo.MAIN_SIDE, "main"), (geo.SATELLITE_SIDE, "satellite")):
        o, cut, holes = plate(side)
        out.append(_dxf(OUT / f"plate-{side}.dxf", {"OUTLINE": [o], "SWITCHES": cut, "STANDOFFS": holes}))
        out.append(_dxf(OUT / f"pcb-outline-{side}.dxf", {"OUTLINE": [geo.pcb_outline(side)]}))
        fo, fcut = plate_foam(side)
        out.append(_dxf(OUT / f"foam-plate-{side}.dxf", {"OUTLINE": [fo], "CUTOUTS": fcut}))
        co, ccut = case_foam(side, kicad / board / f"vgacorne-{board}.kicad_pcb")
        out.append(_dxf(OUT / f"foam-case-{side}.dxf", {"OUTLINE": [co], "CUTOUTS": ccut}))
        if (po := pad_foam(side)) is not None:
            out.append(_dxf(OUT / f"foam-trackpad-{side}.dxf", {"OUTLINE": [po]}))
        out.append(_dxf(OUT / f"foam-palm-rest-{side}.dxf", {"OUTLINE": [palm_rest(side)["COVER"]]}))
        out.append(_dxf(OUT / f"case-plan-{side}.dxf", case(side)))
        out.append(write_plate_pcb(side))
    out.append(_dxf(OUT / f"case-plan-{COMPACT}.dxf", case(COMPACT)))  # everything else is the main half's
    for name, plan, _ in trackpad_plates():
        out.append(_dxf(OUT / PAD_PLATES / f"{name}.dxf", {"OUTLINE": [plan]}))
    return out
