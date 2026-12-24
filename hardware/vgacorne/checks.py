"""Design checks: ERC, DRC + schematic parity, netlist intent, firmware config.

Run with ``generate.py check``. Silkscreen cosmetics are reported but don't
fail it; unrouted connections fail it once a board has tracks. Checks that
can't run here (no C compiler, no LIBHMK, no build123d) are listed in the
final line rather than counted as passes.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from . import circuits, firmware
from .firmware import Netlist

HARDWARE = Path(__file__).resolve().parent.parent
KICAD = HARDWARE / "kicad"
TOLERATED_DRC = {"silk_over_copper", "silk_overlap", "silk_edge_clearance"}
TOLERATED_UNROUTED = {"unconnected_items"}  # only while a board has no tracks yet
SKIPPED: list[str] = []


def _skip(what: str, why: str) -> bool:
    SKIPPED.append(what)
    print(f"  {what}: SKIPPED ({why})")
    return True


def _violations(report: Path) -> Counter:
    return Counter(m.group(1) for m in re.finditer(r"^\[(\w+)\]", report.read_text(), re.M))


def _kicad(*args: str) -> None:
    subprocess.run(["kicad-cli", *args], check=True, capture_output=True)


def erc(board: str, sch: Path) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        rpt = Path(tmp) / "erc.rpt"
        _kicad("sch", "erc", "--severity-all", "-o", str(rpt), str(sch))
        v = _violations(rpt)
    print(f"  {board:9} ERC: {sum(v.values())} violations {dict(v) or ''}")
    return not v


def _routed(pcb: Path) -> bool:
    return re.search(r"^\t\((segment|arc|via)\b", pcb.read_text(), re.M) is not None


def drc(board: str, pcb: Path, categories: set[str] | None = None) -> bool:
    """DRC with schematic parity, on freshly filled zones (as the Gerbers will be).
    ``categories``: only these violation kinds count (e.g. parity alone)."""
    with tempfile.TemporaryDirectory() as tmp:
        rpt = Path(tmp) / "drc.rpt"
        _kicad("pcb", "drc", "--severity-all", "--schematic-parity", "--refill-zones", "-o", str(rpt), str(pcb))
        v = _violations(rpt)
    if categories is not None:
        v = Counter({k: n for k, n in v.items() if k in categories})
    tolerated = TOLERATED_DRC | (set() if _routed(pcb) else TOLERATED_UNROUTED)
    bad = {k: n for k, n in v.items() if k not in tolerated}
    ok_part = {k: n for k, n in v.items() if k in tolerated}
    print(f"  {board:9} DRC: {sum(bad.values())} errors {bad or ''} (tolerated: {ok_part})")
    return not bad


NET_CLASS_EXPECT = [(r"/HE_", "Analog"), (r"/ADC_", "Analog"), (r"/LINK_[ABC]$", "Analog"),
                    (r"/OPA_", "Analog"), (r"/MUX_[ABC]$", "Analog"), (r"/ENC$", "Analog"), (r"/USB_", "USB"),
                    (r"/\+5V_LINK$", "Power"), (r"^(GND|VBUS|\+)", "Power")]


def net_classes(board: str, pcb: Path) -> bool:
    """Net-class patterns in the .kicad_pro must actually match (KiCad prefixes label nets with '/')."""
    import pcbnew

    wrong = []
    for name, net in pcbnew.LoadBoard(str(pcb)).GetNetsByName().items():
        name = str(name)
        for pattern, cls in NET_CLASS_EXPECT:
            if re.search(pattern, name) and net.GetNetClassName() != cls:
                wrong.append(f"{name}={net.GetNetClassName()}")
                break
    print(f"  {board:9} net classes: {'ok' if not wrong else 'WRONG ' + ', '.join(sorted(wrong)[:6])}")
    return not wrong


def intent(board: str, sch: Path) -> bool:
    """Does the schematic still say what circuits.py says? (Informational once hand-edited.)"""
    c = circuits.BOARDS[board]()
    nl = Netlist.load(sch)
    got = {frozenset(n) for net, pins in nl.net_pins.items() if not net.startswith("unconnected-")
           for n in [[(r, p) for r, p, _ in pins]]}
    want = {frozenset(v) for v in c.nets().values()}
    same = got == want
    print(f"  {board:9} netlist {'matches' if same else 'DIFFERS from'} circuits.py "
          f"({len(want)} nets{'' if same else f'; {len(want - got)} missing, {len(got - want)} extra'})")
    return same


PULLS = ("R11", "R12", "R13")        # hold the remote ADC inputs at a rail with the cable out
SPARE_PULLS = ("R14", "R15", "R16")  # to the other rail: never both sets


def sensor_choice() -> bool:
    """The schematics' sensors must be circuits.SENSOR, which the firmware's
    invert_adc comes from, and just one set of cable-unplugged pulls fitted."""
    problems = []
    for board in ("main", "satellite"):
        c = circuits.BOARDS[board]()
        nl = Netlist.load(KICAD / board / f"{c.name}.kicad_sch")
        mpns = {p["mpn"] or p["value"] for r, p in nl.parts.items() if r.startswith("HE") and r[2:].isdigit()}
        if mpns != {circuits.SENSOR.mpn}:
            problems.append(f"{board} sensors are {sorted(mpns)}, circuits.SENSOR is {circuits.SENSOR.mpn}")
        if board == "main":
            fitted = {r for r in PULLS + SPARE_PULLS if not nl.parts[r]["dnp"]}
            if fitted != set(PULLS):
                problems.append(f"main fits {sorted(fitted)} as cable-unplugged pulls, not {list(PULLS)}")
    print(f"  sensors: {'all ' + circuits.SENSOR.mpn + ', pulls fitted' if not problems else 'MISMATCH ' + '; '.join(problems)}"
          + ("" if not problems else " (run generate.py --force schematics)"))
    return not problems


def firmware_config() -> bool:
    from . import qmk

    ok = True
    ws = firmware.wirings()
    for path, text in qmk.generate(ws[qmk.MODULE]).items():
        same = path.exists() and path.read_text() == text
        ok &= same
        print(f"  qmk/{path.name} {'up to date' if same else 'STALE - run generate.py firmware'}")
    for module, fresh in firmware.generate(ws).items():
        path = firmware.out_path(module)
        on_disk = json.loads(path.read_text()) if path.exists() else None
        same = fresh == on_disk
        ok &= same
        print(f"  {path.parent.name}/keyboard.json {'up to date' if same else 'STALE - run generate.py firmware'}")
        libhmk = os.environ.get("LIBHMK")
        if not libhmk:
            _skip(f"{path.parent.name}/keyboard.json libhmk schema", "set LIBHMK to a libhmk checkout")
        else:
            sys.path.insert(0, str(Path(libhmk) / "scripts" / "schema"))
            from keyboard import Keyboard  # type: ignore

            Keyboard.model_validate(fresh)
            # Without detachable.patch the schema has no `detachable` and silently drops it.
            from keyboard import KeyboardAnalog  # type: ignore

            patched = ("detachable" not in fresh or "detachable" in Keyboard.model_fields) and \
                      ("sample_cycles" not in fresh["analog"] or "sample_cycles" in KeyboardAnalog.model_fields)
            ok &= patched
            print(f"  {path.parent.name}/keyboard.json validates against libhmk's schema"
                  + ("" if patched else " but LIBHMK lacks firmware/libhmk/detachable.patch"))
    return ok


def _host_test(name: str, script: Path, env: dict | None = None) -> bool:
    import shutil

    if not shutil.which("cc"):
        return _skip(f"{name} host test", "no C compiler")
    r = subprocess.run(["sh", str(script)], capture_output=True, text=True, env=env)
    lines = r.stdout.strip().splitlines()
    print(f"  {name} host test: {lines[-1] if lines else r.stderr.strip()[-200:]}")
    if r.returncode:
        print("    " + "\n    ".join(l for l in lines if l.startswith("FAIL")))
    return r.returncode == 0


def qmk_host_test() -> bool:
    """Run the QMK hall-effect matrix against simulated sensors (needs a host C compiler)."""
    return _host_test("qmk", HARDWARE.parent / "firmware" / "qmk" / "tests" / "run.sh")


def libhmk_host_test() -> bool:
    """Run libhmk's matrix with detachable.patch against a simulated cable (needs LIBHMK and a C compiler)."""
    if not os.environ.get("LIBHMK"):
        return _skip("libhmk host test", "set LIBHMK to a libhmk checkout")
    return _host_test("libhmk", HARDWARE.parent / "firmware" / "libhmk" / "tests" / "run.sh", dict(os.environ))


