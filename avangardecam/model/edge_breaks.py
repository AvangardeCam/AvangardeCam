# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Deburring found by Verify: which sharp edges of the part the program
breaks and which it leaves sharp.

The part's model has sharp edges; a deburring tool, a chamfer mill or a
contour rounded off at a corner (R0.2) takes a little off them. Verify
would count that as too deep. Here each convex sharp edge of the part
(engine.edge_breaks: its points, and the outward normals of its two
faces there) is checked against the volume the tools sweep, with the
exact depths of the check for too deep (stocklab.verify):

- broken: the tool went into the part at the edge, MIN_BREAK_MM or more
  (the distance from the sharp edge to the cut: a 0.2 x 45 degree chamfer
  on a square edge is 0.14, R0.2 0.08);
- made here: a tool cut a face of it there: the point TOUCH_MM outside the
  face was swept. An edge no tool came to (material left on it, or not
  machined in this setup) is not reported;
- cut deeper than MAX_BREAK_MM anywhere: no break but too deep, left to
  the check for too deep;
- made here and not broken: sharp, to deburr by hand (or in the program),
  unless a later setup of the project breaks it (later()).

Points of the part found too deep within MAX_BREAK_MM of a broken edge,
and no deeper than that, are the break, not a fault: they are taken out of
the gouges.

Plain Python with numpy, no FreeCAD.
"""

import importlib
from typing import NamedTuple

import numpy as np

from avangardecam.stocklab.cut import swept_box, tool_axis
from avangardecam.stocklab import oblique
from avangardecam.stocklab.program import segments

# stocklab's verify() hides its module of the same name
stock_verify = importlib.import_module("avangardecam.stocklab.verify")

MIN_BREAK_MM = 0.03  # less is a sharp edge (a 0.05 x 45 degree chamfer is 0.035)
MAX_BREAK_MM = 0.5  # deeper, or further from the edge, is too deep
TOUCH_MM = 0.05  # how far outside a face a tool that cut it has been
_CHORD = 0.0005  # mm: arcs as chords (as stocklab.verify.gouges with its tolerance)
_EXACT_FROM = 0.002  # mm: from this the depth is searched exactly

BROKEN = "broken"
PARTLY = "partly"
SHARP = "sharp"


class Edge(NamedTuple):
    """A convex sharp edge of the part, in the setup's coordinates."""

    name: str  # as the user finds it in the model (Edge12, or Clone: Edge12)
    points: np.ndarray  # (n, 3) along it, its ends left out
    normals: np.ndarray  # (n, 2, 3): the outward normals of its two faces there
    length_mm: float = 0.0


class Break(NamedTuple):
    """An edge a tool came to in the setup."""

    edge: str
    status: str  # BROKEN, PARTLY or SHARP
    length_mm: float
    middle: tuple  # a point of it, in the setup's coordinates
    depth_mm: float  # how much was taken off it: the median where broken, 0 when sharp
    broken: float  # the part of its length made here that is broken, 0..1
    operation: str  # which broke the most of it, "" when sharp
    points: np.ndarray  # (n, 3) of the edge made here
    taken: np.ndarray  # (n,) bool: broken there
    later: str = ""  # left sharp here: the later setup that breaks it, and how ("Setup 2: Deburr")
    made_mm: float = 0.0  # how much of its length a tool came to here


