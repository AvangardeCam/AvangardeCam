# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The fixture of a setup (Others > Fixture): a vise saved on the setup's
Job (AvangardeFixture, model.fixtures.to_text), so it goes with the setup,
is undone with it and leaves no objects of its own in the document. Its
boxes are laid out anew around the stock as it is (model.fixtures.blocks):
a stock with other allowances or a zero point moved keep the jaws at the
stock's sides.
"""

from avangardecam.engine import ProjectError
from avangardecam.engine import freecad_cam as cam
from avangardecam.model import fixtures as model

PROPERTY = "AvangardeFixture"
_GROUP = "AvangardeCam"


def vise_of(job):
    """The setup's vise (model.fixtures.Vise) or None."""
    if job is None:
        return None
    return model.from_text(getattr(job, PROPERTY, ""))


def set_vise(job, vise):
    """Give the setup this vise (None: no fixture)."""
    if vise is not None:
        try:
            vise.validate()
        except model.FixtureError as exc:
            raise ProjectError(str(exc))
    if not hasattr(job, PROPERTY):
        if vise is None:
            return
        job.addProperty("App::PropertyString", PROPERTY, _GROUP, "The setup's fixture (a vise), AvangardeCam's text")
        job.setEditorMode(PROPERTY, 1)
        try:
            job.setPropertyStatus(PROPERTY, "NoRecompute")  # FreeCAD's Job does not use it
        except Exception:
            pass
    setattr(job, PROPERTY, model.to_text(vise) if vise is not None else "")


def set_jaw(job, index, jaw):
    vise = vise_of(job)
    if vise is None or not 0 <= index < len(vise.jaws):
        raise ProjectError("{} has no such jaw.".format(job.Label))
    set_vise(job, vise.with_jaw(index, jaw))


def remove(job):
    set_vise(job, None)


def blocks(job):
    """The vise's boxes in the setup's coordinates (the Job's), or []."""
    vise = vise_of(job)
    if vise is None or job.Stock is None:
        return []
    return model.blocks(vise, cam.stock_bounds(job))


def grip(job, index):
    vise = vise_of(job)
    if vise is None or job.Stock is None:
        return None
    return model.grip(vise, index, cam.stock_bounds(job))


def shapes(job):
    """The boxes as solids (Block, Part shape) in the Job's coordinates,
    for checks against the tool."""
    import FreeCAD
    import Part

    result = []
    for block in blocks(job):
        b = block.bounds
        sx, sy, sz = b.size
        result.append((block, Part.makeBox(sx, sy, sz, FreeCAD.Vector(b.x_min, b.y_min, b.z_min))))
    return result
