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

From one loop to the next the tool feeds straight over to the nearest
point when it is no more than two steps away and the way stays off the
walls; else it goes over the safe height. A closed loop come to so is
started on a helix within the loops already cut (none on the walls'
own loop: there it goes straight down). The material a setup before
left is not read: the loops cover the whole area on each level.
"""

import math

import FreeCAD
import Part

from avangardecam.model import clearing

OUTSIDE_GAP_MM = 1.0  # as engine.adaptive: the tool goes down this far clear of the stock
SPACING_MM = 0.2  # the loops are walked in steps of this (then straight runs joined)
HELIX_PART = 0.25  # the helix into a closed loop: at most this part of the tool's diameter
_TINY_MM2 = 1e-4


def _offset(shape, distance):
    """The faces of shape (flat on Z0) grown by distance (negative:
    shrunk); an empty list when nothing is left."""
    faces = []
    for face in shape.Faces:
        try:
            moved = face.makeOffset2D(distance, join=0)
        except (ValueError, Part.OCCError, FreeCAD.Base.FreeCADError):
            continue  # shrunk to nothing
        if moved.Faces and (moved.Area - face.Area) * distance < 0.0:
            try:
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
    (a point in cutting): [(closed, points)]."""
    flags = [any(_inside(f, p) for f in reach) for p in points]
    if not any(flags):
        return []
    if all(flags):
        runs = [(True, points)]
        return runs if any(any(_inside(f, p) for f in cutting) for p in points) else []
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
    return [r for r in runs if len(r[1]) > 1 and any(any(_inside(f, p) for f in cutting) for p in r[1])]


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
        material = region.common(stock) if stock.Faces else region
    else:
        material = stock.cut(region) if region.Faces else stock
    if not material.Faces or material.Area < _TINY_MM2:
        return []
    reach = _offset(material, radius + OUTSIDE_GAP_MM)
    cutting = _offset(material, radius - 0.01)  # the tool centre there takes some of it
    if not inside and not region.Faces:  # nothing kept out: the whole stock, from beside it in
        region, inside = _compound(reach), True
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
            begin = points[0]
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
            result[-1][2].append((clearing.CUT, tuple(_straight(points, tol))))
            at = points[-1]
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