def module_connector(module: str) -> bool:
    """Every castellated module pad must sit on the main-board landing pad with the same net.

    Both boards are drawn in the main PCB's coordinates. A castellated pad's
    position is its hole, on the module edge; the landing pad is centred on that
    edge, so the two positions must coincide.
    """
    import pcbnew

    def pads(pcb: Path, ref: str) -> dict[str, tuple[float, float, str]]:
        board = pcbnew.LoadBoard(str(pcb))
        fp = next(f for f in board.GetFootprints() if f.GetReference() == ref)
        return {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y), p.GetNetname())
                for p in fp.Pads()}

    carrier = pads(KICAD / "main" / "vgacorne-main.kicad_pcb", "J4")
    mod = pads(KICAD / module / f"vgacorne-{module.replace('_', '-')}.kicad_pcb", "J1")
    bad = [f"main J4 pad {n} has no module pad" for n in sorted(set(carrier) - set(mod))]
    for n, (x, y, net) in mod.items():
        cx, cy, cnet = carrier.get(n, (1e9, 1e9, None))
        if abs(x - cx) > 0.05 or abs(y - cy) > 0.05 or cnet != net:
            bad.append(f"pad {n}: module {net} at ({x:.2f}, {y:.2f}) / main {cnet} at ({cx:.2f}, {cy:.2f})")
    print(f"  {module:11} edge pads vs main J4: {'all %d pads match' % len(mod) if not bad else 'MISMATCH ' + '; '.join(bad[:3])}")
    return not bad


