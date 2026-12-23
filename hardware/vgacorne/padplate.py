"""The flat plates that hold a trackpad in the bay (needs build123d).

The bay in the right half's frame (trackpad.BAY) takes one 71 x 55 x 1 mm plate,
taped to its ledge and flush with the case top. What's on the plate is up to it:

- trackpad-cover: plain. A rectangular pad such as the TPS65 is glued under it.
- trackpad-<pad>-plate and -back: for a pad whose own face is the surface. It
  sits in the hole of the first, its rim taped to the second, which is taped
  under the first. The same 0.15 mm tape everywhere makes all of it flush.

All are flat, so any of them can be printed without supports or cut from sheet
(the DXFs next to them, by mechanical.py). Not from metal.
"""

from __future__ import annotations

from pathlib import Path

from build123d import Solid, extrude

from . import mechanical as mech
from .case3d import _face, sound
from .tent import check_parts, write_parts
from .trackpad import CANDIDATES, CIRQUE_ADAPTER, PADS


class Plate:
    def __init__(self, name: str, plan, thickness: float):
        self.name, self.plan, self.thickness = name, plan, thickness

    def part(self) -> Solid:
        # Not prism(): a solid that was only moved is saved as an assembly, which the
        # STEP writer numbers, so the file would depend on what else was written first.
        return extrude(_face(self.plan), amount=self.thickness, dir=(0, 0, 1)).solid()

    def problems(self, part: Solid) -> list[str]:
        out = sound(part, self.name)
        if self.plan.geom_type != "Polygon" or self.plan.buffer(-0.7).geom_type != "Polygon":
            out.append(f"{self.name}: in pieces, or too thin somewhere")
        return out


def plates() -> list[Plate]:
    return [Plate(*p) for p in mech.trackpad_plates()]


def _bay() -> list[str]:
    return [p for part in [*PADS.values(), *CANDIDATES.values(), CIRQUE_ADAPTER] for p in part.problems()]


def write(out: Path) -> tuple[list[Path], list[str]]:
    written, problems = write_parts(plates(), out / mech.PAD_PLATES)
    return written, problems + _bay()


def check() -> list[str]:
    return check_parts(plates(), mech.OUT / mech.PAD_PLATES) + _bay()
