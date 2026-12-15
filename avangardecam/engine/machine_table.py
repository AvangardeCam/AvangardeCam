# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The machine's table under a setup's fixture (model.machine_table): laid
under the vises as engine.fixtures lays them, in the setup's coordinates
(the Job's). Nothing is saved: the table belongs to the machine, which is
the postprocessor's (post.machines)."""

from avangardecam.engine import fixtures
from avangardecam.model import machine_table as model


def top(job):
    """Where the middle of the table's top is in the Job's coordinates, or
    None (no fixture): along X and Y under the fixture as first laid out
    (a vise moved alone goes on the table) and moved with the vises when the
    part is moved in them (Move part), less how far the part was moved on
    the table (Fixture.moved); under the lowest vise."""
    at = model.under(fixtures.blocks(job))
    if at is None:
        return None
    from avangardecam.engine import freecad_cam as cam
    from avangardecam.model import fixtures as model_fixtures

    fixture = fixtures.fixture_of(job)
    stock = cam.stock_bounds(job)
    x, y, _z = model.under(model_fixtures.blocks(model_fixtures.unmoved(fixture), stock))
    mx, my = fixture.moved
    part = model_fixtures.part_offset(fixture, stock)  # the part moved in the vises: they go with the table
    if fixture.along == model_fixtures.ALONG_Y:
        x += part
    else:
        y += part
    return (x - mx, y - my, at[2])


def blocks(job, machine):
    """The table's boxes (model.machine_table.Block) or [] (no fixture, the
    table not turned on, or a machine whose table is not known)."""
    fixture = fixtures.fixture_of(job)
    at = top(job)
    if machine is None or at is None or not fixture.table:
        return []
    return model.blocks(machine.table, at)


def preset(job, machine):
    """The setup's zero in the machine's REF (X, Y, Z), or None."""
    at = top(job)
    if machine is None or at is None:
        return None
    return model.preset(machine, at)
