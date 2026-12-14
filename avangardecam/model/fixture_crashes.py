# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The tool running into the setup's fixture or the machine's table (user
2026-12-14: once they are turned on, Verify and Play find it).

The obstacles are boxes (the vises' parts as model.fixtures lays them,
the table's as model.machine_table does) in the setup's coordinates. The
tool is the simulation's (model.verify.stock_tool, model.crashes.shank_tool:
the cutting part, the neck and the shank up to the tool's length), taken
as cylinders one above the other (bands): each piece of its profile, a
rounded or pointed one in BAND_SPLIT, each as wide as at its top. What it
runs into with its holder above that is not found. Every move counts,
rapid or cutting: a tool milling a jaw is a crash too. A move runs into a
box when a band swept along it goes into the box by more than DEPTH_MM (a
tool running past a jaw at its face does not).

It is geometry only (the moves against a few boxes, no material): a move
whose box (with the tool round it) misses an obstacle's is not looked at
further. Play checks the moves as it plays them (Checker), like the
material it cuts; Verify all of them.

Only moves along Z (a zero point not tilted): a tilted tool is not
checked (checked()).

Plain Python with numpy, no FreeCAD.
"""

import math
from typing import NamedTuple

import numpy as np

DEPTH_MM = 0.01  # into a box by less: touching it
SAG_MM = 0.01  # an arc's chords stay this close to it
BAND_SPLIT = 4  # bands of a rounded or pointed piece of the tool
_SAME = 1e-9


class Obstacle(NamedTuple):
    name: str  # for the user: "Vise 1, fixed jaw", "Machine table"
    bounds: object  # model.stock.Bounds


class Band(NamedTuple):
    """A cylinder of the tool, from z0 to z1 over its tip."""

    z0: float
    z1: float
    radius: float


class Hit(NamedTuple):
    """An operation's moves running into an obstacle: the first of them."""

    operation: int  # index in the setup
    move: int  # the first move (the caller's index)
    start: tuple  # of that move, the tool's tip
    end: tuple
    obstacle: str
    moves: int  # how many of its moves run into it


def bands(*tools):
    """The bands of stocklab tools one above the other (the cutting part,
    its shank; None left out)."""
    result = []
    for tool in tools:
        if tool is None:
            continue
        for part in tool.parts:
            for piece in part.pieces:
                n = 1 if getattr(piece, "slope", None) == 0.0 else BAND_SPLIT
                for k in range(n):
                    z0 = piece.h0 + (piece.h1 - piece.h0) * k / n
                    z1 = piece.h0 + (piece.h1 - piece.h0) * (k + 1) / n
                    if z1 - z0 > _SAME:
                        result.append(Band(float(z0), float(z1), float(max(piece.radius(z0), piece.radius(z1)))))
    return tuple(result)


def arc_points(start, end, centre, ccw):
    """Points along an arc (a helix: z goes evenly) round the axis through
    centre (x, y), from start to end; a whole turn when they are above
    each other. Its chords stay within SAG_MM of it."""
    cx, cy = centre[0], centre[1]
    r = math.hypot(start[0] - cx, start[1] - cy)
    a0 = math.atan2(start[1] - cy, start[0] - cx)
    a1 = math.atan2(end[1] - cy, end[0] - cx)
    sweep = a1 - a0
    if ccw:
        while sweep <= _SAME:
            sweep += 2.0 * math.pi
    else:
        while sweep >= -_SAME:
            sweep -= 2.0 * math.pi
    if math.hypot(end[0] - start[0], end[1] - start[1]) > 1e-6 and abs(abs(sweep) - 2.0 * math.pi) < 1e-9:
        sweep = 0.0
    if r <= SAG_MM:
        return [tuple(start), tuple(end)]
    step = 2.0 * math.acos(max(-1.0, 1.0 - SAG_MM / r))
    n = max(1, int(math.ceil(abs(sweep) / step)))
    points = []
    for i in range(n + 1):
        f = i / n
        a = a0 + sweep * f
        points.append((cx + r * math.cos(a), cy + r * math.sin(a), start[2] + (end[2] - start[2]) * f))
    points[-1] = tuple(end)
    return points


def _clip(p0, d, lo, hi, t0, t1):
    """Liang-Barsky along one axis: the share [t0, t1] of the segments left
    inside [lo, hi] (arrays)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        ta = (lo - p0) / d
        tb = (hi - p0) / d
    flat = np.abs(d) <= _SAME
    inside = (p0 >= lo) & (p0 <= hi)
    t_in = np.where(flat, np.where(inside, -np.inf, np.inf), np.minimum(ta, tb))
    t_out = np.where(flat, np.where(inside, np.inf, -np.inf), np.maximum(ta, tb))
    return np.maximum(t0, t_in), np.minimum(t1, t_out)


def _point_rect(px, py, x0, y0, x1, y1):
    dx = np.maximum(np.maximum(x0 - px, 0.0), px - x1)
    dy = np.maximum(np.maximum(y0 - py, 0.0), py - y1)
    return np.hypot(dx, dy)


def _point_segment(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    length2 = vx * vx + vy * vy
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(length2 > _SAME, ((px - ax) * vx + (py - ay) * vy) / length2, 0.0)
    t = np.clip(t, 0.0, 1.0)
    return np.hypot(ax + t * vx - px, ay + t * vy - py)


def _segment_rect(ax, ay, bx, by, x0, y0, x1, y1):
    """The distance (XY) of segments from a rectangle, 0 when they cross it."""
    dx, dy = bx - ax, by - ay
    t0, t1 = _clip(ax, dx, x0, x1, np.zeros_like(ax), np.ones_like(ax))
    t0, t1 = _clip(ay, dy, y0, y1, t0, t1)
    crossing = t0 <= t1
    far = np.minimum(_point_rect(ax, ay, x0, y0, x1, y1), _point_rect(bx, by, x0, y0, x1, y1))
    for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        far = np.minimum(far, _point_segment(cx, cy, ax, ay, bx, by))
    return np.where(crossing, 0.0, far)


def _band_into(starts, ends, band, bounds):
    d = ends - starts
    # the tip where the band is in the box's height, by more than DEPTH_MM
    t0, t1 = _clip(starts[:, 2], d[:, 2], bounds.z_min - band.z1 + DEPTH_MM, bounds.z_max - band.z0 - DEPTH_MM,
                   np.zeros(len(starts)), np.ones(len(starts)))  # fmt: skip
    low = t0 <= t1
    a = starts + d * np.where(low, t0, 0.0)[:, None]
    b = starts + d * np.where(low, t1, 0.0)[:, None]
    near = _segment_rect(a[:, 0], a[:, 1], b[:, 0], b[:, 1], bounds.x_min, bounds.y_min, bounds.x_max, bounds.y_max)
    # into the box by DEPTH_MM: closer than the radius, or crossing it
    return low & ((near < band.radius - DEPTH_MM) | (near <= 0.0))


def into(starts, ends, tool_bands, bounds):
    """Which of the tool's straight moves (its tip from starts to ends,
    (n, 3)) run into a box (model.stock.Bounds): a bool array."""
    starts = np.asarray(starts, dtype=float).reshape(-1, 3)
    ends = np.asarray(ends, dtype=float).reshape(-1, 3)
    result = np.zeros(len(starts), dtype=bool)
    if not len(starts) or not tool_bands:
        return result
    r = max(band.radius for band in tool_bands)
    z0 = min(band.z0 for band in tool_bands)
    z1 = max(band.z1 for band in tool_bands)
    lo, hi = np.minimum(starts, ends), np.maximum(starts, ends)
    near = ((lo[:, 0] < bounds.x_max + r) & (hi[:, 0] > bounds.x_min - r) & (lo[:, 1] < bounds.y_max + r)
            & (hi[:, 1] > bounds.y_min - r) & (lo[:, 2] + z0 < bounds.z_max) & (hi[:, 2] + z1 > bounds.z_min))  # fmt: skip
    k = np.nonzero(near)[0]
    if not len(k):
        return result
    for band in tool_bands:
        result[k] |= _band_into(starts[k], ends[k], band, bounds)
    return result


def _operation_hits(index, tool_bands, moves, obstacles):
    if not tool_bands or not moves:
        return []
    owners, starts, ends = [], [], []
    for move, points in moves:
        for p, q in zip(points[:-1], points[1:]):
            owners.append(move)
            starts.append(p)
            ends.append(q)
    if not owners:
        return []
    owners = np.array(owners)
    starts, ends = np.array(starts, dtype=float), np.array(ends, dtype=float)
    found = []
    for obstacle in obstacles:
        inside = into(starts, ends, tool_bands, obstacle.bounds)
        if not inside.any():
            continue
        k = int(np.argmax(inside))
        first = int(owners[k])
        points = next(points for move, points in moves if move == first)
        found.append(Hit(index, first, tuple(points[0]), tuple(points[-1]), obstacle.name, len(set(owners[inside].tolist()))))
    return sorted(found, key=lambda h: h.move)


def hits(operations, obstacles):
    """What the operations run into. operations: (index, bands of the tool,
    moves) with moves a list of (index, polyline points of the tip, in the
    setup's coordinates); one Hit per operation and obstacle, in the order
    of the operations and their moves."""
    result = []
    for index, tool_bands, moves in operations:
        result += _operation_hits(index, tool_bands, moves, obstacles)
    return result


class Checker:
    """The moves checked a few at a time, as they are played: each
    (operation, obstacle) found once, at its first move."""

    def __init__(self, obstacles):
        self.obstacles = list(obstacles)
        self._seen = set()

    def check(self, index, tool_bands, moves):
        """New Hits of an operation's moves (as hits() takes them)."""
        if not self.obstacles:
            return []
        new = []
        for hit in _operation_hits(index, tool_bands, moves, self.obstacles):
            if (hit.operation, hit.obstacle) not in self._seen:
                self._seen.add((hit.operation, hit.obstacle))
                new.append(hit)
        return new
