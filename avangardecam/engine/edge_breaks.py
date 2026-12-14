# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The part's sharp convex edges for Verify to check for deburring
(model.edge_breaks), taken from the Job's model clones and put into the
setup's coordinates as engine.verify puts the part's triangles.

An edge counts when it joins two faces of a solid, their normals at least
SHARP_DEG apart (a fillet's edges are tangent), and the solid bends away
from it (convex: no burr in an inner corner). Its points are STEP_MM apart
(more on a long part, at most MAX_POINTS in all), its ends left out: at a
corner three edges meet.
"""

import math

import numpy as np

from avangardecam.engine import freecad_cam as cam
from avangardecam.engine import op_zero
from avangardecam.model import edge_breaks as model
from avangardecam.model import verify as model_verify

SHARP_DEG = 30.0
STEP_MM = 0.5
MAX_POINTS = 30_000
_PROBE_MM = 0.02  # beside the edge, to tell convex from concave

# the edges of each setup (by its Job's name), while its shapes stay the same
_found = {}


def _key(job):
    return (job.Document.Name, job.Name, str(op_zero.to_default(job)),
            tuple((c.Name, c.Shape.hashCode(), str(c.Placement)) for c in job.Model.Group if getattr(c, "Shape", None) is not None))  # fmt: skip


def _normal(face, point):
    import FreeCAD

    u, v = face.Surface.parameter(FreeCAD.Vector(*point))
    n = face.normalAt(u, v)
    return (n.x, n.y, n.z)


def _faces_of_edges(solid):
    """{edge's hash: [faces]} of a solid, its faces as they bound it."""
    found = {}
    for face in solid.Faces:
        for edge in face.Edges:
            found.setdefault(edge.hashCode(), []).append(face)
    return found


def _convex(solid, point, n1, n2):
    import FreeCAD

    d = np.subtract(n1, n2)
    if float(np.linalg.norm(d)) < 1e-9:
        return False
    d = d / np.linalg.norm(d) * _PROBE_MM
    out = [not solid.isInside(FreeCAD.Vector(*(np.add(point, s * d))), 1e-6, False) for s in (1.0, -1.0)]
    return all(out)


def _edges_of(name, shape, step):
    """(Edge, its points, its normals) of a shape's solids, in the Job's coordinates."""
    result = []
    numbers = {e.hashCode(): i + 1 for i, e in enumerate(shape.Edges)}
    cos_sharp = math.cos(math.radians(SHARP_DEG))
    for solid in shape.Solids:
        faces = _faces_of_edges(solid)
        for edge in solid.Edges:
            two = faces.get(edge.hashCode(), [])
            if len(two) != 2 or edge.Length < 1e-6 or getattr(edge, "Degenerated", False):
                continue
            count = max(1, int(math.ceil(edge.Length / step)))
            # evenly along its length, the ends left out
            at = [edge.getParameterByLength((i + 0.5) / count * edge.Length) for i in range(count)]
            points = [tuple(edge.valueAt(t)) for t in at]
            middle = points[len(points) // 2]
            m1, m2 = _normal(two[0], middle), _normal(two[1], middle)
            if float(np.dot(m1, m2)) > cos_sharp or not _convex(solid, middle, m1, m2):
                continue
            flat = [getattr(f.Surface, "TypeId", "") == "Part::GeomPlane" for f in two]
            normals = []
            for p in points:
                normals.append([m if is_flat else _normal(f, p) for f, m, is_flat in zip(two, (m1, m2), flat)])
            label = "Edge{}".format(numbers.get(edge.hashCode(), 0))
            result.append((name + label, np.array(points, float), np.array(normals, float), float(edge.Length)))
    return result


def edges(job):
    """The part's sharp convex edges (model.edge_breaks.Edge) in the
    setup's coordinates (its default zero point's); reads FreeCAD, in its
    thread. Worked out again only when a shape of the model changed."""
    key = _key(job)
    if key in _found.get(job.Name, ()):
        return _found[job.Name][key]
    clones = [c for c in job.Model.Group if getattr(c, "Shape", None) is not None and not c.Shape.isNull()]
    length = sum(e.Length for c in clones for e in c.Shape.Edges)
    step = max(STEP_MM, length / MAX_POINTS)
    found = []
    for clone in clones:
        # the model's own label: the same edge in each setup has the same name
        name = "" if len(clones) == 1 else "{}: ".format(cam._original(clone).Label)
        found += _edges_of(name, clone.Shape, step)
    turn = op_zero.to_default(job)
    rotate = np.eye(3) if turn is None else np.array(turn.toMatrix().A, float).reshape(4, 4)[:3, :3]
    result = tuple(
        model.Edge(label, op_zero.on_default(job, points), normals @ rotate.T, length)
        for label, points, normals, length in found
    )  # fmt: skip
    _found[job.Name] = {key: result}
    return result


def later_setups(job, post=None):
    """What model.edge_breaks.later needs of the setups after job: (its
    label, its edges, its checked operations' labels, the operations); reads
    FreeCAD, in its thread. post: the machine's postprocessor, as for Verify."""
    from avangardecam.post import machines

    doc = job.Document
    jobs = cam.setups(doc)
    index = jobs.index(job)
    if index + 1 >= len(jobs):
        return []
    program = cam.nc_program(doc, "VERIFY")
    machine = machines.able(post, program)
    result = []
    for other, setup in zip(jobs[index + 1:], program.setups[index + 1:]):
        if not setup.operations:
            continue
        tools = {t.number: t.tool for t in cam.project_tools(other)}
        try:
            planned = model_verify.plan(setup, tools, machine.retract_z_mm, machine.start_z_mm, machine.anew)
        except ValueError:  # a tool not in the project: Verify of that setup says so
            continue
        checked = [p for p in planned if p.kind not in model_verify.NOT_CHECKED]
        result.append((other.Label, edges(other), [p.label for p in checked], [p.operation for p in checked]))
    return result