def cirque_adapter() -> bool:
    """The round Cirque's cable adapter, from where things lie on the two boards and on
    Cirque's drawing: which conductor meets which pin, and which sides the cables are bare on.

    Neither cable is twisted, so a conductor keeps its place across the cable. J5, J1
    and J2 take the bare side down, and the pad's own connector takes it towards the pad's rim.
    """
    import pcbnew
    from . import geometry as geo
    from .trackpad import CIRQUE_ADAPTER as ADAPTER, FFC_MOUTH, PADS

    def pins(pcb: Path, ref: str) -> tuple[dict, tuple[float, float], bool]:
        """{number: (x, y, signal)}, the direction the mouth faces, and whether it's on top."""
        fp = next(f for f in pcbnew.LoadBoard(str(pcb)).GetFootprints() if f.GetReference() == ref)
        turn = fp.GetOrientation().AsRadians()  # at 0 the mouth faces +y
        out = {}
        for p in fp.Pads():
            net = p.GetNetname().removeprefix("/").replace("TP_", "I2C_")
            if p.GetNumber() != "MP":
                out[p.GetNumber()] = (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y),
                                      "" if net.startswith("unconnected-") else net)
        return out, (round(math.sin(turn)), round(math.cos(turn))), fp.GetLayer() == pcbnew.F_Cu

    bad = []
    adapter = KICAD / "cirque_adapter" / "vgacorne-cirque-adapter.kicad_pcb"
    j5, out5, top5 = pins(KICAD / "main" / "vgacorne-main.kicad_pcb", "J5")
    j1, out1, top1 = pins(adapter, "J1")
    j2, out2, top2 = pins(adapter, "J2")
    if (out5, out1, out2) != ((0, 1), (0, -1), (1, 0)) or not (top5 and top1 and top2):
        bad.append("a connector is turned the wrong way")
    # J5 to J1: straight across, so the same x.
    for n, (x, _, sig) in j5.items():
        there = next((s for a, _, s in j1.values() if abs(a - x) < 0.1), None)
        if there is None or (there or "I2C_NRST") != sig:
            bad.append(f"J5 pin {n} ({sig}) meets {there or 'nothing'}")
    if ADAPTER.j1_cable[1] != "same side":  # both face up, and the cable only bends
        bad.append("J5's cable must be bare on the same side at both ends")
    reach = abs(next(iter(j1.values()))[1] - next(iter(j5.values()))[1]) - 2 * (FFC_MOUTH + 1.6)
    if not 6.5 <= ADAPTER.j1_cable[0] - reach <= 10.0:  # 3 to 4 mm goes into each connector, and it drops 3.5 mm
        bad.append(f"J5's cable has {reach:.1f} mm to cross: {ADAPTER.j1_cable[0]} mm is the wrong length")
    # The pad's connector, right way up on the real (right) half: at the pad's left
    # edge, pin 1 at the front, 0.5 mm apart.
    c = PADS["cirque40"].outline(geo.MAIN_SIDE).centroid
    px, py = c.x - ADAPTER.pad_j[0], c.y + ADAPTER.pad_j[1]
    for n, what in ADAPTER.pad_j_pins.items():
        y = py + (6.5 - int(n)) * 0.5
        there = next((s for _, b, s in j2.values() if abs(b - y) < 0.1), None)
        want = ADAPTER.nets.get(what, "")
        if there != want:
            bad.append(f"the pad's pin {n} ({what}) meets {there or 'nothing'}")
    # Down out of the pad with the bare side to the left, then to J2: to the left turns it up, J2 wants it down.
    side = "opposite sides" if next(iter(j2.values()))[0] < px else "same side"
    if ADAPTER.j2_cable[1] != side:
        bad.append(f"the pad's cable must be bare on {side}")
    print("  Cirque adapter: " + ("both cables meet the right pins" if not bad else "WRONG " + "; ".join(bad[:4])))
    return not bad


