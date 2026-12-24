"""Build starting-point KiCad PCBs from the circuits.

Switches, sensors, per-key capacitors, muxes, the MCU, connectors and
standoffs are placed deterministically from :mod:`geometry`; remaining support
parts are auto-placed near their functional anchor, avoiding everything else.
Nets and schematic links (footprint paths) are assigned so that KiCad's
"Update PCB from Schematic" keeps working once you start routing.

Routing is intentionally left to a human (or Freerouting).
"""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import geometry as geo
from .corner import CORNER, LEAD
from .display import DISPLAY, MODULES as DISPLAY_MODULES, PIN_NAMES
from .modules import BALL, BOARD, DOCK, SIDE as BAY_SIDE, place, place_point
from .trackpad import BAY, CIRQUE_ADAPTER
from .circuits import MUX_REFS, key_index
from .schematic import Circuit, symbol_uuid

STOCK_FP = Path(os.environ.get("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints"))
LOCAL_FP = Path(__file__).resolve().parent.parent / "lib"
# Courtyard clearance for the main board's link and ADC-resistor groups beside
# the module, its most crowded routing.
LINK_GAP = 1.0


def mm(v: float) -> int:
    return pcbnew.FromMM(v)


def vec(x: float, y: float):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def _fp_path(lib: str) -> str:
    local = LOCAL_FP / f"{lib}.pretty"
    return str(local if local.exists() else STOCK_FP / f"{lib}.pretty")


