#!/usr/bin/env python3
"""VGACorne generator.

    generate.py [--force] [lib|schematics|pcbs|firmware|mechanical|case|bom|fab|check|all ...]

Schematics and PCBs are *scaffolding*: once you start editing them in KiCad
they are the source of truth, so they are only (re)written with --force. A
routed PCB is never rebuilt: ``pcbs`` only copies each part's value, fields
and DNP flag onto it from circuits.py, layout untouched, and refuses while the
schematic itself is out of date. So a part change such as a sensor swap is

    generate.py --force schematics && generate.py pcbs firmware bom fab check

``fab`` runs DRC with schematic parity on each board first and writes nothing
if a board fails it.
Firmware config and mechanical outputs are always regenerated -- the libhmk
mux matrix is read back from the schematics, so it follows any channel swaps
you make in KiCad.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from vgacorne import circuits, customlib, project, schematic  # noqa: E402

KICAD_DIR = HERE / "kicad"


def board_dir(board: str) -> Path:
    return KICAD_DIR / board


def paths(board: str) -> tuple[Path, Path, str]:
    c = circuits.BOARDS[board]()
    d = board_dir(board)
    return d / f"{c.name}.kicad_sch", d / f"{c.name}.kicad_pcb", c.name


def _guard(path: Path, force: bool) -> bool:
    if path.exists() and not force:
        print(f"  skip {path.relative_to(HERE)} (exists; use --force to overwrite)")
        return False
    return True


def do_lib(_force: bool) -> None:
    customlib.build()
    print("  wrote lib/vgacorne.kicad_sym, lib/vgacorne.pretty")


def do_schematics(force: bool) -> None:
    for board, fn in circuits.BOARDS.items():
        c = fn()
        sch, _, name = paths(board)
        project.write_project(sch.parent, name)
        if _guard(sch, force):
            schematic.write(c, sch)
            print(f"  wrote {sch.relative_to(HERE)} ({len(c.parts)} parts)")


def _routed(path: Path) -> bool:
    """Does the board have tracks (top-level segments, arcs or vias)?"""
    import re
    return path.exists() and re.search(r"^\t\((segment|arc|via)\b", path.read_text(), re.M) is not None


def _sync_one(board: str) -> None:
    """Child process: sync one routed board's fields (pcbnew wants a fresh process per board)."""
    import os
    from vgacorne import pcb

    _, path, name = paths(board)
    try:
        changed = pcb.sync_fields(circuits.BOARDS[board](), path)
        if changed:
            project.write_project(path.parent, name)  # Save() may have rewritten it
        for line in changed:
            print(f"    {line}")
        print(f"  synced {path.relative_to(HERE)}: {len(changed) or 'no'} changes (layout untouched)", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"  {path.relative_to(HERE)}: {e}", flush=True)
        os._exit(1)
    os._exit(0)


def _schematic_stale(board: str) -> list[str]:
    """Parts whose value, MPN or DNP in the schematic differ from circuits.py."""
    from vgacorne.firmware import Netlist

    sch, _, _ = paths(board)
    nl = Netlist.load(sch)
    out = []
    for part in circuits.BOARDS[board]().parts:
        got = nl.parts.get(part.ref)
        if got is None:
            out.append(f"{part.ref} missing")
        elif (got["value"], got["mpn"] or None, got["dnp"]) != (part.value, part.fields.get("MPN"), bool(part.dnp)):
            out.append(f"{part.ref} {got['value']}")
    return out


def do_pcbs(force: bool) -> None:
    import subprocess
    from vgacorne import pcb

    for board, fn in circuits.BOARDS.items():
        c = fn()
        _, path, name = paths(board)
        if _routed(path):
            # Routed: never rebuilt. Values, fields and DNP still follow circuits.py,
            # through the schematic: the BOM and the fab files are made from it.
            stale = _schematic_stale(board)
            if stale:
                sys.exit(f"  {board}: the schematic is out of date with circuits.py "
                         f"({', '.join(stale[:4])}{' ...' if len(stale) > 4 else ''}): "
                         "run generate.py --force schematics first")
            subprocess.run([sys.executable, __file__, "--sync-one", board], check=True)
            continue
        if not _guard(path, force):
            continue
        b = pcb.BUILDERS[board](c, path)
        b.save(path)
        project.write_project(path.parent, name)  # NewBoard() may have written a default one
        print(f"  wrote {path.relative_to(HERE)}")


