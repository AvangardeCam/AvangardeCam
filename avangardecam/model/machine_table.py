# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The machine's table under a setup's fixture (stage 1 of
docs/machine-plan-pl.md, user 2026-12-14).

A machine has one point it counts from: its zero (REF), the coordinates
of its preset table. Its table is known there by one datum, the middle of
the table's top in REF (the axes standing at zero), measured once on the
machine. For now the table is laid under the fixture: its top under the
vises' beds, its middle under the middle of the fixture. The preset, the
setup's zero in REF, follows from that (preset); later stages put the
fixture on the table instead (the table first, the vise on it, the part
in the vise).

The setup's axes are taken as the machine's (a 3-axis setup, the zero
point not turned about Z).

The T-slots run along the table (X), the middle one in the table's axis,
the others every slot_pitch_mm from it; what is left at the long edges is
wider than the lands between the slots. A slot is drawn as its neck only
(slot_width_mm wide, slot_depth_mm deep), without the wider foot of the T.

Plain Python, no FreeCAD: boxes are model.stock.Bounds.
"""

from dataclasses import dataclass
from typing import NamedTuple, Optional, Tuple

from avangardecam.model.stock import Bounds


@dataclass(frozen=True)
class Table:
    length_mm: float  # along X
    width_mm: float  # along Y
    slot_width_mm: float
    slot_count: int
    slot_pitch_mm: float  # between the middles of two slots
    slot_depth_mm: float = 30.0  # drawn
    thickness_mm: float = 80.0  # drawn

    def slots(self):
        """The middles of the slots across the table (Y), from its middle."""
        first = -(self.slot_count - 1) / 2.0 * self.slot_pitch_mm
        return tuple(first + i * self.slot_pitch_mm for i in range(self.slot_count))

    def lands(self):
        """The flat strips of the top between the slots and at the edges:
        (from, to) across the table, from its middle."""
        edges = [-self.width_mm / 2.0]
        for middle in self.slots():
            edges += [middle - self.slot_width_mm / 2.0, middle + self.slot_width_mm / 2.0]
        edges.append(self.width_mm / 2.0)
        return tuple((edges[i], edges[i + 1]) for i in range(0, len(edges), 2))


@dataclass(frozen=True)
class Machine:
    key: str  # its postprocessor's (post.machines)
    name: str
    table: Table
    table_ref: Tuple[float, float, float]  # the middle of the table's top in REF
    # how far the spindle nose goes in REF: (X, Y, Z) each (lowest, highest);
    # for the collision stages, not used yet
    travels: Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]


# measured on a Bridgeport V1000 with a TNC 620 (user 2026-12-14): at the
# travels' corner (X least, Y and Z most) REF X -2, Y +2; the nose at Z most
# is REF Z +502.00 (a tool 139.35 long touched at +362.65); the table's top,
# probed, REF Z -211.046 (nose to table 713 / 103 mm, the maker says 710 / 100);
# the table's left end 93.5 mm left of the spindle at X -2, so its middle is
# at X -2 - 93.5 + 600; the table in the middle of the Y travel. The maker:
# table 1200 x 600, T-slots 18 x 5 x 100, travels 1020 x 610 x 610.
BRIDGEPORT_V1000 = Machine(
    key="bridgeport_v1000",
    name="Bridgeport V1000",
    table=Table(1200.0, 600.0, 18.0, 5, 100.0),
    table_ref=(504.5, -303.0, -211.046),
    travels=((-2.0, 1018.0), (-608.0, 2.0), (-108.0, 502.0)),
)
MACHINES = (BRIDGEPORT_V1000,)


def find(key) -> Optional[Machine]:
    """The machine of a postprocessor (its key), None when its table is not known."""
    return next((m for m in MACHINES if m.key == key), None)


class Block(NamedTuple):
    part: str  # "land" (the top between the slots), "base" (under the slots)
    bounds: Bounds


def under(fixture_blocks):
    """Where the middle of the table's top goes under a fixture (its
    model.fixtures blocks): under the middle of the fixture's footprint, at
    the bottom of its beds. None without blocks."""
    if not fixture_blocks:
        return None
    boxes = [b.bounds for b in fixture_blocks]
    x0, x1 = min(b.x_min for b in boxes), max(b.x_max for b in boxes)
    y0, y1 = min(b.y_min for b in boxes), max(b.y_max for b in boxes)
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0, min(b.z_min for b in boxes))


def blocks(table, top):
    """The table's boxes with the middle of its top at top (x, y, z)."""
    x, y, z = top
    x0, x1 = x - table.length_mm / 2.0, x + table.length_mm / 2.0
    result = [Block("land", Bounds(x0, y + a, z - table.slot_depth_mm, x1, y + b, z)) for a, b in table.lands()]
    y0, y1 = y - table.width_mm / 2.0, y + table.width_mm / 2.0
    result.append(Block("base", Bounds(x0, y0, z - table.thickness_mm, x1, y1, z - table.slot_depth_mm)))
    return result


def preset(machine, top):
    """The setup's zero in REF (the preset to give the machine), with the
    middle of the table's top at top in the setup's coordinates."""
    return tuple(ref - here for ref, here in zip(machine.table_ref, top))