def netlist_pins(sch: Path) -> dict[tuple[str, str], str]:
    """(ref, pad) -> net name, exactly as KiCad names them (incl. unconnected-(...))."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "net.xml"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                        "-o", str(out), str(sch)], check=True, capture_output=True)
        root = ET.parse(out).getroot()
    def internal(name: str) -> str:
        # The XML export un-escapes "/" inside pin names; KiCad's own net names keep {slash}.
        if name.startswith("unconnected-("):
            return "unconnected-(" + name[len("unconnected-("):].replace("/", "{slash}")
        return name

    return {(n.get("ref"), n.get("pin")): internal(net.get("name"))
            for net in root.iter("net") for n in net.iter("node")}


class Builder:
    def __init__(self, circuit: Circuit, side: str, outline: Polygon, pcb_path: Path,
                 has_keys: bool = True, layers: int = 2, thickness: float = 1.6):
        self.c = circuit
        self.pin_nets = netlist_pins(pcb_path.with_suffix(".kicad_sch"))
        self.has_keys = has_keys
        self.side = side
        self.outline = outline
        self.board = pcbnew.NewBoard(str(pcb_path))
        self.board.GetDesignSettings().SetCopperLayerCount(layers)
        self.board.GetDesignSettings().SetBoardThickness(mm(thickness))
        self.nets: dict[str, pcbnew.NETINFO_ITEM] = {}
        self.fps: dict[str, pcbnew.FOOTPRINT] = {}
        self.occupied = {"F": [], "B": []}
        self.inside = outline.buffer(-0.4)
        self._load_all()

    # -- footprints -----------------------------------------------------------
    def net(self, name: str):
        if name not in self.nets:
            item = pcbnew.NETINFO_ITEM(self.board, name)
            self.board.Add(item)
            self.nets[name] = item
        return self.nets[name]

    def _load_all(self) -> None:
        from . import symlib
        for part in self.c.parts:
            lib, name = part.footprint.split(":", 1)
            fp = pcbnew.FootprintLoad(_fp_path(lib), name)
            if fp is None:
                raise FileNotFoundError(part.footprint)
            fp.SetFPID(pcbnew.LIB_ID(lib, name))
            fp.SetReference(part.ref)
            fp.SetValue(part.value)
            fp.SetPath(pcbnew.KIID_PATH(f"/{symbol_uuid(self.c, part.ref)}"))
            for setter, val in (("SetSheetfile", f"{self.c.name}.kicad_sch"), ("SetSheetname", "")):
                if hasattr(fp, setter):
                    getattr(fp, setter)(val)
            if part.dnp:
                fp.SetDNP(True)
            sym = symlib.load(part.lib_id)
            ds = sym.properties.get("Datasheet") or ""
            fp.SetField("Datasheet", "" if ds == "~" else ds)
            fp.SetField("Description", part.description or sym.properties.get("Description", ""))
            for k, v in part.fields.items():
                fp.SetField(k, v)
                fp.GetField(k).SetVisible(False)  # MPN, tolerance: BOM data, not silkscreen
            for pad in fp.Pads():
                n = self.pin_nets.get((part.ref, pad.GetNumber()))
                if n is not None:
                    pad.SetNet(self.net(n))
            self.board.Add(fp)
            self.fps[part.ref] = fp

    def put(self, ref: str, x: float, y: float, rot: float, layer: str = "B",
            mirror: bool = True) -> pcbnew.FOOTPRINT:
        """Place ``ref``. Coordinates are left-half frame unless ``mirror`` is False."""
        if mirror:
            x, y, rot = geo.place(self.side, x, y, rot)
        fp = self.fps[ref]
        fp.SetPosition(vec(x, y))
        if layer == "B" and fp.GetLayer() == pcbnew.F_Cu:
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(rot)
        self.occupied[layer].append((ref, self.poly(fp, layer)))
        return fp

    def poly(self, fp, layer: str, grow: float = 0.0) -> Polygon:
        fp.BuildCourtyardCaches()
        cy = fp.GetCourtyard(pcbnew.B_CrtYd if layer == "B" else pcbnew.F_CrtYd)
        if cy.OutlineCount() == 0:
            bb = fp.GetBoundingBox(False)
        else:
            bb = cy.BBox()
        p = box(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()),
                pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))
        return p.buffer(grow, join_style="mitre") if grow else p

    def face(self, ref: str, x: float, y: float, direction: tuple[float, float], layer="B",
             mirror=True) -> None:
        """Place a connector so its mouth points along ``direction`` (left-half frame)."""
        if mirror and self.side == "right":
            direction = (-direction[0], direction[1])
            x, y = geo.mirror_point(x, y)
        fp = self.fps[ref]
        best = None
        for rot in (0, 90, 180, 270):
            fp.SetPosition(vec(x, y))
            if layer == "B" and fp.GetLayer() == pcbnew.F_Cu:
                fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            fp.SetOrientationDegrees(rot)
            m = self._mouth(fp, layer)
            score = m[0] * direction[0] + m[1] * direction[1]
            if best is None or score > best[0]:
                best = (score, rot)
        fp.SetOrientationDegrees(best[1])
        self.occupied[layer].append((ref, self.poly(fp, layer)))

    def _mouth(self, fp, layer) -> tuple[float, float]:
        pads = [p for p in fp.Pads() if p.GetNumber() not in ("", "SH", "MP")]
        px = sum(pcbnew.ToMM(p.GetPosition().x) for p in pads) / len(pads)
        py = sum(pcbnew.ToMM(p.GetPosition().y) for p in pads) / len(pads)
        c = self.poly(fp, layer).centroid
        dx, dy = c.x - px, c.y - py
        n = math.hypot(dx, dy) or 1
        return dx / n, dy / n

    def keepouts(self) -> list[Polygon]:
        if not self.has_keys:
            return []
        k = geo.sensor_keepouts(self.side)
        k += [Point(x, y).buffer(2.6) for x, y in geo.standoffs(self.side)]
        k += [Point(x, y).buffer(geo.MOUNT_BOSS / 2 + 1.0) for x, y in geo.mounts(self.side)]
        return k

    def autoplace(self, ref: str, near: tuple[float, float], rot: float = 0.0, layer="B",
                  max_r: float = 30.0, mirror=True, avoid=None, gap: float = 0.15) -> None:
        """Place ``ref`` at the free spot nearest ``near``, ``gap`` mm clear of other courtyards."""
        if mirror:
            near = geo.mirror_point(*near) if self.side == "right" else near
            rot = -rot if self.side == "right" else rot
        fp = self.fps[ref]
        blocked = unary_union([p for _, p in self.occupied[layer]] + self.keepouts()
                              + list(avoid or []))
        step = 0.5
        r = 0.0
        while r <= max_r:
            n = max(1, int(2 * math.pi * r / step))
            for i in range(n):
                a = 2 * math.pi * i / n
                x, y = near[0] + r * math.cos(a), near[1] + r * math.sin(a)
                for ro in (rot, rot + 90):
                    fp.SetPosition(vec(x, y))
                    if layer == "B" and fp.GetLayer() == pcbnew.F_Cu:
                        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
                    fp.SetOrientationDegrees(ro)
                    p = self.poly(fp, layer, grow=gap)
                    if self.inside.contains(p) and not p.intersects(blocked):
                        self.occupied[layer].append((ref, self.poly(fp, layer)))
                        return
            r += step
        raise RuntimeError(f"could not place {ref} near {near}")

    # -- board ----------------------------------------------------------------
    def edge(self, poly: Polygon) -> None:
        rings = [poly.exterior, *poly.interiors]
        for ring in rings:
            pts = list(ring.coords)
            for a, b in zip(pts, pts[1:]):
                s = pcbnew.PCB_SHAPE(self.board)
                s.SetShape(pcbnew.SHAPE_T_SEGMENT)
                s.SetStart(vec(*a))
                s.SetEnd(vec(*b))
                s.SetLayer(pcbnew.Edge_Cuts)
                s.SetWidth(mm(0.1))
                self.board.Add(s)

    def ground_zones(self, poly: Polygon, planes: dict | None = None) -> None:
        """GND pours on both outer layers, plus any inner planes ({layer: net})."""
        for layer, net in [(pcbnew.F_Cu, "GND"), (pcbnew.B_Cu, "GND"), *(planes or {}).items()]:
            z = pcbnew.ZONE(self.board)
            z.SetLayer(layer)
            z.SetNet(self.net(net))
            z.SetLocalClearance(mm(0.25))
            z.SetMinThickness(mm(0.2))
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
            ol = z.Outline()
            ol.NewOutline()
            for x, y in list(poly.exterior.coords)[:-1]:
                ol.Append(mm(x), mm(y))
            self.board.Add(z)

    def text(self, s: str, x: float, y: float, layer=pcbnew.B_SilkS, size=1.2) -> None:
        t = pcbnew.PCB_TEXT(self.board)
        t.SetText(s)
        t.SetPosition(vec(x, y))
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(size * 0.15))
        if layer in (pcbnew.B_SilkS, pcbnew.B_Fab):
            t.SetMirrored(True)
        self.board.Add(t)

    def save(self, path: Path) -> None:
        # Bottom silk is hidden inside the case; keep it for ICs/connectors only.
        for ref, fp in self.fps.items():
            if ref[0] in "RC" and ref[1:].isdigit():
                fp.Reference().SetVisible(False)
        self.board.Save(str(path))


# ---------------------------------------------------------------------------
# Shared placements
# ---------------------------------------------------------------------------

def place_keys(b: Builder) -> None:
    """Switch pegs on F.Cu; sensor, its two caps and output resistor on B.Cu under the switch centre.

    The sensor/cap arrangement matches the proven HE60 layout; the output
    resistor sits in line below the output cap.
    """
    for key in geo.keys_for(b.side):
        n = key_index(key.name)
        b.put(f"SW{n}", key.x, key.y, key.rot, "F", mirror=False)
        b.put(f"HE{n}", key.x, key.y, key.rot - 90, "B", mirror=False)
        x, y = key.local(-2.6, -0.8)
        b.put(f"C{100 + n}", x, y, key.rot - 90, "B", mirror=False)
        x, y = key.local(2.6, -0.8)
        b.put(f"C{200 + n}", x, y, key.rot + 90, "B", mirror=False)
        x, y = key.local(2.6, 1.35)
        b.put(f"R{300 + n}", x, y, key.rot + 90, "B", mirror=False)
        for ref in (f"HE{n}", f"C{100 + n}", f"R{300 + n}", f"C{200 + n}"):
            b.fps[ref].Reference().SetVisible(False)


def switch_bodies(b: Builder) -> list[Polygon]:
    return [k.square(15.0) for k in geo.keys_for(b.side)]


def place_fingers(b: Builder, near: tuple[tuple[float, float], tuple[float, float]]) -> None:
    """The two case-grounding spring fingers (G1 by the connectors, G2 at the
    front outer corner) on the underside, over plain floor: clear of the mount
    bosses (a keepout already), the USB ear's floor pocket and the board edge."""
    avoid = [box(*geo.USB_EAR).buffer(2.0)] if b.side == geo.MAIN_SIDE else []
    for ref, at in zip(("G1", "G2"), near):
        b.autoplace(ref, at, 0, max_r=30, avoid=avoid)


