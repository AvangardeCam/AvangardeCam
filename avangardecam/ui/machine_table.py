# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The machine's table drawn under the setup's fixture (model.machine_table),
for the machine of the postprocessor chosen last (File > Export NC
program), and the preset that follows from it."""

from avangardecam import tr
from avangardecam.engine import machine_table as engine
from avangardecam.model import machine_table as model

_NODE_NAME = "AvangardeCamTable"
COLORS = {"land": (0.62, 0.64, 0.66), "base": (0.42, 0.44, 0.46)}


def machine():
    """The machine the setups are made for: the last postprocessor's, None
    when its table is not known."""
    from avangardecam.ui import postprocessors

    return model.find(postprocessors.last().key)


def draw(job, on):
    """Draw the table under the setup's fixture (on) or take it away."""
    vo = getattr(job, "ViewObject", None)
    if vo is None:
        return
    root = vo.RootNode
    for i in reversed(range(root.getNumChildren())):
        if root.getChild(i).getName() == _NODE_NAME:
            root.removeChild(i)
    found = engine.blocks(job, machine()) if on else []
    if not found:
        return
    from pivy import coin

    from avangardecam.ui.fixtures import _box

    node = coin.SoSeparator()
    node.setName(_NODE_NAME)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    node.addChild(pick)
    for block in found:
        node.addChild(_box(coin, block.bounds, COLORS[block.part]))
    root.addChild(node)


def preset_row(job):
    """(label, text) of the preset on the machine, or None."""
    found = machine()
    at = engine.preset(job, found)
    if at is None:
        return None
    from avangardecam.ui import details

    text = "   ".join("{} {}".format(axis, details.mm(v)) for axis, v in zip("XYZ", at))
    return "{} ({})".format(tr("Preset"), found.name), text
