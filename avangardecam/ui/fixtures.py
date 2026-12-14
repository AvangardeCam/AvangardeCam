# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Others > Fixture (user 2026-12-14): a vise for the active setup, with
one jaw or two and the parallels the user puts in (stuck to the inside of
each jaw). The vise is drawn in 3D around the stock (draw, called by
ui.scene) and listed under the setup in the project list: a right click on
the vise edits or deletes it, a right click on a jaw edits that jaw alone
(moved along X, Y and Z, its size, its parallel and the parallel's
height). Every change is one undo step.

Only drawn for now: Simulate, Verify and the program do not know it yet.
"""

import FreeCADGui

from PySide import QtWidgets

from avangardecam import tr
from avangardecam.engine import ProjectError
from avangardecam.engine import fixtures as engine
from avangardecam.model import fixtures as model
from avangardecam.ui import manual, window_fit

_NODE_NAME = "AvangardeCamFixture"
JAW_COLOR = (0.45, 0.52, 0.60)
PARALLEL_COLOR = (0.93, 0.62, 0.20)
TRANSPARENCY = 0.15

MANUAL = (
    "A vise for the setup: one jaw or two, standing at the sides of the stock across the clamping axis, and a "
    "parallel stuck to the inside of each jaw. The stock rests on the highest parallel; all of them stand on the "
    "vise's bed, so a lower one leaves a gap. The vise follows the stock: other allowances or a moved zero point "
    "keep the jaws at its sides.\n\nIn the project list the vise is under its setup. A right click on it: Edit "
    "vise..., Delete. A right click on a jaw: Edit jaw... moves that jaw along the setup's X, Y and Z (its parallel "
    "goes with it) and changes its size, its parallel and the parallel's height.\n\nFor now the vise is only "
    "drawn: Simulate, Verify and the NC program do not check the tool against it yet."
)


# -- drawing ---------------------------------------------------------------------------


def draw(job, on):
    """Draw the setup's vise (on) or take it away, in the setup's node (which
    ui.scene draws on the zero point, like the stock)."""
    vo = getattr(job, "ViewObject", None)
    if vo is None:
        return
    root = vo.RootNode
    for i in reversed(range(root.getNumChildren())):
        if root.getChild(i).getName() == _NODE_NAME:
            root.removeChild(i)
    found = engine.blocks(job) if on else []
    if not found:
        return
    from pivy import coin

    node = coin.SoSeparator()
    node.setName(_NODE_NAME)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE  # clicks go to the part and the stock
    node.addChild(pick)
    for block in found:
        node.addChild(_box(coin, block.bounds, JAW_COLOR if block.part == "jaw" else PARALLEL_COLOR))
    root.addChild(node)


def _box(coin, bounds, color):
    sep = coin.SoSeparator()
    at = coin.SoTranslation()
    at.translation.setValue(
        (bounds.x_min + bounds.x_max) / 2.0, (bounds.y_min + bounds.y_max) / 2.0, (bounds.z_min + bounds.z_max) / 2.0
    )
    sep.addChild(at)
    cube = coin.SoCube()
    cube.width, cube.height, cube.depth = bounds.size
    edges = coin.SoSeparator()
    style = coin.SoDrawStyle()
    style.style = coin.SoDrawStyle.LINES
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    black = coin.SoBaseColor()
    black.rgb.setValue(0.1, 0.1, 0.1)
    for child in (style, light, black, cube):
        edges.addChild(child)
    sep.addChild(edges)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*color)
    material.transparency.setValue(TRANSPARENCY)
    sep.addChild(material)
    sep.addChild(cube)
    return sep


# -- texts --------------------------------------------------------------------------------


def vise_text(vise):
    return tr(model.vise_name(vise))


def jaw_text(vise, index):
    jaw = vise.jaws[index]
    name = tr(model.jaw_name(vise, index))
    if jaw.parallel is None:
        return "{}  ({})".format(name, tr("no parallel"))
    return "{}  ({} {:g} × {:g})".format(name, tr("parallel"), jaw.parallel.thickness_mm, jaw.parallel.height_mm)


def grip_text(job, index):
    from avangardecam.ui import details

    found = engine.grip(job, index)
    if found is None:
        return details.NONE
    held, above = found
    if held <= 0.0:
        return tr("does not reach the stock")
    if above >= 0.0:
        return tr("holds {}, the stock {} above the jaw").format(details.mm(held), details.mm(above))
    return tr("holds {}, the stock {} below the top of the jaw").format(details.mm(held), details.mm(-above))


# -- windows ---------------------------------------------------------------------------------


def _length(value, minimum=0.0, maximum=model.MAX_MM, name=""):
    from avangardecam.ui import details

    box = details.length_box(value, minimum, maximum)
    if name:
        box.setObjectName(name)
    return box


def _value(box):
    return float(box.property("rawValue"))


class ParallelFields:
    """A check box "Parallel" and its thickness and height."""

    def __init__(self, form, parallel, name):
        self.on = QtWidgets.QCheckBox(tr("Parallel stuck to the jaw"))
        self.on.setObjectName(name + "On")
        self.on.setToolTip(tr("A parallel on the inside of the jaw, under the stock; the stock rests on the highest one"))  # fmt: skip
        shown = parallel or model.Parallel()
        self.on.setChecked(parallel is not None)
        self.thickness_box = _length(shown.thickness_mm, 0.0, model.MAX_MM, name + "Thickness")
        self.thickness_box.setToolTip(tr("Across the jaw"))
        self.height_box = _length(shown.height_mm, 0.0, model.MAX_MM, name + "Height")
        self.height_box.setToolTip(tr("From the vise's bed; the higher the parallel, the more of the stock stands above the jaw"))  # fmt: skip
        form.addRow(self.on)
        form.addRow(tr("Parallel thickness") + ":", self.thickness_box)
        form.addRow(tr("Parallel height") + ":", self.height_box)
        self.on.toggled.connect(self._enable)
        self._enable(self.on.isChecked())

    def _enable(self, on):
        self.thickness_box.setEnabled(on)
        self.height_box.setEnabled(on)

    def parallel(self):
        if not self.on.isChecked():
            return None
        return model.Parallel(_value(self.thickness_box), _value(self.height_box))


class ViseDialog(QtWidgets.QDialog):
    """A new vise, or the vise of a setup changed as a whole: one jaw or two,
    across X or Y, the jaws' size and each jaw's parallel. vise() after exec()."""

    def __init__(self, job, vise=None, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setObjectName("AvangardeCamViseDialog")
        self.setWindowTitle(tr("Fixture"))
        self.old = vise
        start = vise or model.two_jaws()
        box = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        box.addLayout(form)
        form.addRow(tr("Setup") + ":", QtWidgets.QLabel(job.Label))
        self.layout_choice = QtWidgets.QComboBox()
        self.layout_choice.setObjectName("AvangardeCamViseLayout")
        self.layout_choice.addItem(tr("Vise, two jaws"), 2)
        self.layout_choice.addItem(tr("Vise, one jaw"), 1)
        self.layout_choice.setCurrentIndex(0 if len(start.jaws) == 2 else 1)
        form.addRow(tr("Fixture") + ":", self.layout_choice)
        self.along = QtWidgets.QComboBox()
        self.along.setObjectName("AvangardeCamViseAlong")
        self.along.addItem(tr("Across Y (the stock held at its Y sides)"), model.ALONG_Y)
        self.along.addItem(tr("Across X (the stock held at its X sides)"), model.ALONG_X)
        self.along.setCurrentIndex(0 if start.along == model.ALONG_Y else 1)
        form.addRow(tr("Jaws") + ":", self.along)
        first = start.jaws[0]
        self.width_box = _length(first.width_mm, 0.0, model.MAX_MM, "AvangardeCamViseJawWidth")
        self.width_box.setToolTip(tr("Along the jaw"))
        self.height_box = _length(first.height_mm, 0.0, model.MAX_MM, "AvangardeCamViseJawHeight")
        self.height_box.setToolTip(tr("From the vise's bed"))
        self.thickness_box = _length(first.thickness_mm, 0.0, model.MAX_MM, "AvangardeCamViseJawThickness")
        self.thickness_box.setToolTip(tr("Across the jaw"))
        form.addRow(tr("Jaw width") + ":", self.width_box)
        form.addRow(tr("Jaw height") + ":", self.height_box)
        form.addRow(tr("Jaw thickness") + ":", self.thickness_box)
        self.parallels = []
        for index, name in ((model.FIXED, "Fixed"), (model.MOVING, "Moving")):
            group = QtWidgets.QGroupBox()
            group.setObjectName("AvangardeCamVise{}Group".format(name))
            inner = QtWidgets.QFormLayout(group)
            jaw = start.jaws[index] if index < len(start.jaws) else start.jaws[0]
            self.parallels.append((group, ParallelFields(inner, jaw.parallel, "AvangardeCamVise{}Parallel".format(name))))
            box.addWidget(group)
        if vise is not None:
            note = QtWidgets.QLabel(tr("The jaws keep how far they were moved; the size here is given to both."))
            note.setWordWrap(True)
            box.addWidget(note)
        self.message = QtWidgets.QLabel()
        self.message.setObjectName("AvangardeCamViseMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #c0392b;")
        box.addWidget(self.message)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("Add vise") if vise is None else tr("Change vise"))
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        manual.add_button(buttons, tr("Fixture"), tr(MANUAL))
        box.addWidget(buttons)
        self.layout_choice.currentIndexChanged.connect(self._titles)
        self._titles()
        self.setMinimumWidth(460)
        window_fit.fit_contents(self)

    def _count(self):
        return int(self.layout_choice.currentData())

    def _titles(self, *_args):
        count = self._count()
        probe = model.Vise(tuple(model.Jaw() for _ in range(count)))
        for index, (group, _fields) in enumerate(self.parallels):
            group.setVisible(index < count)
            group.setTitle(tr(model.jaw_name(probe, index)))

    def vise(self):
        jaws = []
        for index in range(self._count()):
            old = self.old.jaws[index] if self.old is not None and index < len(self.old.jaws) else model.Jaw()
            jaws.append(
                model.Jaw(
                    _value(self.width_box),
                    _value(self.height_box),
                    _value(self.thickness_box),
                    old.shift_x_mm,
                    old.shift_y_mm,
                    old.shift_z_mm,
                    self.parallels[index][1].parallel(),
                )
            )
        return model.Vise(tuple(jaws), self.along.currentData())

    def _accept(self):
        try:
            self.vise().validate()
        except model.FixtureError as exc:
            self.message.setText(tr(str(exc)))
            return
        self.accept()


class JawDialog(QtWidgets.QDialog):
    """One jaw: moved along the setup's axes, its size and its parallel. jaw() after exec()."""

    def __init__(self, job, vise, index, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setObjectName("AvangardeCamJawDialog")
        self.setWindowTitle(tr("Edit jaw"))
        self.job, self.vise, self.index = job, vise, index
        jaw = vise.jaws[index]
        box = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        box.addLayout(form)
        form.addRow(tr("Setup") + ":", QtWidgets.QLabel(job.Label))
        form.addRow(tr("Jaw") + ":", QtWidgets.QLabel(tr(model.jaw_name(vise, index))))
        self.shift = []
        for axis, value in zip("XYZ", jaw.shift):
            field = _length(value, -model.MAX_SHIFT_MM, model.MAX_SHIFT_MM, "AvangardeCamJawShift" + axis)
            field.setToolTip(tr("How far the jaw (with its parallel) is moved along the setup's {} axis from where it holds the stock; minus: the other way").format(axis))  # fmt: skip
            form.addRow(tr("Move {}").format(axis) + ":", field)
            self.shift.append(field)
        self.width_box = _length(jaw.width_mm, 0.0, model.MAX_MM, "AvangardeCamJawWidth")
        self.height_box = _length(jaw.height_mm, 0.0, model.MAX_MM, "AvangardeCamJawHeight")
        self.thickness_box = _length(jaw.thickness_mm, 0.0, model.MAX_MM, "AvangardeCamJawThickness")
        form.addRow(tr("Jaw width") + ":", self.width_box)
        form.addRow(tr("Jaw height") + ":", self.height_box)
        form.addRow(tr("Jaw thickness") + ":", self.thickness_box)
        self.parallel = ParallelFields(form, jaw.parallel, "AvangardeCamJawParallel")
        self.grip = QtWidgets.QLabel(grip_text(job, index))
        self.grip.setObjectName("AvangardeCamJawGrip")
        self.grip.setWordWrap(True)
        form.addRow(tr("Grip now") + ":", self.grip)
        self.message = QtWidgets.QLabel()
        self.message.setObjectName("AvangardeCamJawMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #c0392b;")
        box.addWidget(self.message)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("Change jaw"))
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        manual.add_button(buttons, tr("Fixture"), tr(MANUAL))
        box.addWidget(buttons)
        self.setMinimumWidth(420)
        window_fit.fit_contents(self)

    def jaw(self):
        x, y, z = (_value(f) for f in self.shift)
        return model.Jaw(
            _value(self.width_box), _value(self.height_box), _value(self.thickness_box), x, y, z, self.parallel.parallel()
        )

    def _accept(self):
        try:
            self.jaw().validate()
        except model.FixtureError as exc:
            self.message.setText(tr(str(exc)))
            return
        self.accept()


