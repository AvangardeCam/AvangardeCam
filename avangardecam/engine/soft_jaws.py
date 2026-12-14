# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The part's section that soft jaws are cut to (model.soft_jaws): the
material the setup starts from, in the setup's coordinates. A stock left
by another setup or a blank from a file is cut into the jaws as it is
(turned with the setup: a part snapped on a face at 45° lies in them at
45°); a stock that is a box as its box. Worked out once for a stock and a
fixture as they are (kept until one of them changes).
"""

from avangardecam.engine import freecad_cam as cam
from avangardecam.model import fixtures as model_fixtures
from avangardecam.model import soft_jaws as model

_CACHE = {}  # job's name -> (key, bands)


def _key(job, fixture, z1):
    from avangardecam.engine import next_setup

    src = next_setup.source(job) if next_setup.kind(job) != next_setup.STANDARD else None
    mesh = getattr(src, "Mesh", None)
    size = mesh.CountPoints if mesh is not None else None
    return (
        next_setup.kind(job), getattr(src, "Name", None), size, tuple(cam.stock_bounds(job)),
        str(cam.zero(job)), fixture.along, round(z1, 6), job.Stock.Shape.hashCode() if src is not None else None,
    )  # fmt: skip


def bands(job, fixture):
    """The part's section across the jaws for the fixture's soft jaws
    (model.soft_jaws.mesh_bands), or None: no soft jaws, or a stock that is a box."""
    soft = [v.soft for v in fixture.vises if v.soft is not None]
    if not soft or job.Stock is None:
        return None
    from avangardecam.engine import next_setup

    stock = cam.stock_bounds(job)
    z1 = stock.z_min + max(model.held(s, stock) for s in soft) + model.BAND_MM
    key = _key(job, fixture, z1)
    found = _CACHE.get(job.Name)
    if found is not None and found[0] == key:
        return found[1]
    mesh = next_setup.start_mesh(job)
    if mesh is None:
        result = None
    else:
        along_y = fixture.along == model_fixtures.ALONG_Y
        result = model.mesh_bands(mesh.vertices, mesh.triangles, along_y, stock.z_min, min(z1, stock.z_max))
    _CACHE[job.Name] = (key, result)
    return result