def depths(points, operations):
    """How deep the operations' tools (stocklab.Operation) went into the
    points: the distance of each to the edge of the volume swept, as
    stocklab.verify.gouges finds it, and the number of the operation that
    went deepest (-1: none)."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    depth = np.zeros(len(points))
    owner = np.full(len(points), -1)
    if not len(points):
        return depth, owner
    size = float(np.max(np.ptp(points, axis=0)))
    grid = stock_verify.PointGrid(points, max(4.0, size / 50.0))
    for index, operation in enumerate(operations):
        moves = [(a, b) for a, b, _, _ in segments(operation, _CHORD)]
        if not moves:
            continue
        before = depth.copy()
        starts, ends = (np.array(x) for x in zip(*moves))
        tilted = oblique.direction(operation.axis)
        if tilted is None:
            k, sigma = tool_axis(operation.axis)
            seen, seen_grid = points, grid
        else:
            turn = np.array(oblique.basis(tilted) + (tilted,))
            k, sigma = 2, 1
            starts, ends = starts @ turn.T, ends @ turn.T
            seen = points @ turn.T
            seen_grid = stock_verify.PointGrid(seen, grid.cell)
        for part in operation.tool.parts:
            low, high = swept_box(part, k, sigma, starts, ends)
            count = seen_grid.count(low, high)
            near = np.flatnonzero(count)
            if near.size == 0:
                continue
            chunk = (np.cumsum(count[near]) - count[near]) // stock_verify.PAIRS
            for some in np.split(near, np.flatnonzero(np.diff(chunk)) + 1):
                point, move = seen_grid.pairs(low[some], high[some])
                move = some[move]
                bound = stock_verify._depth(part, k, sigma, starts[move], ends[move], seen[point])
                shallow = bound <= _EXACT_FROM
                np.maximum.at(depth, point[shallow], bound[shallow])
                deep = ~shallow
                stock_verify._deepen(depth, part, k, sigma, starts[move[deep]], ends[move[deep]], seen, point[deep], bound[deep])
        owner[depth > before] = index
    return depth, owner


def check(edges, labels, operations):
    """The edges (Edge) the operations (stocklab.Operation, their labels)
    came to: Break for each, the sharp ones first."""
    edges = [e for e in edges if len(e.points)]
    if not edges or not operations:
        return []
    points = np.concatenate([e.points for e in edges])
    normals = np.concatenate([e.normals for e in edges])
    outside = np.concatenate([points + TOUCH_MM * normals[:, 0], points + TOUCH_MM * normals[:, 1]])
    depth, owner = depths(np.concatenate([points, outside]), operations)
    n = len(points)
    at_edge, by = depth[:n], owner[:n]
    made = (depth[n:2 * n] >= TOUCH_MM / 2.0) | (depth[2 * n:] >= TOUCH_MM / 2.0) | (at_edge >= MIN_BREAK_MM)
    result = []
    start = 0
    for edge in edges:
        here = slice(start, start + len(edge.points))
        start += len(edge.points)
        mine = made[here]
        # cut deeper than a break anywhere: too deep, the check for too deep
        # reports it (and round it the cut runs out through any depth)
        if not mine.any() or (at_edge[here] > MAX_BREAK_MM).any():
            continue
        p = edge.points[mine]
        d = at_edge[here][mine]
        taken = d >= MIN_BREAK_MM
        share = float(taken.mean())
        status = BROKEN if share == 1.0 else PARTLY if share > 0.0 else SHARP
        operation = ""
        if taken.any():
            who = by[here][mine][taken]
            operation = labels[int(np.bincount(who[who >= 0]).argmax())] if (who >= 0).any() else ""
        result.append(Break(
            edge.name, status, edge.length_mm, tuple(float(v) for v in edge.points[len(edge.points) // 2]),
            float(np.median(d[taken])) if taken.any() else 0.0, share, operation, p, taken,
            made_mm=edge.length_mm * float(mine.mean()),
        ))  # fmt: skip
    order = {SHARP: 0, PARTLY: 1, BROKEN: 2}
    return sorted(result, key=lambda b: order[b.status])


def later(breaks, others):
    """breaks with Break.later filled in for the edges left sharp (or
    partly) that a later setup breaks; others: (the setup's label, its
    edges, its operations' labels, its operations) for each later setup.
    An edge is the same in each setup by its name (engine.edge_breaks)."""
    found = {}
    for setup, edges, labels, operations in others:
        for b in check(edges, labels, operations):
            if b.status != SHARP and b.edge not in found:
                found[b.edge] = "{}: {}".format(setup, b.operation)
    return [b._replace(later=found[b.edge]) if b.status != BROKEN and b.edge in found else b for b in breaks]


def _segment_distance(points, a, b):
    """The distance of each point to the nearest of the segments a[i]-b[i]."""
    best = np.full(len(points), np.inf)
    ab = b - a
    length2 = np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-24)
    step = max(1, 2_000_000 // max(len(a), 1))
    for first in range(0, len(points), step):
        p = points[first:first + step]
        t = np.clip(np.einsum("pij,ij->pi", p[:, None] - a[None], ab) / length2, 0.0, 1.0)
        nearest = a[None] + t[..., None] * ab[None]
        best[first:first + step] = np.linalg.norm(p[:, None] - nearest, axis=2).min(axis=1)
    return best


def not_gouges(gouges, breaks):
    """gouges (stocklab.verify.Gouges) without the points that are the
    break of an edge: too deep by no more than MAX_BREAK_MM, within it of
    a part of an edge found broken."""
    too_deep = gouges.too_deep() & (gouges.depth <= MAX_BREAK_MM)
    if not too_deep.any():
        return gouges
    a, b = [], []
    for found in breaks:
        if not found.taken.any() or len(found.points) < 2:
            continue
        # the segments between its points, either end broken
        ends = found.taken[:-1] | found.taken[1:]
        a.append(found.points[:-1][ends])
        b.append(found.points[1:][ends])
        lone = found.points[found.taken]
        a.append(lone)
        b.append(lone)
    if not a:
        return gouges
    a, b = np.concatenate(a), np.concatenate(b)
    which = np.flatnonzero(too_deep)
    near = _segment_distance(gouges.points[which], a, b) <= MAX_BREAK_MM
    if not near.any():
        return gouges
    depth = gouges.depth.copy()
    depth[which[near]] = 0.0
    return gouges._replace(depth=depth)