def bay_modules() -> bool:
    """The clip-in modules' boards: every signal from J5 to the part that uses it, by
    where things lie on the boards, and the boards against the plastic round them."""
    import pcbnew
    from shapely.geometry import Point, Polygon
    from . import modules as mod
    from .customlib import PMW3610_PINS

    def load(board: str):
        pcb = pcbnew.LoadBoard(str(KICAD / board / f"vgacorne-{board.replace('_', '-')}.kicad_pcb"))
        return pcb, {f.GetReference(): f for f in pcb.GetFootprints()}

    def mm(p) -> tuple[float, float]:
        return pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)

    def pads(fp) -> dict:
        """{number: (x, y, signal)}. TP_ is the main PCB's side of the bus's series
        resistors, _MOD what the dock's fuse lets through."""
        return {p.GetNumber(): (*mm(p.GetPosition()), p.GetNetname().removeprefix("/").replace("TP_", "I2C_").replace("_MOD", ""))
                for p in fp.Pads() if p.GetNumber() not in ("", "MP")}

    def mouth(fp) -> tuple[int, int]:
        turn = fp.GetOrientation().AsRadians()  # at 0 it faces +y
        return round(math.sin(turn)), round(math.cos(turn))

    bad = []
    main, dock, cont, ball = load("main")[1], load("bay_dock"), load("bay_contacts"), load("bay_ball")
    j5 = pads(main["J5"])
    # Both cables run straight, so a conductor keeps its x. J5 is wired like the TPS65's
    # own connector, which lies right over it with the same mouth: the fold of its usual
    # cable keeps the x too. So J5 stands in for the pad as well.
    for fp, what in ((dock[1]["J1"], "the dock's J1"), (cont[1]["J2"], "the contact board's J2")):
        there = pads(fp)
        for n, (x, _, sig) in j5.items():
            got = next((s for a, _, s in there.values() if abs(a - x) < 0.1), "nothing")
            if got != sig:
                bad.append(f"{sig} meets {got} at {what}")
        if (mouth(main["J5"]), mouth(fp)) != ((0, 1), (0, -1)) or fp.GetLayer() != pcbnew.F_Cu:
            bad.append(f"{what} is turned the wrong way")
    if (mod.DOCK.j1_cable[1], mod.BOARD.pad_cable[1]) != ("same side", "opposite sides"):
        bad.append("a cable is bare on the wrong side")  # J1 faces up like J5; the pad's connector faces down
    # Spring pins under their pads, supply last: a module comes down from the outer side
    p1 = pads(cont[1]["P1"])
    if cont[1]["P1"].GetLayer() != pcbnew.B_Cu or any(dock[1][f"P{n}"].GetLayer() != pcbnew.F_Cu for n in p1):
        bad.append("pins and pads don't face each other")
    for n, (x, y, sig) in p1.items():
        a, b, got = pads(dock[1][f"P{n}"])["1"]
        if math.dist((a, b), (x, y)) > 0.05 or got != sig:
            bad.append(f"pin {n} ({got}) isn't under the pad for {sig}")
    order = [s for _, _, s in sorted(p1.values(), key=lambda p: math.dist(p[:2], mod.place_point(-60, p1["1"][1])))]
    if order[0] != "GND" or order[-1] != "+3V3":
        bad.append("ground must touch first and the supply last")
    # The JST-SH cable goes pin to pin; one made crossed over must not short the supply
    j3, j1 = ({n: s for n, (_, _, s) in pads(fp).items()} for fp in (cont[1]["J3"], ball[1]["J1"]))
    if j3 != j1:
        bad.append("the sensor board's cable: J3 and J1 differ")
    if any({s, j1[str(7 - int(n))]} == {"GND", "+3V3"} for n, s in j3.items()):
        bad.append("a crossed cable to the sensor board would short the supply")
    u1 = pads(ball[1]["U1"])
    names = {name: u1[str(n)][2] for n, name, _ in PMW3610_PINS}
    for name, sig in (("SCLK", "I2C_SCL"), ("SDIO", "I2C_SDA"), ("NCS", "I2C_RDY"), ("GND", "GND"), ("VDD", "+1V8"), ("VDDIO", "+3V0")):
        if names[name] != sig:
            bad.append(f"the sensor's {name} is on {names[name] or 'nothing'}")
    # The boards are drawn once: do they still match modules.py, which the plastic is made from?
    def outline(pcb) -> Polygon:
        s = pcbnew.SHAPE_POLY_SET()
        pcb.GetBoardPolygonOutlines(s, False)
        o = s.Outline(0)
        return Polygon([mm(o.CPoint(i)) for i in range(o.PointCount())])

    def at(what: str, fp, x: float, y: float) -> None:
        if math.dist(mm(fp.GetPosition()), (x, y)) > 0.05:
            bad.append(f"{what} isn't where modules.py has it")
    for what, (pcb, _), want in (("dock", dock, mod.DOCK), ("contact board", cont, mod.BOARD)):
        if outline(pcb).symmetric_difference(mod.place(want.outline())).area > 0.5:
            bad.append(f"the {what}'s outline differs from modules.py")
    at("the dock's J1", dock[1]["J1"], *mod.place_point(*mod.DOCK.j1))
    for ref, spot in (("J2", mod.BOARD.j2), ("J3", mod.BOARD.j3), *zip(("H1", "H2"), mod.BOARD.holes)):
        at(f"the contact board's {ref}", cont[1][ref], *mod.place_point(*spot))
    t = mod.BALL
    ox, oy = mm(ball[1]["U1"].GetPosition())  # its own origin is the optical centre
    x0, y0, x1, y1 = outline(ball[0]).bounds
    if any(abs(p - q) > 0.05 for p, q in zip((x0 - ox, x1 - ox, oy - y1, oy - y0), (*t.along, *t.across))):
        bad.append("the sensor board's outline differs from modules.py")
    for ref, u in zip(("H1", "H2"), t.holes):
        at(f"the sensor board's {ref}", ball[1][ref], ox + u, oy)
    front = u1["1"][0] - ox  # pin 1 end of the row, by the lens hole's long side
    if not (u1["8"][0] > u1["1"][0] and u1["1"][1] > oy) or abs(front + 3.18) > 0.05:
        bad.append("the sensor is turned the wrong way")
    if not Point(ox, oy).buffer(3).within(Polygon(outline(ball[0]).exterior)):
        bad.append("the sensor hangs over its board's edge")
    print("  modules' boards: " + ("pins, pads and cables meet, and they match the printed parts" if not bad
                                   else "WRONG " + "; ".join(bad[:4])))
    return not bad