def place_muxes(b: Builder) -> None:
    for i, (mux, ref) in enumerate(MUX_REFS.items()):
        x, y = geo.anchor(f"MUX_{mux}", "left")
        b.put(ref, x, y, -90, "B")
        b.autoplace(f"C{31 + i}", (x + 3.6, y), 90)


def place_standoffs(b: Builder) -> None:
    for i, (x, y) in enumerate(geo.standoffs(b.side)):
        b.put(f"H{i + 1}", x, y, 0, "F", mirror=False)


# ---------------------------------------------------------------------------
# Boards
# ---------------------------------------------------------------------------

def build_main(c: Circuit, pcb_path: Path) -> Builder:
    b = Builder(c, geo.MAIN_SIDE, geo.pcb_outline(geo.MAIN_SIDE), pcb_path)
    place_keys(b)
    place_standoffs(b)
    place_muxes(b)

    # USB-C on the ear behind column 4, J3 at the top of the tab: both face the back wall.
    # The footprint's body front is 3.65 mm from its origin; HRO's drawing puts
    # it USB_OVERHANG past the board edge.
    ux, uy = geo.anchor("USB", "left")
    b.face("J1", ux, uy + 3.65 - geo.USB_OVERHANG, (0, -1))
    lx, ly = geo.anchor("LINK", "left")
    b.face("J3", lx, ly, (0, -1))
    # Landing pads for the castellated MCU module, on top of the tab under the
    # trackpad; nothing else goes on top there.
    mx, my = geo.anchor("MODULE_CONN", "left")
    b.put("J4", mx, my, geo.MODULE_CONN_ROT, "F")
    b.occupied["F"].append(("module", geo.module_rect(b.side)))
    tx, ty = geo.anchor("TAB", "left")
    # Tag-Connect guide pins poke through the board: keep them out from under switches
    # and the soldered-down module.
    b.autoplace("J2", (tx - 3, ty + 2), 0, max_r=24,
                avoid=switch_bodies(b) + [b.poly(b.fps["J4"], "F", grow=0.5)])

    # USB input on the ear, spilling under column 4, with both regulators beside
    # it (their 5 V comes from there): the tab under the module is the board's
    # most crowded routing. Module decoupling right under the module.
    for ref, rot in (("U4", 0), ("R1", 90), ("R2", 90), ("F1", 0), ("C1", 0)):
        b.autoplace(ref, (ux, uy + 9), rot, max_r=26)
    for ref in ("U2", "U3", "C2", "C3", "C4", "C5"):
        b.autoplace(ref, (ux, uy + 14), 0, max_r=30)
    # The ADC reference's regulator shares C1; the sensor switch's parts sit near
    # U8, whose enable is one of the two pins they drive.
    for ref in ("U10", "C28"):
        b.autoplace(ref, (ux - 18, uy + 14), 0, max_r=30)
    for ref in ("C9", "C10"):
        b.autoplace(ref, (mx, my), 0, max_r=20)
    for ref in ("SW22", "SW23"):
        b.autoplace(ref, (tx - 12, ty + 5), 0, max_r=24)
    # Link: the ESD, the satellite's supply and the select/detect resistors between
    # J3 and the module; the remote ADC lines' series resistors and cable-out
    # pulls at the module's front-edge ADC pads, which they serve.
    for ref in ("U8", "C18", "D1", "C15", "U6", "U7"):
        b.autoplace(ref, (lx - 4, ly + 3), 0, max_r=26, gap=LINK_GAP)
    for ref in ("R27", "R28", "C27"):
        b.autoplace(ref, (lx + 12, ly + 9), 90, max_r=26, gap=LINK_GAP)
    for ref in ("R5", "R6", "R7", "R17", "R18"):
        b.autoplace(ref, (lx - 9, ly + 6), 90, max_r=26, gap=LINK_GAP)
    adc = [p for p in b.fps["J4"].Pads() if p.GetNetname().lstrip("/").startswith("ADC_R")]
    ax = sum(pcbnew.ToMM(p.GetPosition().x) for p in adc) / len(adc)
    ay = max(pcbnew.ToMM(p.GetPosition().y) for p in adc) + 2.5
    for ref in ("R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15", "R16"):
        b.autoplace(ref, (ax, ay), 90, max_r=20, mirror=False, gap=LINK_GAP)
    # Trackpad FFC connector on top of the board, under the pad's well, its mouth
    # toward the pad's own connector; the pull-ups beside it.
    fx, fy = geo.corne(*BAY.j5)
    b.face("J5", fx, fy, BAY.j5_mouth, layer="F")
    for ref, rot in (("R19", 90), ("R20", 90), ("C16", 0), ("C17", 0)):
        if ref in b.fps:
            b.autoplace(ref, (fx, fy), rot, max_r=20)

    place_fingers(b, ((ux - 9, uy + 9), geo.corne(-112.0, 33.0)))

    outline = b.outline
    b.edge(outline)
    b.ground_zones(outline)
    # Strip between the middle column's bottom key and T0: visible between keycaps.
    b.text(f"VGACorne  {b.side}  rev {c.rev}", *geo.place(b.side, *geo.corne(-64.0, 35.7))[:2],
           pcbnew.F_SilkS, size=0.9)
    return b


