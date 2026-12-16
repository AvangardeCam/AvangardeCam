# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The setup's pen stop (model.pen_stop) in the document: saved on the Job
as text, placed against the setup's material and finished part, checked
against the fixture, and written for the postprocessor.

The material is what the setup starts from (engine.soft_jaws.material: the
stock another setup left, a blank, or the stock's box), the finished part
the Job's clones; both in the setup's coordinates (the Job's). Their reach
outward on the pen's side is worked out in bands BAND_MM high in the pen's
width (model.soft_jaws.mesh_bands); the wall the pen touches exactly from
the part's shape. Worked out once for a setup as it is.
"""

import numpy as np

from avangardecam.engine import ProjectError
from avangardecam.engine import freecad_cam as cam
from avangardecam.model import nc as model_nc
from avangardecam.model import pen_stop as model
from avangardecam.model import soft_jaws as model_soft

PROPERTY = "AvangardePenStop"
_GROUP = "AvangardeCam"
BAND_MM = 0.5
DEFLECTION_MM = 0.02  # the part's faces as triangles this close

_CACHE = {}  # job's name -> (key, placement)


def stop_of(job):
    """The setup's pen stop (model.pen_stop.PenStop) or None."""
    if job is None:
        return None
    return model.from_text(getattr(job, PROPERTY, ""))


def set_stop(job, stop):
    """Give the setup this pen stop (None: none)."""
    if stop is not None:
        try:
            stop.validate()
        except model.PenError as exc:
            raise ProjectError(str(exc))
    if not hasattr(job, PROPERTY):
        if stop is None:
            return
        job.addProperty("App::PropertyString", PROPERTY, _GROUP, "The setup's pen stop, AvangardeCam's text")
        job.setEditorMode(PROPERTY, 1)
        try:
            job.setPropertyStatus(PROPERTY, "NoRecompute")
        except Exception:
            pass
    setattr(job, PROPERTY, model.to_text(stop) if stop is not None else "")
    _CACHE.pop(job.Name, None)


def _part_shape(job):
    shapes = [o.Shape for o in job.Model.Group if hasattr(o, "Shape") and not o.Shape.isNull()]
    if not shapes:
        return None
    shape = shapes[0]
    for other in shapes[1:]:
        shape = shape.fuse(other)
    return shape


def _mesh(shape):
    points, faces = shape.tessellate(DEFLECTION_MM)
    vertices = np.array([(p.x, p.y, p.z) for p in points], float).reshape(-1, 3)
    return vertices, np.array(faces, np.int64).reshape(-1, 3)


def _reach(vertices, triangles, stop, lo, hi, z0, z1):
    """{band index: outermost reach outward} of a mesh in the pen's width (lo..hi along the wall)."""
    k, sign = model.axis(stop.side)
    found = model_soft.mesh_bands(vertices, triangles, k == 1, z0, z1, band=BAND_MM, cell=BAND_MM)
    result = {}
    for band in found:
        if band.u_max <= lo or band.u_min >= hi:
            continue
        i = int(round((band.z_min - z0) / BAND_MM))
        reach = band.high if sign > 0 else -band.low
        result[i] = max(result.get(i, -np.inf), reach)
    return result


def _box_reach(stock, stop, count):
    k, sign = model.axis(stop.side)
    reach = (stock.x_max if sign > 0 else -stock.x_min) if k == 0 else (stock.y_max if sign > 0 else -stock.y_min)
    return {i: reach for i in range(count)}


def _key(job, stop):
    from avangardecam.engine import next_setup, op_zero

    src = next_setup.source(job) if next_setup.kind(job) != next_setup.STANDARD else None
    mesh = getattr(src, "Mesh", None)
    return (
        model.to_text(stop), next_setup.kind(job), getattr(src, "Name", None), mesh.CountPoints if mesh is not None else None,
        tuple(cam.stock_bounds(job)), str(cam.zero(job)), job.Stock.Shape.hashCode() if src is not None else None,
        str(getattr(job, "AvangardeBlock", None)), str(op_zero.stock_zero(job)),
        tuple(str(o.Shape.BoundBox) for o in job.Model.Group if hasattr(o, "Shape")),
    )  # fmt: skip


def placement(job, stop=None):
    """Where the setup's pen stop stands (model.pen_stop.Placement), or
    None: no stop, no stock, or no wall of the part on its side. stop: this
    one instead of the saved one (the window shows it as it is changed)."""
    stop = stop if stop is not None else stop_of(job)
    if stop is None or job is None or job.Stock is None:
        return None
    key = _key(job, stop)
    found = _CACHE.get(job.Name)
    if found is not None and found[0] == key:
        return found[1]
    result = _place(job, stop)
    _CACHE[job.Name] = (key, result)
    return result


def _place(job, stop):
    from avangardecam.engine import soft_jaws

    shape = _part_shape(job)
    if shape is None:
        return None
    stock = cam.stock_bounds(job)
    k, sign = model.axis(stop.side)
    bb = shape.BoundBox
    middle = (bb.YMin + bb.YMax) / 2.0 if k == 0 else (bb.XMin + bb.XMax) / 2.0
    along = middle + stop.along_mm
    lo, hi = along - stop.pen.tip_radius, along + stop.pen.tip_radius
    # the bands' sides a hair under whole steps: a face level with a step (the cap's
    # underside) is in the band above it only
    z0 = min(stock.z_min, bb.ZMin) - 0.001
    z1 = max(stock.z_max, bb.ZMax)
    count = max(1, int(np.ceil((z1 - z0) / BAND_MM - 1e-9)))
    z1 = z0 + count * BAND_MM
    part = _reach(*_mesh(shape), stop, lo, hi, z0, z1)
    material = soft_jaws.material(job)
    if material is None:
        held = _box_reach(stock, stop, count)
        held = {i: r for i, r in held.items() if stock.z_min - 1e-9 <= z0 + i * BAND_MM < stock.z_max - 1e-9}
    else:
        held = _reach(material.vertices, material.triangles, stop, lo, hi, z0, z1)
    profiles = [
        model.Profile(z0 + i * BAND_MM, z0 + (i + 1) * BAND_MM, held.get(i), part.get(i))
        for i in range(count)
        if i in held or i in part
    ]
    found = model.place(stop, profiles, along - stop.along_mm, stock.z_max, stock.z_min)
    if found is None:
        return None
    exact = _exact_wall(shape, stop, lo, hi, found.tip_z)
    if exact is not None and abs(exact - found.wall) < model.FINISHED_MM:
        found = _moved_to(found, stop, exact)
    return found


def _exact_wall(shape, stop, lo, hi, tip_z):
    """The part's wall outward at the tip's height in the pen's width, from its shape."""
    import FreeCAD
    import Part

    k, sign = model.axis(stop.side)
    bb = shape.BoundBox
    big = 10.0 + max(bb.XLength, bb.YLength, bb.ZLength)
    if k == 0:
        box = Part.makeBox(bb.XLength + 2 * big, hi - lo, stop.pen.tip_length_mm, FreeCAD.Vector(bb.XMin - big, lo, tip_z))
    else:
        box = Part.makeBox(hi - lo, bb.YLength + 2 * big, stop.pen.tip_length_mm, FreeCAD.Vector(lo, bb.YMin - big, tip_z))
    try:
        common = shape.common(box)
    except Exception:
        return None
    if common.isNull() or not common.Solids:
        return None
    c = common.BoundBox
    return (c.XMax if sign > 0 else -c.XMin) if k == 0 else (c.YMax if sign > 0 else -c.YMin)


def _moved_to(found, stop, wall):
    k, sign = model.axis(stop.side)
    shift = sign * (wall - found.wall)
    centre = [found.x, found.y]
    away = list(found.away)
    centre[k] += shift
    away[k] += shift
    return found._replace(x=centre[0], y=centre[1], away=tuple(away), wall=wall)


def crashes(job, machine, stop=None):
    """Names of the fixture's parts (and the table) the pen runs into on its
    way, [] when the fixture is off or there is none; None: no placement."""
    from avangardecam.engine import fixture_crashes
    from avangardecam.model import fixture_crashes as model_crashes

    stop = stop if stop is not None else stop_of(job)
    found = placement(job, stop)
    if found is None:
        return None
    pen = stop.pen
    bands = (
        model_crashes.Band(0.0, pen.tip_length_mm, pen.tip_radius),
        model_crashes.Band(pen.tip_length_mm, pen.tip_length_mm + pen.shank_length_mm, pen.shank_radius),
    )
    ways = model.moves(found)
    starts = np.array([a for a, _b, _c in ways], float)
    ends = np.array([b for _a, b, _c in ways], float)
    result = []
    for obstacle in fixture_crashes.obstacles(job, machine):
        if model_crashes.into(starts, ends, bands, obstacle.bounds).any():
            result.append(obstacle.name)
    return result


def nc_pen(job):
    """The setup's pen stop for the program (model.nc.PenStop), None without
    one. It counts from the zero point active when the program is made (the
    one the Job's coordinates are in; user 2026-12-16): its zero is that
    one as the setup's default zero point (the preset) sees it, None on it."""
    from avangardecam.engine import op_zero

    stop = stop_of(job)
    if stop is None:
        return None
    zero = None if op_zero.at_default(job) else op_zero.from_default(job)
    found = placement(job, stop)
    if found is None:
        raise ProjectError("{}: the part has no wall at {} for the pen stop.".format(job.Label, stop.side))
    return model_nc.PenStop(
        stop.pen.number, stop.pen.tip_diameter_mm, found.x, found.y, found.tip_z, found.near_z, found.safe_z,
        found.away[0], found.away[1], stop.feed_mm_min, stop.side, zero,
    )  # fmt: skip
