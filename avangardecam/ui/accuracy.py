# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Choosing the accuracy of a stock model (model.accuracy) in a window:
Rough, Medium, Fine, each with the size of its cells on the stock."""

from avangardecam import tr
from avangardecam.engine import freecad_cam as cam
from avangardecam.model import accuracy


def stock_of(job):
    """The stock box of a setup, None when it has none."""
    try:
        return cam.stock_bounds(job)
    except Exception:  # said when the work starts
        return None


def fill(combo, stock, number):
    """The levels in a combo box (their number is its data), number's
    chosen; stock: model.stock.Bounds, or None (no sizes)."""
    combo.blockSignals(True)
    combo.clear()
    for level in accuracy.LEVELS:
        name = tr(level.name)
        if stock is not None:
            name = "{} ({})".format(name, tr("cells of {:.2f} mm").format(accuracy.cell_mm(stock, level.number)))
        combo.addItem(name, level.number)
    combo.setCurrentIndex([v.number for v in accuracy.LEVELS].index(number))
    combo.blockSignals(False)