# -- changing the project (one undo step each) ---------------------------------------------


def _warn(text):
    QtWidgets.QMessageBox.warning(FreeCADGui.getMainWindow(), tr("Fixture"), text)


def _change(job, step, fn):
    doc = job.Document
    doc.openTransaction(step)
    try:
        fn()
    except ProjectError as exc:
        doc.abortTransaction()
        _warn(str(exc))
        return False
    doc.commitTransaction()  # no recompute: nothing of FreeCAD's depends on the vise; the list is refreshed by the caller
    return True


def _select(kind, name):
    from avangardecam import handlers

    handlers._select(kind, name)


def ask(job, vise=None):
    """Others > Fixture: the window (a vise given: none, for tests), then the
    vise set on the setup. A setup with a vise already: the vise changed."""
    old = engine.vise_of(job)
    if vise is None:
        dialog = ViseDialog(job, old)
        if not dialog.exec():
            return False
        vise = dialog.vise()
    step = tr("Fixture") if old is None else tr("Change vise")
    if not _change(job, step, lambda: engine.set_vise(job, vise)):
        return False
    _select(FIXTURE, job.Name)
    return True


def edit_jaw(job, index, jaw=None):
    """A right click on a jaw > Edit jaw... (a jaw given: no window, for tests)."""
    vise = engine.vise_of(job)
    if vise is None or index >= len(vise.jaws):
        return False
    if jaw is None:
        dialog = JawDialog(job, vise, index)
        if not dialog.exec():
            return False
        jaw = dialog.jaw()
    if not _change(job, tr("Edit jaw"), lambda: engine.set_jaw(job, index, jaw)):
        return False
    _select(JAW, jaw_key(job, index))
    return True


