# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The fixture of a setup (Others > Fixture): one vise or two saved on the setup's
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


def fixture_of(job):
    """The setup's fixture (model.fixtures.Fixture) or None."""
    if job is None:
        return None
    return model.from_text(getattr(job, PROPERTY, ""))


def set_fixture(job, fixture, keep_part=True):
    """Give the setup this fixture (None: no fixture). keep_part: the part
    stays where it sits along the jaws (model.fixtures.repinned), the
    vises not changed stay where they stand; False for Move part."""
    if fixture is not None:
        try:
            fixture.validate()
        except model.FixtureError as exc:
            raise ProjectError(str(exc))
        if keep_part and job.Stock is not None:
            fixture = model.repinned(fixture_of(job), fixture, cam.stock_bounds(job))
    if not hasattr(job, PROPERTY):
        if fixture is None:
            return
        job.addProperty("App::PropertyString", PROPERTY, _GROUP, "The setup's fixture (vises), AvangardeCam's text")
        job.setEditorMode(PROPERTY, 1)
        try:
            job.setPropertyStatus(PROPERTY, "NoRecompute")  # FreeCAD's Job does not use it
        except Exception:
            pass
    setattr(job, PROPERTY, model.to_text(fixture) if fixture is not None else "")


def _fixture(job, vise, jaw=0):
    fixture = fixture_of(job)
    if fixture is None or not 0 <= vise < len(fixture.vises) or not 0 <= jaw < 2:
        raise ProjectError("{} has no such vise or jaw.".format(job.Label))
    return fixture


def set_vise(job, index, vise):
    set_fixture(job, _fixture(job, index).with_vise(index, vise))


def set_jaw(job, vise, index, jaw, own=None):
    """own: the moving jaw's own parallel (model.fixtures.Vise.with_jaw)."""
    set_fixture(job, _fixture(job, vise, index).with_jaw(vise, index, jaw, own))


def copy_vise(job, index):
    """A copy of a vise next to it; the others stay where they are."""
    _change_vises(job, index, model.copied)


def remove_vise(job, index):
    """Take a vise away (not the last one); the others stay where they are."""
    _change_vises(job, index, model.without)


def _change_vises(job, index, fn):
    fixture = _fixture(job, index)
    if job.Stock is None:
        raise ProjectError("{} has no stock.".format(job.Label))
    try:
        set_fixture(job, fn(fixture, cam.stock_bounds(job), index))
    except model.FixtureError as exc:
        raise ProjectError(str(exc))


def place_part(job, out, degrees=0.0):
    """Move part: the part sits along the jaws as out asks (a
    model.fixtures.PartOut; None: in the middle), first turned degrees
    about Z in the vise: that turns the setup's zero point with it (as
    Rotate 0-Point does), so the program changes."""
    from dataclasses import replace

    fixture = fixture_of(job)
    if fixture is None:
        raise ProjectError("{} has no fixture.".format(job.Label))
    if degrees % 360.0:
        cam.rotate_zero(job, degrees)
    set_fixture(job, replace(fixture, part_out=out), keep_part=False)


def remove(job):
    set_fixture(job, None)


def blocks(job):
    """The fixture's boxes in the setup's coordinates (the Job's), or []
    (none, or turned off)."""
    fixture = fixture_of(job)
    if fixture is None or not fixture.on or job.Stock is None:
        return []
    return model.blocks(fixture, cam.stock_bounds(job), section(job, fixture))


def grip(job, vise, index):
    fixture = fixture_of(job)
    if fixture is None or job.Stock is None:
        return None
    return model.grip(fixture, vise, index, cam.stock_bounds(job), section(job, fixture))


def section(job, fixture):
    """The part's section for the fixture's soft jaws (engine.soft_jaws), None without them."""
    if all(v.soft is None for v in fixture.vises):
        return None
    from avangardecam.engine import soft_jaws

    return soft_jaws.bands(job, fixture)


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
