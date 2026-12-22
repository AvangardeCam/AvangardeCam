# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""What an Adaptive leaves out although there is material (user,
2026-12-22: never without a word).

libarea leaves an area out without saying so when it finds no way into it.
engine.adaptive.pieces notes such areas here (LeftOut) when the user would
expect them cleared: the tool fits in with its smallest helix, or a floor
picked for the operation lies there. A hole smaller than the tool in a
whole model is not one: it is drilled.

They are kept with the operation (LEFT_PROPERTY, hidden, as JSON), shown
in red in its details (ui.details) and said in FreeCAD's report view.
"""

import json
from typing import NamedTuple

import Path

LEFT_PROPERTY = "AvangardeAdaptiveLeft"


class LeftOut(NamedTuple):
    """An area no path was found for: its box (the setup's coordinates) and
    the lowest level of it."""

    x_min: float
    x_max: float
    y_min: float
    y_max: float
    level: float


def box(shape, level):
    """The LeftOut of an area (flat on Z0)."""
    b = shape.BoundBox
    return LeftOut(*(round(v, 2) + 0.0 for v in (b.XMin, b.XMax, b.YMin, b.YMax, level)))


def merged(found):
    """The same area on several levels: once, with the lowest."""
    lowest = {}
    for area in found:
        lowest[area[:4]] = min(area.level, lowest.get(area[:4], area.level))
    return [LeftOut(*key, level) for key, level in lowest.items()]


def keep(op, found):
    """Keep what op (an Adaptive) leaves out and say it in the report view."""
    found = merged(found)
    value = json.dumps(found) if found else ""
    if not hasattr(op, LEFT_PROPERTY):
        if not value:
            return
        op.addProperty("App::PropertyString", LEFT_PROPERTY, "AvangardeCam", "Areas with material it has no path for")
        op.setEditorMode(LEFT_PROPERTY, 2)
    if getattr(op, LEFT_PROPERTY) != value:
        setattr(op, LEFT_PROPERTY, value)
    if found:
        Path.Log.warning("{}: {}".format(op.Label, text(found)))


def of(op):
    """[LeftOut] of an Adaptive as it was last computed."""
    try:
        return [LeftOut(*area) for area in json.loads(getattr(op, LEFT_PROPERTY, "") or "[]")]
    except (TypeError, ValueError):
        return []


HEADER = "Not cleared: there is material here, but no path into it was found. Try a smaller tool, a smaller Finish XY or the offset pattern."  # fmt: skip
ROW = "X {:.1f} to {:.1f}, Y {:.1f} to {:.1f}, down to Z {:.2f} mm"
MORE = "and {} more"
ROWS = 4


def text(found, translate=lambda s: s):
    """The warning for areas left out, "" for none; translate: the GUI's tr."""
    if not found:
        return ""
    rows = [translate(ROW).format(*area) for area in found[:ROWS]]
    if len(found) > ROWS:
        rows.append(translate(MORE).format(len(found) - ROWS))
    return translate(HEADER) + "\n" + "\n".join(rows)