def build_satellite(c: Circuit, pcb_path: Path) -> Builder:
    b = Builder(c, geo.SATELLITE_SIDE, geo.pcb_outline(geo.SATELLITE_SIDE), pcb_path)
    place_keys(b)
    place_standoffs(b)
    place_muxes(b)

    lx, ly = geo.anchor("LINK", "left")
    b.face("J3", lx, ly, (0, -1))
    # Rotary encoder on top of the mouse column's bottom cell, through the plate
    # like a switch; its legs come through, so keep the underside clear there too.
    ex, ey, erot = geo.encoder_placement(b.side)
    b.put("ENC1", ex, ey, erot, "F", mirror=False)
    b.occupied["B"] += [("ENC1", box(pcbnew.ToMM(p.GetBoundingBox().GetX()), pcbnew.ToMM(p.GetBoundingBox().GetY()),
                                     pcbnew.ToMM(p.GetBoundingBox().GetRight()),
                                     pcbnew.ToMM(p.GetBoundingBox().GetBottom())).buffer(0.5))
                        for p in b.fps["ENC1"].Pads()]
    for ref in ("R21", "R22", "R23", "R24", "C5"):
        b.autoplace(ref, (ex, ey), 90, max_r=20, mirror=False)
    b.autoplace("R17", (lx, ly + 5), 0, max_r=15)
    for ref in ("U6", "U7"):
        b.autoplace(ref, (lx, ly + 6), 0, max_r=20)
    tx, ty = geo.anchor("TAB", "left")
    b.autoplace("U5", (tx, ty), 0, max_r=24)
    for ref in ("R1", "R2", "R3", "C4"):
        b.autoplace(ref, (tx, ty), 90, max_r=24)
    for ref in ("U2", "C1", "C2", "C3"):
        b.autoplace(ref, (tx - 4, ty + 5), 0, max_r=26)
    place_fingers(b, ((lx - 6, ly + 10), geo.corne(-112.0, 33.0)))

    b.edge(b.outline)
    b.ground_zones(b.outline)
    b.text(f"VGACorne  {b.side}  rev {c.rev}", *geo.place(b.side, *geo.corne(-64.0, 35.7))[:2],
           pcbnew.F_SilkS, size=0.9)
    return b


# Daughterboard: stands vertically against the case wall. Its height is capped
# by the case's internal height (see mechanical.STACK).
LINK_W, LINK_H = 33.0, 13.0
DSUB_CENTRE = (-4.315, 1.98)  # connector centre relative to pin 1


def link_outline(x0=100.0, y0=100.0) -> Polygon:
    cx, cy = x0 + DSUB_CENTRE[0], y0 + DSUB_CENTRE[1]
    return box(cx - LINK_W / 2, cy - LINK_H / 2, cx + LINK_W / 2, cy + LINK_H / 2).buffer(
        -1.0).buffer(1.0)


def build_link(c: Circuit, pcb_path: Path) -> Builder:
    outline = link_outline()
    b = Builder(c, "left", outline, pcb_path, has_keys=False)
    b.put("J1", 100, 100, 0, "F", mirror=False)
    # The connector's THT pins and board locks come through to the back.
    pins = [box(pcbnew.ToMM(p.GetPosition().x) - 1.3, pcbnew.ToMM(p.GetPosition().y) - 1.3,
                pcbnew.ToMM(p.GetPosition().x) + 1.3, pcbnew.ToMM(p.GetPosition().y) + 1.3)
            for p in b.fps["J1"].Pads()]
    b.occupied["B"] += [("J1", g) for g in pins]
    cx, cy = 100 + DSUB_CENTRE[0], 100 + DSUB_CENTRE[1]
    # Pigtail pads along the top edge, leaving a via channel above the DE-15's pins.
    b.put("J2", cx, cy - LINK_H / 2 + 1.45, 0, "B", mirror=False)
    # Both cable-variant jumpers need pins 9 and 15: side by side under the
    # connector's left end, with +5V_LINK's cap beside them.
    y = cy + LINK_H / 2 - 1.55
    b.put("JP1", cx - 7.9, y, 0, "B", mirror=False)
    b.put("JP2", cx - 3.05, y, 0, "B", mirror=False)
    b.put("C1", cx + 0.9, y, 0, "B", mirror=False)
    b.edge(outline)
    b.ground_zones(outline)
    b.text("VGACorne", cx + 13.0, cy - LINK_H / 2 + 1.6, pcbnew.B_SilkS, size=0.8)
    return b


def place_beside_pins(b: Builder, cx: float, cy: float) -> None:
    """Put each MCU support part just outside the LQFP pin it serves.

    The crystal goes at the oscillator pins with its load caps beside its pads;
    parts on one MCU signal (reference resistor, boot and reset parts) at that
    pin; supply caps shared out over the supply pins of their rail, smallest
    value first, so each supply pin gets its own 100 nF.
    """
    u1 = b.fps["U1"]
    net_pads: dict[str, list] = {}
    for p in u1.Pads():
        net_pads.setdefault(p.GetNetname(), []).append(p)

    def outside(pad, dist=2.1):
        px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
        dx, dy = px - cx, py - cy
        if abs(dx) > abs(dy):
            return px + math.copysign(dist, dx), py
        return px, py + math.copysign(dist, dy)

    def nets_of(ref):
        return [p.GetNetname() for p in b.fps[ref].Pads() if p.GetNetname() not in ("GND", "")]

    def value(ref):
        v = b.fps[ref].GetValue().lower().replace("u", "e-6").replace("n", "e-9").replace("p", "e-12")
        try:
            return float(v)
        except ValueError:
            return 0.0

    rest = [r for r in b.fps if r not in ("J1", "J2", "U1")]
    crystal = [r for r in rest if r.startswith("Y")]
    for ref in crystal:
        pads = [p for n in nets_of(ref) for p in net_pads.get(n, [])]
        x = sum(outside(p, 3.2)[0] for p in pads) / len(pads)
        y = sum(outside(p, 3.2)[1] for p in pads) / len(pads)
        b.autoplace(ref, (x, y), 0, layer="F", max_r=8, mirror=False)
    xpads = {p.GetNetname(): p for r in crystal for p in b.fps[r].Pads()}
    load = [r for r in rest if r not in crystal and any(n in xpads for n in nets_of(r))]
    for ref in load:
        p = xpads[next(n for n in nets_of(ref) if n in xpads)]
        b.autoplace(ref, (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)), 0,
                    layer="F", max_r=8, mirror=False)
    power = {"+3V3", "+3.3VADC", "/VCAP"}
    single = [r for r in rest if r not in crystal + load and any(n not in power for n in nets_of(r))]
    for ref in single:
        pads = [p for n in nets_of(ref) if n not in power for p in net_pads.get(n, [])]
        target = outside(pads[0]) if pads else (cx, cy)
        b.autoplace(ref, target, 0, layer="F", max_r=10, mirror=False)
    used: dict[str, int] = {}
    for ref in sorted((r for r in rest if r not in crystal + load + single), key=value):
        pads = [p for n in nets_of(ref) for p in net_pads.get(n, [])]
        if not pads:
            b.autoplace(ref, (cx, cy), 0, layer="F", max_r=14, mirror=False)
            continue
        pad = min(pads, key=lambda p: (used.get(p.GetNumber(), 0), int(p.GetNumber())))
        used[pad.GetNumber()] = used.get(pad.GetNumber(), 0) + 1
        b.autoplace(ref, outside(pad), 0, layer="F", max_r=10, mirror=False)


