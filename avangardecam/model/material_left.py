# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Whether a stock model has material worth a pass in an area (Adaptive).

A stock model (stocklab.Stock) is made of rays along X, Y and Z: each
stands in the middle of a cell, but knows exactly where on it the
material starts and ends. So a wall is where the tool left it, whatever
the size of the cells, along the rays across it. The question whether an
area still has material is put to those ends, not to the cells: a notch
20 x 11.5 mm full of material on a stock 998 mm long was taken for empty
at cells of 4 mm (2026-12-22), as material nearer than almost three cells
to a wall counted as the rounding of the cells.

What is thinner than WORTH_MM beside a wall is left to the finishing.

Plain Python with numpy, no FreeCAD.
"""

import numpy as np

from avangardecam import stocklab

# material beside a wall (past the allowance) thinner than this is not
# worth a pass of Adaptive: the finishing takes it (user, 2026-12-22: for
# now, to be judged on the machine)
WORTH_MM = 0.5
# a ray along X or Y meeting less material than this meets a cusp between two passes
CUSP_MM = 0.1
# the rows are looked at this much off the middles of the cells, so that
# none goes through a corner of the area
_NUDGE_MM = 1.2345e-5


def cells(stock, across=250):
    """The cells on the longest edge of a stock (model.stock.Bounds) that
    give its model as many rays as a cube of across cells has (3 x across²).

    With the same number on the longest edge whatever the shape, a cube of
    100 mm gets cells of 0.4 mm and 187 500 rays, a plate 998 x 153 x 25
    cells of 4 mm and 11 000 rays; with the same number of rays the
    plate's cells are 1 mm. Never less than across."""
    x, y, z = (max(float(high) - float(low), 1e-9) for low, high in zip(stock[:3], stock[3:]))
    cell = ((x * y + y * z + z * x) / (3.0 * across * across)) ** 0.5
    return max(int(across), int(round(max(x, y, z) / cell)))


def found(material, segments, inside, low, high, reached=None):
    """Whether the material (stocklab.Stock) between the heights low and
    high has some in an area seen from the tool (along Z): inside the
    closed loops made of segments, an array (n, 4) of (x0, y0, x1, y1) in
    any order, or outside them (inside False; no segments: everywhere).
    reached: which of the points (an array (n, 2) of (x, y)) the tool gets
    to, [bool]; what it does not get to (the corners of a pocket) does not
    count. None: it gets everywhere."""
    segments = np.round(np.asarray(segments, float).reshape(-1, 4), 6)
    if inside and len(segments) == 0:
        return False
    if high - low <= 0.0:
        return False
    seen = stocklab.material_mask(material, "+Z", low, high - low)
    x, y, z = (material.centers(axis) for axis in range(3))
    heights = (z > low) & (z < high)
    along_x, along_y = material.rays[0], material.rays[1]  # over (Y, Z), over (Z, X)
    for row in _rows(y, segments[:, 1::2], inside):
        ends = _crossings(segments, y[row] + _NUDGE_MM)
        at = x[seen[:, row] & (_within(ends, x) == inside)]
        if len(at) and _any(reached, at, y[row], False):
            return True
        at = _met(along_x.lo[row, heights], along_x.hi[row, heights], ends, inside, x[1] - x[0] if len(x) > 1 else 1.0)
        if len(at) and _any(reached, at, y[row], False):
            return True
    turned = segments[:, (1, 0, 3, 2)]
    for row in _rows(x, segments[:, 0::2], inside):
        ends = _crossings(turned, x[row] + _NUDGE_MM)
        at = _met(along_y.lo[heights, row], along_y.hi[heights, row], ends, inside, y[1] - y[0] if len(y) > 1 else 1.0)
        if len(at) and _any(reached, at, x[row], True):
            return True
    return False


def _any(reached, along, across, turned):
    """Whether the tool gets to one of the points at along on the row at
    across (turned: along Y, the row at an x)."""
    if reached is None:
        return True
    points = np.stack((along, np.full(len(along), across)), axis=1)
    return bool(np.any(reached(points[:, ::-1] if turned else points)))


def _rows(middles, reach, inside):
    """The rows of cells an area may reach (outside: all of them)."""
    if not inside:
        return range(len(middles))
    return np.nonzero((middles > reach.min() - 1.0) & (middles < reach.max() + 1.0))[0]


def _crossings(segments, at):
    """Where the loops cross the row v = at, sorted (an even number)."""
    u0, v0, u1, v1 = segments.T
    crosses = (v0 > at) != (v1 > at)
    u0, v0, u1, v1 = u0[crosses], v0[crosses], u1[crosses], v1[crosses]
    return np.sort(u0 + (at - v0) * (u1 - u0) / (v1 - v0))


def _within(ends, points):
    return np.searchsorted(ends, points) % 2 == 1


def _met(lo, hi, ends, inside, step):
    """Points on the pieces of the rays (lo, hi: their material) longer than
    CUSP_MM between the crossings (inside), or out of them: the ends and the
    middle of each, and one every step."""
    if not inside:
        ends = np.concatenate(([-np.inf], ends, [np.inf]))
    if len(ends) < 2 or lo.size == 0:
        return np.empty(0)
    starts, stops = ends[0::2], ends[1::2]
    first, last = np.maximum(lo[..., None], starts), np.minimum(hi[..., None], stops)
    long = last - first > CUSP_MM
    pieces = np.unique(np.round(np.stack((first[long], last[long]), axis=1), 6), axis=0)
    points = [np.linspace(a, b, max(3, int((b - a) / step) + 2)) for a, b in pieces]
    return np.concatenate(points) if points else np.empty(0)