def display_board() -> bool:
    """The display's board, from where things lie on the two boards and on the makers'
    drawings: every signal from J5 round the cable's turn to the display's pin, and the
    board against the case that was cut for it and the metal it lies on."""
    import pcbnew
    from shapely.geometry import LineString, Polygon
    from .display import DISPLAY, NICE_VIEW, OLED, PIN_NAMES
    from .mechanical import COMPACT, display_rest

    def load(board: str):
        pcb = pcbnew.LoadBoard(str(KICAD / board / f"vgacorne-{board}.kicad_pcb"))
        return pcb, {f.GetReference(): f for f in pcb.GetFootprints()}

    def mm(p) -> tuple[float, float]:
        return pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)

    def pads(fp) -> dict:
        """{number: (x, y, signal)}. TP_ is the main PCB's side of the bus's series resistors."""
        return {p.GetNumber(): (*mm(p.GetPosition()), p.GetNetname().removeprefix("/").replace("TP_", "I2C_"))
                for p in fp.Pads() if p.GetNumber() not in ("", "MP")}

    bad = []
    j5 = load("main")[1]["J5"]
    pcb, fps = load("display")
    j1, j2 = fps["J1"], fps["J2"]
    # One above the other, both on top with the mouth to the front: a conductor keeps its
    # x round the turn. The turn puts the cable's other side down, where J1 has its contacts.
    if any(fp.GetLayer() != pcbnew.F_Cu or round(math.cos(fp.GetOrientation().AsRadians()), 3) != 1 for fp in (j5, j1)):
        bad.append("J5 and J1 don't face the same way")
    if DISPLAY.cable[1] != "opposite sides":
        bad.append("the cable must be bare on opposite sides")
    for n, (x, y, sig) in pads(j5).items():
        a, b, got = min(pads(j1).values(), key=lambda p: abs(p[0] - x))
        if abs(a - x) > 0.05 or abs(b - y) > 0.05 or (got != sig and not (sig == "I2C_NRST" and got.startswith("unconnected-"))):
            bad.append(f"J5 pin {n} ({sig}) meets {got}")
    # What each display calls the signals, and where its maker's drawing puts the pins
    is_called = {"MOSI": "I2C_SDA", "SCK": "I2C_SCL", "CS": "I2C_RDY", "SDA": "I2C_SDA", "SCL": "I2C_SCL", "VCC": "+3V3", "GND": "GND"}
    holes = list(pads(j2).values())
    for m, row in ((NICE_VIEW, 0), (OLED, 1)):
        names = PIN_NAMES[m.name]
        for i, name in enumerate(names):
            x, y = DISPLAY.x + (i - (len(names) - 1) / 2) * 2.54, DISPLAY.rows[row]
            a, b, sig = min(holes, key=lambda p: math.dist(p[:2], (x, y)))
            if math.dist((a, b), (x, y)) > 0.05 or sig != is_called[name]:
                bad.append(f"{m.name}'s {name} meets {sig}")
    r1 = {p[2] for p in pads(fps["R1"]).values()}
    if r1 != {"I2C_RDY", "GND"} or fps["R1"].GetValue() != "4.7k":
        bad.append("R1 must hold RDY low: the firmware looks for it")
    # The board as cut, and its screws, are the case's
    shape = pcbnew.SHAPE_POLY_SET()
    pcb.GetBoardPolygonOutlines(shape, False)
    o = shape.Outline(0)
    cut = Polygon([mm(o.CPoint(i)) for i in range(o.PointCount())])
    if cut.symmetric_difference(DISPLAY.outline()).area > 0.5 or shape.OutlineCount() != 1:
        bad.append("the board's outline isn't display.py's")
    if any(math.dist(mm(fps[ref].GetPosition()), xy) > 0.02 for ref, xy in zip(("H1", "H2"), DISPLAY.holes)):
        bad.append("the screws' holes aren't over the tray's threads")
    # The solder mask alone doesn't insulate it from the tray's bare metal
    metal = display_rest(COMPACT)
    for t in pcb.GetTracks():
        via = t.Type() == pcbnew.PCB_VIA_T
        if t.GetNetname() != "GND" and (via or t.GetLayer() == pcbnew.B_Cu):
            width = pcbnew.ToMM(t.GetWidth(pcbnew.B_Cu) if via else t.GetWidth())
            if (LineString([mm(t.GetStart()), mm(t.GetEnd())]).distance(metal) - width / 2) < 0.3:
                bad.append(f"{t.GetNetname()} runs under the board where it lies on the tray")
    print("  display board: " + ("J5 to every pin of either display, fits the case" if not bad else "WRONG " + "; ".join(bad[:4])))
    return not bad


