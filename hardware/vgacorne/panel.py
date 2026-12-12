"""A tab-routed panel of one board, for JLC's Standard assembly of the modules.

    python -m vgacorne.panel <board.kicad_pcb> <panel.kicad_pcb> <columns> <rows>

JLC only assembles castellated boards on its Standard line, which wants at least
70 x 70 mm, 5 mm rails, fiducials and tooling holes; a module is 19.4 x 25 mm.
So ``fab`` assembles them as a panel of copies in a frame:

    rail | gap | board | gap | strip | gap | board | ... | gap | rail

with rails all round (5 mm, or wider where the copies alone don't reach
MIN_SIZE: a 2 x 2 panel of modules gets 10.6 mm at the sides and 7.5 mm at top
and bottom), 3 mm strips between the columns and 2 mm routed gaps everywhere
else, so the castellated (top and bottom) edges stay free and
are routed like a single board's. Each copy hangs from its left and right
edges by 2 mm tabs at the spots its board marks with rule areas named
"panel tab L ..." / "panel tab R ..." (kept free of copper 0.9 mm in from the
edge, and placed clear of the parts near those edges). Each tab breaks along a
row of three 0.5 mm NPTH mouse bites just inside the board edge, so the nubs
stay within the board outline. Three fiducials (1 mm copper, 2 mm opening) and
four 1.152 mm tooling holes sit in the rails, as JLC asks for.

The copies keep their references and nets (silkscreen unchanged); fab writes the
CPL from the single board's placements and the copy offsets this saves in
``<panel>.json``. Runs in its own process: pcbnew wants one board per process.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import sys
from pathlib import Path

RAIL = 5.0  # narrowest rail
MIN_SIZE = 71.0  # JLC's Standard assembly wants >= 70 x 70 mm; 1 mm over for the router's tolerance
GAP = 2.0  # routed gap around each board
STRIP = 3.0  # strip between two columns
TAB = 2.0  # tab width along the board edge
BITE_D, BITE_PITCH, BITE_IN = 0.5, 0.8, 0.25  # mouse bites: drill, pitch, centre inside the board edge
TOOL_D = 1.152  # JLC's tooling hole
MARK_IN = 2.5  # fiducial and tooling hole centres from the panel's outer edge
FID_X = 10.0  # fiducials from the panel's left and right edges
EDGE_WIDTH = 0.1
TEXT = 1.0, 0.15  # silkscreen size and stroke, as on the boards


def layout(bbox: tuple[float, float, float, float], cols: int, rows: int) -> dict:
    """Frame, rails and copy offsets for a board whose outline spans ``bbox``;
    the first copy stays where the board is. Rails are widened (to 0.1 mm)
    until the panel is MIN_SIZE each way."""
    x0, y0, x1, y1 = (round(v, 4) for v in bbox)
    px, py = round(x1 - x0 + 2 * GAP + STRIP, 4), round(y1 - y0 + GAP, 4)
    inner = x1 - x0 + (cols - 1) * px + 2 * GAP, y1 - y0 + (rows - 1) * py + 2 * GAP
    rx, ry = (max(RAIL, math.ceil(round((MIN_SIZE - w) / 2 * 10, 6)) / 10) for w in inner)
    frame = [round(v, 4) for v in (x0 - GAP - rx, y0 - GAP - ry,
                                   x1 + (cols - 1) * px + GAP + rx, y1 + (rows - 1) * py + GAP + ry)]
    return {"frame": frame, "size": [round(frame[2] - frame[0], 4), round(frame[3] - frame[1], 4)],
            "rails": [rx, ry], "pitch": [px, py],
            "offsets": [[round(c * px, 4), round(r * py, 4)] for r in range(rows) for c in range(cols)]}


def build(src: Path, dest: Path, cols: int, rows: int) -> dict:
    import pcbnew
    from shapely import set_precision
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union

    mm, iu = pcbnew.ToMM, pcbnew.FromMM

    def vec(x: float, y: float):
        return pcbnew.VECTOR2I(iu(x), iu(y))

    # The project's rules (clearances, the .kicad_dru) go along, for the zone fill.
    for suffix in (".kicad_pro", ".kicad_dru"):
        if src.with_suffix(suffix).exists():
            shutil.copyfile(src.with_suffix(suffix), dest.with_suffix(suffix))
    b = pcbnew.LoadBoard(str(src))
    outline = pcbnew.SHAPE_POLY_SET()
    if not b.GetBoardPolygonOutlines(outline, False) or outline.OutlineCount() != 1:
        raise ValueError(f"{src.name}: needs one closed board outline")
    chain = outline.Outline(0)
    shape = Polygon([(mm(chain.CPoint(i).x), mm(chain.CPoint(i).y)) for i in range(chain.PointCount())])
    x0, y0, x1, y1 = shape.bounds
    lay = layout(shape.bounds, cols, rows)
    # A tab's rule area keeps copper a hole clearance from its mouse bites.
    clear = mm(b.GetDesignSettings().m_HoleClearance)
    reach = max(TAB / 2, BITE_PITCH + BITE_D / 2) + clear - 1e-3, BITE_IN + BITE_D / 2 + clear - 1e-3
    tabs: dict[str, list[float]] = {"L": [], "R": []}
    for z in b.Zones():
        name = z.GetZoneName()
        if z.GetIsRuleArea() and name.startswith("panel tab "):
            bb, side = z.Outline().BBox(), name.split()[2]
            depth = mm(bb.GetRight()) - x0 if side == "L" else x1 - mm(bb.GetLeft())
            if mm(bb.GetHeight()) / 2 < reach[0] or depth < reach[1]:
                raise ValueError(f"{src.name}: rule area {name!r} at y {mm(bb.Centre().y):.2f} "
                                 f"is too small for a {TAB} mm tab and its mouse bites")
            tabs[side].append(round(mm(bb.Centre().y), 4))
    if not tabs["L"] or not tabs["R"]:
        raise ValueError(f"{src.name}: no 'panel tab L/R' rule areas")
    lay["tabs"] = {side: sorted(ys) for side, ys in tabs.items()}

    # The copies: everything but the outline, moved.
    edges = [d for d in b.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]
    items = [*b.GetFootprints(), *b.Tracks(), *b.Zones(), *(d for d in b.GetDrawings() if d.GetLayer() != pcbnew.Edge_Cuts)]
    for dx, dy in lay["offsets"][1:]:
        for item in items:
            try:  # footprints and zones take addToParentGroup, the rest nothing
                copy = item.Duplicate(False).Cast()
            except TypeError:
                copy = item.Duplicate().Cast()
            copy.Move(vec(dx, dy))
            b.Add(copy)
    for d in edges:
        b.Remove(d)

    # The outline: frame less one window per column, plus the boards and their tabs.
    fx0, fy0, fx1, fy1 = lay["frame"]
    px, ry = lay["pitch"][0], lay["rails"][1]
    windows = [box(x0 + c * px - GAP, fy0 + ry, x1 + c * px + GAP, fy1 - ry) for c in range(cols)]
    parts = [box(fx0, fy0, fx1, fy1).difference(unary_union(windows))]
    bites = []
    for dx, dy in lay["offsets"]:
        parts.append(Polygon([(x + dx, y + dy) for x, y in shape.exterior.coords]))
        for side, ys in lay["tabs"].items():
            edge, out = (x0 + dx, -1) if side == "L" else (x1 + dx, 1)
            for y in ys:
                lo, hi = sorted((edge - 0.1 * out, edge + (GAP + 0.1) * out))
                parts.append(box(lo, y + dy - TAB / 2, hi, y + dy + TAB / 2))
                bites += [(edge - BITE_IN * out, y + dy + k * BITE_PITCH) for k in (-1, 0, 1)]
    material = set_precision(unary_union(parts), 1e-4)
    if material.geom_type != "Polygon":
        raise ValueError("panel outline isn't one piece")
    for ring in (material.exterior, *material.interiors):
        pts = list(ring.simplify(1e-5).coords)
        for a, c in zip(pts, pts[1:]):
            seg = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
            seg.SetLayer(pcbnew.Edge_Cuts)
            seg.SetWidth(iu(EDGE_WIDTH))
            seg.SetStart(vec(*a))
            seg.SetEnd(vec(*c))
            b.Add(seg)

    def footprint(ref: str, x: float, y: float) -> "pcbnew.FOOTPRINT":
        fp = pcbnew.FOOTPRINT(b)
        fp.SetReference(ref)
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        fp.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM)
        fp.SetPosition(vec(x, y))
        b.Add(fp)
        return fp

    def hole(fp, x: float, y: float, d: float) -> None:
        pad = pcbnew.PAD(fp)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
        pad.SetSize(vec(d, d))
        pad.SetDrillSize(vec(d, d))
        pad.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
        pad.SetFPRelativePosition(vec(x - mm(fp.GetPosition().x), y - mm(fp.GetPosition().y)))
        fp.Add(pad)

    for n, (x, y) in enumerate(bites):
        if n % 3 == 0:
            fp = footprint(f"MB{n // 3 + 1}", x, y)
        hole(fp, x, y, BITE_D)
    corners = [(fx0 + MARK_IN, fy0 + MARK_IN), (fx1 - MARK_IN, fy0 + MARK_IN),
               (fx0 + MARK_IN, fy1 - MARK_IN), (fx1 - MARK_IN, fy1 - MARK_IN)]
    for n, (x, y) in enumerate(corners, 1):
        hole(footprint(f"TH{n}", x, y), x, y, TOOL_D)
    # Three fiducials, not four: a panel turned round must not look the same.
    fids = [(fx0 + FID_X, fy0 + MARK_IN), (fx1 - FID_X, fy0 + MARK_IN), (fx0 + FID_X, fy1 - MARK_IN)]
    lib = Path(os.environ.get("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints")) / "Fiducial.pretty"
    for n, (x, y) in enumerate(fids, 1):
        fp = pcbnew.FootprintLoad(str(lib), "Fiducial_1mm_Mask2mm")
        fp.SetReference(f"FID{n}")
        fp.Reference().SetVisible(False)
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        fp.SetPosition(vec(x, y))
        b.Add(fp)
    lay["fiducials"], lay["tooling"] = ([[round(v, 4) for v in p] for p in ps] for ps in (fids, corners))

    # Rail text: what it is, and where JLC may put its order number.
    for text, y in ((f"{src.stem} {cols}x{rows}", fy0 + MARK_IN), ("JLCJLCJLCJLC", fy1 - MARK_IN)):
        t = pcbnew.PCB_TEXT(b)
        t.SetText(text)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(vec(TEXT[0], TEXT[0]))
        t.SetTextThickness(iu(TEXT[1]))
        t.SetPosition(vec((fx0 + fx1) / 2, y))
        b.Add(t)

    b.BuildConnectivity()
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(str(dest))
    lay["bbox"] = [round(v, 4) for v in (x0, y0, x1, y1)]
    dest.with_suffix(".json").write_text(json.dumps(lay, indent=1) + "\n")
    return lay


if __name__ == "__main__":
    try:
        build(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    except Exception as e:  # noqa: BLE001
        print(f"panel: {e}", file=sys.stderr, flush=True)
        os._exit(1)
    os._exit(0)