def build_module(c: Circuit, pcb_path: Path) -> Builder:
    """MCU module, drawn in the carrier's coordinates so its edge pads land on J4.

    A castellated "stamp" module: soldered flat onto the main PCB, so every part
    is on top and the underside stays flat. It sits under the trackpad, which
    leaves 4.3 mm above the PCB (see mechanical.STACK).
    """
    side = geo.MAIN_SIDE
    outline = geo.module_rect(side).buffer(-0.5).buffer(0.5)
    b = Builder(c, side, outline, pcb_path, has_keys=False, layers=4, thickness=1.0)
    cx, cy, rot = geo.place(side, *geo.corne(*geo.MODULE_CONN), geo.MODULE_CONN_ROT)
    b.put("J1", cx, cy, rot, "F", mirror=False)  # same place and way round as J4 below it
    # J1's courtyard is two strips along the edges; its bounding box would block the lot.
    rows: dict[bool, list[Polygon]] = {}
    for p in b.fps["J1"].Pads():
        bb = p.GetBoundingBox()
        rows.setdefault(bb.GetY() < mm(cy), []).append(
            box(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())))
    b.occupied["F"] = [(r, g) for r, g in b.occupied["F"] if r != "J1"] + [
        ("J1", box(*unary_union(row).bounds).buffer(0.35, join_style="mitre")) for row in rows.values()]
    b.put("U1", cx, cy, 0, "F", mirror=False)
    if "J2" in b.fps:  # the display's pads, beside their pins: pad 1 at the back
        pads = CORNER.pads()
        b.put("J2", pads[0][0], (pads[0][1] + pads[-1][1]) / 2, 0, "F", mirror=False)
    place_beside_pins(b, cx, cy)
    b.edge(outline)
    # Four layers: solid GND and +3V3 planes under everything, so every cap and
    # supply pin drops a via and the signals route over unbroken ground.
    b.ground_zones(outline, planes={pcbnew.In1_Cu: "GND", pcbnew.In2_Cu: "+3V3"})
    # The chip's own marking names the module on top; label the flat underside too,
    # for telling them apart before soldering.
    b.text(c.part("U1").value, cx, cy, pcbnew.B_SilkS, size=1.2)
    return b


def _tracks(b: Builder, net: str, layer, points: list[tuple[float, float]], width: float = 0.2) -> None:
    for p, q in zip(points, points[1:]):
        if p == q:
            continue
        t = pcbnew.PCB_TRACK(b.board)
        t.SetStart(vec(*p))
        t.SetEnd(vec(*q))
        t.SetLayer(layer)
        t.SetWidth(mm(width))
        t.SetNet(b.net(net))
        b.board.Add(t)


def _via(b: Builder, net: str, x: float, y: float) -> None:
    v = pcbnew.PCB_VIA(b.board)
    v.SetPosition(vec(x, y))
    v.SetWidth(mm(0.6))
    v.SetDrill(mm(0.3))
    v.SetNet(b.net(net))
    b.board.Add(v)


def _route_cirque_adapter(b: Builder) -> None:
    """Few enough tracks to place here rather than with route.py. SDA stays on top,
    along the front edge; the rest cross under it on the bottom, along the back."""
    F, B = pcbnew.F_Cu, pcbnew.B_Cu

    def pad(ref: str, net: str) -> tuple[float, float, str]:
        """Of the net on that connector's own pins, and the net's full name."""
        for p in b.fps[ref].Pads():
            if p.GetNumber() != "MP" and p.GetNetname().endswith(net):
                return pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y), p.GetNetname()
        raise KeyError((ref, net))

    x0, y0, x1, y1 = b.outline.bounds
    for ref in ("J1", "J2"):  # their fine ground pads get a track and a via, no spokes
        for p in b.fps[ref].Pads():
            if p.GetNumber() != "MP" and p.GetNetname() == "GND":
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_NONE)
    # J1's pads, at the right, seen from below: down, spread, and a via each. dx: how far they spread.
    vy = pad("J1", "GND")[1] + 1.8
    ends = {}
    for net, dx, w in (("RDY", -0.85, 0.2), ("GND", -0.6, 0.3), ("+3V3", -0.15, 0.3), ("SCL", 0.35, 0.2)):
        x, y, name = pad("J1", net)
        _tracks(b, name, F, [(x, y), (x, vy - 0.4 - abs(dx)), (x + dx, vy - 0.4), (x + dx, vy)], w)
        _via(b, name, x + dx, vy)
        ends[net] = x + dx
    # J2's pads, at the left: to the right, then a via under the connector. Column and row on the bottom.
    row = y1 - 7.3
    for net, bend, dy, col, dr, w in (("+3V3", 1.0, 0.0, 2.65, 0.7, 0.3), ("SCL", 0.85, 1.0, 3.45, 0.0, 0.2),
                                      ("RDY", 1.0, 0.0, 1.45, 1.35, 0.2)):
        x, y, name = pad("J2", net)
        _tracks(b, name, F, [(x, y), (x + bend, y), (x + bend + dy, y + dy), (x + col, y + dy)], w)
        _via(b, name, x + col, y + dy)
        r, e = row + dr, ends[net]
        _tracks(b, name, B, [(x + col, y + dy), (x + col, r - 1.0), (x + col + 1.0, r), (e - (vy - r), r), (e, vy)], w)
        tp = next((f for k, f in b.fps.items() if k.startswith("TP") and f.GetValue().endswith(net)), None)
        if tp:
            tx, ty = pcbnew.ToMM(tp.GetPosition().x), pcbnew.ToMM(tp.GetPosition().y)
            _via(b, name, tx, r)
            _tracks(b, name, F, [(tx, r), (tx, ty)], w)
    x, y, name = pad("J2", "GND")
    _tracks(b, name, F, [(x, y), (x + 1.5, y), (x + 1.85, y + 0.35)])
    _via(b, name, x + 1.85, y + 0.35)
    x, y, name = pad("J2", "SDA")
    ex, ey, _ = pad("J1", "SDA")
    col, low, up = x + 5.05, y1 - 0.9, ex + 0.95
    _tracks(b, name, F, [(x, y), (x + 1.0, y), (x + 1.8, y + 0.8), (col - 0.5, y + 0.8), (col, y + 1.3),
                         (col, low - 1.0), (col + 1.0, low), (up - 0.7, low), (up, low - 0.7), (up, ey + 1.7),
                         (ex, ey + 0.75), (ex, ey)])
    tp = b.fps["TP3"]
    assert tp.GetValue().endswith("SDA")
    tx = pcbnew.ToMM(tp.GetPosition().x)
    _tracks(b, name, F, [(tx, low), (tx, pcbnew.ToMM(tp.GetPosition().y))])
    # Both ground pours, tied together all round.
    for x, y in ((x0 + 1.0, y0 + 0.8), (col + 1.2, y0 + 1.2), (col + 1.2, y0 + 8.5), (x0 + 0.8, y1 - 6.5), (x0 + 0.8, y1 - 0.8),
                 (x0 + 14.6, y1 - 2.0), (x1 - 15.8, y1 - 1.9), (x1 - 0.8, y1 - 0.8), (x1 - 0.8, y1 - 6.4)):
        _via(b, "GND", x, y)