def corner_display_board() -> bool:
    """The board behind the trackpad (corner.py), from where things lie on the two boards and on
    the maker's drawing: every wire of the lead from the F446's own pins on, every conductor of the
    panel's tail as it turns under the board, what the chip needs round it, and the board against the case."""
    import pcbnew
    from shapely.geometry import LineString, Polygon, box
    from .corner import CORNER, LEAD
    from .mechanical import display_rest

    def load(board: str):
        pcb = pcbnew.LoadBoard(str(KICAD / board / f"vgacorne-{board.replace('_', '-')}.kicad_pcb"))
        return pcb, {f.GetReference(): f for f in pcb.GetFootprints()}

    def mm(p) -> tuple[float, float]:
        return pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)

    def pads(fp) -> dict:
        return {p.GetNumber(): (*mm(p.GetPosition()), p.GetNetname().removeprefix("/")) for p in fp.Pads() if p.GetNumber()}

    bad, d, panel = [], CORNER, CORNER.panel
    module = load("module_f446")[1]
    pcb, fps = load("display_corner")
    # The lead: wire n joins pad n on the module to J1's pin n
    for i, net in enumerate(LEAD):
        x, y, got = pads(module["J2"])[str(i + 1)]
        if got != net or module["J2"].GetLayer() != pcbnew.F_Cu or math.dist((x, y), d.pads()[i]) > 0.05:
            bad.append(f"the F446 module's J2 pad {i + 1} isn't {net} at {d.pads()[i]}")
        if pads(fps["J1"])[str(i + 1)][2] != net:
            bad.append(f"J1's pin {i + 1} is {pads(fps['J1'])[str(i + 1)][2]}, not {net}")
    # The tail. Seen from the front, upright, the panel's pin 1 is at the left of its lower end.
    # Lying with the tail to the left (x), its left side is at the back (small y), and the turn
    # under the board keeps every conductor's y. The turn puts the tail's back up, against the board.
    j2 = fps["J2"]
    if j2.GetLayer() != pcbnew.B_Cu:
        bad.append("J2 must hang under the board: the tail's contacts face up there")
    signals = {n: p for n, p in pads(j2).items() if n != "MP"}
    if min(p[0] for p in signals.values()) < min(p[0] for n, p in pads(j2).items()) or len(signals) != len(panel.pins):
        bad.append("J2's mouth isn't towards the tail")
    # What each of the panel's pins ends on: the F446's pins of SPI2 (RM0390: PB13 SCK, PB15 MOSI), at 3.3 V
    gpio = {"33": "PB12", "34": "PB13", "35": "PB14", "36": "PB15"}    # its data sheet's LQFP64
    mcu = {p[2]: gpio.get(n, f"the F446's pin {n}") for n, p in pads(module["U1"]).items() if p[2] in LEAD and p[2] not in ("GND", "+3V3")}
    must = {"VDD": "+3V3", "VSS": "GND", "SCLK": "PB13", "SDIN": "PB15", "CS": "PB12", "DC": "PB14"}
    net_of = {}
    for i, pin in enumerate(panel.pins):
        x, y, net = min(signals.values(), key=lambda p: abs(p[1] - d.pin(i)))
        net_of[pin] = net
        if abs(y - d.pin(i)) > 0.05:
            bad.append(f"the panel's {pin} meets no pin")
        elif mcu.get(net, net) != must.get(pin, net) or (pin not in must and net in LEAD):
            bad.append(f"the panel's {pin} meets {mcu.get(net, net)}")
    parts = {frozenset(p[2] for p in pads(fp).values()): fp.GetValue() for ref, fp in fps.items() if ref[0] in "RC"}
    for a, b, value in (("C1P", "C1N", "1u"), ("C2P", "C2N", "1u"), ("VCC", "VSS", "4.7u"), ("VCOMH", "VSS", "4.7u"),
                        ("IREF", "VSS", "560k"), ("RES", "VSS", "1u"), ("RES", "VDD", "47k"),
                        ("DC", "VSS", "4.7k"), ("CS", "VDD", "47k")):    # how the firmware finds it; quiet until it does
        if parts.get(frozenset((net_of[a], net_of[b]))) != value:
            bad.append(f"no {value} between the panel's {a} and {b}")
    # The board as cut, and its screws, are the case's
    shape = pcbnew.SHAPE_POLY_SET()
    pcb.GetBoardPolygonOutlines(shape, False)
    o = shape.Outline(0)
    cut = Polygon([mm(o.CPoint(i)) for i in range(o.PointCount())])
    if cut.symmetric_difference(d.outline()).area > 0.5 or shape.OutlineCount() != 1:
        bad.append("the board's outline isn't corner.py's")
    if any(math.dist(mm(fps[ref].GetPosition()), xy) > 0.02 for ref, xy in zip(("H1", "H2"), d.holes)):
        bad.append("the screws' holes aren't over the tray's threads")
    # Nothing but ground where it lies on bare metal, no part there either, and none in the tail's way
    metal = display_rest("right")
    for t in pcb.GetTracks():
        via = t.Type() == pcbnew.PCB_VIA_T
        if t.GetNetname() != "GND" and (via or t.GetLayer() == pcbnew.B_Cu):
            width = pcbnew.ToMM(t.GetWidth(pcbnew.B_Cu) if via else t.GetWidth())
            if (LineString([mm(t.GetStart()), mm(t.GetEnd())]).distance(metal) - width / 2) < 0.3:
                bad.append(f"{t.GetNetname()} runs under the board where it lies on the tray")
    for ref, fp in fps.items():
        if ref[0] == "H":
            continue
        q = fp.GetBoundingBox(False)
        body = box(*(pcbnew.ToMM(v) for v in (q.GetLeft(), q.GetTop(), q.GetRight(), q.GetBottom()))).buffer(-0.2).intersection(cut)
        if fp.GetLayer() != pcbnew.B_Cu:
            bad.append(f"{ref} is on top, under the panel")
        if body.intersects(metal):
            bad.append(f"{ref} sits on the tray's metal")
        if ref != "J2" and body.intersects(d.tail_room()):
            bad.append(f"{ref} is in the tail's way")
    print("  corner display board: " + ("the F446's pins to every pin of the panel's tail, fits the case" if not bad
                                          else "WRONG " + "; ".join(bad[:4])))
    return not bad


