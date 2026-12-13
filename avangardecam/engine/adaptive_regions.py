# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Plan 2.5D clearing regions from planar BReps, independently of the XY solver.

All shapes are in setup coordinates on Z0. The outside solver receives
the area to keep. The inside solver receives an area to clear.
"""

import FreeCAD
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
