# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Plan 2.5D clearing regions from planar BReps, independently of the XY solver.

All shapes are in setup coordinates on Z0. The outside solver receives
the area to keep. The inside solver receives an area to clear.
"""

import FreeCAD
import numpy as np
import Part


def _union(faces):
    if len(faces) == 1:
        return faces[0]
    return faces[0].fuse(faces[1:]).removeSplitter()


def _grow(face, reach_mm):
    """The sign for an outward OCC offset can change with wire orientation.
    For a single circle an inward offset larger than its radius can fail."""
    for distance in (reach_mm, -reach_mm):
        try:
            grown = face.makeOffset2D(distance)
        except (ValueError, Part.OCCError, FreeCAD.Base.FreeCADError):
            continue
        if grown.Faces and grown.isValid() and grown.Area > face.Area and face.cut(grown).Area < 1e-6:
            return grown
    from avangardecam.engine import freecad_cam

    raise freecad_cam.ProjectError("Cannot expand the Adaptive floor boundary.")


def outline(floors, reach_mm):
    """Expand outer boundaries to allow the cutter to overrun open edges."""
    return _union([_grow(Part.Face(face.OuterWire), reach_mm) for face in floors.Faces])


def floor_areas(floors, reach_mm, above, within=None):
    """Keep connected components that actually cover a floor. A wall can
    separate the expanded outline into an intended pocket and strips on
    the far side. Test against the original floors including their holes,
    before extending open areas for entry from outside the stock."""
    boundary = outline(floors, reach_mm)
    if within is not None:
        boundary = boundary.common(within)
    left = boundary.cut(above) if above.Wires else boundary
    return [face for face in left.Faces if face.common(floors).Area > 1e-6]


def full_areas(above):
    """Fill all outer loops for the external pass. Subtract the actual
    projected solid to get pockets and through holes, preserving islands."""
    if not above.Faces:
        return Part.Shape(), []
    keep = _union([Part.Face(face.OuterWire) for face in above.Faces])
    if not keep.Faces or not keep.isValid() or above.cut(keep).Area > 1e-6:
        from avangardecam.engine import freecad_cam

        raise freecad_cam.ProjectError("Cannot determine the outer Adaptive boundary.")
    return keep, keep.cut(above).Faces


def circle(shape):
    """A complete analytic disk, possibly split into several circular edges."""
    if len(shape.Faces) != 1 or len(shape.Wires) != 1 or not shape.isValid():
        return None
    edges = shape.Edges
    if not edges or not all(isinstance(edge.Curve, Part.Circle) for edge in edges):
        return None
    centre, radius = edges[0].Curve.Center, edges[0].Curve.Radius
    if any((e.Curve.Center - centre).Length > 1e-7 or abs(e.Curve.Radius - radius) > 1e-7 for e in edges):
        return None
    return (centre.x, centre.y), radius


SEGMENT_MM = 0.005  # arcs as lines this close to them (segments)


def segments(faces):
    """The edges of faces (flat on Z0) as lines (x0, y0, x1, y1), in no order."""
    result = []
    for face in faces:
        for edge in face.Edges:
            if isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
                points = [v.Point for v in edge.Vertexes]
            else:
                points = edge.discretize(Deflection=SEGMENT_MM)
            result += [(a.x, a.y, b.x, b.y) for a, b in zip(points, points[1:])]
    return result


class Near:
    """The points within a distance of the material (faces flat on Z0): what
    the faces grown by it hold, without growing them. The stock's outline
    goes along its cells in steps, and FreeCAD's makeOffset2D did not end
    in 25 s on one of 0.23 mm steps grown by 5 mm (2026-12-22)."""

    CHUNK = 64  # points after each other looked at together
    NUDGE_MM = 1.2345e-5  # a point level with a corner is looked at this much beside it

    def __init__(self, faces, distance):
        self.distance = distance
        # rounded: two edges meet in the same point
        self.lines = np.round(np.array(segments(faces), float).reshape(-1, 4), 6)
        self.low = np.minimum(self.lines[:, :2], self.lines[:, 2:])
        self.high = np.maximum(self.lines[:, :2], self.lines[:, 2:])

    def flags(self, points):
        """[bool] of points (x, y): in the faces, or within the distance of them."""
        return self._each(points, lambda some, close: self._to_lines(some, close) | self.inside(some)).tolist()

    def edges(self, points):
        """Whether each of points (x, y) is within the distance of an edge, an array."""
        return self._each(points, self._to_lines, alone=False)

    def _each(self, points, look, alone=None):
        points = np.asarray(points, float).reshape(-1, 2)
        result = np.zeros(len(points), bool)
        for i in range(0, len(points), self.CHUNK):
            some = points[i : i + self.CHUNK]
            low, high = some.min(axis=0) - self.distance, some.max(axis=0) + self.distance
            close = self.lines[np.all((self.high >= low) & (self.low <= high), axis=1)]
            if len(close):
                result[i : i + self.CHUNK] = look(some, close)
            else:  # no edge around: all of them in the faces, or none
                result[i : i + self.CHUNK] = self.inside(some[:1])[0] if alone is None else alone
        return result

    def _to_lines(self, points, lines):
        start, along = lines[:, :2], lines[:, 2:] - lines[:, :2]
        off = points[:, None, :] - start
        length2 = np.maximum((along**2).sum(axis=1), 1e-18)
        part = np.clip((off * along).sum(axis=2) / length2, 0.0, 1.0)
        return (((off - part[..., None] * along) ** 2).sum(axis=2) <= self.distance**2).any(axis=1)

    def inside(self, points):
        """Whether each of points (an array of (x, y)) is in the faces."""
        x, y = points[:, :1], points[:, 1:] + self.NUDGE_MM
        x0, y0, x1, y1 = self.lines.T
        crosses = (y0 > y) != (y1 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
        return (crosses & (x < at)).sum(axis=1) % 2 == 1


OFF_MM = 0.02  # a shrunk area may be this much nearer to the edges than asked (shrunk)


def shrunk(face, distance):
    """The faces left of a face (flat on Z0) shrunk by distance; [] when
    nothing is.

    FreeCAD's makeOffset2D says that nothing is left in three ways (a
    ValueError, an OCCError, on 26.3 a CADKernelError), or not at all: past
    the middle of an area with small steps in its outline it gives a face
    turned inside out, that grows again with the distance and out of the
    area (a shelf 36 mm wide, 2026-12-22: shrunk by 33 mm to a face 43
    mm wide, 9 mm into the wall). So a face only counts when all of its
    outline is in the area and as far from its edges as asked."""
    if distance <= 0.0:
        return [face]
    for signed in (-distance, distance):  # the other way on a face turned over (a hole's region)
        try:
            moved = face.makeOffset2D(signed, join=0)
        except (ValueError, Part.OCCError, FreeCAD.Base.FreeCADError):
            continue
        if moved.Faces and moved.Area < face.Area:
            break
    else:
        return []
    near = Near([face], max(distance - OFF_MM, 0.0))
    result = []
    for part in moved.Faces:
        lines = np.array(segments([part]), float).reshape(-1, 4)
        points = np.concatenate((lines[:, :2], (lines[:, :2] + lines[:, 2:]) / 2.0))
        if len(points) and near.inside(points).all() and not near.edges(points).any():
            result.append(part)
    return result