def _module_fit(name: str) -> list[str]:
    from . import module3d
    return module3d.fit(module3d.MODULES[name])


def bay_module_fit() -> bool:
    """The clip-in modules' printed parts in the case, in and out, and their STEP files up to date (needs build123d)."""
    try:
        from . import module3d
    except ImportError:
        return _skip("clip-in modules", "needs build123d")
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    # Half a minute each, side by side
    with ProcessPoolExecutor(min(3, os.cpu_count() or 1), multiprocessing.get_context("spawn")) as pool:
        fits = [pool.submit(_module_fit, name) for name in module3d.MODULES]
        problems = module3d.check() + [p for f in fits for p in f.result()]
    for p in problems:
        print(f"  clip-in modules: {p}")
    if not problems:
        print(f"  clip-in modules: {len(module3d.MODULES)} go in, hold and come out, STEP files up to date")
    return not problems


def _case(name: str) -> list[str]:
    from . import case3d
    return case3d.check((name,))


def case_fit() -> bool:
    """The 3D case against what goes inside it, and its STEP files up to date (needs build123d)."""
    try:
        from . import case3d  # noqa: F401
    except ImportError:
        return _skip("3D case", "needs build123d")
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    from . import mechanical

    # Half a minute each, side by side
    with ProcessPoolExecutor(min(3, os.cpu_count() or 1), multiprocessing.get_context("spawn")) as pool:
        problems = [p for found in pool.map(_case, mechanical.CASES) for p in found]
    for p in problems:
        print(f"  3D case: {p}")
    if not problems:
        print(f"  3D case: {', '.join(mechanical.CASES)}: fit, STEP files up to date")
    return not problems