def build_cirque_adapter(c: Circuit, pcb_path: Path) -> Builder:
    """Drawn where it lies under the pad, in the main PCB's coordinates (like the modules)."""
    a, side = CIRQUE_ADAPTER, geo.MAIN_SIDE
    outline = a.outline(side)
    b = Builder(c, side, outline, pcb_path, has_keys=False)
    b.face("J1", *geo.corne(*a.j1), a.j1_mouth, layer="F")
    b.face("J2", *geo.corne(*a.j2), a.j2_mouth, layer="F")
    x0, _, x1, y1 = outline.bounds
    # Silkscreen on the bar: which cable goes where, and the test pads' nets.
    for ref, x, y, lines in (("J1", x1 - 7.7, y1 - 3.4, ("J1 to main J5:", "{} mm, {}".format(*a.j1_cable))),
                             ("J2", x0 + 7.2, y1 - 5.1, ("J2 to Cirque:", f"{a.j2_cable[0]} mm cable,", a.j2_cable[1]))):
        b.fps[ref].Reference().SetVisible(False)
        for i, line in enumerate(lines):
            b.text(line, x, y + 1.55 * i, pcbnew.F_SilkS, size=1.0)
    for i in range(4):
        fp, x = b.fps[f"TP{i + 1}"], (x0 + x1) / 2 + (i - 1.5) * 3.7 - 0.8
        b.put(f"TP{i + 1}", x, y1 - 2.6, 0, "F", mirror=False)
        fp.Reference().SetVisible(False)
        b.text(fp.GetValue().removeprefix("I2C_"), x, y1 - 4.6, pcbnew.F_SilkS, size=1.0)
    b.edge(outline)
    b.ground_zones(outline)
    _route_cirque_adapter(b)
    pcbnew.ZONE_FILLER(b.board).Fill(b.board.Zones())
    return b


def _finish(b: Builder, nets: list[tuple[str, float]], cutouts=(), heads=(), seed: int = 1, head_r: float = 1.9,
            rests_on: Polygon | None = None) -> None:
    """Pours and tracks of a small board. ``nets`` is the order to try first; the screws'
    ``heads`` (on the component side, M2 pan heads unless ``head_r`` says otherwise) keep
    tracks from under them, and so does the bare metal that the other side ``rests_on``."""
    from .maze import Maze

    full = {n.lstrip("/"): n for n in {p.GetNetname() for fp in b.board.GetFootprints() for p in fp.Pads()}}
    for fp in b.board.GetFootprints():
        for p in fp.Pads():  # every ground pad has a track to a via of its own: no spokes into fine ones
            if p.GetNetname() == "GND":  # and a connector's lugs, which hold it down, sit in the pour whole
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL if p.GetNumber() == "MP" else pcbnew.ZONE_CONNECTION_NONE)
    b.ground_zones(b.outline)

    def joined() -> bool:
        pcbnew.ZONE_FILLER(b.board).Fill(b.board.Zones())
        b.board.BuildConnectivity()
        return b.board.GetConnectivity().GetUnconnectedCount(False) == 0

    Maze(b, b.outline, list(cutouts), [(*h, head_r) for h in heads], seed, rests_on).solve([(full[net], width) for net, width in nets], "GND", joined)


def _label(b: Builder, lines, x: float, y: float, layer=pcbnew.F_SilkS, size: float = 1.0) -> None:
    for i, line in enumerate(lines):
        b.text(line, x, y + 1.55 * i, layer, size=size)


