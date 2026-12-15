# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The eye in the project list's second column for the entries drawn in 3D,
as the fixture's parts have it (ui.fixtures): each model, sketch, stock and
operation, and the groups Model, Sketches and Operations (all their entries
at once). A click hides the entry in 3D or shows it again.

Only the view: a hidden model, stock or operation stays in the program, in
Verify and in Play. A sketch is hidden with FreeCAD's own visibility, so
that is saved with the project (ui.sketch_visibility); the others are not
saved (ui.scene keeps them while FreeCAD runs). A hidden model or stock has
"(hidden)" after its name, grey, as an operation and a sketch.
"""

import FreeCAD
from PySide import QtGui

from avangardecam import tr
from avangardecam.engine import freecad_cam as cam
from avangardecam.ui import icons, scene, sketch_visibility

EYE_COLUMN = 1  # the column of ui.fixtures' eyes


def _kinds():
    from avangardecam.ui import project_panel as p

    return p


def _sketches(doc):
    return [o for o in doc.Objects if cam.owner(o) == ("sketch", o)]


def objects(panel, item):
    """The document objects an entry's eye hides: one, or a group's all; [] = no eye."""
    p = _kinds()
    doc = FreeCAD.ActiveDocument
    if doc is None or item is None:
        return []
    kind, name = item.data(0, p.KIND_ROLE), item.data(0, p.NAME_ROLE)
    if kind in (p.MODEL, p.SKETCH, p.STOCK, p.OPERATION):
        obj = doc.getObject(name)
        return [obj] if obj is not None else []
    if kind != p.GROUP:
        return []
    key, job_name = p._split_group_key(name)
    if key == "model":
        return list(cam.models(doc))
    if key == "sketches":
        return _sketches(doc)
    if key == "operations":
        job = doc.getObject(job_name)
        return list(cam.operations(job)) if job is not None else []
    return []


def _is_sketch(obj):
    return cam.owner(obj) == ("sketch", obj)


def hidden(obj):
    return sketch_visibility.hidden(obj) if _is_sketch(obj) else scene.hidden(obj)


def set_hidden(found, hide):
    """Hide the objects in 3D or show them again, the 3D view drawn once."""
    for obj in found:
        if _is_sketch(obj):
            sketch_visibility.set_hidden(obj, hide)
    scene.set_all_hidden([o for o in found if not _is_sketch(o)], hide)


def mark(panel, item):
    """The eye of an entry drawn in 3D; a hidden model or stock also grey with "(hidden)"."""
    p = _kinds()
    found = objects(panel, item)
    if not found:
        return
    is_hidden = all(hidden(o) for o in found)
    item.setIcon(EYE_COLUMN, icons.get("AvangardeCam_EyeHidden" if is_hidden else "AvangardeCam_Eye"))
    if item.data(0, p.KIND_ROLE) == p.GROUP:
        tip = tr("All hidden in 3D: click to show them") if is_hidden else tr("Click to hide them all in 3D")
    else:
        tip = tr("Hidden in 3D: click to show it") if is_hidden else tr("Click to hide it in 3D")
    item.setToolTip(EYE_COLUMN, tip + ". " + tr("Only the view: it stays in the program"))
    if is_hidden and item.data(0, p.KIND_ROLE) in (p.MODEL, p.STOCK):
        item.setText(0, "{}  ({})".format(item.text(0), tr("hidden")))
        item.setForeground(0, item.treeWidget().palette().brush(QtGui.QPalette.Disabled, QtGui.QPalette.Text))


def mark_all(panel):
    for item in panel._items():
        mark(panel, item)


def clicked(panel, item):
    """A click on the eye column of an entry: hidden or shown. False: no eye there."""
    found = objects(panel, item)
    if not found:
        return False
    set_hidden(found, not all(hidden(o) for o in found))
    panel.refresh()  # the eyes and the marks after the names
    return True
