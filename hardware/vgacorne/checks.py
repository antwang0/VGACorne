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


def case_fit() -> bool:
    """The 3D case against what goes inside it, and its STEP files up to date (needs build123d)."""
    try:
        from . import case3d
    except ImportError:
        return _skip("3D case", "needs build123d")
    problems = case3d.check()
    for p in problems:
        print(f"  3D case: {p}")
    if not problems:
        print("  3D case: fits, STEP files up to date")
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
    ok &= firmware_config()
    ok &= qmk_host_test()
    ok &= libhmk_host_test()
    ok &= case_fit()
    ok &= desk_parts()
    skipped = f" ({len(SKIPPED)} skipped: {', '.join(SKIPPED)})" if SKIPPED else ""
    print(("  PASS" if ok else "  FAIL") + skipped)
    return ok
