# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Rough, Medium, Fine: how small the cells of the stock model are in
Verify, Play and the stock a setup leaves (CAM > Next setup).

A level has its number of cells on the longest edge of the stock. On a
part of 100 mm Medium's 250 make cells of 0.4 mm; on a plate 998 x 153 x 25
they are 4 mm, half a cutter wide (user, 2026-12-22: the size by what the
part needs). So where the cells come out larger than the level's
size in mm there are more of them: down to that size, or to as many rays
(stocklab: 3 x across²) as the stock model of a cube of across cells on
each edge has, so the time and the memory stay those of a compact part.

Plain Python, no FreeCAD.
"""

from typing import NamedTuple

from avangardecam.model import material_left


class Level(NamedTuple):
    name: str
    number: int  # cells on the longest edge at least; the level is kept as this (preferences, files)
    cell_mm: float  # cells no larger than this, as far as across allows
    across: int  # and no more rays than a cube of this many cells


ROUGH = Level("Rough", 150, 1.0, 150)
MEDIUM = Level("Medium", 250, 0.5, 250)
# 350: at 500 the plate above took 3 million triangles
FINE = Level("Fine", 500, 0.25, 350)
LEVELS = (ROUGH, MEDIUM, FINE)


def cells(stock, number):
    """The cells on the longest edge of a stock (model.stock.Bounds) at the
    level with this number; another number: itself."""
    level = next((v for v in LEVELS if v.number == number), None)
    if level is None:
        return int(number)
    wanted = int(-(-longest(stock) // level.cell_mm))
    return max(level.number, min(wanted, material_left.cells(stock, level.across)))


def cell_mm(stock, number):
    """The size of those cells."""
    return longest(stock) / cells(stock, number)


def longest(stock):
    return max(float(high) - float(low) for low, high in zip(stock[:3], stock[3:]))
