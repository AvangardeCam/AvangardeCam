# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The offset pattern of an adaptive clearing (model.operations.Adaptive,
pattern PATTERN_OFFSET): loops parallel to the walls, a step over apart.

The user (2026-12-15): a floor is finished with Adaptive "in the offset
version", 40 % step over, kept off the walls (0.2 mm is enough when the
tool does not touch them); an option for any clearing. engine.adaptive
cuts the levels and works out the areas as for libarea; only the XY
paths of an area come from here (plan), in libarea's form: [(helix
centre or None, start, paths)].

An area is either cleared inside (FreeCAD's ClearingInside: the area
itself, its edges the walls) or outside (ClearingOutside: the area kept
out is given, the stock around it is cleared). The loops are where the
tool centre is at c_k = radius + Finish XY + k x step from the walls:
inside the edges of the area shrunk by c_k, outside the area kept out
grown by c_k. The loop furthest from the walls comes first, the one on
them last (the finishing loop): inside a pocket from the middle out
(the middle left inside the last loop gets a loop of its own, nearer to
it, first: still a slot, cut on both sides), outside from the edge of the
stock in to the part.

Only the parts of a loop where the tool reaches material (the area to
clear in the stock, grown by the radius and OUTSIDE_GAP_MM) are cut,
and of them only those taking some of it;
where a loop leaves it, the tool goes over the safe height to where it
comes back, going down in the air beside the stock. Each loop goes with
the material on its right (climb milling with the spindle turning
clockwise): a pocket counterclockwise, round a part clockwise.

Along a loop, where the tool would take nothing (cleared by an operation
before, or the air) for more than AIR_MM it goes over at the lift height,
as over cleared floor in libarea's paths.

From one loop to the next the tool feeds straight over to the nearest
point when it is no more than two steps away and the way stays off the
walls; else it goes over the safe height. A closed loop come to so is
started on a helix within the loops already cut (none on the walls'
own loop: there it goes straight down).