def delete(job):
    if engine.vise_of(job) is None:
        return False
    if not _change(job, tr("Delete fixture"), lambda: engine.remove(job)):
        return False
    _select("setup", job.Name)
    return True


# -- the project list ------------------------------------------------------------------------

FIXTURE = "fixture"  # kinds of the project list's entries; the fixture's name is its Job's
JAW = "jaw"  # name "<Job name>:<index>"


def jaw_key(job, index):
    return "{}:{}".format(job.Name, index)


def split_jaw_key(name):
    job_name, _sep, index = name.rpartition(":")
    return job_name, int(index)


def add_to_list(panel, setup_item, job):
    """The setup's vise and its jaws under the setup's entry (called after the stock is added)."""
    vise = engine.vise_of(job)
    if vise is None:
        return
    item = panel._add_item(setup_item, FIXTURE, job.Name, vise_text(vise))
    item.setToolTip(0, tr("Right click: Edit vise..., Delete"))
    for index in range(len(vise.jaws)):
        child = panel._add_item(item, JAW, jaw_key(job, index), jaw_text(vise, index))
        child.setToolTip(0, tr("Right click: Edit jaw... (move it, its size, its parallel)"))
    item.setExpanded(True)


def entry(doc, kind, name):
    """(job, jaw index or None) of a FIXTURE or JAW entry, or None."""
    if doc is None:
        return None
    if kind == FIXTURE:
        job = doc.getObject(name)
        return (job, None) if job is not None and engine.vise_of(job) is not None else None
    if kind == JAW:
        job_name, index = split_jaw_key(name)
        job = doc.getObject(job_name)
        vise = engine.vise_of(job) if job is not None else None
        return (job, index) if vise is not None and index < len(vise.jaws) else None
    return None