def build_bay_dock(c: Circuit, pcb_path: Path) -> Builder:
    """Drawn where it lies on the tray's floor, in the main PCB's coordinates."""
    d = DOCK
    outline = place(d.outline())
    b = Builder(c, BAY_SIDE, outline, pcb_path, has_keys=False, thickness=d.pcb)
    b.face("J1", *place_point(*d.j1), (0, -1), layer="F", mirror=False)
    for ref, (at, rot) in {"F1": (d.parts[0], 0), "C1": (d.parts[1], 0)}.items():
        b.put(ref, *place_point(*at), rot, "F", mirror=False)
        b.fps[ref].Reference().SetVisible(False)
    for i, net in enumerate(d.pins):
        x, y = place_point(*d.pin(i))
        b.put(f"P{i + 1}", x, y, 0, "F", mirror=False)
        b.fps[f"P{i + 1}"].Reference().SetVisible(False)
        b.text({"+3V3": "3V3", "TP_NRST": "RST"}.get(net, net.split("_")[-1]), x, y + 2.3 + 1.4 * (i % 2), pcbnew.F_SilkS, size=1.0)
    b.fps["J1"].Reference().SetVisible(False)
    x, y = place_point(d.pin(2)[0] + 1.4, d.pin(0)[1] - 5.6)
    _label(b, ("J1 to main J5:", "{} mm, {}".format(*d.j1_cable)), x, y)
    b.edge(outline)
    _finish(b, [("+3V3_MOD", 0.3), ("+3V3", 0.2), ("I2C_SCL", 0.2), ("I2C_SDA", 0.2), ("I2C_RDY", 0.2), ("TP_NRST", 0.2)])
    return b


def build_bay_contacts(c: Circuit, pcb_path: Path) -> Builder:
    """Drawn where it sits in a seated module, in the main PCB's coordinates."""
    m = BOARD
    outline = place(m.outline())
    b = Builder(c, BAY_SIDE, outline, pcb_path, has_keys=False)
    n = len(DOCK.pins)
    x, y = place_point((DOCK.pin(0)[0] + DOCK.pin(n - 1)[0]) / 2, DOCK.pin(0)[1])
    first = place_point(*DOCK.pin(0))[0]
    fp = b.put("P1", x, y, 0, "B", mirror=False)
    if abs(pcbnew.ToMM(next(p for p in fp.Pads() if p.GetNumber() == "1").GetPosition().x) - first) > 0.01:
        fp.SetOrientationDegrees(180)  # pad 1 over pin 1
    b.face("J2", *place_point(*m.j2), (0, -1), layer="F", mirror=False)
    b.face("J3", *place_point(*m.j3), (place_point(-1, 0)[0] - place_point(0, 0)[0], 0), layer="F", mirror=False)
    for ref, at in zip(("H1", "H2"), m.holes):
        b.put(ref, *place_point(*at), 0, "F", mirror=False)
        b.fps[ref].Reference().SetVisible(False)
    b.put("C1", *place_point(11.1, 15.2), 0, "F", mirror=False)
    for ref in ("P1", "J2", "J3"):
        b.fps[ref].Reference().SetVisible(False)
    b.edge(outline)
    _finish(b, [("+3V3", 0.2), ("I2C_SCL", 0.2), ("I2C_SDA", 0.2), ("I2C_RDY", 0.2), ("TP_NRST", 0.2)],
            heads=[place_point(*h) for h in m.holes])
    return b


def build_bay_ball(c: Circuit, pcb_path: Path) -> Builder:
    """The trackball's sensor board, seen from the sensor's side: the front to the right, up is up."""
    t = BALL
    ox, oy = 100.0, 100.0       # the optical centre
    (u0, u1), (v0, v1) = t.along, t.across
    outline = box(ox + u0 + 1, oy - v1 + 1, ox + u1 - 1, oy - v0 - 1).buffer(1.0, 16)
    b = Builder(c, BAY_SIDE, outline, pcb_path, has_keys=False)
    at = {
        "U1": (0, 0, 180), "J1": (t.j1, -0.4, None),
        "H1": (t.holes[0], 0, 0), "H2": (t.holes[1], 0, 0),
        # by the pins of the upper row, from the front: 9 VCP, 10 PASS_T, 11 GND, 12 CP, 13 CN, 14 VDD
        "C4": (12.45, -6.3, 0), "C3": (13.4, -4.1, 0), "C5": (7.5, -6.65, 180), "C2": (3.94, -6.65, 180), "C6": (0.85, -6.65, 0),
        # lower row, from the front: 7 NRESET, 6 VDDIO, 5 NCS
        "C8": (12.6, 5.9, 0), "R2": (12.6, 4.6, 0), "C1": (12.6, 3.3, 0),
        "R1": (-7.6, 3.6, 90),
        # supplies: 1.8 V above the screw, 3.0 V below it
        "U3": (-8.4, -4.2, 180), "C7": (-11.9, -2.9, 90), "C11": (-12.0, -5.9, 0), "R3": (-15.2, -6.4, 0),
        "U2": (-11.0, 4.35, 180), "C10": (-14.6, 5.7, 0), "C9": (-17.6, 5.7, 0),
    }
    for ref, (x, y, rot) in at.items():
        if rot is None:
            b.face(ref, ox + x, oy + y, (-1, 0), layer="F", mirror=False)
        else:
            b.put(ref, ox + x, oy + y, rot, "F", mirror=False)
        b.fps[ref].Reference().SetVisible(False)
    b.edge(outline)
    x0, y0, x1, y1 = t.cutout
    _finish(b, [("CP", 0.5), ("CN", 0.5), ("VCP", 0.5), ("VCSEL_N", 0.3), ("I2C_SDA", 0.2), ("I2C_SCL", 0.2),
                ("I2C_RDY", 0.2), ("NRESET", 0.2), ("+1V8", 0.3), ("VCSEL_P", 0.2), ("+3V0", 0.2), ("GND", 0.3),
                ("V_RAMP", 0.3), ("+3V3", 0.3)],
            cutouts=[box(ox + x0, oy - y1, ox + x1, oy - y0)],
            heads=[(ox + h, oy) for h in t.holes])
    return b