The material is what engine.adaptive gives as the stock of a level: the
Job's stock, or what the operations before left (engine.op_stock,
start_stock.area): a loop over material cleared before is left out, or
gone over at the lift height (a finishing offset after a roughing with
Finish XY keeps to the band left along the walls).
"""

import math

import FreeCAD
import Part

from avangardecam.engine import adaptive_regions
from avangardecam.model import clearing

OUTSIDE_GAP_MM = 1.0  # as engine.adaptive: the tool goes down this far clear of the stock
SPACING_MM = 0.2  # the loops are walked in steps of this (then straight runs joined)
AIR_MM = 2.0  # ways over cleared floor (or air) longer than this are gone over at the lift height
HELIX_PART = 0.25  # the helix into a closed loop: at most this part of the tool's diameter
_TINY_MM2 = 1e-4


def _offset(shape, distance):
    """The faces of shape (flat on Z0) grown by distance (negative:
    shrunk, adaptive_regions.shrunk); an empty list when nothing is left."""
    faces = []
    for face in shape.Faces:
        if distance < 0.0:
            faces += [f for f in adaptive_regions.shrunk(face, -distance) if f.Area > _TINY_MM2]
            continue
        try:
            moved = face.makeOffset2D(distance, join=0)
            if moved.Faces and moved.Area < face.Area:
                moved = face.makeOffset2D(-distance, join=0)
        except (ValueError, Part.OCCError, FreeCAD.Base.FreeCADError):
            continue
        faces += [f for f in moved.Faces if f.Area > _TINY_MM2]
    if len(faces) > 1 and distance > 0.0:
        fused = faces[0].fuse(faces[1:]).removeSplitter()
        faces = [f for f in fused.Faces if f.Area > _TINY_MM2]
    return faces


def _compound(faces):
    return Part.makeCompound(faces) if faces else Part.Shape()


def _points(wire):
    points = [(p.x, p.y) for p in wire.discretize(Distance=SPACING_MM)]
    if len(points) > 1 and math.dist(points[0], points[-1]) < 1e-6:
        points.pop()
    return points


def _signed_area(points):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))


def _loops(faces, inside):
    """[points] of the wires of faces, each closed loop turned so the
    material is on its right: inside, the area's outline counterclockwise
    and its holes clockwise; outside the other way round."""
    loops = []
    for face in faces:
        for wire in face.Wires:
            points = _points(wire)
            if len(points) < 3:
                continue
            outer = wire.isSame(face.OuterWire)
            counterclockwise = outer if inside else not outer
            if (_signed_area(points) > 0.0) != counterclockwise:
                points.reverse()
            loops.append(points)
    return loops


def _inside(face, point):
    return face.isInside(FreeCAD.Vector(point[0], point[1], 0.0), 1e-6, True)


def _runs(points, reach, cutting):
    """The parts of a closed loop (points) in reach that cut somewhere
    (a point in cutting; both adaptive_regions.Near): [(closed, points)]."""
    flags = reach.flags(points)
    if not any(flags):
        return []
    if all(flags):
        runs = [(True, points)]
        return runs if any(cutting.flags(points)) else []
    first = flags.index(False)  # start where the loop is out of reach
    order = points[first:] + points[:first]
    flags = flags[first:] + flags[:first]
    runs, run = [], []
    for point, flag in zip(order, flags):
        if flag:
            run.append(point)
        elif run:
            runs.append((False, run))
            run = []
    if run:
        runs.append((False, run))
    return [r for r in runs if len(r[1]) > 1 and any(cutting.flags(r[1]))]


def _with_cleared(region, stock):
    """An area to clear (flat on Z0) with the stock's holes touching it:
    where the operations before took all the material from the level up
    (engine.adaptive._regions cut them out of the area). They are no
    walls: the part is never in them, and a loop going there cuts nothing
    (_sections)."""
    holes = [Part.Face(w) for f in stock.Faces for w in f.Wires if not w.isSame(f.OuterWire)]
    touching = [h for h in holes if h.distToShape(region)[0] < 1e-3]
    if not touching:
        return region
    try:
        filled = region.fuse(touching).removeSplitter()
    except (Part.OCCError, FreeCAD.Base.FreeCADError):
        return region
    faces = [f for f in filled.Faces if f.Area > _TINY_MM2]
    return _compound(faces) if faces else region


def _length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def _sections(points, cutting, closed):
    """[(CUT or LINK, points)] along a loop or a run: where the tool takes
    nothing (no material within its radius: cleared before, or the air) for
    more than AIR_MM, it goes over at the lift height (LINK, as libarea's
    ways over cleared floor), else it cuts. An open run keeps no more than
    OUTSIDE_GAP_MM of air at its ends (the tool goes down there)."""
    flags = cutting.flags(points)
    if not any(flags):
        return []
    # a point's neighbours too: the tool takes some there between the points
    near = [flags[i] or (i > 0 and flags[i - 1]) or (i + 1 < len(flags) and flags[i + 1]) for i in range(len(flags))]
    groups = []  # [cutting, [points]]
    for point, flag in zip(points, near):
        if groups and groups[-1][0] == flag:
            groups[-1][1].append(point)
        else:
            groups.append([flag, [groups[-1][1][-1]] if groups else [], ])
            groups[-1][0] = flag
            groups[-1][1].append(point)
    if not closed:
        for end in (0, -1):
            flag, part = groups[end]
            if not flag and _length(part) > OUTSIDE_GAP_MM:
                part = part if end == -1 else part[::-1]
                kept = [part[0]]
                for a, b in zip(part, part[1:]):
                    kept.append(b)
                    if _length(kept) >= OUTSIDE_GAP_MM:
                        break
                groups[end][1] = kept if end == -1 else kept[::-1]
    result = []
    for i, (flag, part) in enumerate(groups):
        inner = 0 < i < len(groups) - 1 or closed
        kind = clearing.LINK if not flag and inner and _length(part) > AIR_MM else clearing.CUT
        if result and result[-1][0] == kind == clearing.CUT:
            result[-1][1].extend(part[1:])
        elif kind == clearing.LINK:
            result.append((kind, part[1:]))
        else:
            result.append((kind, list(part)))
    if result and result[0][0] == clearing.LINK:  # a loop starting over cleared floor: start where it cuts
        result = result[1:]
    if result and result[-1][0] == clearing.LINK:
        result = result[:-1]
    return result


def _straight(points, tolerance):
    """points without those on a straight run (within tolerance)."""
    if len(points) < 3:
        return list(points)
    kept = [points[0]]
    for i in range(1, len(points) - 1):
        a, b, c = kept[-1], points[i], points[i + 1]
        length = math.dist(a, c)
        if length < 1e-9:
            continue
        off = abs((c[0] - a[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (c[1] - a[1])) / length
        if off > tolerance or math.dist(a, b) > 5.0:
            kept.append(b)
    kept.append(points[-1])
    return kept


def plan(region, stock, inside, tool_diameter_mm, adaptive, tolerance):
    """[(helix centre or None, start, paths)] of the offset pattern in an
    area: region (flat on Z0) is the area to clear when inside, else the
    area kept out; stock: the stock on the level (flat on Z0)."""
    radius = tool_diameter_mm / 2.0
    step = adaptive.offset_step_mm(tool_diameter_mm)
    first = radius + adaptive.finish_xy_mm
    if inside:
        region = _with_cleared(region, stock)
        material = region.common(stock) if stock.Faces else region
    else:
        material = stock.cut(region) if region.Faces else stock
    if not material.Faces or material.Area < _TINY_MM2:
        return []
    reach = adaptive_regions.Near(material.Faces, radius + OUTSIDE_GAP_MM)
    cutting = adaptive_regions.Near(material.Faces, radius - 0.01)  # the tool centre there takes some of it
    if not inside and not region.Faces:  # nothing kept out: the whole stock, from beside it in
        region, inside = _compound(_offset(material, radius + OUTSIDE_GAP_MM)), True
    free0 = _compound(_offset(region, -first)) if inside else None  # where the tool centre may go
    if inside and not free0.Faces:
        return []  # narrower than the tool
    keep_out = _compound(_offset(region, first)) if not inside else None

    rings = []  # [(k, loops)], from the walls out
    k = 0
    while True:
        distance = first + k * step
        if inside:
            faces = _offset(region, -distance)
            if not faces:
                break
        else:
            reached = _offset(region, distance - radius) if distance - radius > 1e-6 else region.Faces
            if reached and material.cut(_compound(reached)).Area < _TINY_MM2:
                break  # all of the material is within the loops before
            faces = _offset(region, distance)
            if not faces:
                break
        rings.append((k, faces))
        k += 1
        if k > 10000:
            break
    if not rings:
        return []
    if inside:  # the middle left inside the last loop: a loop nearer to it, cut first
        last = first + rings[-1][0] * step
        for part in (0.5, 0.25, 0.125):
            faces = _offset(region, -(last + part * step))
            if faces:
                rings.append((rings[-1][0] + part, faces))
                break

    def off_walls(point):
        if inside:
            return any(_inside(f, point) for f in free0.Faces)
        return not any(_inside(f, point) for f in keep_out.Faces)

    def way_free(a, b):
        n = max(2, int(math.dist(a, b) / SPACING_MM) + 1)
        return all(off_walls((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)) for i in range(n + 1))

    near = 2.0 * step + 2.0 * SPACING_MM
    tol = min(0.01, max(0.001, tolerance))
    result = []  # [helix, start, paths]
    at = None
    for k, faces in reversed(rings):
        items = []
        for points in _loops(faces, inside):
            items += [(closed, pts) for closed, pts in _runs(points, reach, cutting)]
        while items:
            if at is None:
                i = 0
            else:
                i = min(range(len(items)), key=lambda j: min(math.dist(at, p) for p in (items[j][1] if items[j][0] else items[j][1][:1])))  # fmt: skip
            closed, points = items.pop(i)
            if closed:
                j = 0 if at is None else min(range(len(points)), key=lambda m: math.dist(at, points[m]))
                points = points[j:] + points[: j + 1]
            sections = _sections(points, cutting, closed)
            if not sections:
                continue
            begin = sections[0][1][0]
            if at is not None and math.dist(at, begin) <= near and way_free(at, begin):
                result[-1][2].append((clearing.CUT, (begin,)))
            elif not closed:
                if at is None:
                    result.append([None, begin, []])
                else:
                    result[-1][2].append((clearing.UP, (begin,)))
            else:
                helix, start = _entry(begin, k * step, tool_diameter_mm)
                result.append([helix, start, []])
                if helix is not None:
                    result[-1][2].append((clearing.CUT, (begin,)))
            for kind, part in sections:
                result[-1][2].append((kind, tuple(_straight(part, tol)) if kind == clearing.CUT else tuple(part)))
            at = sections[-1][1][-1]
    return [(helix, start, tuple(paths)) for helix, start, paths in result]


def _entry(point, room_mm, tool_diameter_mm):
    """(helix centre or None, start) into a closed loop at point, room_mm
    off the walls' own loop: the helix keeps off the walls
    (its circle within room_mm of point), ending at point."""
    helix = min(HELIX_PART * tool_diameter_mm, room_mm / 2.0)
    if helix < 2.0 * clearing.HELIX_INSET_MM:
        return None, point
    centre = (point[0] - helix, point[1])
    return centre, (centre[0] + helix + clearing.HELIX_INSET_MM, centre[1])