def menu(job, index, parent=None):
    """The menu of a right click on the vise (index None) or on one jaw."""
    result = QtWidgets.QMenu(parent)
    result.setObjectName("AvangardeCamFixtureMenu")
    result.setToolTipsVisible(True)
    if index is None:
        action = result.addAction(tr("Edit vise..."))
        action.setObjectName("AvangardeCamEditVise")
        action.setToolTip(tr("One jaw or two, across X or Y, the jaws' size and the parallels"))
        action.triggered.connect(lambda: ask(job))
        result.addSeparator()
        action = result.addAction(tr("Delete"))
        action.setObjectName("AvangardeCamDeleteFixture")
        action.setToolTip(tr("Take the vise away from the setup"))
        action.triggered.connect(lambda: delete(job))
    else:
        action = result.addAction(tr("Edit jaw..."))
        action.setObjectName("AvangardeCamEditJaw")
        action.setToolTip(tr("Move this jaw along X, Y and Z, change its size, its parallel and the parallel's height"))  # fmt: skip
        action.triggered.connect(lambda: edit_jaw(job, index))
    return result


def view(job, index):
    """The details of the vise or of one jaw."""
    from avangardecam.ui import details

    vise = engine.vise_of(job)
    if index is None:
        result = details.DetailsView(vise_text(vise), tr("Right click on the vise or on a jaw in the list to change it. For now only drawn: Simulate, Verify and the program do not check the tool against it yet."))  # fmt: skip
        result.add_row(tr("Setup"), job.Label)
        result.add_row(tr("Jaws"), tr("across Y") if vise.along == model.ALONG_Y else tr("across X"))
        for i in range(len(vise.jaws)):
            result.add_row(tr(model.jaw_name(vise, i)), grip_text(job, i))
        result.add_button(tr("Edit vise..."), lambda: ask(job), "AvangardeCamEditViseButton")
        return result
    jaw = vise.jaws[index]
    result = details.DetailsView(tr(model.jaw_name(vise, index)), tr("Right click on the jaw in the list to change it."))  # fmt: skip
    result.add_row(tr("Size"), "{} × {} × {}".format(details.mm(jaw.width_mm), details.mm(jaw.height_mm), details.mm(jaw.thickness_mm)))  # fmt: skip
    result.add_row(tr("Moved"), "X {:+.2f}  Y {:+.2f}  Z {:+.2f} mm".format(*(v + 0.0 for v in jaw.shift)))
    if jaw.parallel is None:
        result.add_row(tr("Parallel"), tr("none"))
    else:
        result.add_row(tr("Parallel"), "{} × {}".format(details.mm(jaw.parallel.thickness_mm), details.mm(jaw.parallel.height_mm)))  # fmt: skip
    result.add_row(tr("Grip"), grip_text(job, index))
    result.add_button(tr("Edit jaw..."), lambda: edit_jaw(job, index), "AvangardeCamEditJawButton")
    return result