def build_display(c: Circuit, pcb_path: Path) -> Builder:
    """Drawn where it lies on the compact tray, in the main PCB's coordinates."""
    from .mechanical import COMPACT, display_rest

    d = DISPLAY
    outline = d.outline()
    b = Builder(c, BAY_SIDE, outline, pcb_path, has_keys=False, thickness=d.pcb)
    b.face("J1", *d.j1, (0, 1), layer="F", mirror=False)
    b.put("J2", d.x, sum(d.rows) / 2, 0, "F", mirror=False)
    for ref, at in zip(("H1", "H2"), d.holes):
        b.put(ref, *at, 0, "F", mirror=False)
    b.put("R1", d.j1[0] - 2.4, d.j1[1] - 4.6, 0, "F", mirror=False)
    b.put("C1", d.j1[0] + 1.6, d.j1[1] - 4.6, 0, "F", mirror=False)
    for ref in ("J1", "J2", "H1", "H2"):
        b.fps[ref].Reference().SetVisible(False)
    _label(b, ("to main J5:", f"{d.cable[0]} mm,", *d.cable[1].split()), 151.4, 44.4)
    _label(b, ("BACK ROW", "nice!view"), 150.6, 62.9)
    _label(b, ("FRONT ROW", '0.91" OLED'), 150.6, 67.0)
    for m, row in zip(DISPLAY_MODULES, d.rows):  # the outer pins' names beside each row
        names, n = PIN_NAMES[m.name], len(m.pins)
        for i, sign in ((0, -1), (n - 1, 1)):
            b.text(names[i], d.pin(m, i)[0] + sign * (1.05 + 0.4 * len(names[i])) - (0.15 if i == 0 else 0), row, pcbnew.F_SilkS, size=1.0)
    b.edge(outline)
    _finish(b, [("+3V3", 0.3), ("I2C_SCL", 0.2), ("I2C_SDA", 0.2), ("I2C_RDY", 0.2)], heads=d.holes, head_r=d.head[0] / 2 + 0.15,
            rests_on=display_rest(COMPACT).buffer(0.3))
    return b


def build_display_corner(c: Circuit, pcb_path: Path) -> Builder:
    """Drawn where it lies on the right tray, in the main PCB's coordinates. The panel covers
    its top, so everything is underneath."""
    from .mechanical import display_rest

    d = CORNER
    outline = d.outline()
    b = Builder(c, BAY_SIDE, outline, pcb_path, has_keys=False, thickness=d.pcb)
    b.face("J1", *d.j1, (0, 1), mirror=False)
    b.face("J2", d.j2_x, d.y + d.panel.tail_off, (-1, 0), mirror=False)
    for ref, at in zip(("H1", "H2"), d.holes):
        b.put(ref, *at, 0, "F", mirror=False)
    # Between the tail and the front edge, in the order in which J2's tracks turn to the front
    for ref, x, y, rot in (("C4", 133.7, 34.7, 270), ("C5", 131.6, 34.4, 270), ("R1", 129.9, 34.4, 270), ("C7", 128.2, 34.4, 270),
                           ("R2", 126.7, 34.1, 270), ("C6", 125.0, 34.4, 270), ("C3", 122.3, 34.1, 0), ("C2", 118.7, 34.1, 0),
                           ("C1", 133.0, 37.7, 180), ("R4", 129.8, 37.8, 0), ("R3", 127.4, 37.8, 0)):
        b.put(ref, x, y, rot, mirror=False)
    for fp in b.fps.values():
        fp.Reference().SetVisible(False)
    _label(b, (f"J2: {d.panel.mpn}",), 130.0, 30.4, pcbnew.B_SilkS)
    _label(b, ("J1 = pads on the module:", *(" ".join(f"{i + 1} {net.removeprefix('OLED_').removeprefix('+')}" for i, net in part)
                                             for part in (list(enumerate(LEAD))[:3], list(enumerate(LEAD))[3:]))), 130.0, 25.4, pcbnew.B_SilkS)
    b.text("< tail       panel on this side", 131.0, 38.4, pcbnew.F_SilkS, size=1.0)
    b.edge(outline)
    _finish(b, [("C2P", 0.2), ("C2N", 0.2), ("C1P", 0.2), ("C1N", 0.2), ("VCC", 0.3), ("VCOMH", 0.3), ("IREF", 0.2), ("RES", 0.2),
                ("OLED_SCK", 0.2), ("OLED_SDI", 0.2), ("OLED_DC", 0.2), ("OLED_CS", 0.2), ("+3V3", 0.3)], heads=d.holes,
            head_r=d.head[0] / 2 + 0.15, rests_on=display_rest(geo.MAIN_SIDE).buffer(0.3))
    return b


BUILDERS = {"main": build_main, "satellite": build_satellite, "link": build_link,
            "module_at32": build_module, "module_f446": build_module,
            "cirque_adapter": build_cirque_adapter,
            "bay_dock": build_bay_dock, "bay_contacts": build_bay_contacts, "bay_ball": build_bay_ball,
            "display": build_display, "display_corner": build_display_corner}


def sync_fields(c: Circuit, pcb_path: Path) -> list[str]:
    """Bring a routed board's footprint values, fields and DNP flags in line with
    circuits.py, as KiCad's Update PCB from Schematic would, leaving the layout
    alone. Saves only if something changed; returns what did."""
    board = pcbnew.LoadBoard(str(pcb_path))
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    changed = []
    for part in c.parts:
        fp = fps.get(part.ref)
        if fp is None:
            raise ValueError(f"{pcb_path.name}: {part.ref} is in circuits.py but not on the board")
        if fp.GetFPIDAsString() != part.footprint:
            raise ValueError(f"{pcb_path.name}: {part.ref} is a {fp.GetFPIDAsString()} on the board, "
                             f"{part.footprint} in circuits.py: that needs a layout change")
        if fp.GetValue() != part.value:
            changed.append(f"{part.ref} value {fp.GetValue()} -> {part.value}")
            fp.SetValue(part.value)
        for k, v in part.fields.items():
            if not fp.HasField(k) or fp.GetFieldText(k) != v:
                changed.append(f"{part.ref} {k} -> {v}")
                fp.SetField(k, v)
                fp.GetField(k).SetVisible(False)
        if part.description and fp.GetFieldText("Description") != part.description:
            changed.append(f"{part.ref} description")
            fp.SetField("Description", part.description)
            fp.GetField("Description").SetVisible(False)
        if fp.IsDNP() != bool(part.dnp):
            changed.append(f"{part.ref} {'DNP' if part.dnp else 'fitted'}")
            fp.SetDNP(bool(part.dnp))
    if changed:
        board.Save(str(pcb_path))
    return changed