def do_firmware(_force: bool) -> None:
    from vgacorne import firmware

    for out in firmware.write():
        print(f"  wrote {out.relative_to(HERE.parent)}")


def do_mechanical(_force: bool) -> None:
    from vgacorne import mechanical

    for p in mechanical.write_all():
        print(f"  wrote {p.relative_to(HERE)}")


def do_case(_force: bool) -> None:
    try:
        from vgacorne import case3d, module3d, padplate, palm, tent
    except ImportError:
        print("  skip: needs build123d (see README)")
        return
    from vgacorne import mechanical

    problems = []
    for write in (lambda out: case3d.write("left", out), lambda out: case3d.write("right", out),
                  lambda out: case3d.write(mechanical.COMPACT, out),
                  tent.write, palm.write, padplate.write, module3d.write):
        written, fit = write(mechanical.OUT)
        problems += fit
        for p in written:
            print(f"  wrote {p.relative_to(HERE)}")
    for p in problems:
        print(f"  FIT: {p}")
    if problems:
        sys.exit(1)


def do_bom(_force: bool) -> None:
    import subprocess

    out = HERE / "bom"
    out.mkdir(exist_ok=True)
    for board in circuits.BOARDS:
        sch, _, name = paths(board)
        dest = out / f"{name}.csv"
        subprocess.run(["kicad-cli", "sch", "export", "bom", "-o", str(dest),
                        "--fields", "Reference,Value,Tolerance,Footprint,MPN,${QUANTITY},${DNP}",
                        "--labels", "Refs,Value,Tolerance,Footprint,MPN,Qty,DNP",
                        "--group-by", "Value,Tolerance,Footprint,MPN,${DNP}", str(sch)],
                       check=True, capture_output=True)
        print(f"  wrote {dest.relative_to(HERE)}")


def do_fab(_force: bool) -> None:
    from vgacorne import checks, fab

    # The BOM comes from the schematic and the placements from the board: never
    # ship a pair that disagree, or a board that fails DRC.
    failed = [board for board in circuits.BOARDS if not checks.drc(board, paths(board)[1])]
    if failed:
        sys.exit(f"  fab: DRC or schematic parity fails on {', '.join(failed)}; nothing written")
    for board in circuits.BOARDS:
        sch, pcb_path, name = paths(board)
        out = HERE / "fab" / name
        panel = fab.PANELS.get(board)
        unplaced = fab.write(sch, pcb_path, out, panel)
        print(f"  wrote {out.relative_to(HERE)}/" + (" (panel of {}x{})".format(*panel) if panel else "")
              + (f" (no LCSC number: {', '.join(unplaced)})" if unplaced else ""))
    for side in ("left", "right"):  # the FR4 plates: an outline, nothing to assemble
        plate = HERE / "mechanical" / f"plate-{side}" / f"vgacorne-plate-{side}.kicad_pcb"
        out = HERE / "fab" / plate.stem
        out.mkdir(parents=True, exist_ok=True)
        fab.gerbers(plate, out / f"{plate.stem}-gerbers.zip")
        print(f"  wrote {out.relative_to(HERE)}/ (FR4 plate: order it 1.6 mm thick)")


def do_check(_force: bool) -> None:
    from vgacorne import checks

    ok = checks.run_all()
    if not ok:
        sys.exit(1)


STEPS = {"lib": do_lib, "schematics": do_schematics, "pcbs": do_pcbs, "firmware": do_firmware,
         "mechanical": do_mechanical, "case": do_case, "bom": do_bom, "fab": do_fab, "check": do_check}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("steps", nargs="*", default=["all"], choices=[*STEPS, "all"])
    ap.add_argument("--force", action="store_true", help="overwrite existing schematics/PCBs")
    ap.add_argument("--sync-one", metavar="BOARD", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.sync_one:
        _sync_one(args.sync_one)
    steps = list(STEPS) if "all" in args.steps else args.steps
    for s in steps:
        print(f"[{s}]", flush=True)
        STEPS[s](args.force)


if __name__ == "__main__":
    main()