def desk_parts() -> bool:
    """The printable tent wedges, palm rests and trackpad plates, and their STEP files up to date (needs build123d)."""
    try:
        from . import padplate, palm, tent
    except ImportError:
        return _skip("printed parts", "needs build123d")
    problems = tent.check() + palm.check() + padplate.check()
    for p in problems:
        print(f"  printed parts: {p}")
    if not problems:
        print("  tent wedges, palm rests, trackpad plates: sound, everything fits, STEP files up to date")
    return not problems


def run_all() -> bool:
    ok = True
    for board in circuits.BOARDS:
        c = circuits.BOARDS[board]()
        sch = KICAD / board / f"{c.name}.kicad_sch"
        pcb = sch.with_suffix(".kicad_pcb")
        ok &= erc(board, sch)
        ok &= drc(board, pcb)
        ok &= net_classes(board, pcb)
        intent(board, sch)
    ok &= sensor_choice()
    for module in firmware.MODULES:
        ok &= module_connector(module)
    ok &= cirque_adapter()
    ok &= bay_modules()
    ok &= display_board()
    ok &= corner_display_board()
    ok &= firmware_config()
    ok &= qmk_host_test()
    ok &= libhmk_host_test()
    ok &= case_fit()
    ok &= desk_parts()
    ok &= bay_module_fit()
    skipped = f" ({len(SKIPPED)} skipped: {', '.join(SKIPPED)})" if SKIPPED else ""
    print(("  PASS" if ok else "  FAIL") + skipped)
    return ok
